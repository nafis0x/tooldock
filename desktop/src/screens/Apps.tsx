import { useState } from "react";
import type { ScreenProps } from "../App";
import { type AiApp, type ConnectResult, engine } from "../engine";
import { cost, number } from "../format";
import { Steps } from "../Restart";
import { Button, Confirm, Notice, Screen, useWork } from "../ui";

export function Apps({ state, reload }: ScreenProps) {
  const [results, setResults] = useState<Record<string, ConnectResult>>({});
  const [leaving, setLeaving] = useState<string | null>(null);
  const [helping, setHelping] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const { run, message } = useWork(reload);

  const connect = (name: string, replace = false) =>
    run(async () => {
      const result = await engine.connect(name, replace);
      setResults((all) => ({ ...all, [name]: result }));
    });
  const disconnect = (name: string) =>
    run(async () => {
      const { note: left } = await engine.disconnect(name);
      setNote(left);
      setLeaving(null);
      setResults(({ [name]: _, ...others }) => others);
    });
  const clear = (name: string) => setResults(({ [name]: _, ...others }) => others);

  // Connected apps come first. Apps that are not installed come last.
  const order = [...state.apps].sort((a, b) => rank(a) - rank(b));
  return (
    <Screen title="AI apps" intro="ToolDock uses the account you are signed in to in each app. What an app reads goes to that account.">
      {message}
      {note && <Notice kind="warning" onClose={() => setNote(null)}>{note}</Notice>}
      <ul className="rows">
        {order.map((app) => {
          const result = results[app.name];
          return (
            <li key={app.name}>
              <div className="row">
                <div>
                  <h2>{app.title}</h2>
                  <p>{status(app)}</p>
                  {saved(app) > 0 && <p>Saved about {number(saved(app))} tokens this month ({cost(saved(app), state.price)})</p>}
                </div>
                {app.connected && app.problem && <Button kind="primary" work={() => connect(app.name)}>Repair</Button>}
                {app.connected && !app.problem && (
                  <Button aria-expanded={helping === app.name} aria-label={`Help with ${app.title}`} onClick={() => setHelping(helping === app.name ? null : app.name)}>Not working?</Button>
                )}
                {app.connected && <Button onClick={() => setLeaving(app.name)}>Disconnect</Button>}
                {!app.connected && app.installed && <Button kind="primary" work={() => connect(app.name)}>Connect</Button>}
              </div>
              {helping === app.name && (
                <Notice onClose={() => setHelping(null)}>
                  <p><strong>First, restart {app.title}.</strong></p>
                  <Steps apps={[app]} />
                  <p>If your AI does not use ToolDock, start a new chat. An old chat may not know it yet.</p>
                  <p>If that does not help, disconnect {app.title} here and connect it again.</p>
                </Notice>
              )}
              {leaving === app.name && (
                <Confirm yes={`Disconnect ${app.title}`} onYes={() => disconnect(app.name)} onNo={() => setLeaving(null)}>
                  <p>{app.title} can no longer use ToolDock or your folders with it.</p>
                </Confirm>
              )}
              {result?.status === "connected" && app.connected && (
                <Notice kind="good" onClose={() => clear(app.name)}>{result.next_step}</Notice>
              )}
              {result?.status === "other_entry" && (
                <Confirm yes="Replace it" onYes={() => connect(app.name, true)} onNo={() => clear(app.name)}>
                  <p>{app.title} already has an entry called tooldock that this ToolDock did not make.</p>
                </Confirm>
              )}
              {result?.status === "manual" && (
                <Notice kind="warning" onClose={() => clear(app.name)}>
                  <p>{result.reason}</p>
                  <pre>{result.steps}</pre>
                </Notice>
              )}
            </li>
          );
        })}
      </ul>
    </Screen>
  );
}

function rank(app: AiApp): number {
  return app.connected ? 0 : app.installed ? 1 : 2;
}

const saved = (app: AiApp) => (app.month ? app.month.full_tokens - app.month.sent_tokens : 0);

function status(app: AiApp): string {
  if (!app.installed && !app.connected) return "Not found on this computer";
  if (!app.connected) return "Not connected";
  if (app.problem) return `Needs repair: ${app.problem}`;
  if (!app.opened) return `Added. ${app.next_step}`;
  if (app.needs_restart) return "Restart it to use ToolDock again";
  if (!app.last_used) return "Connected. Not used yet";
  const today = new Date().toLocaleDateString("sv");
  if (app.last_used === today) return "Connected. Last used today";
  const day = new Date(`${app.last_used}T00:00`).toLocaleDateString("en", { day: "numeric", month: "long", year: "numeric" });
  return `Connected. Last used ${day}`;
}
