// Example data for working on the screens in a normal browser with `npm run dev`.
// The desktop app never uses this file.
import type { AppState, Run } from "./engine";

// Add ?pictures for the pictures in the README: the same data, but without problems.
const pictures = new URLSearchParams(location.search).has("pictures");
const empty = new URLSearchParams(location.search).has("empty");
const app = (name: string, title: string, connected: boolean, more = {}) => ({
  name, title, connected, installed: true, problem: null, last_used: connected ? today() : null, opened: connected,
  needs_restart: connected && new URLSearchParams(location.search).has("updated"),
  restart_steps: ["In VS Code: press Ctrl+Shift+P, type Reload Window and press Enter. Then open your chat again.", "In a terminal: close it and start it again."],
  month: connected ? { calls: 40, sent_tokens: 21_000, full_tokens: 96_000 } : null,
  next_step: `Start a new ${title} session to load ToolDock.`, ...more,
});

const state: AppState = {
  apps: [
    app("claude-code", "Claude Code", !empty),
    app("claude-desktop", "Claude Desktop", false, { installed: false }),
    app("vscode", "VS Code chat", !empty, { problem: empty || pictures ? null : "it points to a ToolDock that no longer exists" }),
    app("gemini-cli", "Gemini CLI", false),
    app("codex", "Codex", !empty, pictures ? {} : { opened: false, last_used: null, month: null }),
  ],
  folders: empty ? [] : [
    { path: "D:\\Projects\\shop", name: "shop", reachable: true, readers: ["claude-code", "vscode"], runners: ["claude-code"] },
    { path: "E:\\Archive\\Annual reports", name: "Annual reports", reachable: pictures, readers: ["claude-code"], runners: [] },
  ],
  version: "0.8.0",
  waiting: empty || !new URLSearchParams(location.search).has("ask") ? [] : [
    { id: 1, app: "Codex", command: pictures ? 'npm test' : 'npm test -- --reporter=verbose --with-a-very-long-option=that-should-wrap-inside-the-box-and-never-be-hidden', folder: "D:\\Projects\\shop", subfolder: "api" },
  ],
  price: { model: "Claude Sonnet 5.6", dollars: 2 },
  models: { "Claude Sonnet 5.6": 2, "Claude Opus 5.6": 4, "Claude Haiku 5.5": 0.1 },
  export_folder: "C:\\Users\\you\\ToolDock Exports",
  recording: true,
  browser: {
    status: "off", kind: "", address: "", problem: "", installed: { tailscale: false, cloudflare: false },
    progress: 0, own_port: 47823, pairing: null,
    websites: empty ? [] : [{ id: "web-1", title: "Claude on the web", since: "2026-12-20T10:00:00+00:00", last_used: null, folders: ["D:\\Projects\\shop"] }],
  },
};

const now = Date.now() / 1000;
const run = (id: string, command: string, status: Run["status"], ago: number, more = {}): Run => ({
  id, command, app: "Claude Code", status, started: now - ago, seconds: 4.2, exit_code: status === "completed" ? 0 : 1, tests: null, full_tokens: 8809, sent_tokens: 320, ...more,
});
let runs: Run[] = empty ? [] : [
  run("run-1", "npm run dev", "running", 60, { seconds: null, exit_code: null }),
  run("run-2", "npm test", "failed", 300, { tests: { outcome: "failed", total: 214, passed: 196, failed: 18, skipped: 0, since_last_run: { fixed: 2, new_failures: 1, still_failing: 17 } } }),
  run("run-6", "Searched a document", "document", 900, { seconds: null, exit_code: null, full_tokens: 10723, sent_tokens: 164 }),
  run("run-7", "npm publish", "blocked", 1500, { seconds: null, exit_code: null, full_tokens: null, sent_tokens: null }),
  run("run-3", "npm run build", "completed", 4000, { seconds: 38.5, full_tokens: 177, sent_tokens: 160 }),
  run("run-8", "npx playwright test", "completed", 5000, { seconds: 551, full_tokens: 10149, sent_tokens: 110, tests: { outcome: "passed", total: 20, passed: 20, failed: 0, skipped: 0, slowest: [{ test_id: "tests/campaign.spec.ts:11 > plays every level", seconds: 456 }] } }),
  run("run-4", "python -m pytest", "completed", 90000, { tests: { outcome: "passed", total: 96, passed: 95, failed: 0, skipped: 1 } }),
  run("run-9", "npm run test:e2e:all", "failed", 150000, { seconds: 1000, tests: { outcome: "failed", total: 174, passed: 141, failed: 33, skipped: 0, failed_earlier_and_not_run: 2, steps: [{ command: "npm run test:e2e", passed: 118, failed: 27 }, { command: "npm run test:e2e:public", passed: 23, failed: 6 }] } }),
  run("run-10", "npx playwright test", "timed_out", 170000, { seconds: 3600, tests: { outcome: "incomplete", total: 120, passed: 117, failed: 3, skipped: 0, not_run: 54 } }),
  run("run-5", "python scripts/import.py", "timed_out", 200000),
];

function today(): string {
  return new Date().toLocaleDateString("sv");
}

function bars(period: string, when: string) {
  const result: Record<string, { sent: number; full: number }> = {};
  const count = period === "year" ? 12 : 25;
  for (let n = 1; n <= count && !empty; n += n % 6 === 0 ? 3 : 1) {
    const full = ((n * 7919) % 83) * 1200;
    result[`${when}-${String(n).padStart(2, "0")}`] = { full, sent: n === 4 ? full + 9000 : Math.round(full * 0.18) + 900 };
  }
  return result;
}

const actions: Record<string, (args: any) => unknown> = {
  state: () => structuredClone(state),
  connect: ({ app: name }) => {
    if (name === "gemini-cli") return { status: "manual", reason: "settings.json has comments, so it was not changed.", steps: 'Add this to settings.json:\n{ "mcpServers": { "tooldock": { } } }' };
    Object.assign(state.apps.find((item) => item.name === name)!, { connected: true, problem: null });
    return { status: "connected", next_step: "Start a new session to load ToolDock." };
  },
  disconnect: ({ app: name }) => {
    state.apps.find((item) => item.name === name)!.connected = false;
    return { note: null };
  },
  allow: ({ folder, apps, broad_is_fine }) => {
    if (/^[A-Z]:\\?$/.test(folder) && !broad_is_fine) return { status: "broad" };
    state.folders.push({ path: folder, name: folder.split("\\").pop()!, reachable: true, readers: apps, runners: [] });
    return { status: "allowed", path: folder };
  },
  revoke: ({ folder }) => ((state.folders = state.folders.filter((item) => item.path !== folder)), {}),
  set_access: ({ folder, app: name, reading, commands }) => {
    const item = state.folders.find((entry) => entry.path === folder)!;
    item.readers = item.readers.filter((entry) => entry !== name).concat(reading ? [name] : []);
    item.runners = item.runners.filter((entry) => entry !== name).concat(reading && commands ? [name] : []);
    if (!item.readers.length) state.folders = state.folders.filter((entry) => entry !== item);
    return {};
  },
  answer: ({ request_id }) => {
    state.waiting = state.waiting.filter((item) => item.id !== request_id);
    return { saved: true };
  },
  set_price: ({ model, dollars }) => ((state.price = { model, dollars: state.models[model] ?? dollars }), {}),
  recent_runs: () => ({ runs }),
  run_log: ({ run_id }) => ({
    status: runs.find((item) => item.id === run_id)?.status, total_lines: 40, first_line: 0,
    lines: Array.from({ length: 40 }, (_, n) => (n === 20 ? "FAIL src/cart.test.ts > total adds tax" : `[12:00:${n}] compiled module ${n} without problems`)),
    failures: run_id === "run-2" ? [{ test_id: "src/cart.test.ts > total adds tax", location: "src/cart.test.ts:41", message: "AssertionError: expected 107.5 to be 110" }, { test_id: "src/login.test.ts > opens", location: "src/login.test.ts:12", message: "Error: getByLabel('Password') resolved to 2 elements", tests_with_this_message: 17 }] : [],
  }),
  stop_run: ({ run_id }) => ((runs = runs.map((item) => (item.id === run_id ? { ...item, status: "cancelled" } : item))), {}),
  delete_run: ({ run_id }) => ((runs = runs.filter((item) => item.id !== run_id)), {}),
  clear_runs: () => ((runs = runs.filter((item) => item.status === "running")), {}),
  usage: ({ period, when }) => {
    const quiet = new URLSearchParams(location.search).has("quiet"); // Connected, but no work yet.
    const all = quiet ? {} : bars(period, when);
    const full = Object.values(all).reduce((sum, bar) => sum + bar.full, 0);
    const loss = new URLSearchParams(location.search).has("loss");
    const sent = loss ? full + 6201 : Object.values(all).reduce((sum, bar) => sum + bar.sent, 0);
    const documents = { requests: quiet ? 0 : 41, full_tokens: Math.round(full * 0.6), sent_tokens: Math.round(sent * 0.3) };
    const commands = { finished: quiet ? 0 : 58, seconds: 4123, full_tokens: full - documents.full_tokens, sent_tokens: Math.round(sent * 0.4) };
    return { documents, commands, other_tokens: sent - documents.sent_tokens - commands.sent_tokens, price: state.price,
      saved_dollars: ((full - sent) * state.price.dollars) / 1e6, full_tokens: full, sent_tokens: sent, saved_tokens: full - sent, saved_percent: full ? Math.round((100 * (full - sent)) / full) : null, bars: all,
      apps: empty ? [] : [{ title: "Claude Code", calls: 312, sent_tokens: sent - 9000, full_tokens: full - 40000 }, { title: "VS Code chat", calls: 48, sent_tokens: 9000, full_tokens: 40000 }] };
  },
  set_recording: ({ on }) => ((state.recording = on), {}),
  clear_usage: () => ({}),
  set_export_folder: ({ folder }) => ((state.export_folder = folder), {}),
  browser_on: ({ kind }) => (Object.assign(state.browser, { status: "on", kind, address: "https://home.tail1234.ts.net/mcp" }), {}),
  install_tunnel: ({ kind }) => (Object.assign(state.browser, { status: "installing", kind, progress: 42 }), {}),
  tailscale_step: () => ({ step: new URLSearchParams(location.search).get("step") ?? "install" }),
  tailscale_sign_in: () => ({}),
  open_site: () => ({}),
  open_licenses: () => ({}),
  browser_off: () => (Object.assign(state.browser, { status: "off", pairing: null }), {}),
  pair: () => ((state.browser.pairing = { code: "K7QM-4XWP", expires: Date.now() / 1000 + 600 }), {}),
  cancel_pairing: () => ((state.browser.pairing = null), {}),
  set_website_folder: ({ folder, on }) => {
    const site = state.browser.websites[0];
    site.folders = site.folders.filter((item) => item !== folder).concat(on ? [folder] : []);
    return {};
  },
  disconnect_website: () => ((state.browser.websites = []), {}),
  check: () => ({ checks: [{ good: true, text: "Settings can be read", fix: "" }, { good: false, text: "VS Code settings: it points to a ToolDock that no longer exists", fix: "tooldock connect vscode" }] }),
};

export async function answer(action: string, args: Record<string, unknown>) {
  await new Promise((done) => setTimeout(done, 120));
  return { ok: true as const, data: actions[action](args) };
}
