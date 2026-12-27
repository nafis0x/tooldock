import { useState } from "react";
import type { ScreenProps } from "../App";
import { engine, type Question } from "../engine";
import { Button, Icon, Screen, useWork } from "../ui";

type Result = "allowed" | "denied" | "gone";
const DONE: Record<Result, string> = {
  allowed: "Allowed. ToolDock will not ask again for this app and folder. If the command does not start, tell the AI to try again.",
  denied: "Not allowed. Nothing will run. You can change this in Folders.",
  gone: "This question is gone. If the AI asks again, it will show up here.",
};

export function Approvals({ state, reload, go }: ScreenProps) {
  // Answered questions stay in place, so the next one never slides under the mouse.
  const [answered, setAnswered] = useState<{ question: Question; result: Result }[]>([]);
  const { run, message } = useWork(reload);

  const answer = (question: Question, allow: boolean) =>
    run(async () => {
      const { saved } = await engine.answer(question.id, allow);
      const result = !saved ? "gone" : allow ? "allowed" : "denied";
      setAnswered((all) => [...all.filter((item) => item.question.id !== question.id), { question, result }]);
    });

  const waiting = state.waiting.map((question) => question.id);
  const shown = [...state.waiting, ...answered.filter((item) => !waiting.includes(item.question.id)).map((item) => item.question)]
    .sort((a, b) => a.id - b.id);
  return (
    <Screen title="Approvals" intro="ToolDock asks you once for each AI app and folder."
      actions={<Button icon="folder" onClick={() => go("Folders")}>Open Folders</Button>}>
      {message}
      {!shown.length && (
        <div className="empty">
          <Icon name="approve" />
          <p>No questions now. When an AI app wants to run commands in a folder for the first time, it asks here.</p>
        </div>
      )}
      <ul className="requests">
        {shown.map((question) => {
          const result = waiting.includes(question.id) ? null : answered.find((item) => item.question.id === question.id)?.result;
          return (
            <li key={question.id} className={result ? "answered" : undefined}>
              <h2>Can {question.app} run commands in this folder?</h2>
              <p className="path">{question.folder}</p>
              <div className="first">
                <p>The first command it wants to run{question.subfolder && <>, in <span className="path">{question.subfolder}</span></>}:</p>
                <pre>{question.command}</pre>
              </div>
              {result ? (
                <p className="result" role="status"><Icon name={result === "allowed" ? "good" : "bad"} /> {DONE[result]}</p>
              ) : (
                <>
                  <CommandWarning app={question.app} />
                  <div className="actions">
                    <Button work={() => answer(question, false)}>Don't allow</Button>
                    <Button kind="primary" work={() => answer(question, true)}>Allow</Button>
                  </div>
                </>
              )}
            </li>
          );
        })}
      </ul>
    </Screen>
  );
}

/** Shown everywhere a user can allow commands, so nobody allows them without knowing this. */
export function CommandWarning({ app }: { app: string }) {
  return <p>If you allow this, {app} can run <strong>any command</strong> without asking again. A command can also change or delete files outside this folder.</p>;
}
