"""The helper process that converts one document, so a bad file cannot harm ToolDock.

It reads the document from stdin and writes one JSON message per line.
"""

import json
import os
import sys
from dataclasses import asdict

from tooldock.documents.convert import convert
from tooldock.documents.parts import Bookmarks, Total
from tooldock.errors import RESOURCE_LIMIT, UNSUPPORTED_FORMAT, ToolDockError
from tooldock.system.processes import limit_own_memory

LINUX_MEMORY_MB = 6000  # Linux counts reserved memory, which is far more than is used.


def run_worker(ending: str) -> None:
    """Convert the document from stdin."""
    limit_own_memory(LINUX_MEMORY_MB)
    data = sys.stdin.buffer.read()
    # Keep stdout for messages only. Stray prints go to stderr.
    output = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", newline="\n")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())

    def send(kind: str, value: object) -> None:
        output.write(json.dumps([kind, value]) + "\n")
        output.flush()

    try:
        for item in convert(data, ending):
            if isinstance(item, Total):
                send("total", item.count)
            elif isinstance(item, Bookmarks):
                send("bookmarks", item.items)
            else:
                send("part", asdict(item))
        send("done", None)
    except ToolDockError as error:
        send("error", error.as_dict())
    except MemoryError:
        send(
            "error", ToolDockError(RESOURCE_LIMIT, "The document needs too much memory.").as_dict()
        )
    except Exception:  # noqa: BLE001 - details could quote the document, so they are not passed on
        problem = ToolDockError(
            UNSUPPORTED_FORMAT, "The document is damaged or uses an unusual layout."
        )
        send("error", problem.as_dict())
