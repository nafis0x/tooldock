import { type ReactNode, useCallback, useEffect, useState } from "react";
import { type AppState, engine, onEvent, restartEngine } from "./engine";
import { Activity } from "./screens/Activity";
import { Apps } from "./screens/Apps";
import { Folders } from "./screens/Folders";
import { Home } from "./screens/Home";
import { Savings } from "./screens/Savings";
import { Settings } from "./screens/Settings";
import { Websites } from "./screens/Websites";
import { Welcome } from "./screens/Welcome";
import { Questions } from "./Questions";
import { Button, Icon, type IconName, Notice } from "./ui";

export interface ScreenProps {
  state: AppState;
  reload: () => Promise<void>;
  /** Opens another screen. */
  go: (screen: string) => void;
  /** Shows the questions that the user wanted to answer later. */
  ask: () => void;
}

const SCREENS: { name: string; icon: IconName; view: (props: ScreenProps) => ReactNode }[] = [
  { name: "Home", icon: "home", view: Home },
  { name: "AI apps", icon: "apps", view: Apps },
  { name: "Websites", icon: "website", view: Websites },
  { name: "Folders", icon: "folder", view: Folders },
  { name: "Activity", icon: "activity", view: Activity },
  { name: "Savings", icon: "savings", view: Savings },
  { name: "Settings", icon: "settings", view: Settings },
];

export default function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [current, setCurrent] = useState("Home");
  const [settingUp, setSettingUp] = useState(false);
  const [later, setLater] = useState<number[]>([]); // Questions the user will answer later.

  const reload = useCallback(async () => {
    try {
      setState(await engine.state());
      setProblem(null);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "ToolDock did not answer.");
    }
  }, []);

  useEffect(() => {
    void reload();
    const stops = [
      onEvent("changed", () => void reload()),
      onEvent("engine-failed", () => setProblem("ToolDock's engine keeps stopping. Try again, or reinstall ToolDock.")),
    ];
    return () => stops.forEach((stop) => stop());
  }, [reload]);

  // Decide once, on the first answer, whether this is a new user.
  const isNew = state !== null && !state.apps.some((app) => app.connected);
  useEffect(() => {
    if (state && isNew && !settingUp) setSettingUp(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state === null]);

  if (!state) {
    return (
      <div className="starting">
        {problem ? <EngineProblem text={problem} reload={reload} /> : <p role="status">Starting ToolDock…</p>}
      </div>
    );
  }
  if (settingUp) {
    return <Welcome state={state} reload={reload} go={setCurrent} ask={() => {}} onDone={() => setSettingUp(false)} />;
  }
  const View = SCREENS.find((screen) => screen.name === current)!.view;
  const broken = state.apps.filter((app) => app.connected && app.problem).length;
  return (
    <div className="window">
      <nav aria-label="Main">
        <p className="wordmark">ToolDock</p>
        <ul>
          {SCREENS.map(({ name, icon }) => {
            const count = name === "Home" ? state.waiting.length : name === "AI apps" ? broken : 0;
            const what = name === "Home" ? "waiting for your answer" : "with a problem";
            return (
              <li key={name}>
                <button type="button" aria-current={name === current ? "page" : undefined} onClick={() => setCurrent(name)}>
                  <Icon name={icon} />
                  {name}
                  {count > 0 && <span className="count" aria-label={`${count} ${what}`}>{count}</span>}
                </button>
              </li>
            );
          })}
        </ul>
      </nav>
      <main>
        {problem && <EngineProblem text={problem} reload={reload} />}
        <Questions state={state} reload={reload} later={later} onLater={(id) => setLater([...later, id])} />
        <View key={current} state={state} reload={reload} go={setCurrent} ask={() => setLater([])} />
      </main>
    </div>
  );
}

function EngineProblem({ text, reload }: { text: string; reload: () => Promise<void> }) {
  return (
    <Notice kind="bad">
      <p>{text}</p>
      <Button work={() => restartEngine().then(reload)}>Try again</Button>
    </Notice>
  );
}
