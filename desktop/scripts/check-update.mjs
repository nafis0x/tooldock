// Updates ToolDock while an AI app is connected, and checks that the same connection still works.
// GitHub runs this on Windows. Usage: node check-update.mjs SETUP.exe
import { spawn, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import path from "node:path";

const { command, args } = JSON.parse(readFileSync(path.join(homedir(), ".gemini/settings.json"), "utf8")).mcpServers.tooldock;
if (!command.includes("tooldock-connect")) throw new Error(`The AI app does not start the helper: ${command}`);
const app = spawn(command, args, { stdio: ["pipe", "pipe", "inherit"] });
const waiting = new Map();
let text = "";
let last = 0;
app.stdout.on("data", (data) => {
  const lines = (text + data).split("\n");
  text = lines.pop();
  for (const line of lines) {
    const message = JSON.parse(line);
    waiting.get(message.id)?.(message);
  }
});

function ask(method, params) {
  const id = ++last;
  app.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`);
  return new Promise((resolve, reject) => {
    waiting.set(id, resolve);
    setTimeout(() => reject(new Error(`No answer to ${method}`)), 60_000).unref();
  });
}

async function works() {
  const { result } = await ask("tools/call", { name: "workspace_list", arguments: {} });
  const answer = JSON.parse(result.content[0].text);
  if (!answer.ok) throw new Error(result.content[0].text);
}

await ask("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "check", version: "1" } });
app.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n');
await works();
const update = spawnSync(process.argv[2], ["/S"], { stdio: "inherit" });
if (update.status !== 0) throw new Error(`The installer ended with ${update.status}`);
await works();
if (app.exitCode !== null) throw new Error("The helper ended");
console.log("The chat survived the update.");
app.stdin.end();
