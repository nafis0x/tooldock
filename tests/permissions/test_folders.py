"""An AI app can read files in allowed folders and nothing else."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tooldock.connect.manage import Manager
from tooldock.errors import ToolDockError
from tooldock.permissions.blocked import is_blocked

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows behavior")
MISSING = {
    "code": "ACCESS_DENIED",
    "message": "Not found or not allowed. Use workspace_list to see the available files.",
    "retryable": False,
}


def read(client, workspace, path):
    return client.box.permissions.resolve_read(client.connection_id, workspace, path)


def refused(client, workspace, path) -> bool:
    with pytest.raises(ToolDockError) as problem:
        read(client, workspace, path)
    return problem.value.as_dict() == MISSING


def link_folder(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        subprocess.run(["cmd", "/c", "mklink", "/J", link, target], check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)


def link_file(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("This Windows account cannot create file links")


def test_reads_a_file(client, docs):
    (docs / "a.txt").write_bytes(b"hello")
    file = read(client, client.allow(docs), "a.txt")
    assert file.data == b"hello"


@pytest.mark.parametrize(
    "path",
    [
        "../secret.txt",
        "sub/../../secret.txt",
        "/secret.txt",
        "",
        ".",
        "missing.txt",
        "a\0.txt",
        "sub",
    ],
)
def test_refuses_paths_that_leave_the_folder(client, docs, path):
    (docs / "sub").mkdir()
    (docs.parent / "secret.txt").write_text("secret")
    assert refused(client, client.allow(docs), path)


@windows_only
@pytest.mark.parametrize(
    "path",
    [
        "..\\secret.txt",
        "C:\\Windows\\win.ini",
        "C:secret.txt",
        "\\\\server\\share\\a.txt",
        "\\\\?\\C:\\Windows\\win.ini",
        "a.txt:hidden",
        "a.txt::$DATA",
        "CON",
        "nul.txt",
        "COM1",
        "a.txt.",
        "a.txt ",
        "sub\\..\\..\\secret.txt",
    ],
)
def test_refuses_special_windows_paths(client, docs, path):
    (docs / "a.txt").write_text("visible")
    (docs.parent / "secret.txt").write_text("secret")
    assert refused(client, client.allow(docs), path)


def test_full_path_inside_the_folder_is_refused(client, docs):
    (docs / "a.txt").write_text("x")
    assert refused(client, client.allow(docs), str(docs / "a.txt"))


def test_linked_folder_outside_is_refused(client, docs, tmp_path):
    outside = tmp_path / "Private"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret")
    link_folder(docs / "link", outside)
    workspace = client.allow(docs)
    assert refused(client, workspace, "link/secret.txt")
    assert client.error("workspace_list", workspace_id=workspace, folder="link") == MISSING
    assert client.data("workspace_list", workspace_id=workspace)["files"] == []


def test_linked_folder_inside_works(client, docs):
    (docs / "real").mkdir()
    (docs / "real" / "a.txt").write_bytes(b"inside")
    link_folder(docs / "link", docs / "real")
    assert read(client, client.allow(docs), "link/a.txt").data == b"inside"


def test_linked_file_outside_is_refused(client, docs, tmp_path):
    (tmp_path / "secret.txt").write_text("secret")
    link_file(docs / "link.txt", tmp_path / "secret.txt")
    workspace = client.allow(docs)
    assert refused(client, workspace, "link.txt")
    assert client.data("workspace_list", workspace_id=workspace)["files"] == []


def test_folder_replaced_by_a_link_is_refused(client, docs, tmp_path):
    workspace = client.allow(docs)
    outside = tmp_path / "Private"
    outside.mkdir()
    (outside / "a.txt").write_text("secret")
    shutil.rmtree(docs)
    link_folder(docs, outside)
    assert refused(client, workspace, "a.txt")


@windows_only
def test_letter_case_and_short_names_reach_the_same_file(client, docs):
    (docs / "Quarterly Report.txt").write_bytes(b"same")
    workspace = client.allow(docs)
    assert read(client, workspace, "QUARTERLY REPORT.TXT").data == b"same"
    listing = subprocess.run(
        ["cmd", "/c", "dir", "/x", docs], capture_output=True, text=True, check=True
    )
    if "QUARTE~1.TXT" in listing.stdout:
        assert read(client, workspace, "QUARTE~1.TXT").data == b"same"


def test_similar_folder_name_is_refused(client, docs):
    private = docs.with_name("Reports-private")
    private.mkdir()
    (private / "a.txt").write_text("secret")
    assert refused(client, client.allow(docs), "../Reports-private/a.txt")


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".ENV.local",
        ".ssh/notes.txt",
        "sub/.SSH/config.txt",
        "server.key",
        "id_rsa",
        "Google/Chrome/User Data/a.txt",
        "Mozilla/Firefox/a.txt",
    ],
)
def test_secret_places_are_refused_and_hidden(client, docs, path):
    target = docs / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("secret")
    workspace = client.allow(docs)
    assert refused(client, workspace, path)
    listed = client.data("workspace_list", workspace_id=workspace, all_files=True)["files"]
    assert listed == []


def test_own_data_and_secret_folders_cannot_be_allowed(client, private_home):
    (private_home / ".ssh").mkdir()
    for folder in (private_home / ".ssh", private_home / "tooldock-data"):
        with pytest.raises(ToolDockError):
            client.allow(folder)
    assert not is_blocked(private_home / "Documents")


@pytest.mark.parametrize("name", ["চুক্তি.txt", "تقرير.txt", "plan 🚀 final.txt", "Zürich été.txt"])
def test_names_in_any_language(client, docs, name):
    (docs / name).write_bytes(b"ok")
    workspace = client.allow(docs)
    listed = client.data("workspace_list", workspace_id=workspace)["files"][0]["path"]
    assert read(client, workspace, listed).data == b"ok"


def test_very_long_paths(client, docs):
    parts = ["long-folder-name-" + "x" * 40] * 6
    folder = docs.joinpath(*parts)
    full = f"\\\\?\\{folder}" if sys.platform == "win32" else str(folder)
    os.makedirs(full)
    with open(os.path.join(full, "deep.txt"), "wb") as file:
        file.write(b"deep")
    workspace = client.allow(docs)
    listed = client.data("workspace_list", workspace_id=workspace)["files"]
    assert len(str(folder)) > 260 and len(listed) == 1
    assert read(client, workspace, listed[0]["path"]).data == b"deep"
    shutil.rmtree(f"\\\\?\\{docs}" if sys.platform == "win32" else docs)


def test_new_and_edited_files_need_no_new_permission(client, docs):
    workspace = client.allow(docs)
    (docs / "new.txt").write_bytes(b"one")
    first = read(client, workspace, "new.txt")
    (docs / "new.txt").write_bytes(b"two")
    second = read(client, workspace, "new.txt")
    assert second.data == b"two" and first.revision != second.revision


@windows_only
def test_file_locked_by_another_program_can_be_retried(client, docs):
    import ctypes

    path = docs / "open.txt"
    path.write_text("x")
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateFileW.restype = ctypes.c_void_p
    handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)
    try:
        with pytest.raises(ToolDockError) as problem:
            read(client, client.allow(docs), "open.txt")
        assert problem.value.code == "FILE_UNAVAILABLE" and problem.value.retryable
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def test_allowing_twice_makes_no_duplicate(client, docs):
    (docs / "sub").mkdir()
    assert client.allow(docs) == client.allow(docs)
    inner = client.allow(docs / "sub")
    assert len(client.box.permissions.folders(client.connection_id)) == 2
    client.manager.revoke(docs)
    assert [f.id for f in client.box.permissions.folders(client.connection_id)] == [inner]


def test_revoking_works_at_once_even_if_the_folder_is_gone(client, docs):
    (docs / "a.txt").write_text("x")
    workspace = client.allow(docs)
    client.data("document_outline", workspace_id=workspace, path="a.txt")
    shutil.rmtree(docs)
    assert client.error("workspace_list", workspace_id=workspace)["code"] == "WORKSPACE_UNAVAILABLE"
    assert client.manager.revoke(docs) == ["claude-code"]
    assert client.error("workspace_list", workspace_id=workspace) == MISSING


def test_other_apps_get_the_same_answer_as_for_an_unknown_id(client, other_client, docs):
    (docs / "a.txt").write_text("x")
    workspace = client.allow(docs)
    for wanted in (workspace, "unknown-123456"):
        assert other_client.error("document_outline", workspace_id=wanted, path="a.txt") == MISSING


def test_permissions_survive_a_restart(client, docs):
    workspace = client.allow(docs)
    again = Manager()
    assert again.permissions.folders(client.connection_id)[0].id == workspace


def test_damaged_settings_turn_access_off(client, docs):
    (docs / "a.txt").write_text("x")
    workspace = client.allow(docs)
    client.manager.database.path.write_bytes(b"not a database" * 100)
    assert client.error("workspace_list", workspace_id=workspace)["code"] == "SETTINGS_DAMAGED"
    assert client.manager.database.path.exists()
