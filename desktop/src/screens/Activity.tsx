import { useCallback, useEffect, useRef, useState } from "react";
import type { ScreenProps } from "../App";
import { engine, type Run, type RunLog, type RunStatus } from "../engine";
import { Button, Confirm, Icon, type IconName, Screen, useWork } from "../ui";

const STATUS: Record<RunStatus, { text: string; icon: IconName; tone: string }> = {
  running: { text: "Running", icon: "clock", tone: "info" },
  completed: { text: "Finished", icon: "good", tone: "good" },
  failed: { text: "Failed", icon: "bad", tone: "bad" },
  timed_out: { text: "Ran out of time", icon: "warning", tone: "warning" },
  cancelled: { text: "Stopped", icon: "stop", tone: "info" },
  interrupted: { text: "Interrupted", icon: "warning", tone: "warning" },
};
const SHOWN_LINES = 500;

export function Activity({ state }: ScreenProps) {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [clearing, setClearing] = useState(false);
  const load = useCallback(async () => setRuns((await engine.runs()).runs), []);
  const { run, message } = useWork(load);

  // `state` changes whenever anything happens, including new output.
  useEffect(() => void load().catch(() => {}), [state, load]);

  const chosen = runs?.find((item) => item.id === selected) ?? runs?.[0] ?? null;
  return (
    <Screen title="Activity" intro="Commands from the last seven days. Passwords and keys that ToolDock recognizes are hidden."
      actions={runs && runs.length > 0 && <Button onClick={() => setClearing(true)}>Delete all</Button>}>
      {message}
      {clearing && (
        <Confirm yes="Delete all" onYes={() => run(engine.clearRuns).then(() => setClearing(false))} onNo={() => setClearing(false)}>
          <p>This deletes every finished command and its log. Running commands continue.</p>
        </Confirm>
      )}
      {runs?.length === 0 && (
        <div className="empty">
          <Icon name="activity" />
          <p>No commands yet. To let an AI app ask, turn on commands for a folder on the Folders screen.</p>
        </div>
      )}
      {runs && chosen && (
        <div className="split">
          <ul className="picker" aria-label="Commands">
            {runs.map((item) => (
              <li key={item.id}>
                <button type="button" aria-current={item.id === chosen.id} onClick={() => setSelected(item.id)}>
                  <code>{item.command}</code>
                  <Status run={item} />
                </button>
              </li>
            ))}
          </ul>
          <Details key={chosen.id} item={chosen} version={state}
            onStop={() => run(() => engine.stopRun(chosen.id))} onDelete={() => run(() => engine.deleteRun(chosen.id))} />
        </div>
      )}
    </Screen>
  );
}

function Status({ run }: { run: Run }) {
  const { text, icon, tone } = STATUS[run.status];
  return (
    <span className={`status ${tone}`}><Icon name={icon} /> {text} <span className="when">{ago(run.started)}</span></span>
  );
}

function Details({ item, version, onStop, onDelete }: { item: Run; version: unknown; onStop: () => Promise<unknown>; onDelete: () => Promise<unknown> }) {
  const [log, setLog] = useState<RunLog | null>(null);
  const [first, setFirst] = useState(-SHOWN_LINES);
  const box = useRef<HTMLPreElement>(null);
  const atEnd = useRef(true);
  const finished = item.status !== "running";

  useEffect(() => {
    let current = true;
    engine.runLog(item.id, first).then((answer) => current && setLog(answer), () => {});
    return () => void (current = false);
    // A finished log never changes, so other changes do not reload it.
  }, [item.id, item.status, first, finished ? null : version]);

  useEffect(() => {
    if (atEnd.current && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [log]);

  const start = log?.first_line ?? 0;
  return (
    <article>
      <pre className="command">{item.command}</pre>
      <p>{item.app}, {new Date(item.started * 1000).toLocaleString("en", { dateStyle: "medium", timeStyle: "short" })}
        {item.seconds !== null && `, took ${duration(item.seconds)}`}{item.exit_code ? `, exit code ${item.exit_code}` : ""}</p>
      {item.tests && <p><strong>{testText(item.tests)}</strong></p>}
      {log && log.failures.length > 0 && (
        <ul className="failures">
          {log.failures.map((failure, at) => (
            <li key={at}><strong>{failure.test_id}</strong><p>{failure.message}</p><p className="path">{failure.location}</p></li>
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
      <pre className="log" ref={box} tabIndex={0} aria-label="Output"
        onScroll={({ currentTarget: el }) => (atEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 30)}>
        {log ? log.lines.join("\n") || "No output." : "Loading…"}
      </pre>
      <div className="actions">
        {finished ? <Button work={onDelete}>Delete</Button> : <Button kind="danger" icon="stop" work={onStop}>Stop</Button>}
      </div>
    </article>
  );
}

function testText(tests: NonNullable<Run["tests"]>): string {
  switch (tests.outcome) {
    case "passed": return `All ${tests.passed} tests passed${tests.skipped ? `, ${tests.skipped} skipped` : ""}`;
    case "failed": return `${tests.failed} of ${tests.total} tests failed`;
    case "no_tests": return "No tests were found";
    case "incomplete": return "The tests stopped early, so this is not a pass";
    case "unknown": return "ToolDock cannot count these tests";
  }
}

function duration(seconds: number): string {
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`;
}

function ago(started: number): string {
  const minutes = Math.floor((Date.now() / 1000 - started) / 60);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} h ago`;
  const days = Math.floor(minutes / 1440);
  return days === 1 ? "yesterday" : `${days} days ago`;
}
