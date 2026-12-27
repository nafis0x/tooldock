"""Asks in the terminal whether an AI app may run commands, and saves the answer."""

import subprocess
import time
import unicodedata

from tooldock.permissions.commands import WARNING, CommandPermissions, Question


def command_text(command: list[str]) -> str:
    """Write a command so that nothing in it can hide or change the text around it."""
    text = subprocess.list2cmdline(command)
    return "".join(
        character if unicodedata.category(character)[0] != "C" else f"\\u{ord(character):04x}"
        for character in text
    )


def describe(question: Question, titles: dict[str, str]) -> str:
    place = question.folder + (f" ({question.subfolder})" if question.subfolder else "")
    return "\n".join(
        [
            f"{titles.get(question.app, question.app)} wants to run commands in {question.folder}",
            f"  First command: {command_text(question.command)}",
            f"  Runs in: {place}",
            f"  {WARNING}",
        ]
    )


def review(permissions: CommandPermissions, titles: dict[str, str], *, keep_watching: bool) -> int:
    """Ask once for each app and folder. Enter leaves the question open."""
    if keep_watching:
        print("Waiting for questions. Press Ctrl+C to stop.")
    skipped: set[int] = set()
    while True:
        questions = [item for item in permissions.waiting() if item.id not in skipped]
        for item in questions:
            print(f"\n{describe(item, titles)}")
            answer = input("Allow? yes (y), no (n), or Enter to decide later: ").strip().lower()
            if answer not in ("y", "yes", "n", "no"):
                skipped.add(item.id)
                print("No answer saved. Nothing has run.")
            elif not permissions.answer(item.id, answer.startswith("y")):
                print("That question is gone.")
            elif answer.startswith("y"):
                print("Allowed. It will not ask again for this folder.")
            else:
                print("Not allowed. To change this later: tooldock allow-commands FOLDER")
        if not keep_watching:
            if not questions:
                print("\nNo AI app is waiting.")
            return 0
        time.sleep(1)
