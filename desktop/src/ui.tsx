// Small shared pieces, so every screen looks and behaves the same.
import { type ButtonHTMLAttributes, type ReactNode, useId, useState } from "react";
import { EngineError } from "./engine";

const PATHS = {
  home: "M4 11l8-7 8 7v9h-5v-6H9v6H4z",
  document: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
  apps: "M4 5h7v6H4zM13 13h7v6h-7zM11 8h5v5M8 11v5h5",
  folder: "M3 7a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z",
  website: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM4 12h16M12 4c-5 5-5 11 0 16M12 4c5 5 5 11 0 16",
  approve: "M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6zM9 12l2 2 4-4",
  activity: "M4 6h16M4 12h10M4 18h13",
  savings: "M5 20V11M12 20V4M19 20v-6",
  settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4",
  good: "M5 12.5l4.5 4.5L19 7.5",
  bad: "M6 6l12 12M18 6L6 18",
  warning: "M12 4L2.8 19.5h18.4zM12 10v4M12 17v.2",
  clock: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4l3 2",
  stop: "M7 7h10v10H7z",
  plus: "M12 5v14M5 12h14",
  back: "M14 6l-6 6 6 6",
  next: "M10 6l6 6-6 6",
  copy: "M9 9h10v10H9zM5 15V5h10",
};

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  kind?: "primary" | "plain" | "danger";
  icon?: IconName;
  /** Runs the work, and blocks more clicks until it ends. */
  work?: () => Promise<unknown>;
};

export function Button({ kind = "plain", icon, work, children, disabled, ...rest }: ButtonProps) {
  const [busy, setBusy] = useState(false);
  const run = work && (() => {
    setBusy(true);
    void work().finally(() => setBusy(false));
  });
  return (
    <button type="button" className={`button ${kind}`} disabled={disabled || busy} aria-busy={busy || undefined} onClick={run} {...rest}>
      {icon && <Icon name={icon} />}
      {children}
    </button>
  );
}

export function Switch({ label, checked, disabled, onChange }: { label: string; checked: boolean; disabled?: boolean; onChange: (on: boolean) => void }) {
  return (
    <button type="button" role="switch" className="switch" aria-checked={checked} aria-label={label} disabled={disabled} onClick={() => onChange(!checked)}>
      <span />
    </button>
  );
}

export function Notice({ kind = "info", children, onClose }: { kind?: "info" | "good" | "warning" | "bad"; children: ReactNode; onClose?: () => void }) {
  return (
    <div className={`notice ${kind}`} role={kind === "bad" ? "alert" : "status"}>
      <Icon name={kind === "good" ? "good" : kind === "info" ? "clock" : "warning"} />
      <div>{children}</div>
      {onClose && (
        <button type="button" className="icon-button" aria-label="Close message" onClick={onClose}>
          <Icon name="bad" />
        </button>
      )}
    </div>
  );
}

export function Screen({ title, intro, actions, children }: { title: string; intro?: string; actions?: ReactNode; children: ReactNode }) {
  const id = useId();
  return (
    <section className="screen" aria-labelledby={id}>
      <header>
        <div>
          <h1 id={id}>{title}</h1>
          {intro && <p>{intro}</p>}
        </div>
        {actions && <div className="actions">{actions}</div>}
      </header>
      {children}
    </section>
  );
}

/** Buttons that switch between a few views. */
export function Segments<T extends string>({ label, options, value, onChange }: { label: string; options: readonly (readonly [T, string])[]; value: T; onChange: (value: T) => void }) {
  return (
    <div className="segments" role="group" aria-label={label}>
      {options.map(([name, text]) => (
        <button key={name} type="button" aria-pressed={name === value} onClick={() => onChange(name)}>{text}</button>
      ))}
    </div>
  );
}

/** A question inside the page, used before anything that is hard to undo. */
export function Confirm({ children, yes, onYes, onNo }: { children: ReactNode; yes: string; onYes: () => Promise<unknown>; onNo: () => void }) {
  return (
    <div className="notice warning" role="alertdialog" aria-label={yes}>
      <Icon name="warning" />
      <div>
        {children}
        <div className="actions">
          <Button onClick={onNo} autoFocus>Cancel</Button>
          <Button kind="danger" work={onYes}>{yes}</Button>
        </div>
      </div>
    </div>
  );
}

export function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button icon={copied ? "good" : "copy"} work={async () => {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    }}>
      {copied ? "Copied" : "Copy"}
    </Button>
  );
}

/** Keeps the latest problem of a screen and runs work that may fail. */
export function useWork(reload?: () => Promise<unknown>) {
  const [problem, setProblem] = useState<string | null>(null);
  async function run(work: () => Promise<unknown>): Promise<boolean> {
    try {
      await work();
      setProblem(null);
      return true;
    } catch (error) {
      setProblem(error instanceof EngineError ? error.message : "Something went wrong. Please try again.");
      return false;
    } finally {
      await reload?.().catch(() => {});
    }
  }
  const message = problem && <Notice kind="bad" onClose={() => setProblem(null)}>{problem}</Notice>;
  return { run, message, setProblem };
}

export function list(names: string[]): string {
  return new Intl.ListFormat("en").format(names);
}
