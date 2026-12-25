import { useState } from "react";
import type { ScreenProps } from "../App";
import { type Check, engine, pickFolder } from "../engine";
import { Button, Confirm, Notice, Screen, Switch, useWork } from "../ui";

export function Settings({ state, reload }: ScreenProps) {
  const [checks, setChecks] = useState<Check[] | null>(null);
  const [clearing, setClearing] = useState(false);
  const { run, message } = useWork(reload);
  return (
    <Screen title="Settings">
      {message}
      <ul className="rows">
        <li>
          <div className="row">
            <div>
              <h2>Check setup</h2>
              <p>Tests the connections, the folders and whether ToolDock starts. This can take a few seconds.</p>
            </div>
            <Button work={() => run(async () => setChecks((await engine.check()).checks))}>Check now</Button>
          </div>
          {checks && (
            <div role="status">
              {checks.every((check) => check.good) && <Notice kind="good">Everything looks good.</Notice>}
              {checks.filter((check) => !check.good).map((check) => (
                <Notice key={check.text} kind="warning"><p>{check.text}</p>{fixText(check)}</Notice>
              ))}
            </div>
          )}
        </li>
        <li className="row">
          <div>
            <h2>Export folder</h2>
            <p>Markdown files that you ask your AI to save go here.</p>
            <p className="path">{state.export_folder}</p>
          </div>
          <Button work={() => run(async () => {
            const folder = await pickFolder();
            if (folder) await engine.setExportFolder(folder);
          })}>Change</Button>
        </li>
        <li>
          <div className="row">
            <div>
              <h2>Count savings</h2>
              <p>Counts stay on this computer. They never include file names, searches or content.</p>
            </div>
            <Switch label="Count savings" checked={state.recording} onChange={(on) => void run(() => engine.setRecording(on))} />
          </div>
          {clearing ? (
            <Confirm yes="Delete counts" onYes={() => run(engine.clearUsage).then(() => setClearing(false))} onNo={() => setClearing(false)}>
              <p>This deletes all savings numbers.</p>
            </Confirm>
          ) : (
            <Button onClick={() => setClearing(true)}>Delete all counts</Button>
          )}
        </li>
      </ul>
    </Screen>
  );
}

/** The engine describes fixes as terminal commands. Here they have a screen instead. */
function fixText(check: Check) {
  if (check.fix.startsWith("tooldock connect")) return <p>Choose Repair on the AI apps screen.</p>;
  if (check.fix.startsWith("tooldock setup")) return <p>Connect an app on the AI apps screen.</p>;
  if (check.fix.startsWith("tooldock allow")) return <p>Add a folder on the Folders screen.</p>;
  if (check.fix.startsWith("Reconnect the drive")) return <p>Reconnect the drive, or remove the folder on the Folders screen.</p>;
  return check.fix ? <p>{check.fix}</p> : null;
}
