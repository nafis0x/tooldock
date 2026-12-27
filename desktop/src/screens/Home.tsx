import { useEffect, useState } from "react";
import type { ScreenProps } from "../App";
import { engine, type Period, type Usage } from "../engine";
import { cost, duration, localDate, money, number, plural } from "../format";
import { Button, CopyButton, Icon, Notice, Screen, Segments } from "../ui";

const PERIODS = [["day", "Today"], ["month", "This month"], ["year", "This year"]] as const;
const FIRST_QUESTION = "What documents can you see in ToolDock?";

export function Home({ state, go }: ScreenProps) {
  const [period, setPeriod] = useState<Period>("month");
  const [usage, setUsage] = useState<Usage | null>(null);

  useEffect(() => {
    let current = true;
    const when = localDate(new Date()).slice(0, { day: 10, month: 7, year: 4 }[period]);
    engine.usage(period, when).then((answer) => current && setUsage(answer), () => {});
    return () => void (current = false);
  }, [period, state]);

  const asking = [...new Set(state.waiting.map((question) => question.app))];
  return (
    <Screen title="Home" intro="How much ToolDock helped you."
      actions={<Segments label="Period" options={PERIODS} value={period} onChange={setPeriod} />}>
      {asking.length > 0 && (
        <Notice kind="warning">
          <p><strong>{asking.join(" and ")}</strong> {asking.length === 1 ? "wants" : "want"} to run commands and needs your answer.</p>
          <Button kind="primary" onClick={() => go("Approvals")}>Answer</Button>
        </Notice>
      )}
      {!state.recording && (
        <Notice kind="warning"><p>Counting is off, so these numbers do not change.</p><Button onClick={() => go("Settings")}>Open Settings</Button></Notice>
      )}
      {usage && usage.apps.length === 0 && <Nothing state={state} go={go} />}
      {usage && usage.apps.length > 0 && <Results usage={usage} go={go} />}
    </Screen>
  );
}

function Results({ usage, go }: { usage: Usage; go: ScreenProps["go"] }) {
  const { saved_tokens: saved, saved_percent: percent, sent_tokens: sent, full_tokens: full, commands, documents, price } = usage;
  const helped = saved > 0;
  return (
    <>
      <section className="panel saved-panel">
        <div className="big">
          <p className="amount">{helped ? `${percent}%` : number(-saved)}</p>
          <p className="meaning">
            {helped ? <>less for your AI to read<br /><strong>About {number(saved)} tokens saved</strong></> : <>more tokens used than saved<br /><strong>ToolDock did not save anything yet</strong></>}
          </p>
        </div>
        {helped && (
          <div className="share" role="img" aria-label={`${number(sent)} tokens sent to AI, out of ${number(full)}`}>
            <i className="sent" style={{ width: `${(100 * sent) / full}%` }} /><i className="saved" />
          </div>
        )}
        {helped && (
          <p className="legend">
            <span className="key"><i className="sent" /> Sent to AI: {number(sent)}</span>
            <span className="key"><i className="saved" /> Not sent: {number(saved)}</span>
          </p>
        )}
        {!helped && <p>Each new chat costs about 1,200 tokens, because the AI reads what ToolDock can do. Long documents, tests and builds save the most.</p>}
      </section>
      <dl className="figures">
        <div>
          <dt>Money saved</dt>
          <dd>{helped ? money(usage.saved_dollars) : "$0.00"}</dd>
          <dd className="note">About, with the API price of {price.model}. <button type="button" className="link" onClick={() => go("Settings")}>Change</button></dd>
        </div>
        <div>
          <dt>Command time</dt>
          <dd>{duration(commands.seconds)}</dd>
          <dd className="note">How long commands and tests ran</dd>
        </div>
        <div>
          <dt>Work done</dt>
          <dd>{plural(commands.finished, "command")}</dd>
          <dd className="note">and {plural(documents.requests, "document request")}</dd>
        </div>
      </dl>
      <table className="numbers">
        <caption>By AI app</caption>
        <thead><tr><th scope="col">AI app</th><th scope="col">Requests</th><th scope="col">Tokens saved</th><th scope="col">Money saved</th></tr></thead>
        <tbody>
          {usage.apps.map((app) => {
            const tokens = app.full_tokens - app.sent_tokens;
            return <tr key={app.title}><th scope="row">{app.title}</th><td>{number(app.calls)}</td><td>{number(tokens)}</td><td>{cost(tokens, price)}</td></tr>;
          })}
        </tbody>
      </table>
      <p className="fine">
        These are estimates. They compare ToolDock with an AI that reads every document and command output in full. If you have a monthly plan, you do not pay for each token.
      </p>
      <div className="actions">
        <Button icon="activity" onClick={() => go("Activity")}>See each command</Button>
        <Button icon="savings" onClick={() => go("Savings")}>See all numbers</Button>
      </div>
    </>
  );
}

/** What to do next, for a user who has no numbers yet. */
function Nothing({ state, go }: Pick<ScreenProps, "state" | "go">) {
  const connected = state.apps.filter((app) => app.connected);
  if (!connected.length) {
    return <div className="empty"><Icon name="apps" /><p>Connect an AI app to start.</p><Button kind="primary" onClick={() => go("AI apps")}>Connect an app</Button></div>;
  }
  if (!state.folders.length) {
    return <div className="empty"><Icon name="folder" /><p>Choose a folder that your AI apps can read.</p><Button kind="primary" onClick={() => go("Folders")}>Choose a folder</Button></div>;
  }
  return (
    <div className="empty">
      <Icon name="savings" />
      <p>No numbers yet. Start a new chat in {connected.length === 1 ? connected[0].title : "your AI app"} and ask:</p>
      <div className="picked"><span className="path">{FIRST_QUESTION}</span><CopyButton text={FIRST_QUESTION} /></div>
    </div>
  );
}
