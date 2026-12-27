// Writes numbers, times and money the same way on every screen.
import type { Price, Run } from "./engine";

export const number = (value: number) => value.toLocaleString("en");

export function money(dollars: number): string {
  const size = Math.abs(dollars);
  if (size > 0 && size < 0.01) return "Less than $0.01";
  return `${dollars < 0 ? "-" : ""}$${size.toLocaleString("en", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export const cost = (tokens: number, price: Price) => money((tokens * price.dollars) / 1_000_000);

export function duration(seconds: number): string {
  if (seconds < 10) return `${Math.round(seconds * 10) / 10} s`;
  const all = Math.round(seconds);
  if (all < 60) return `${all} s`;
  const minutes = Math.floor(all / 60);
  if (minutes < 60) return `${minutes} min ${all % 60} s`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

export function ago(started: number): string {
  const minutes = Math.floor((Date.now() / 1000 - started) / 60);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} h ago`;
  const days = Math.floor(minutes / 1440);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

export function localDate(date: Date): string {
  return date.toLocaleDateString("sv"); // Year-month-day in local time.
}

export const plural = (count: number, one: string, many = `${one}s`) => `${number(count)} ${count === 1 ? one : many}`;

/** How much of a run the AI did not have to read. Nothing for tiny results, where a percentage says little. */
export function savedPercent(run: Run): number | null {
  if (!run.full_tokens || run.full_tokens < 200 || run.sent_tokens === null || run.status === "running") return null;
  const percent = Math.round((100 * (run.full_tokens - run.sent_tokens)) / run.full_tokens);
  return percent > 0 ? percent : null;
}
