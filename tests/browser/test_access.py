"""Websites can read chosen folders after sign-in, and nothing else."""

import sys
import time

import pytest

from tests.browser.website import HOST, Website
from tooldock.browser import limits, pairing, signin
from tooldock.browser.pairing import PairingDesk
from tooldock.browser.server import LocalServer, reserve_port
from tooldock.browser.signin import SignIn, website_for
from tooldock.errors import ToolDockError
from tooldock.usage.report import usage_report


class Home:
    """The user's computer, with browser access on."""

    def __init__(self, manager):
        self.manager = manager
        self.desk = PairingDesk()
        listener = reserve_port()
        self.port = listener.getsockname()[1]
        self.signin = SignIn(manager, self.desk, f"https://{HOST}")
        self.server = LocalServer(self.signin, HOST, listener)
        assert self.server.start()

    def connect(self, *folders, website: Website | None = None) -> Website:
        code = self.desk.create([str(folder) for folder in folders]).shown
        return (website or Website(self.port)).sign_in(code)


@pytest.fixture
def home(manager):
    home = Home(manager)
    yield home
    home.server.stop()


def test_a_website_signs_in_and_searches(home, docs):
    (docs / "contract.txt").write_text("Late payment costs two percent.")
    site = home.connect(docs)
    listed = site.call("workspace_list")["data"]
    workspace = listed["workspaces"][0]["workspace_id"]
    found = site.call(
        "document_search", workspace_id=workspace, path="contract.txt", query="late payment"
    )
    assert "two percent" in found["data"]["matches"][0]["text"]
    assert [row["app"] for row in home.manager.database.websites()] == ["claude-web"]
    assert usage_report(home.manager.database, "month")["apps"]["claude-web"]["calls"] == 2


def test_discovery_follows_the_rules_of_the_websites(home):
    site = Website(home.port)
    denied = site.rpc("tools/list", token="nonsense")
    assert denied.status_code == 401
    assert (
        f"https://{HOST}/.well-known/oauth-protected-resource/mcp"
        in denied.headers["www-authenticate"]
    )
    resource = site.http.get("/.well-known/oauth-protected-resource/mcp").json()
    server = site.http.get("/.well-known/oauth-authorization-server").json()
    assert resource["resource"] == f"https://{HOST}/mcp"
    assert resource["authorization_servers"] == [server["issuer"]]
    assert server["code_challenge_methods_supported"] == ["S256"]
    for name in ("authorization_endpoint", "token_endpoint", "registration_endpoint"):
        assert server[name].startswith(f"https://{HOST}/")


def test_only_reading_tools_exist(home, docs):
    (docs / "a.txt").write_text("x")
    site = home.connect(docs)
    assert site.tools() == [
        "workspace_list",
        "document_outline",
        "document_search",
        "document_read_section",
    ]
    workspace = site.call("workspace_list")["data"]["workspaces"][0]["workspace_id"]
    for tool, more in (
        ("document_export_markdown", {"path": "a.txt"}),
        ("terminal_run", {"command": ["node"]}),
        ("terminal_status", {"run_id": "run-0000000000"}),
    ):
        assert "Unknown tool" in site.call(tool, workspace_id=workspace, **more)["error"]["message"]


def test_commands_can_never_be_turned_on(home, docs):
    home.connect(docs)
    website = home.manager.database.websites()[0]["id"]
    folder = home.manager.permissions.folders(website)[0]
    with pytest.raises(ToolDockError, match="never run commands"):
        home.manager.commands.turn_on(website, folder.id)
    assert home.manager.allow_commands(docs) == []


def test_local_and_website_folders_stay_apart(home, docs, client):
    private, shared = docs / "private", docs / "shared"
    for folder in (private, shared):
        folder.mkdir()
        (folder / "a.txt").write_text("x")
    site = home.connect(shared)
    hidden = client.allow(private)
    home.manager.allow(private)
    assert [w["name"] for w in site.call("workspace_list")["data"]["workspaces"]] == ["shared"]
    assert site.call("workspace_list", workspace_id=hidden)["error"]["code"] == "ACCESS_DENIED"
    assert client.data("workspace_list")["workspaces"][0]["name"] == "private"


def test_two_websites_have_their_own_folders(home, docs):
    for name in ("one", "two"):
        (docs / name).mkdir()
    first = home.connect(docs / "one")
    chatgpt = Website(home.port, "https://chatgpt.com/connector/oauth/abc_123")
    second = home.connect(docs / "two", website=chatgpt)
    names = [
        site.call("workspace_list")["data"]["workspaces"][0]["name"] for site in (first, second)
    ]
    assert names == ["one", "two"]
    home.manager.disconnect_website(home.manager.database.websites()[0]["id"])
    assert sorted((first.rpc("tools/list").status_code, second.rpc("tools/list").status_code)) == [
        200,
        401,
    ]


def test_removing_a_folder_works_at_once(home, docs):
    site = home.connect(docs)
    assert site.call("workspace_list")["data"]["workspaces"]
    home.manager.revoke(docs)
    assert site.call("workspace_list")["data"]["workspaces"] == []


# Sign-in


@pytest.mark.parametrize(
    "address",
    [
        "https://evil.example/callback",
        "http://claude.ai/api/mcp/auth_callback",
        "https://claude.ai.evil.example/api/mcp/auth_callback",
        "https://claude.ai/api/mcp/auth_callback?x=1",
        "https://claude.ai@evil.example/api/mcp/auth_callback",
        "https://chatgpt.com/connector/oauth/../../evil",
        "https://chatgpt.com/share/x",
        "http://localhost:1234/callback",
        "https://claude.ai/api/mcp/auth_callback/",
        "https://claude.ai/api/mcp/auth_callback%0A",
    ],
)
def test_unknown_return_addresses_cannot_register(home, address):
    assert website_for(address) is None
    assert Website(home.port, address).register().status_code == 400
    assert (
        Website(home.port)
        .register(redirect_uris=["https://claude.ai/api/mcp/auth_callback", address])
        .status_code
        == 400
    )


def test_sign_in_needs_the_right_details(home, docs):
    site = Website(home.port)
    site.register()
    assert "location" not in site.authorize(redirect_uri="https://evil.example/").headers
    assert "error=" in site.authorize(resource="https://other.example/mcp").headers["location"]
    assert "error=" in site.authorize(code_challenge_method="plain").headers["location"]
    assert "connect" not in site.authorize(client_id="unknown").headers.get("location", "")


def test_code_works_once(home, docs):
    code = home.desk.create([str(docs)]).shown
    Website(home.port).sign_in(code)
    second = Website(home.port)
    second.register()
    assert second.type_code(second.visit(), code).status_code == 400
    assert len(home.manager.database.websites()) == 1


def test_code_expires(home, docs, monkeypatch):
    monkeypatch.setattr(pairing, "VALID_SECONDS", -1)
    code = home.desk.create([str(docs)]).shown
    site = Website(home.port)
    site.register()
    assert site.type_code(site.visit(), code).status_code == 400


def test_guessing_cancels_the_code(home, docs):
    code = home.desk.create([str(docs)]).shown
    site = Website(home.port)
    site.register()
    page = site.visit()
    for guess in ("AAAA-AAAA", "", "BBBBBBBB", code[:-1], "ööööööö"):
        answer = site.type_code(page, guess)
        assert answer.status_code == 400 and "wrong or no longer valid" in answer.text
    assert site.type_code(page, code).status_code == 400
    assert home.desk.current() is None and home.manager.database.websites() == []


def test_the_window_hears_when_a_code_stops_working(monkeypatch):
    changes = []
    desk = PairingDesk(lambda: changes.append(desk.current() is not None))
    right = desk.create(["x"]).code
    assert changes == [True]
    for _ in range(pairing.MAX_WRONG_TRIES):
        desk.use("AAAAAAAA")
    assert changes == [True, False] and desk.use(right) is None
    desk.create(["x"])
    desk.cancel()
    assert changes[-2:] == [True, False]
    monkeypatch.setattr(pairing, "VALID_SECONDS", 0)
    desk.create(["x"])
    time.sleep(1.3)
    assert changes[-1] is False


def test_code_can_be_typed_in_any_style(home, docs):
    code = home.desk.create([str(docs)]).code
    home_page = Website(home.port)
    home_page.register()
    typed = f" {code[:3].lower()} {code[3:]} "
    assert home_page.type_code(home_page.visit(), typed).status_code == 303


def test_pairing_page_is_safe_and_clear(home):
    site = Website(home.port)
    site.register(client_name="<script>alert(1)</script> Your Bank")
    page = site.http.get(site.visit())
    assert (
        "Claude on the web" in page.text
        and "claude.ai" in page.text
        and "cannot run commands" in page.text
    )
    assert "<script>" not in page.text and "Your Bank" not in page.text
    policy = page.headers["content-security-policy"]
    assert (
        "frame-ancestors 'none'" in policy
        and "default-src 'none'" in policy
        and page.headers["cache-control"] == "no-store"
    )
    assert site.http.get("/connect?visit=unknown").status_code == 404
    assert site.type_code("/connect?visit=unknown", "x").status_code == 404


def test_authorization_code_needs_the_secret_and_works_once(home, docs):
    code = home.desk.create([str(docs)]).shown
    site = Website(home.port)
    site.register()
    target = site.type_code(site.visit(), code).headers["location"]
    secret = target.split("code=")[1].split("&")[0]
    assert site.exchange(secret, code_verifier="w" * 60).status_code == 400
    thief = Website(home.port)
    thief.register()
    assert thief.exchange(secret).status_code == 400
    assert site.exchange(secret).status_code == 200
    assert site.exchange(secret).status_code == 400


# Tokens


def test_tokens_are_saved_only_as_hashes(home, docs):
    site = home.connect(docs)
    folder = home.manager.database.path.parent
    saved = b"".join(file.read_bytes() for file in folder.glob("settings.db*"))
    assert site.tokens["access_token"].encode() not in saved
    assert site.tokens["refresh_token"].encode() not in saved


def test_expired_access_can_be_renewed(home, docs, monkeypatch):
    monkeypatch.setattr(signin, "ACCESS_SECONDS", 1)
    site = home.connect(docs)
    time.sleep(1.2)
    assert site.rpc("tools/list").status_code == 401
    monkeypatch.setattr(signin, "ACCESS_SECONDS", 3600)
    old = site.tokens
    site.tokens = site.refresh().json()
    assert (
        site.rpc("tools/list").status_code == 200
        and site.tokens["refresh_token"] != old["refresh_token"]
    )


def test_a_reused_old_token_ends_the_connection(home, docs, monkeypatch):
    site = home.connect(docs)
    stolen = site.tokens["refresh_token"]
    site.tokens = site.refresh().json()
    assert site.refresh(stolen).status_code == 200, "a repeated request soon after is allowed"
    monkeypatch.setattr(signin, "RETRY_SECONDS", -1)
    answer = site.refresh(stolen)
    assert answer.status_code == 400 and answer.json()["error"] == "invalid_grant"
    assert site.rpc("tools/list").status_code == 401 and home.manager.database.websites() == []


def test_disconnecting_works_at_once(home, docs):
    site = home.connect(docs)
    home.manager.disconnect_website(home.manager.database.websites()[0]["id"])
    assert site.rpc("tools/list").status_code == 401 and site.refresh().status_code == 400


def test_a_new_address_makes_old_tokens_useless(home, docs):
    site = home.connect(docs)
    home.signin.resource = "https://new.trycloudflare.com/mcp"
    assert site.rpc("tools/list").status_code == 401 and site.refresh().status_code == 400


def test_sign_in_survives_a_restart(home, manager, docs):
    site = home.connect(docs)
    home.server.stop()
    again = Home(manager)
    try:
        later = Website(again.port)
        later.client, later.tokens = site.client, site.tokens
        assert later.rpc("tools/list").status_code == 200 and later.refresh().status_code == 200
    finally:
        again.server.stop()


# Unwanted requests


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "localhost", "evil.example", f"{HOST}.evil.example", ""]
)
def test_requests_that_skip_the_tunnel_are_refused(home, host):
    site = Website(home.port)
    for path in ("/mcp", "/connect", "/.well-known/oauth-authorization-server"):
        assert site.http.get(path, headers={"Host": host}).status_code == 421


def test_only_this_computer_can_reach_the_port(home):
    assert home.server._server.servers[0].sockets[0].getsockname()[0] == "127.0.0.1"
    with pytest.raises(ToolDockError, match="in use"):
        reserve_port(home.port)


def test_too_many_requests(home, monkeypatch):
    site = Website(home.port)
    codes = [site.register().status_code for _ in range(limits.LIMITS["/register"][0] + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {201}


def test_too_large_requests(home, docs):
    site = home.connect(docs)
    large = b"x" * (limits.MAX_BODY_BYTES + 1)
    assert site.http.post("/mcp", content=large).status_code == 413

    def pieces():
        for _ in range(40):
            yield b"x" * 65536

    headers = {"Authorization": f"Bearer {site.tokens['access_token']}"}
    assert site.http.post("/mcp", content=pieces(), headers=headers).status_code >= 400
    assert site.rpc("tools/list").status_code == 200


def test_open_streams_and_other_paths_are_refused(home, docs):
    site = home.connect(docs)
    headers = {"Authorization": f"Bearer {site.tokens['access_token']}"}
    assert site.http.get("/mcp", headers=headers).status_code == 405
    for path in ("/", "/admin", "/settings.db", "/../settings.db", "/docs"):
        assert site.http.get(path).status_code == 404


def test_waiting_registrations_are_limited(home, monkeypatch):
    from tooldock.storage import websites

    monkeypatch.setattr(websites, "MAX_WAITING_CLIENTS", 3)
    codes = [Website(home.port).register().status_code for _ in range(4)]
    assert codes == [201, 201, 201, 400]


def test_python_version_is_not_shown(home):
    headers = Website(home.port).http.get("/").headers
    assert "server" not in headers and sys.version.split()[0] not in str(headers)
