"""Acts like an AI website: registers, signs in and calls tools over real HTTP."""

import base64
import hashlib
import json
from urllib.parse import parse_qs, urlsplit

import httpx

CLAUDE = "https://claude.ai/api/mcp/auth_callback"
HOST = "home.example.ts.net"
VERIFIER = "v" * 60
CHALLENGE = (
    base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")
)


class Website:
    def __init__(self, port: int, redirect: str = CLAUDE):
        self.http = httpx.Client(
            base_url=f"http://127.0.0.1:{port}", headers={"Host": HOST}, timeout=60
        )
        self.redirect = redirect
        self.client: dict = {}
        self.tokens: dict = {}

    def register(self, **changes) -> httpx.Response:
        body = {
            "redirect_uris": [self.redirect], "client_name": "Claude", "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        }  # fmt: skip
        response = self.http.post("/register", json=body | changes)
        self.client = response.json() if response.status_code == 201 else {}
        return response

    def authorize(self, **changes) -> httpx.Response:
        query = {
            "client_id": self.client["client_id"], "redirect_uri": self.redirect, "response_type": "code",
            "code_challenge": CHALLENGE, "code_challenge_method": "S256", "state": "st&te=1",
            "resource": f"https://{HOST}/mcp", "scope": "documents",
        }  # fmt: skip
        return self.http.get("/authorize", params=query | changes)

    def visit(self) -> str:
        """Follow the sign-in to the pairing page and return its path."""
        target = urlsplit(self.authorize().headers["location"])
        assert target.netloc == HOST and target.path == "/connect"
        return f"{target.path}?{target.query}"

    def type_code(self, page: str, code: str) -> httpx.Response:
        return self.http.post(page, data={"code": code})

    def exchange(self, code: str, **changes) -> httpx.Response:
        form = {
            "grant_type": "authorization_code", "code": code, "client_id": self.client["client_id"],
            "redirect_uri": self.redirect, "code_verifier": VERIFIER, "resource": f"https://{HOST}/mcp",
        }  # fmt: skip
        response = self.http.post("/token", data=form | changes)
        if response.status_code == 200:
            self.tokens = response.json()
        return response

    def refresh(self, token: str | None = None) -> httpx.Response:
        form = {"grant_type": "refresh_token", "refresh_token": token or self.tokens["refresh_token"],
                "client_id": self.client["client_id"]}  # fmt: skip
        return self.http.post("/token", data=form)

    def sign_in(self, code: str) -> "Website":
        assert self.register().status_code == 201
        answer = self.type_code(self.visit(), code)
        assert answer.status_code == 303, answer.text
        query = parse_qs(urlsplit(answer.headers["location"]).query)
        assert answer.headers["location"].startswith(self.redirect) and query["state"] == [
            "st&te=1"
        ]
        assert self.exchange(query["code"][0]).status_code == 200
        return self

    def rpc(
        self, method: str, params: dict | None = None, token: str | None = None
    ) -> httpx.Response:
        headers = {
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token or self.tokens.get('access_token', '')}",
        }
        return self.http.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
            headers=headers,
        )

    def tools(self) -> list[str]:
        return [tool["name"] for tool in self.rpc("tools/list").json()["result"]["tools"]]

    def call(self, tool: str, **arguments) -> dict:
        result = self.rpc("tools/call", {"name": tool, "arguments": arguments}).json()["result"]
        return json.loads(result["content"][0]["text"])
