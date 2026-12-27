# Install and update

Download the file for your system from [Releases](https://github.com/nafis0x/tooldock/releases). It includes everything, so you do not need Python or anything else.

| System | File | Tested |
|---|---|---|
| Windows 10 and 11 | ends with `-setup.exe` | Windows 11 by hand, Windows also automatically |
| Mac with an Apple chip (M1 or newer) | ends with `.dmg` | Only automatically |
| Ubuntu, Debian and similar, 64-bit | ends with `.deb` | Only automatically |

The app is not signed yet, because the certificates cost money every year. So your system warns you the first time:

- **Windows:** click **More info**, then **Run anyway**.
- **Mac:** open the app once. Then go to **System Settings**, **Privacy & Security**, and click **Open Anyway**.

Download it only from the page above.

## First start

1. Choose your AI app and one folder. Your AI can then read the documents in this folder and its subfolders.
2. Start a **new chat** in your AI app. Old chats do not know ToolDock.
3. Ask: "What documents can you see in ToolDock?"

If this does not work, open **Settings** in ToolDock and click **Check now**. It tells you what is wrong.

When you close the window, ToolDock stays next to the clock, so it can ask you when an AI app needs a yes. Right-click its icon there to quit.

## Updates

ToolDock looks for a new version once a day and shows **Update now**. You can turn this off in Settings. It sends nothing about you or your files.

- Your open chats stay connected during an update.
- Commands that are running stop, but ToolDock asks you first.
- After a few updates, you must restart your AI apps. ToolDock tells you when. In VS Code, press Ctrl+Shift+P and choose **Reload Window**.

## Remove it

Uninstall ToolDock like any other app. On Windows, this also removes ToolDock from the settings of your AI apps. On Mac and Linux, first disconnect your AI apps on the **AI apps** screen.

## From the source code

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). In a copy of this repository, run:

~~~powershell
uv tool install --python 3.12 .
tooldock setup
~~~

This gives you ToolDock [in a terminal](terminal.md), without the window. To build the app itself, see [CONTRIBUTING](../CONTRIBUTING.md).
