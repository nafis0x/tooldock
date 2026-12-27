import { useEffect, useState } from "react";
import type { ScreenProps } from "../App";
import { type AiApp, engine, onDrop, pickFolder } from "../engine";
import { Button, Confirm, Icon, Notice, Screen, Switch, useWork } from "../ui";
import { CommandWarning } from "../Questions";

export function Folders({ state, reload }: ScreenProps) {
  const connected = state.apps.filter((app) => app.connected);
  const names = connected.map((app) => app.name);
  const [broad, setBroad] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [allowing, setAllowing] = useState<{ folder: string; app: AiApp } | null>(null);
  const [dropping, setDropping] = useState(false);
  const { run, message } = useWork(reload);

  const add = (folder: string | null, broadIsFine = false) =>
    run(async () => {
      if (!folder) return;
      const answer = await engine.allow(folder, names, broadIsFine);
      setBroad(answer.status === "broad" ? folder : null);
    });

  const key = names.join();
  useEffect(
    () => onDrop({ over: setDropping, drop: (paths) => void (async () => { for (const path of paths) await add(path); })() }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [key],
  );

  return (
    <Screen
      title="Folders"
      intro="Choose what each AI app can do with ToolDock in your folders. New files work without asking again."
      actions={<Button kind="primary" icon="plus" disabled={!names.length} work={async () => add(await pickFolder())}>Add folder</Button>}
    >
      {message}
      {broad && (
        <Confirm yes="Allow all of it" onYes={() => add(broad, true)} onNo={() => setBroad(null)}>
          <p><strong>{broad}</strong> includes everything on that drive or in your home folder. AI apps could read any document there. Known secret folders stay blocked.</p>
        </Confirm>
      )}
      {dropping && <Notice>Drop a folder to let your AI apps read it.</Notice>}
      {!names.length && <Notice kind="warning">Connect an AI app first, on the AI apps screen.</Notice>}
      {names.length > 0 && !state.folders.length && (
        <div className="empty">
          <Icon name="folder" />
          <p>No folders yet. Add one, or drag it here from your files.</p>
        </div>
      )}
      <ul className="rows">
        {state.folders.map((folder) => (
          <li key={folder.path}>
            <div className="row">
              <div>
                <h2>{folder.name}</h2>
                <p className="path">{folder.path}</p>
              </div>
              <Button onClick={() => setRemoving(folder.path)} aria-label={`Remove ${folder.name}`}>Remove</Button>
            </div>
            {!folder.reachable && (
              <Notice kind="warning">This folder cannot be reached. Reconnect its drive, or remove it if it was moved or deleted.</Notice>
            )}
            {removing === folder.path && (
              <Confirm yes="Remove folder" onYes={() => run(() => engine.revoke(folder.path)).then(() => setRemoving(null))} onNo={() => setRemoving(null)}>
                <p>AI apps can no longer read it. Your files stay where they are.</p>
              </Confirm>
            )}
            {allowing?.folder === folder.path && (
              <Confirm yes={`Allow ${allowing.app.title}`} onNo={() => setAllowing(null)}
                onYes={() => run(() => engine.setAccess(folder.path, allowing.app.name, true, true)).then(() => setAllowing(null))}>
                <CommandWarning app={allowing.app.title} />
              </Confirm>
            )}
            <table className="access">
              <thead><tr><th scope="col">AI app</th><th scope="col">Read documents</th><th scope="col">Run commands</th></tr></thead>
              <tbody>
                {connected.map((app) => {
                  const reads = folder.readers.includes(app.name);
                  const runs = folder.runners.includes(app.name);
                  const set = (reading: boolean, commands: boolean) => void run(() => engine.setAccess(folder.path, app.name, reading, commands));
                  return (
                    <tr key={app.name}>
                      <th scope="row">{app.title}</th>
                      <td><Switch label={`${app.title} can read ${folder.name}`} checked={reads} onChange={(on) => set(on, false)} /></td>
                      <td><Switch label={`${app.title} can run commands in ${folder.name}`} checked={runs} disabled={!reads || !folder.reachable} onChange={(on) => on ? setAllowing({ folder: folder.path, app }) : set(true, false)} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </li>
        ))}
      </ul>
    </Screen>
  );
}
