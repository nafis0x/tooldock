"""Signs websites in. The MCP library speaks the protocol, and this decides who gets access."""

import re
import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from tooldock.browser.pairing import PairingDesk
from tooldock.connect.manage import Manager
from tooldock.storage.websites import WebsiteStore

SCOPE = "documents"
ACCESS_SECONDS = 3600
REFRESH_SECONDS = 60 * 24 * 3600
RETRY_SECONDS = 60  # A website may repeat a refresh when the answer was lost.
CODE_SECONDS = 60
VISIT_SECONDS = 900
MAX_VISITS = 100

# The only addresses that may receive a sign-in, taken from each company's documentation.
RETURN_ADDRESSES = {
    "claude-web": re.compile(r"https://claude\.(ai|com)/api/mcp/auth_callback"),
    "chatgpt-web": re.compile(
        r"https://chatgpt\.com/(connector_platform_oauth_redirect|connector/oauth/[\w-]{1,200})"
    ),
    "gemini-web": re.compile(
        r"https://oauth-redirect(-sandbox)?\.googleusercontent\.com/r/[\w.-]{1,200}"
    ),
}


def website_for(address: str) -> str | None:
    """Return which website an address belongs to, or None if it is not a known one."""
    for name, pattern in RETURN_ADDRESSES.items():
        if pattern.fullmatch(address):
            return name
    return None


@dataclass
class Visit:
    """A browser that was sent here by a website and still has to enter a code."""

    client_id: str
    website: str
    params: AuthorizationParams
    expires: float

    @property
    def returns_to(self) -> str:
        return urlsplit(str(self.params.redirect_uri)).hostname or ""

    @property
    def origin(self) -> str:
        return f"https://{self.returns_to}"


class SignIn(OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]):
    """Handles one public address. A new address makes all earlier tokens useless."""

    def __init__(self, manager: Manager, desk: PairingDesk, address: str):
        self.manager = manager
        self.desk = desk
        self.address = address
        self.resource = f"{address}/mcp"
        self.store = WebsiteStore(manager.database)
        self._visits: dict[str, Visit] = {}
        self._codes: dict[str, AuthorizationCode] = {}
        self._lock = threading.Lock()

    # Registration

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        info = self.store.client(client_id)
        return OAuthClientInformationFull.model_validate(info) if info else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        addresses = [str(address) for address in client_info.redirect_uris or []]
        if not addresses or not all(website_for(address) for address in addresses):
            raise RegistrationError(
                "invalid_redirect_uri", "ToolDock accepts only Claude, ChatGPT and Gemini."
            )
        if not self.store.add_client(client_info.client_id, client_info.model_dump(mode="json")):
            raise RegistrationError(
                "invalid_client_metadata", "Too many sign-ins are waiting. Try later."
            )

    # Sign-in page

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        """Send the browser to the page that asks for the pairing code."""
        website = website_for(str(params.redirect_uri))
        if website is None:
            raise AuthorizeError("invalid_request", "Unknown return address.")
        if params.resource and params.resource.rstrip("/") not in (self.resource, self.address):
            raise AuthorizeError("invalid_request", "This sign-in is for another address.")
        visit_id = secrets.token_urlsafe(32)
        with self._lock:
            now = time.time()
            self._visits = {
                key: visit for key, visit in self._visits.items() if visit.expires > now
            }
            if len(self._visits) >= MAX_VISITS:
                raise AuthorizeError(
                    "temporarily_unavailable", "Too many sign-ins. Try again later."
                )
            self._visits[visit_id] = Visit(client.client_id, website, params, now + VISIT_SECONDS)
        return f"{self.address}/connect?visit={visit_id}"

    def visit(self, visit_id: str) -> Visit | None:
        with self._lock:
            visit = self._visits.get(visit_id)
            return visit if visit and visit.expires > time.time() else None

    def finish_visit(self, visit_id: str, typed_code: str) -> str | None:
        """Connect the website if the pairing code is right, and return where to send the browser."""
        visit = self.visit(visit_id)
        pairing = self.desk.use(typed_code) if visit else None
        if visit is None or pairing is None:
            return None
        with self._lock:
            self._visits.pop(visit_id, None)
        connection_id = f"web-{secrets.token_hex(8)}"
        self.manager.database.add_connection(connection_id, visit.website, website=True)
        for folder in pairing.folders:
            self.manager.allow_website(connection_id, folder)
        code = AuthorizationCode(
            code=secrets.token_urlsafe(32),
            scopes=[SCOPE],
            expires_at=time.time() + CODE_SECONDS,
            client_id=visit.client_id,
            code_challenge=visit.params.code_challenge,
            redirect_uri=visit.params.redirect_uri,
            redirect_uri_provided_explicitly=visit.params.redirect_uri_provided_explicitly,
            resource=self.resource,
            subject=connection_id,
        )
        with self._lock:
            self._codes[code.code] = code
        return construct_redirect_uri(
            str(visit.params.redirect_uri), code=code.code, state=visit.params.state
        )

    # Tokens

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        with self._lock:
            return self._codes.get(authorization_code)

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        with self._lock:
            known = self._codes.pop(authorization_code.code, None)
        if known is None or known.subject is None:
            raise TokenError("invalid_grant", "This code was already used.")
        return self._new_tokens(known.subject, known.client_id)

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        row = self.store.token(refresh_token, "refresh")
        if row is None or row["resource"] != self.resource:
            return None
        if row["used"] is not None and time.time() - row["used"] > RETRY_SECONDS:
            # Two parties hold this token, so one of them stole it. Both have to sign in again.
            self.manager.disconnect_website(row["connection_id"])
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=row["client_id"],
            scopes=[SCOPE],
            expires_at=int(row["expires"]),
            resource=row["resource"],
            subject=row["connection_id"],
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        self.store.mark_used(refresh_token.token)
        return self._new_tokens(refresh_token.subject or "", refresh_token.client_id)

    async def load_access_token(self, token: str) -> AccessToken | None:
        row = self.store.token(token, "access")
        if row is None or row["resource"] != self.resource:
            return None
        return AccessToken(
            token=token,
            client_id=row["client_id"],
            scopes=[SCOPE],
            expires_at=int(row["expires"]),
            resource=row["resource"],
            subject=row["connection_id"],
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        """The website signs itself out."""
        if token.subject in {row["id"] for row in self.manager.database.websites()}:
            self.manager.disconnect_website(token.subject)

    def _new_tokens(self, connection_id: str, client_id: str) -> OAuthToken:
        access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.store.add_token(
            access, "access", connection_id, client_id, self.resource, ACCESS_SECONDS
        )
        self.store.add_token(
            refresh, "refresh", connection_id, client_id, self.resource, REFRESH_SECONDS
        )
        return OAuthToken(
            access_token=access, expires_in=ACCESS_SECONDS, refresh_token=refresh, scope=SCOPE
        )
