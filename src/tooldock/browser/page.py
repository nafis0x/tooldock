"""The page where the user types the pairing code."""

import base64
import hashlib
from html import escape

from starlette.responses import HTMLResponse

STYLE = """
:root{color-scheme:light dark}
body{margin:0;min-height:100vh;display:grid;place-content:center;padding:1.5rem;box-sizing:border-box;
font:16px/1.5 "Segoe UI",system-ui,sans-serif;background:light-dark(#f7f5ed,#0f1e1f);color:light-dark(#132e31,#e6efe9)}
main{max-width:26rem}h1{font-size:1.5rem;line-height:1.25;margin:0 0 .75rem}p{margin:0 0 1rem}
label{display:block;font-weight:600;margin-bottom:.4rem}
input{box-sizing:border-box;width:100%;padding:.7rem .8rem;font:600 1.4rem/1.3 Consolas,monospace;letter-spacing:.12em;
text-transform:uppercase;border:1px solid light-dark(#7b918f,#5d7c7a);border-radius:8px;background:light-dark(#fff,#15292b);color:inherit}
button{margin-top:1rem;width:100%;padding:.75rem;font:600 1rem/1.2 inherit;border:0;border-radius:8px;cursor:pointer;
background:light-dark(#11665d,#7fdcb5);color:light-dark(#fff,#0b2b28)}
:focus-visible{outline:3px solid light-dark(#b85a0b,#ffb871);outline-offset:2px}
.problem{padding:.7rem .9rem;border-radius:8px;background:light-dark(#fde4df,#43211d);color:light-dark(#8a2216,#ffc3b8)}
"""
STYLE_HASH = base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()


def pairing_page(title: str, returns_to: str, origin: str, *, wrong: bool = False) -> HTMLResponse:
    """Ask for the code and say clearly who will get access."""
    problem = (
        '<p class="problem" role="alert">That code is wrong or no longer valid. '
        "Check it in ToolDock, or make a new one there.</p>"
        if wrong
        else ""
    )
    body = f"""<h1>Connect {escape(title)} to ToolDock</h1>
<p>{escape(title)} will be able to read documents in the folders you chose in ToolDock.
It cannot run commands or change files.</p>
<p>After this you return to <strong>{escape(returns_to)}</strong>.</p>{problem}
<form method="post"><label for="code">Pairing code from ToolDock on your computer</label>
<input id="code" name="code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="20" required autofocus>
<button>Connect</button></form>"""
    return _page(
        f"Connect {title}", body, form_targets=f"'self' {origin}", status=400 if wrong else 200
    )


def message_page(title: str, text: str, status: int) -> HTMLResponse:
    return _page(
        title,
        f"<h1>{escape(title)}</h1><p>{escape(text)}</p>",
        form_targets="'none'",
        status=status,
    )


def _page(title: str, body: str, *, form_targets: str, status: int) -> HTMLResponse:
    policy = (
        f"default-src 'none'; style-src 'sha256-{STYLE_HASH}'; form-action {form_targets}; "
        "frame-ancestors 'none'; base-uri 'none'"
    )
    return HTMLResponse(
        f'<!doctype html><html lang="en"><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width"><title>{escape(title)}</title>'
        f"<style>{STYLE}</style><main>{body}</main></html>",
        status_code=status,
        headers={
            "Content-Security-Policy": policy,
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
