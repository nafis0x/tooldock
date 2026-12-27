# Browser connection security design

For task 7 of the [plan](../plans/2026-12-19-foundation.md). Written on 26 December 2026 before the code.

## Goal

Claude, ChatGPT or Gemini in the browser can search documents in chosen folders while the user's computer is on. They can never run commands, change files or see other folders.

## How a request travels

```text
Website's servers -> HTTPS tunnel -> 127.0.0.1 on this computer -> sign-in check -> folder check -> documents
```

ToolDock listens only on 127.0.0.1. The tunnel program is the only way in, and it stops when browser access is turned off or ToolDock quits.

| Tunnel | Address | Who can read the traffic |
|---|---|---|
| Tailscale Funnel | Stays the same. Needs a free account | Encrypted up to this computer, so Tailscale's relays cannot |
| Cloudflare Quick Tunnel | Changes at every start. No account | Cloudflare handles the encryption, so it could |
| The user's own | Up to the user | Depends on the tunnel |

The desktop app can get these programs after the user clicks a button. For Cloudflare, it downloads one fixed version from Cloudflare's release page and compares the program with the SHA-256 sum written in ToolDock's own code. Anything else is thrown away and never started. Tailscale is installed by `winget`, which does its own check, and Windows asks the user for permission. ToolDock opens Tailscale's sign-in page only if the address starts with `https://login.tailscale.com/`.

## Sign-in

Websites use OAuth with dynamic registration and PKCE, as their documentation requires.

1. The user chooses folders in ToolDock and gets a pairing code.
2. The website opens a ToolDock page in the user's browser.
3. The user types the code there. The website receives a token for those folders only.

The code is typed into the website's page, not the other way round. Someone who only knows the address cannot connect, even if the user is careless, because they never see the code.

| Item | Rule |
|---|---|
| Pairing code | 8 characters from 31. Works once, for 10 minutes. Five wrong tries cancel it |
| Return addresses | Only the known addresses of Claude, ChatGPT and Google. Others cannot register |
| Access token | One hour. Bound to this address |
| Refresh token | 60 days, replaced at each use. Reusing an old one more than a minute later ends the connection |
| Storage | Only SHA-256 hashes of tokens are saved. Client secrets issued to a website are stored because the protocol has to compare them |

## Limits on what a website can do

- Tools: list files, outline, search and read a section. Export and all command tools are absent, and direct calls to them are refused.
- Folders are chosen for each website. Allowing a folder for local apps never includes websites.
- The command permission cannot be turned on for a website connection.
- Every call checks the token, the connection and the folder again.

## Other attacks considered

| Attack | Defense |
|---|---|
| A web page calls 127.0.0.1 from the user's own browser | Requests must carry the tunnel's host name |
| Many requests | Limits for registration, pairing, sign-in and tool calls. Requests over 1 MB are refused |
| Fake sign-in page inside another site | The page cannot be shown in a frame |
| Stolen token | Expires within an hour. The user can disconnect at any time |
| Text in a document gives orders to the AI | It cannot change permissions. The website has read access only, but the AI could still be misled by it |
| Tunnel address found by scanners | Every path except sign-in needs a token |

## Accepted limits

- Someone who knows the address can use up the sign-in limits and delay new pairings. Existing connections keep working.
- What a website reads is stored by that website under its own rules.
- Nothing is queued while the computer is off.
- An independent security review is still needed before a public release.
