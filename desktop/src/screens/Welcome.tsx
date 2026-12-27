import { useState } from "react";
import type { ScreenProps } from "../App";
import { type ConnectResult, engine, pickFolder } from "../engine";
import { Button, Confirm, CopyButton, Icon, list, Notice, useWork } from "../ui";

const FIRST_QUESTION = "What documents can you see in ToolDock?";

export function Welcome({ state, reload, onDone }: ScreenProps & { onDone: () => void }) {
  const found = state.apps.filter((app) => app.installed);
  const [chosen, setChosen] = useState<string[]>([]);
  const [folder, setFolder] = useState<string | null>(null);
  const [asksBroad, setAsksBroad] = useState(false);
  const [results, setResults] = useState<Record<string, ConnectResult> | null>(null);
  const { run, message } = useWork(reload);
  const names = list(found.filter((app) => chosen.includes(app.name)).map((app) => app.title));

  async function connect(broadIsFine: boolean) {
    await run(async () => {
      const answers: Record<string, ConnectResult> = {};
      for (const name of chosen) answers[name] = await engine.connect(name);
      const connected = chosen.filter((name) => answers[name].status === "connected");
      if (folder && connected.length) {
        const allowed = await engine.allow(folder, connected, broadIsFine);
        if (allowed.status === "broad") return setAsksBroad(true);
      }
      setAsksBroad(false);
      setResults(answers);
    });
  }

  return (
    <div className="welcome">
      <aside>
        <p className="wordmark">ToolDock</p>
        <p className="promise">Let your AI search big documents and run commands, without reading everything.</p>
        <ul>
          <li><Icon name="folder" /> With ToolDock, AI apps can read only the folders you choose.</li>
          <li><Icon name="approve" /> ToolDock asks you before an app runs commands in a folder.</li>
          <li><Icon name="good" /> ToolDock never changes your documents.</li>
          <li><Icon name="warning" /> Some AI apps can also open files and run commands without ToolDock.</li>
        </ul>
      </aside>
      <main>
        {results ? (
          <Finished results={results} state={state} folder={folder} onDone={onDone} />
        ) : (
          <form onSubmit={(event) => event.preventDefault()}>
            <h1>Set up ToolDock</h1>
            <fieldset>
              <legend>Which AI apps should use ToolDock?</legend>
              {found.length === 0 && (
                <p>No supported app was found. Install {state.apps.map((app) => app.title).join(", ")}, then open ToolDock again.</p>
              )}
              {found.map((app) => (
                <label key={app.name} className="choice">
                  <input type="checkbox" checked={chosen.includes(app.name)}
                    onChange={(event) => setChosen(event.target.checked ? [...chosen, app.name] : chosen.filter((name) => name !== app.name))} />
                  {app.title}
                </label>
              ))}
            </fieldset>
            <fieldset>
              <legend>Which folder can they read?</legend>
              <p>You can add more folders later. New files in it work without asking again.</p>
              <div className="picked">
                {folder && <span className="path">{folder}</span>}
                <Button icon="folder" work={async () => setFolder((await pickFolder()) ?? folder)}>
                  {folder ? "Change folder" : "Choose a folder"}
                </Button>
              </div>
            </fieldset>
            {message}
            {asksBroad ? (
              <Confirm yes="Allow all of it" onYes={() => connect(true)} onNo={() => setAsksBroad(false)}>
                <p><strong>{folder}</strong> includes everything on that drive or in your home folder. AI apps could read any document there. Known secret folders stay blocked.</p>
              </Confirm>
            ) : (
              <>
              {chosen.length > 0 && (
                <p role="status">
                  {folder
                    ? <><strong>{names}</strong> will be able to read <span className="path">{folder}</span>.</>
                    : <><strong>{names}</strong> will be connected, but cannot read any folder yet.</>}
                </p>
              )}
              <div className="actions">
                <Button kind="primary" disabled={!chosen.length} work={() => connect(false)}>
                  {folder ? "Connect and allow folder" : "Connect without a folder"}
                </Button>
                <Button onClick={onDone}>Skip setup</Button>
              </div>
              </>
            )}
          </form>
        )}
      </main>
    </div>
  );
}

function Finished({ results, state, folder, onDone }: { results: Record<string, ConnectResult>; state: ScreenProps["state"]; folder: string | null; onDone: () => void }) {
  const title = (name: string) => state.apps.find((app) => app.name === name)?.title ?? name;
  const entries = Object.entries(results);
  const worked = entries.filter(([, result]) => result.status === "connected");
  return (
    <div className="finished">
      <h1>{worked.length ? "Added. One more step" : "Almost there"}</h1>
      {entries.map(([name, result]) => (
        <Notice key={name} kind={result.status === "connected" ? "good" : "warning"}>
          <strong>{title(name)}</strong>
          {result.status === "connected" && <p>{result.next_step}</p>}
          {result.status === "other_entry" && <p>It already has another entry called tooldock. You can replace it on the AI apps screen.</p>}
          {result.status === "manual" && <><p>{result.reason}</p><pre>{result.steps}</pre></>}
        </Notice>
      ))}
      {worked.length > 0 && folder && (
        <>
          <p>Then ask your AI:</p>
          <div className="picked"><span className="path">{FIRST_QUESTION}</span><CopyButton text={FIRST_QUESTION} /></div>
        </>
      )}
      <div className="actions"><Button kind="primary" onClick={onDone}>Open ToolDock</Button></div>
    </div>
  );
}
