# AI in the browser

> **Experimental.** We have not tried this on the real Claude, ChatGPT and Gemini websites yet. Google allows custom apps only for some users. Nobody outside the project has checked the security yet.

Claude, ChatGPT or Gemini in the browser can read folders that you choose, while ToolDock is open. They can never run commands or change files.

If you use Claude, the Claude Desktop app is easier, because it needs none of this.

## In the app

Open **Websites** and follow the steps. ToolDock gets the program it needs after you click a button:

| Choice | Good to know |
|---|---|
| **Try it now** | Uses [Cloudflare](https://github.com/cloudflare/cloudflared). Needs no account, but the address changes each time. Cloudflare could technically read what is sent |
| **Use it every day** | Uses [Tailscale](https://tailscale.com/download). Keeps the same address, and Tailscale cannot read your documents. Needs a free account |
| **My own web address** | Any https address that forwards to `http://127.0.0.1:47823` |

## In a terminal

Install Tailscale or `cloudflared` yourself. Then run this with your folder:

~~~powershell
tooldock browser D:\Reports --tunnel tailscale
~~~

Add the address it shows as a custom connector on the website. The website then opens a ToolDock page, where you type the pairing code. **Never give this code to anyone.**

The [security design](project/browser-security.md) explains how this is protected.
