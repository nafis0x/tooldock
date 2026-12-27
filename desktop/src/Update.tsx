import { useEffect, useState } from "react";
import { engine, findUpdate, installUpdate, type NewVersion, onUpdateProgress } from "./engine";
import { Button, Notice } from "./ui";

const LOOK_AGAIN = 24 * 3600 * 1000;
const AUTOMATIC = "look-for-updates";
const LATER = "update-later";

export const looksForUpdates = () => localStorage.getItem(AUTOMATIC) !== "off";
export const setLooksForUpdates = (on: boolean) => localStorage.setItem(AUTOMATIC, on ? "on" : "off");

/** Looks for a new version once a day and offers it. Problems stay quiet, because nobody asked. */
export function UpdateOffer() {
  const [found, setFound] = useState<NewVersion | null>(null);
  useEffect(() => {
    const look = () => {
      if (looksForUpdates()) findUpdate().then((update) => update?.version !== localStorage.getItem(LATER) && setFound(update), () => {});
    };
    look();
    const timer = setInterval(look, LOOK_AGAIN);
    return () => clearInterval(timer);
  }, []);
  if (!found) return null;
  return <Offer update={found} onLater={() => { localStorage.setItem(LATER, found.version); setFound(null); }} />;
}

/** Offers one new version and installs it. */
export function Offer({ update, onLater }: { update: NewVersion; onLater?: () => void }) {
  const [percent, setPercent] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  useEffect(() => onUpdateProgress(setPercent), []);

  async function install(evenIfRunning: boolean) {
    setProblem(null);
    // An update stops commands, so ask first.
    const { runs } = await engine.runs().catch(() => ({ runs: [] }));
    if (!evenIfRunning && runs.some((run) => run.status === "running")) return setRunning(true);
    setRunning(false);
    setPercent(0);
    try {
      await installUpdate();
    } catch (error) {
      setPercent(null);
      setProblem(typeof error === "string" ? error : "The update could not be installed. Try again later.");
    }
  }

  if (percent !== null) {
    return (
      <Notice>
        <label htmlFor="update">{percent < 100 ? `Downloading ToolDock ${update.version}: ${percent}%` : "Installing. ToolDock closes and opens again."}</label>
        <progress id="update" max={100} value={percent} />
      </Notice>
    );
  }
  return (
    <Notice kind={problem ? "bad" : running ? "warning" : "good"}>
      <p><strong>ToolDock {update.version} is ready.</strong></p>
      {update.notes && <p className="notes">{update.notes}</p>}
      {problem && <p>{problem}</p>}
      {running && <p>An AI app is running a command. The update would stop it.</p>}
      <div className="actions">
        <Button kind="primary" work={() => install(running)}>{running ? "Update anyway" : "Update now"}</Button>
        {running ? <Button onClick={() => setRunning(false)}>Wait</Button> : onLater && <Button onClick={onLater}>Later</Button>}
      </div>
    </Notice>
  );
}
