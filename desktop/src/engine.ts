// Everything the window asks of ToolDock goes through this file.
import { invoke, isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

export interface AiApp {
  name: string;
  title: string;
  installed: boolean;
  /** ToolDock was added to the app's settings. */
  connected: boolean;
  /** The app has really started ToolDock. */
  opened: boolean;
  /** ToolDock was updated, and this app still has the old one. */
  needs_restart: boolean;
  restart_steps: string[];
  problem: string | null;
  last_used: string | null;
  month: { calls: number; sent_tokens: number; full_tokens: number } | null;
  next_step: string;
}

export interface Folder {
  path: string;
  name: string;
  reachable: boolean;
  readers: string[];
  runners: string[];
}

/** An app that wants to run commands in a folder, with its first command. */
export interface Question {
  id: number;
  app: string;
  command: string;
  folder: string;
  subfolder: string;
}

export interface Price {
  model: string;
  /** US dollars for 1 million tokens. */
  dollars: number;
}
export const OWN_PRICE = "My own price";

export type Site = "claude" | "chatgpt" | "gemini" | "tailscale";
export type TunnelKind = "tailscale" | "cloudflare" | "own";

export interface Browser {
  status: "off" | "installing" | "starting" | "on" | "failed";
  /** Percent, while installing. */
  progress: number;
  kind: TunnelKind | "";
  address: string;
  problem: string;
  installed: Record<string, boolean>;
  own_port: number;
  pairing: { code: string; expires: number } | null;
  websites: { id: string; title: string; since: string; last_used: string | null; folders: string[] }[];
}

export interface AppState {
  apps: AiApp[];
  folders: Folder[];
  version: string;
  waiting: Question[];
  price: Price;
  models: Record<string, number>;
  export_folder: string;
  recording: boolean;
  browser: Browser;
}

/** "document" and "blocked" are notes: a document was used, or a command was not allowed to run. */
export type RunStatus = "running" | "completed" | "failed" | "timed_out" | "cancelled" | "interrupted" | "document" | "blocked";

export interface TestResult {
  outcome: "passed" | "failed" | "no_tests" | "incomplete" | "unknown";
  total?: number;
  passed?: number;
  failed?: number;
  skipped?: number;
  passed_on_retry?: number;
  not_run?: number;
  failed_earlier_and_not_run?: number;
  steps?: { command: string; passed: number; failed: number }[];
  since_last_run?: { fixed: number; new_failures: number; still_failing: number };
  slowest?: { test_id: string; seconds: number }[];
}

export interface Run {
  id: string;
  command: string;
  app: string;
  status: RunStatus;
  started: number;
  seconds: number | null;
  exit_code: number | null;
  tests: TestResult | null;
  full_tokens: number | null;
  sent_tokens: number | null;
}

export interface RunLog {
  status: RunStatus;
  total_lines: number;
  first_line: number;
  lines: string[];
  failures: { test_id: string; location: string; message: string; tests_with_this_message?: number }[];
}

export type Period = "day" | "month" | "year";

export interface Usage {
  full_tokens: number;
  sent_tokens: number;
  saved_tokens: number;
  saved_percent: number | null;
  saved_dollars: number;
  price: Price;
  other_tokens: number;
  documents: { requests: number; sent_tokens: number; full_tokens: number };
  commands: { finished: number; seconds: number; sent_tokens: number; full_tokens: number };
  apps: { title: string; calls: number; sent_tokens: number; full_tokens: number }[];
  bars: Record<string, { sent: number; full: number }>;
}

export type ConnectResult =
  | { status: "connected"; next_step: string }
  | { status: "other_entry"; title: string }
  | { status: "manual"; reason: string; steps: string };

export interface Check {
  good: boolean;
  text: string;
  fix: string;
}

export class EngineError extends Error {
  constructor(
    message: string,
    readonly code: string,
  ) {
    super(message);
  }
}

type Answer = { ok: true; data: unknown } | { ok: false; error: { code: string; message: string } };

async function ask<T>(action: string, args: Record<string, unknown> = {}): Promise<T> {
  const answer: Answer =
    import.meta.env.DEV && !isTauri()
      ? await (await import("./engine.preview")).answer(action, args)
      : await invoke("ask_engine", { action, arguments: args });
  if (!answer.ok) throw new EngineError(answer.error.message, answer.error.code);
  return answer.data as T;
}

export const engine = {
  state: () => ask<AppState>("state"),
  connect: (app: string, replace = false) => ask<ConnectResult>("connect", { app, replace }),
  disconnect: (app: string) => ask<{ note: string | null }>("disconnect", { app }),
  allow: (folder: string, apps: string[], broadIsFine = false) =>
    ask<{ status: "allowed" | "broad"; path?: string }>("allow", { folder, apps, broad_is_fine: broadIsFine }),
  revoke: (folder: string) => ask("revoke", { folder }),
  setAccess: (folder: string, app: string, reading: boolean, commands: boolean) =>
    ask("set_access", { folder, app, reading, commands }),
  answer: (id: number, allow: boolean) => ask<{ saved: boolean }>("answer", { request_id: id, allow }),
  runs: () => ask<{ runs: Run[] }>("recent_runs"),
  runLog: (id: string, firstLine: number) => ask<RunLog>("run_log", { run_id: id, first_line: firstLine }),
  stopRun: (id: string) => ask("stop_run", { run_id: id }),
  deleteRun: (id: string) => ask("delete_run", { run_id: id }),
  clearRuns: () => ask("clear_runs"),
  usage: (period: Period, when: string) => ask<Usage>("usage", { period, when }),
  setPrice: (model: string, dollars = 0) => ask("set_price", { model, dollars }),
  setRecording: (on: boolean) => ask("set_recording", { on }),
  clearUsage: () => ask("clear_usage"),
  setExportFolder: (folder: string) => ask("set_export_folder", { folder }),
  browserOn: (kind: TunnelKind, address: string) => ask("browser_on", { kind, address }),
  installTunnel: (kind: TunnelKind) => ask("install_tunnel", { kind }),
  tailscaleStep: () => ask<{ step: "install" | "sign_in" | "ready" }>("tailscale_step"),
  tailscaleSignIn: () => ask("tailscale_sign_in"),
  openLicenses: () => ask("open_licenses"),
  openSite: (site: Site) => ask("open_site", { site }),
  browserOff: () => ask("browser_off"),
  pair: (folders: string[]) => ask("pair", { folders }),
  cancelPairing: () => ask("cancel_pairing"),
  setWebsiteFolder: (website: string, folder: string, on: boolean) =>
    ask("set_website_folder", { website, folder, on }),
  disconnectWebsite: (website: string) => ask("disconnect_website", { website }),
  check: () => ask<{ checks: Check[] }>("check"),
};

export async function pickFolder(): Promise<string | null> {
  return isTauri() ? invoke<string | null>("pick_folder") : "D:\\Clients\\Harbor Foods";
}

export interface NewVersion {
  version: string;
  notes: string;
}

/** Asks GitHub for a newer version. Null when this is the newest one. */
export async function findUpdate(): Promise<NewVersion | null> {
  if (isTauri()) return invoke<NewVersion | null>("find_update");
  return new URLSearchParams(location.search).has("new") ? { version: "0.8.0", notes: "Reads scanned PDF pages.\nStarts faster." } : null;
}

export async function installUpdate(): Promise<void> {
  if (isTauri()) await invoke("install_update");
}

export function onUpdateProgress(callback: (percent: number) => void): () => void {
  if (!isTauri()) return () => {};
  const stop = listen<number>("update-progress", (event) => callback(event.payload));
  return () => void stop.then((unlisten) => unlisten());
}

export async function restartEngine(): Promise<void> {
  if (isTauri()) await invoke("restart_engine");
}

/** Calls back on every change, whether it came from this window, an AI app or the command line. */
export function onEvent(event: "changed" | "engine-failed", callback: () => void): () => void {
  if (!isTauri()) return () => {};
  const stop = listen(event, callback);
  return () => void stop.then((unlisten) => unlisten());
}

/** Calls back with folders or files that were dropped on the window. */
export function onDrop(callbacks: { over: (inside: boolean) => void; drop: (paths: string[]) => void }): () => void {
  if (!isTauri()) return () => {};
  const stops = [
    listen("tauri://drag-enter", () => callbacks.over(true)),
    listen("tauri://drag-leave", () => callbacks.over(false)),
    listen<{ paths: string[] }>("tauri://drag-drop", (event) => {
      callbacks.over(false);
      callbacks.drop(event.payload.paths);
    }),
  ];
  return () => stops.forEach((stop) => void stop.then((unlisten) => unlisten()));
}
