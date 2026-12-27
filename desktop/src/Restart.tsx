import { useRef, useState } from "react";
import type { AiApp, AppState } from "./engine";
import { list, Notice } from "./ui";

const CLOSED = "restart-message-closed";

/** After an update, open AI apps have lost ToolDock. Says how to get it back, until they have it again. */
export function Restart({ state }: { state: AppState }) {
  const [closed, setClosed] = useState(() => localStorage.getItem(CLOSED) === state.version);
  const waited = useRef(new Set<string>());
  const waiting = state.apps.filter((app) => app.connected && app.needs_restart);
  waiting.forEach((app) => waited.current.add(app.name));
  const back = state.apps.filter((app) => app.connected && !app.needs_restart && waited.current.has(app.name));
  if (closed || (!waiting.length && !back.length)) return null;
  return (
    <Notice kind={waiting.length ? "warning" : "good"} onClose={() => { localStorage.setItem(CLOSED, state.version); setClosed(true); }}>
      {back.length > 0 && <p><strong>{names(back)} can use ToolDock again.</strong></p>}
      {waiting.length > 0 && (
        <>
          <p><strong>ToolDock was updated. Restart {names(waiting)} to use it again.</strong></p>
          <Steps apps={waiting} />
        </>
      )}
    </Notice>
  );
}

/** How to restart each app. Apps with the same steps are shown together. */
export function Steps({ apps }: { apps: AiApp[] }) {
  const groups = new Map<string, AiApp[]>();
  for (const app of apps) {
    const key = app.restart_steps.join();
    groups.set(key, [...(groups.get(key) ?? []), app]);
  }
  return (
    <>
      {[...groups.values()].map((group) => (
        <div key={group[0].name} className="restart">
          {groups.size > 1 && <p>{names(group)}:</p>}
          <ul>{group[0].restart_steps.map((step) => <li key={step}>{step}</li>)}</ul>
        </div>
      ))}
      <p>Your chats stay. But a restart stops work that the AI is still doing. If your AI says "Transport closed", this is how to fix it.</p>
    </>
  );
}

const names = (apps: AiApp[]) => list(apps.map((app) => app.title));
