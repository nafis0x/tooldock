import { useState } from "react";
import type { AiApp, AppState } from "./engine";
import { Icon, list, Notice } from "./ui";

const CLOSED = "restart-message-closed";

/**
 * Some updates change how AI apps reach ToolDock. Then every open AI app needs one restart.
 * The message is for all of them, and shows which ones work again.
 */
export function Restart({ state }: { state: AppState }) {
  const [closed, setClosed] = useState(() => localStorage.getItem(CLOSED) === state.version);
  const [shown, setShown] = useState(false); // Stays open until every app is back, and then says so.
  const connected = state.apps.filter((app) => app.connected && !app.problem);
  const waiting = connected.some((app) => app.needs_restart);
  if (waiting && !shown) setShown(true);
  if (closed || (!waiting && !shown)) return null;
  const close = () => {
    localStorage.setItem(CLOSED, state.version);
    setClosed(true);
  };
  if (!waiting) return <Notice kind="good" onClose={close}><p><strong>Your AI apps can use ToolDock again.</strong></p></Notice>;
  return (
    <Notice kind="warning" onClose={close}>
      <p><strong>ToolDock was updated. Restart your AI apps to use it again.</strong></p>
      <Steps apps={connected} />
      <ul className="app-states">
        {connected.map((app) => (
          <li key={app.name}>
            <Icon name={app.needs_restart ? "warning" : app.opened ? "good" : "clock"} />
            {app.title}: {app.needs_restart ? "restart it" : app.opened ? "works" : "not opened yet"}
          </li>
        ))}
      </ul>
    </Notice>
  );
}

/** How to restart these apps. A step that is the same for several apps is shown once. */
export function Steps({ apps }: { apps: AiApp[] }) {
  const steps = new Map<string, string[]>();
  for (const app of apps) {
    for (const step of app.restart_steps) steps.set(step, [...(steps.get(step) ?? []), app.title]);
  }
  return (
    <>
      <ul className="restart">
        {[...steps].map(([step, titles]) => <li key={step}>{apps.length > 1 && <strong>{list(titles)}: </strong>}{step}</li>)}
      </ul>
      <p>Your chats stay. But a restart stops work that the AI is still doing. If your AI says "Transport closed", this is how to fix it.</p>
    </>
  );
}
