"""Shows waiting commands to the user and saves their answers."""

import subprocess
import time
import unicodedata

from tooldock.permissions.commands import CommandPermissions, WaitingRequest

ANSWERS = {"o": "once", "a": "always", "d": "deny"}


def command_text(command: list[str]) -> str:
    """Write a command so that nothing in it can hide or change the text around it."""
    text = subprocess.list2cmdline(command)
    return "".join(
        character if unicodedata.category(character)[0] != "C" else f"\\u{ord(character):04x}"
        for character in text
    )


def describe(waiting: WaitingRequest, titles: dict[str, str]) -> str:
    request = waiting.request
    folder = waiting.folder + (f" ({request.subfolder})" if request.subfolder else "")
    lines = [
        f"{titles.get(waiting.app, waiting.app)} wants to run:",
        f"  {command_text(request.command)}",
        f"  in {folder}",
        f"  using {request.program}",
    ]
    if request.chooses_tests:
        lines.append("  The AI may also choose which tests to run.")
    return "\n".join(lines)


def review(permissions: CommandPermissions, titles: dict[str, str], *, keep_watching: bool) -> int:
    """Ask about each waiting command. Enter leaves it waiting."""
    print("Commands run with your normal access to this computer. Allow only what you trust.")
    if keep_watching:
        print("Waiting for requests. Press Ctrl+C to stop.")
    skipped: set[int] = set()
    while True:
        requests = [item for item in permissions.waiting() if item.id not in skipped]
        for item in requests:
            print(f"\n{describe(item, titles)}")
            answer = ANSWERS.get(
                input("Allow once (o), always (a), deny (d), or Enter to skip: ").strip().lower()
            )
            if answer is None:
                skipped.add(item.id)
                print("Skipped. It has not run.")
            elif permissions.answer(item.id, answer):
                print(
                    {"once": "Allowed once.", "always": "Always allowed.", "deny": "Denied."}[
                        answer
                    ]
                )
            else:
                print("That request is no longer waiting.")
        if not keep_watching:
            if not requests:
                print("\nNo commands are waiting.")
            else:
                print("\nNow tell your AI to try again.")
            return 0
        time.sleep(1)
