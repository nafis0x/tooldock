"""The MCP server, started as a real process the way AI apps start it."""

import json
import os
import subprocess
import sys
import time

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from tests.documents.samples import pdf
from tooldock.cli import main
from tooldock.connect.app import start_command


def talk(connection_id: str, work, cwd=None):
    """Start ToolDock, run some requests and return their result."""

    async def run():
        command, *arguments = start_command(connection_id)
        program = StdioServerParameters(
            command=command, args=arguments, env=dict(os.environ), cwd=cwd
        )
        with anyio.fail_after(60):
            async with (
                stdio_client(program, errlog=ignored) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                return await work(session)

    with open(os.devnull, "w") as ignored:
        return anyio.run(run)


def answer(result) -> dict:
    return json.loads(result.content[0].text)


def test_same_answers_as_the_command_line(client, docs, capsys):
    (docs / "a.pdf").write_bytes(pdf([[("h1", "Terms"), ("text", "Pay within thirty days.")]]))
    client.manager.allow(docs)
    workspace = client.data("workspace_list")["workspaces"][0]["workspace_id"]
    requests = [
        ("workspace_list", {}),
        ("document_search", {"workspace_id": workspace, "path": "a.pdf", "query": "thirty"}),
        ("document_outline", {"workspace_id": workspace, "path": "../x.pdf"}),
        ("document_outline", {"workspace_id": workspace}),
    ]

    async def work(session):
        return [answer(await session.call_tool(name, arguments)) for name, arguments in requests]

    from_server = talk(client.connection_id, work)
    for (name, arguments), expected in zip(requests, from_server, strict=True):
        code = main(["call", name, json.dumps(arguments)])
        assert json.loads(capsys.readouterr().out) == expected and code == (
            0 if expected["ok"] else 1
        )
    assert [response["ok"] for response in from_server] == [True, True, False, False]


def test_tool_list_is_small_and_clear(client):
    async def work(session):
        return (await session.list_tools()).tools

    listed = talk(client.connection_id, work)
    assert len(listed) == 10
    assert sum(len(t.description) + len(json.dumps(t.inputSchema)) for t in listed) < 5000


def test_ai_apps_know_what_each_tool_can_do(client):
    async def work(session):
        return (await session.list_tools()).tools

    hints = {t.name: t.annotations for t in talk(client.connection_id, work)}
    given = {
        name: (h.readOnlyHint, h.destructiveHint, h.idempotentHint, h.openWorldHint)
        for name, h in hints.items()
    }
    # Reads only, can destroy, the same when repeated, reaches outside.
    reads = (True, False, True, False)
    assert given == {
        "workspace_list": reads,
        "document_outline": reads,
        "document_search": reads,
        "document_read_section": reads,
        "document_export_markdown": (False, False, False, False),
        "terminal_run": (False, True, False, True),
        "terminal_status": reads,
        "terminal_stop": (False, True, True, False),
        "terminal_get_errors": reads,
        "terminal_read_output": reads,
    }


def test_many_requests_at_once(client, docs):
    for number in range(8):
        (docs / f"{number}.txt").write_text(f"unique{number}")
    workspace = client.allow(docs)

    async def work(session):
        found = {}

        async def one(number):
            arguments = {
                "workspace_id": workspace,
                "path": f"{number}.txt",
                "query": f"unique{number}",
            }
            found[number] = answer(await session.call_tool("document_search", arguments))

        async with anyio.create_task_group() as group:
            for number in range(8):
                group.start_soon(one, number)
        return found

    for number, response in talk(client.connection_id, work).items():
        assert f"unique{number}" in response["data"]["matches"][0]["text"]


def test_revoking_applies_without_a_restart(client, docs):
    workspace = client.allow(docs)

    async def work(session):
        before = await session.call_tool("workspace_list", {"workspace_id": workspace})
        client.manager.revoke(docs)
        after = await session.call_tool("workspace_list", {"workspace_id": workspace})
        return answer(before), after

    before, after = talk(client.connection_id, work)
    assert before["ok"] and after.isError and answer(after)["error"]["code"] == "ACCESS_DENIED"


def test_unknown_connection_is_told_what_to_do():
    async def work(session):
        return answer(await session.call_tool("workspace_list", {}))

    assert "tooldock setup" in talk("made-up", work)["error"]["message"]


def test_files_in_the_open_project_cannot_replace_tooldock(client, tmp_path):
    project = tmp_path / "project"
    (project / "tooldock").mkdir(parents=True)
    for name in ("tooldock/__init__.py", "mcp.py", "json.py", "anyio.py"):
        (project / name).write_text("raise SystemExit('hijacked')")

    async def work(session):
        return len((await session.list_tools()).tools)

    assert talk(client.connection_id, work, cwd=project) == 10


def start(connection_id: str) -> subprocess.Popen:
    process = subprocess.Popen(
        start_command(connection_id),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    hello = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "t", "version": "1"},
    }
    send(process, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": hello})
    json.loads(process.stdout.readline())
    send(process, {"jsonrpc": "2.0", "method": "notifications/initialized"})
    return process


def send(process: subprocess.Popen, message: dict) -> None:
    process.stdin.write(json.dumps(message).encode() + b"\n")
    process.stdin.flush()


def repeat_pages(content: bytes, times: int) -> bytes:
    """Make a PDF that takes long enough to convert for the test to interrupt it."""
    import io

    import pypdfium2 as pdfium

    source, target, buffer = pdfium.PdfDocument(content), pdfium.PdfDocument.new(), io.BytesIO()
    for _ in range(times):
        target.import_pages(source)
    target.save(buffer)
    return buffer.getvalue()


def processes() -> dict[int, tuple[int, str]]:
    """Return the parent and the command line of every process that could belong to a test."""
    if sys.platform == "win32":
        command = (
            "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
            'ForEach-Object { "$($_.ProcessId) $($_.ParentProcessId) $($_.CommandLine)" }'
        )
        arguments = ["powershell", "-NoProfile", "-Command", command]
    else:
        arguments = ["ps", "-eo", "pid,ppid,args"]
    listing = subprocess.run(arguments, check=False, capture_output=True, text=True).stdout
    rows = [line.split(maxsplit=2) for line in listing.splitlines()]
    return {
        int(row[0]): (int(row[1]), row[2]) for row in rows if len(row) == 3 and row[0].isdigit()
    }


def helpers_of(process: subprocess.Popen) -> set[int]:
    """Return the document helpers of one ToolDock. Other tests may use their own."""
    running, family = processes(), {process.pid}
    while more := {pid for pid, (parent, _) in running.items() if parent in family} - family:
        family |= more
    return {pid for pid in family if "convert-worker" in running.get(pid, (0, ""))[1]}


def still_running(helpers: set[int]) -> bool:
    running = processes()
    return any("convert-worker" in running.get(pid, (0, ""))[1] for pid in helpers)


def test_starts_quickly(client):
    started = time.monotonic()
    process = start(client.connection_id)
    elapsed = time.monotonic() - started
    process.stdin.close()
    process.wait(10)
    assert elapsed < 5


@pytest.mark.parametrize("ending", ["client closes", "client crashes"])
def test_nothing_is_left_running(client, docs, ending):
    page = [("h1", "Title"), ("text", "Some longer text about delivery. " * 60)]
    (docs / "big.pdf").write_bytes(repeat_pages(pdf([page] * 5), 390))
    workspace = client.allow(docs)
    process = start(client.connection_id)
    arguments = {"workspace_id": workspace, "path": "big.pdf"}
    call = {"name": "document_outline", "arguments": arguments}
    send(process, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": call})
    deadline = time.monotonic() + 20
    while not (helpers := helpers_of(process)) and time.monotonic() < deadline:
        time.sleep(0.2)
    assert helpers, "the conversion never started"
    if ending == "client closes":
        process.stdin.close()
        assert process.wait(10) == 0
    else:
        process.kill()
        process.wait(10)
    deadline = time.monotonic() + 15
    while still_running(helpers) and time.monotonic() < deadline:
        time.sleep(0.5)
    assert not still_running(helpers)


@pytest.mark.parametrize("ending", ["client closes", "client crashes"])
def test_commands_stop_with_the_client(client, docs, ending):
    if ending == "client crashes" and sys.platform != "win32":
        pytest.skip("Only Windows can stop commands after ToolDock itself was killed")
    workspace = client.allow(docs)
    client.manager.allow_commands(docs)
    code = "import time\nwhile True: open('beat.txt', 'a').write('x'); time.sleep(0.05)"
    arguments = {
        "workspace_id": workspace,
        "command": [sys.executable, "-c", code],
        "background": True,
    }
    process = start(client.connection_id)
    call = {"name": "terminal_run", "arguments": arguments}
    send(process, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": call})
    run = json.loads(json.loads(process.stdout.readline())["result"]["content"][0]["text"])["data"]
    assert run["status"] == "running"
    if ending == "client closes":
        process.stdin.close()
    else:
        process.kill()
    process.wait(10)
    time.sleep(1)
    size = (docs / "beat.txt").stat().st_size
    time.sleep(1)
    assert (docs / "beat.txt").stat().st_size == size
    if ending == "client closes":
        assert client.box.runs.get(run["run_id"])["status"] == "interrupted"


def test_piped_arguments_in_any_language(client, docs):
    (docs / "চুক্তি.txt").write_text("মেয়াদ দুই বছর", encoding="utf-8")
    client.manager.allow(docs)
    workspace = client.data("workspace_list")["workspaces"][0]["workspace_id"]
    arguments = {"workspace_id": workspace, "path": "চুক্তি.txt", "query": "মেয়াদ"}
    done = subprocess.run(
        [sys.executable, "-P", "-m", "tooldock", "call", "document_search", "-"],
        input=json.dumps(arguments, ensure_ascii=False).encode(),
        capture_output=True,
        check=True,
    )
    assert "দুই বছর" in json.loads(done.stdout)["data"]["matches"][0]["text"]
