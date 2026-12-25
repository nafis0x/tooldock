"""Browser access from the command line, for people without the desktop app."""

import logging
import time

from tooldock.browser.access import BrowserAccess
from tooldock.connect.manage import Manager


def run_browser_access(manager: Manager, folders: list[str], kind: str, address: str) -> int:
    """Keep browser access on until the user presses Ctrl+C."""
    # The library would print names that strangers can choose.
    logging.getLogger("mcp").setLevel(logging.CRITICAL)
    access = BrowserAccess(manager)
    access.turn_on(kind, address)
    print("Starting the tunnel...")
    try:
        while access.status == "starting":
            time.sleep(0.2)
        if access.status != "on":
            print(access.problem)
            return 1
        pairing = access.pair(folders)
        print(f"\nAddress for the website: {access.address}/mcp")
        print(f"Pairing code:            {pairing.shown}  (valid for 10 minutes)\n")
        print(
            "Add the address as a connector on the website, then type the code on the page it opens."
        )
        print("Keep this open while you use it. Press Ctrl+C to stop.")
        while access.status == "on":
            time.sleep(1)
        print(access.problem)
        return 1
    except KeyboardInterrupt:
        print("\nBrowser access is off.")
        return 0
    finally:
        access.turn_off()
