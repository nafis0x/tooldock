import { useCallback, useEffect, useRef, useState } from "react";
import type { ScreenProps } from "../App";
import { engine, type Price, type Run, type RunLog, type RunStatus } from "../engine";
import { ago, cost, duration, number, savedPercent } from "../format";
import { Button, Confirm, Icon, type IconName, Notice, Screen, useWork } from "../ui";

const STATUS: Record<RunStatus, { text: string; icon: IconName; tone: string }> = {
  running: { text: "Running", icon: "clock", tone: "info" },
  completed: { text: "Finished", icon: "good", tone: "good" },
  failed: { text: "Failed", icon: "bad", tone: "bad" },
  timed_out: { text: "Ran out of time", icon: "warning", tone: "warning" },
  cancelled: { text: "Stopped", icon: "stop", tone: "info" },
  interrupted: { text: "Interrupted", icon: "warning", tone: "warning" },
  blocked: { text: "Blocked, did not run", icon: "warning", tone: "warning" },
  document: { text: "Done", icon: "document", tone: "info" },
};
const SHOWN_LINES = 500;

export function Activity({ state, go }: ScreenProps) {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [clearing, setClearing] = useState(false);
  const load = useCallback(async () => setRuns((await engine.runs()).runs), []);
  const { run, message } = useWork(load);

  // `state` changes whenever anything happens, including new output.
  useEffect(() => void load().catch(() => {}), [state, load]);

  const chosen = runs?.find((item) => item.id === selected) ?? runs?.[0] ?? null;
  return (
    <Screen title="Activity" intro="What your AI apps did with ToolDock in the last seven days."
      actions={runs && runs.length > 0 && <Button onClick={() => setClearing(true)}>Delete all</Button>}>
      {message}
      {clearing && (
        <Confirm yes="Delete all" onYes={() => run(engine.clearRuns).then(() => setClearing(false))} onNo={() => setClearing(false)}>
          <p>This deletes this list and all command logs. Running commands continue. Your savings stay.</p>
        </Confirm>
      )}
      {runs?.length === 0 && (
        <div className="empty">
          <Icon name="activity" />
          <p>Nothing yet. When an AI app reads a document or runs a command with ToolDock, you see it here.</p>
        </div>
      )}
      {runs && chosen && (
        <div className="split">
          <ul className="picker" aria-label="Activity">
            {runs.map((item) => (
              <li key={item.id}>
                <button type="button" aria-current={item.id === chosen.id} onClick={() => setSelected(item.id)}>
                  {item.status === "document" ? <span>{item.command}</span> : <code>{item.command}</code>}
                  <Status run={item} />
                </button>
              </li>
            ))}
          </ul>
          <Details key={chosen.id} item={chosen} version={state} go={go} price={state.price}
            onStop={() => run(() => engine.stopRun(chosen.id))} onDelete={() => run(() => engine.deleteRun(chosen.id))} />
        </div>
      )}
    </Screen>
  );
}

function Status({ run }: { run: Run }) {
  const { text, icon, tone } = STATUS[run.status];
  const percent = savedPercent(run);
  return (
    <>
      <span className={`status ${tone}`}>
        <Icon name={icon} /> {text}{run.seconds !== null && ` in ${duration(run.seconds)}`}
        <span className="when">{ago(run.started)}</span>
      </span>
      {percent !== null && <span className="percent">Saved {percent}% tokens</span>}
    </>
  );
}

function Details({ item, version, go, price, onStop, onDelete }: { item: Run; version: unknown; go: ScreenProps["go"]; price: Price; onStop: () => Promise<unknown>; onDelete: () => Promise<unknown> }) {
  const [log, setLog] = useState<RunLog | null>(null);
  const [first, setFirst] = useState(-SHOWN_LINES);
  const box = useRef<HTMLPreElement>(null);
  const atEnd = useRef(true);
  const finished = item.status !== "running";
  const isNote = item.status === "document" || item.status === "blocked"; // These have no log.

  useEffect(() => {
    if (isNote) return;
    let current = true;
    engine.runLog(item.id, first).then((answer) => current && setLog(answer), () => {});
    return () => void (current = false);
    // A finished log never changes, so other changes do not reload it.
  }, [item.id, item.status, first, finished ? null : version]);

  useEffect(() => {
    if (atEnd.current && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [log]);

  const when = new Date(item.started * 1000).toLocaleString("en", { dateStyle: "medium", timeStyle: "short" });
  if (isNote) {
    return (
      <article>
        {item.status === "document" ? <h2>{item.command}</h2> : <pre className="command">{item.command}</pre>}
        <p>{item.app}, {when}</p>
        {item.status === "document" ? (
          <><Facts run={item} price={price} /><p className="fine">ToolDock does not save the name of the document or what the AI searched for.</p></>
        ) : (
          <Notice kind="warning">
            <p>This did not run, because commands are off for {item.app} in this folder.</p>
            <Button onClick={() => go("Folders")}>Open Folders</Button>
          </Notice>
        )}
        <div className="actions"><Button work={onDelete}>Delete</Button></div>
      </article>
    );
  }
  const start = log?.first_line ?? 0;
  return (
    <article>
      <pre className="command">{item.command}</pre>
      <p>{item.app}, {when}{item.exit_code ? `, exit code ${item.exit_code}` : ""}</p>
      {finished && <Facts run={item} price={price} />}
      {item.tests && <p><strong>{testText(item.tests)}</strong></p>}
      {item.tests?.steps?.map((step) => (
        <p key={step.command}><code>{step.command}</code>: {step.passed} passed, {step.failed} failed</p>
      ))}
      {!!item.tests?.failed_earlier_and_not_run && (
        <p>{item.tests.failed_earlier_and_not_run} more failed earlier and did not run this time</p>
      )}
      {item.tests?.since_last_run && <p>{changeText(item.tests.since_last_run)}</p>}
      {item.tests?.slowest && (
        <p>Slowest: {item.tests.slowest.map((test) => `${test.test_id} (${duration(test.seconds)})`).join(", ")}</p>
      )}
      {log && log.failures.length > 0 && (
        <ul className="failures">
          {log.failures.map((failure, at) => (
            <li key={at}>
              <strong>{failure.test_id}</strong>
              {failure.tests_with_this_message && <p>{failure.tests_with_this_message} tests failed with this message:</p>}
              <p>{failure.message}</p><p className="path">{failure.location}</p>
            </li>
          ))}
        </ul>
      )}
      {log && log.total_lines > SHOWN_LINES && (
        <div className="actions pages">
          <Button icon="back" disabled={start === 0} onClick={() => setFirst(Math.max(start - SHOWN_LINES, 0))}>Earlier</Button>
          <span>Lines {start + 1} to {start + log.lines.length} of {log.total_lines.toLocaleString("en")}</span>
          <Button icon="next" disabled={start + log.lines.length >= log.total_lines} onClick={() => setFirst(start + SHOWN_LINES)}>Later</Button>
        </div>
      )}
      <pre className="log" ref={box} tabIndex={0} aria-label="Output. Passwords and keys that ToolDock recognizes are hidden."
        onScroll={({ currentTarget: el }) => (atEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 30)}>
        {log ? log.lines.join("\n") || "No output." : "Loading…"}
      </pre>
      <div className="actions">
        {finished ? <Button work={onDelete}>Delete</Button> : <Button kind="danger" icon="stop" work={onStop}>Stop</Button>}
      </div>
    </article>
  );
}

/** Time, tokens and money of one command or document. */
function Facts({ run, price }: { run: Run; price: Price }) {
  const { seconds, full_tokens: full, sent_tokens: sent } = run;
  const percent = savedPercent(run);
  if (full && full < 200 && percent === null) {
    return (
      <dl className="facts">
        {seconds !== null && <div><dt>Time</dt><dd>{duration(seconds)}</dd></div>}
        <div><dt>Tokens</dt><dd>Short output, nothing to save</dd></div>
      </dl>
    );
  }
  return (
    <dl className="facts">
      {seconds !== null && <div><dt>Time</dt><dd>{duration(seconds)}</dd></div>}
      {!!full && <div><dt>Without ToolDock</dt><dd>{number(full)} tokens</dd></div>}
      {sent !== null && <div><dt>With ToolDock</dt><dd>{number(sent)} tokens</dd></div>}
      {percent !== null && full && sent !== null && (
        <div className="good"><dt>Saved</dt><dd>{percent}%, about {number(full - sent)} tokens ({cost(full - sent, price)})</dd></div>
      )}
    </dl>
  );
}

function changeText({ fixed, new_failures: broken, still_failing: still }: { fixed: number; new_failures: number; still_failing: number }): string {
  const parts = [fixed && `${fixed} fixed`, broken && `${broken} new ${broken === 1 ? "failure" : "failures"}`, still && `${still} still failing`];
  return `Since the last run: ${parts.filter(Boolean).join(", ")}`;
}

function testText(tests: NonNullable<Run["tests"]>): string {
  switch (tests.outcome) {
    case "passed": return `All ${tests.passed} tests passed${tests.skipped ? `, ${tests.skipped} skipped` : ""}${tests.passed_on_retry ? `, ${tests.passed_on_retry} only on a second try` : ""}`;
    case "failed": return `${tests.failed} of ${tests.total} tests failed${tests.not_run ? `. ${tests.not_run} did not run` : ""}`;
    case "no_tests": return "No tests were found";
    case "incomplete": return tests.total
      ? `The tests stopped early. So far: ${tests.passed} passed, ${tests.failed} failed${tests.not_run ? `, ${tests.not_run} did not run` : ""}`
      : "The tests stopped early, so this is not a pass";
    case "unknown": return "ToolDock cannot count these tests";
  }
}
