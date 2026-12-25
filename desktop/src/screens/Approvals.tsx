import { useState } from "react";
import type { ScreenProps } from "../App";
import { type CommandRequest, engine } from "../engine";
import { Button, Icon, Screen, useWork } from "../ui";

type Answer = "once" | "always" | "deny";
const DONE: Record<Answer | "gone", string> = {
  once: "Allowed once. Tell your AI to try again.",
  always: "Always allowed. Tell your AI to try again.",
  deny: "Denied. It will not run.",
  gone: "This request is no longer waiting.",
};

export function Approvals({ state, reload }: ScreenProps) {
  // Answered requests stay in place, so the next one never slides under the mouse.
  const [answered, setAnswered] = useState<{ request: CommandRequest; result: Answer | "gone" }[]>([]);
  const { run, message } = useWork(reload);

  const answer = (request: CommandRequest, choice: Answer) =>
    run(async () => {
      const { saved } = await engine.answer(request.id, choice);
      setAnswered((all) => [...all.filter((item) => item.request.id !== request.id), { request, result: saved ? choice : "gone" }]);
    });

  const waiting = state.waiting.map((request) => request.id);
  const shown = [...state.waiting, ...answered.filter((item) => !waiting.includes(item.request.id)).map((item) => item.request)]
    .sort((a, b) => a.id - b.id);
  return (
    <Screen title="Approvals" intro="Commands run with your normal access to this computer. Allow only what you trust.">
      {message}
      {!shown.length && (
        <div className="empty">
          <Icon name="approve" />
          <p>Nothing is waiting. When an AI app wants to run something new, it appears here first.</p>
        </div>
      )}
      <ul className="requests">
        {shown.map((request) => {
          const result = waiting.includes(request.id) ? null : answered.find((item) => item.request.id === request.id)?.result;
          return (
            <li key={request.id} className={result ? "answered" : undefined}>
              <h2>{request.app} wants to run</h2>
              <pre>{request.command}</pre>
              <dl>
                <dt>Folder</dt><dd className="path">{request.folder}{request.subfolder && ` (${request.subfolder})`}</dd>
                <dt>Program</dt><dd className="path">{request.program}</dd>
              </dl>
              {request.chooses_tests && <p>The AI may also choose which tests to run.</p>}
              {result ? (
                <p className="result" role="status"><Icon name={result === "deny" || result === "gone" ? "bad" : "good"} /> {DONE[result]}</p>
              ) : (
                <div className="actions">
                  <Button work={() => answer(request, "deny")}>Deny</Button>
                  <Button work={() => answer(request, "always")} title="The AI can run exactly this command in this folder whenever it wants">Always allow</Button>
                  <Button kind="primary" work={() => answer(request, "once")}>Allow once</Button>
                </div>
              )}
            </li>
          );
        })}
      </ul>
      {state.always.length > 0 && (
        <>
          <h2 className="section">Always allowed</h2>
          <p>These run without asking, but only with exactly these words and in this folder.</p>
          <ul className="rows">
            {state.always.map((item) => (
              <li key={item.id} className="row">
                <div>
                  <code>{item.command}</code>
                  <p>{item.app} in <span className="path">{item.folder}{item.subfolder && ` (${item.subfolder})`}</span></p>
                </div>
                <Button work={() => run(() => engine.forget(item.id))} aria-label={`Ask again for ${item.command}`}>Ask again</Button>
              </li>
            ))}
          </ul>
        </>
      )}
    </Screen>
  );
}
