"""Guides the user from nothing to a working connection."""

from pathlib import Path

from tooldock.connect.apps import APPS, TITLES
from tooldock.connect.manage import Manager
from tooldock.connect.settings_file import ManualStepNeeded
from tooldock.errors import ToolDockError

TRY_THIS = 'Then ask your AI: "What documents can you see in ToolDock?"'


def ask(question: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    return input(f"{question}{hint} ").strip() or default


def yes(question: str) -> bool:
    return ask(f"{question} (y/n)", "n").lower() in ("y", "yes")


def is_broad(folder: Path) -> bool:
    """Say whether a folder is a whole drive or the user's whole home folder."""
    full = folder.expanduser().resolve()
    return full == Path(full.anchor) or full == Path.home().resolve()


def confirm_broad(folder: Path) -> bool:
    print(f"{folder} includes everything on that drive or in your home folder.")
    print("AI apps could read any document there. Known secret folders stay blocked.")
    return yes("Allow all of it?")


def connect_app(manager: Manager, name: str, *, ask_first: bool) -> bool:
    """Connect one app and explain the result. Returns whether it is connected."""
    app = APPS[name]
    connection_id = manager.prepare_connection(name)
    try:
        if manager.is_foreign(name) and not (
            ask_first and yes(f"{app.title} has another entry called tooldock. Replace it?")
        ):
            print(f"{app.title}: not changed. It has another entry called tooldock.")
            return False
        if manager.connect(name):
            print(f"{app.title}: connected. {app.after_connecting}")
        else:
            print(f"{app.title}: already connected.")
        return True
    except ManualStepNeeded as problem:
        print(f"{app.title}: {problem}\n{app.manual_text(connection_id)}")
        return False


def run_setup(manager: Manager, names: list[str], folder: str | None, *, assume_yes: bool) -> int:
    """Find AI apps, connect them and allow a folder."""
    found = [name for name, app in APPS.items() if app.is_installed()]
    allowed = None
    if not names:
        if not found:
            print("No supported AI app was found. ToolDock works with:")
            print("\n".join(f"  {name:<16}{app.title}" for name, app in APPS.items()))
            print("Install one, then run setup again. To connect one anyway: tooldock connect NAME")
            return 1
        print("Found: " + ", ".join(TITLES[name] for name in found))
        names = found
        if not assume_yes:
            names = _choose(found)
    if not folder and not assume_yes:
        folder = ask("Which folder can they read? (Enter to skip)").strip('"')
    if folder and is_broad(Path(folder)) and not assume_yes and not confirm_broad(Path(folder)):
        folder = None
    print("\nToolDock will:")
    for name in names:
        print(f"  {APPS[name].change_text('')}")
    if folder:
        print(f"  Let these apps read {folder}")
    if not assume_yes and not yes("Continue?"):
        print("Nothing was changed.")
        return 1
    print()
    connected = [name for name in names if connect_app(manager, name, ask_first=not assume_yes)]
    if folder:
        try:
            for name in names:
                manager.allow(folder, name)
            allowed, _ = manager.allow(folder)
        except ToolDockError as error:
            print(f"Folder not allowed: {error.message}")
            return 1
        print(f"\nAllowed: {allowed.path}")
        if connected:
            print(TRY_THIS)
    else:
        print("\nNext, allow a folder: tooldock allow FOLDER")
    return 0 if connected else 1


def _choose(found: list[str]) -> list[str]:
    for number, name in enumerate(found, 1):
        print(f"  {number}. {TITLES[name]}")
    while True:
        answer = ask("Connect which? Numbers with commas, or", "all")
        if answer == "all":
            return found
        picks = [pick.strip() for pick in answer.split(",")]
        if all(pick.isdigit() and 1 <= int(pick) <= len(found) for pick in picks):
            return [found[int(pick) - 1] for pick in dict.fromkeys(picks)]
        print("Please enter numbers from the list.")
