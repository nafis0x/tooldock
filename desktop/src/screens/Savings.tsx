import { useEffect, useState } from "react";
import type { ScreenProps } from "../App";
import { engine, type Period, type Usage } from "../engine";
import { cost, localDate, number } from "../format";
import { Button, Icon, Notice, Screen, Segments } from "../ui";

const PERIODS = [["day", "Day"], ["month", "Month"], ["year", "Year"]] as const;

export function Savings({ state }: ScreenProps) {
  const [period, setPeriod] = useState<Period>("month");
  const [date, setDate] = useState(() => new Date());
  const [usage, setUsage] = useState<Usage | null>(null);
  const when = localDate(date).slice(0, { day: 10, month: 7, year: 4 }[period]);

  useEffect(() => {
    let current = true;
    engine.usage(period, when).then((answer) => current && setUsage(answer), () => {});
    return () => void (current = false);
  }, [period, when, state]);

  const isNow = when >= localDate(new Date()).slice(0, when.length);
  return (
    <Screen title="Savings" intro="How much text your AI apps did not have to read.">
      <div className="toolbar">
        <Segments label="Period" options={PERIODS} value={period} onChange={setPeriod} />
        <Button icon="back" aria-label={`Previous ${period}`} onClick={() => setDate(move(date, period, -1))} />
        <strong className="period" aria-live="polite">{periodName(date, period)}</strong>
        <Button icon="next" aria-label={`Next ${period}`} disabled={isNow} onClick={() => setDate(move(date, period, 1))} />
      </div>
      {!state.recording && <Notice kind="warning">Counting is off. You can turn it on in Settings.</Notice>}
      {usage && usage.apps.length === 0 && (
        <div className="empty"><Icon name="savings" /><p>No AI app used ToolDock in this period.</p></div>
      )}
      {usage && usage.apps.length > 0 && (
        <>
          <p className="headline">{headline(usage)}</p>
          <Parts usage={usage} />
          {period !== "day" && <Chart usage={usage} period={period} when={when} />}
          <table className="numbers">
            <caption>By AI app</caption>
            <thead><tr><th scope="col">AI app</th><th scope="col">Requests</th><th scope="col">Without ToolDock</th><th scope="col">With ToolDock</th><th scope="col">Saved</th></tr></thead>
            <tbody>
              {usage.apps.map((app) => (
                <tr key={app.title}><th scope="row">{app.title}</th><td>{number(app.calls)}</td><td>{number(app.full_tokens)}</td><td>{number(app.sent_tokens)}</td><td>{number(app.full_tokens - app.sent_tokens)}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="fine">
            These are estimates in tokens, the units AI apps count. They compare what ToolDock sent with reading every opened document and command log in full.
            An AI that already reads only parts would save less. "Cost of using ToolDock" is the text that tells the AI what ToolDock can do, and lists of files.
            Money uses the API price of {usage.price.model}. Your messages and the AI's replies are not included.
          </p>
        </>
      )}
    </Screen>
  );
}

/** Where the savings come from, and what ToolDock itself costs. */
function Parts({ usage }: { usage: Usage }) {
  const { documents, commands, other_tokens: other, price } = usage;
  const row = (name: string, full: number, sent: number) => (
    <tr key={name}><th scope="row">{name}</th><td>{full ? number(full) : "–"}</td><td>{number(sent)}</td><td>{number(full - sent)}</td><td>{cost(full - sent, price)}</td></tr>
  );
  return (
    <table className="numbers">
      <caption>What saved tokens</caption>
      <thead><tr><th scope="col">Part</th><th scope="col">Without ToolDock</th><th scope="col">With ToolDock</th><th scope="col">Saved</th><th scope="col">Money</th></tr></thead>
      <tbody>
        {row("Documents", documents.full_tokens, documents.sent_tokens)}
        {row("Commands and tests", commands.full_tokens, commands.sent_tokens)}
        {row("Cost of using ToolDock", 0, other)}
      </tbody>
      <tfoot>{row("Total", usage.full_tokens, usage.sent_tokens)}</tfoot>
    </table>
  );
}

function headline(usage: Usage): string {
  const amount = number(Math.abs(usage.saved_tokens));
  if (usage.saved_tokens < 0) return `ToolDock used about ${amount} more tokens than it saved.`;
  return `ToolDock saved you about ${amount} tokens${usage.saved_percent === null ? "" : `. Your AI had ${usage.saved_percent}% less to read`}.`;
}

function Chart({ usage, period, when }: { usage: Usage; period: "month" | "year"; when: string }) {
  const [active, setActive] = useState<string | null>(null);
  const [asTable, setAsTable] = useState(false);
  const count = period === "year" ? 12 : new Date(Number(when.slice(0, 4)), Number(when.slice(5, 7)), 0).getDate();
  const keys = Array.from({ length: count }, (_, at) => `${when}-${String(at + 1).padStart(2, "0")}`);
  const top = niceTop(Math.max(...keys.map((key) => Math.max(usage.bars[key]?.full ?? 0, usage.bars[key]?.sent ?? 0))));
  const width = 720, height = 200, left = 52, step = (width - left) / count, thick = Math.min(step * 0.62, 24);
  const y = (value: number) => height - (value / top) * (height - 12);
  const bar = active ? usage.bars[active] : null;

  return (
    <figure className="chart">
      <figcaption>
        <span className="key"><i className="sent" /> With ToolDock</span>
        <span className="key"><i className="saved" /> Saved</span>
        <Button onClick={() => setAsTable(!asTable)}>{asTable ? "Show chart" : "Show table"}</Button>
      </figcaption>
      {asTable ? (
        <table className="numbers">
          <thead><tr><th scope="col">{period === "year" ? "Month" : "Day"}</th><th scope="col">Without ToolDock</th><th scope="col">With ToolDock</th></tr></thead>
          <tbody>
            {keys.filter((key) => usage.bars[key]).map((key) => (
              <tr key={key}><th scope="row">{barName(key, period)}</th><td>{number(usage.bars[key].full)}</td><td>{number(usage.bars[key].sent)}</td></tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="plot">
          <svg viewBox={`0 0 ${width} ${height + 24}`} role="img" aria-label="Tokens used and saved. Use Show table for the numbers." onMouseLeave={() => setActive(null)}>
            {[0, 0.5, 1].map((part) => (
              <g key={part}>
                <line x1={left} x2={width} y1={y(top * part)} y2={y(top * part)} className="grid" />
                <text x={left - 8} y={y(top * part) + 4} textAnchor="end">{short(top * part)}</text>
              </g>
            ))}
            {keys.map((key, at) => {
              const value = usage.bars[key];
              const x = left + at * step + (step - thick) / 2;
              const showLabel = period === "year" || at === 0 || (at + 1) % 5 === 0;
              return (
                <g key={key} className={active && active !== key ? "dim" : undefined}>
                  {value && <Column x={x} width={thick} base={height} sent={y(value.sent)} full={y(Math.max(value.full, value.sent))} />}
                  {showLabel && <text x={x + thick / 2} y={height + 18} textAnchor="middle">{period === "year" ? barName(key, period).slice(0, 3) : at + 1}</text>}
                  <rect x={left + at * step} y={0} width={step} height={height} fill="transparent" onMouseEnter={() => setActive(value ? key : null)} />
                </g>
              );
            })}
          </svg>
          {active && bar && (
            <div className="tip" style={{ left: `${((left + (keys.indexOf(active) + 0.5) * step) / width) * 100}%` }}>
              <strong>{barName(active, period)}</strong>
              <span>Without ToolDock {number(bar.full)}</span>
              <span>With ToolDock {number(bar.sent)}</span>
            </div>
          )}
        </div>
      )}
    </figure>
  );
}

/** One column: what was sent at the bottom, and what was not sent above it. */
function Column({ x, width, base, sent, full }: { x: number; width: number; base: number; sent: number; full: number }) {
  const hasRest = sent - full > 3;
  return (
    <>
      <path className="sent" d={rounded(x, sent, width, base - sent, hasRest ? 0 : 4)} />
      {hasRest && <path className="saved" d={rounded(x, full, width, sent - full - 2, 4)} />}
    </>
  );
}

function rounded(x: number, y: number, width: number, height: number, radius: number): string {
  const r = Math.min(radius, height, width / 2);
  if (height <= 0) return "";
  return `M${x} ${y + height}V${y + r}q0 ${-r} ${r} ${-r}h${width - 2 * r}q${r} 0 ${r} ${r}V${y + height}z`;
}

function niceTop(value: number): number {
  if (value <= 0) return 1000;
  const size = 10 ** Math.floor(Math.log10(value));
  return [1, 2, 4, 5, 10].map((n) => n * size).find((n) => n >= value)!;
}

function move(date: Date, period: Period, by: number): Date {
  const next = new Date(date);
  if (period === "day") next.setDate(next.getDate() + by);
  else {
    next.setDate(1); // Avoids skipping a month from the 31st.
    if (period === "month") next.setMonth(next.getMonth() + by);
    else next.setFullYear(next.getFullYear() + by);
  }
  return next;
}

function periodName(date: Date, period: Period): string {
  const parts: Record<Period, Intl.DateTimeFormatOptions> = {
    day: { day: "numeric", month: "long", year: "numeric" },
    month: { month: "long", year: "numeric" },
    year: { year: "numeric" },
  };
  return date.toLocaleDateString("en", parts[period]);
}

function barName(key: string, period: Period): string {
  const date = new Date(`${period === "year" ? `${key}-01` : key}T00:00`);
  return date.toLocaleDateString("en", period === "year" ? { month: "long" } : { day: "numeric", month: "long" });
}

const short = (value: number) => new Intl.NumberFormat("en", { notation: "compact" }).format(value);
