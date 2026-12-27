import { useEffect, useId, useRef, useState } from "react";
import { type AppState, engine, type Question } from "./engine";
import { Button, Notice, useWork } from "./ui";

/** Asks on top of every screen when an AI app wants to run commands for the first time. */
export function Questions({ state, reload, later, onLater }: { state: AppState; reload: () => Promise<void>; later: number[]; onLater: (id: number) => void }) {
  const [answered, setAnswered] = useState<{ good: boolean; text: string } | null>(null);
  const question = state.waiting.find((item) => !later.includes(item.id));
  return (
    <>
      {answered && <Notice kind={answered.good ? "good" : "info"} onClose={() => setAnswered(null)}>{answered.text}</Notice>}
      {question && <Ask key={question.id} question={question} reload={reload} onAnswer={setAnswered} onLater={() => onLater(question.id)} />}
    </>
  );
}

function Ask({ question, reload, onAnswer, onLater }: { question: Question; reload: () => Promise<void>; onAnswer: (answer: { good: boolean; text: string }) => void; onLater: () => void }) {
  const { app, folder, subfolder, command } = question;
  const title = useId();
  const box = useRef<HTMLDialogElement>(null);
  const [ready, setReady] = useState(false);
  const { run, message } = useWork(reload);

  useEffect(() => {
    if (!box.current?.open) box.current?.showModal();
    // The question can appear while the user is clicking. A click meant for something else must not answer it.
    const timer = setTimeout(() => setReady(true), 800);
    return () => clearTimeout(timer);
  }, []);

  const answer = (allow: boolean) =>
    run(async () => {
      const { saved } = await engine.answer(question.id, allow);
      if (!saved) onAnswer({ good: false, text: "This question is gone. If the AI asks again, it will show up here." });
      else if (allow) onAnswer({ good: true, text: `Allowed. ${app} can now run commands in ${folder}. If the command does not start, tell ${app} to try again.` });
      else onAnswer({ good: false, text: "Not allowed. Nothing will run. You can change this in Folders." });
    });

  return (
    <dialog ref={box} className="question" aria-labelledby={title} onCancel={(event) => { event.preventDefault(); onLater(); }}>
      <h2 id={title}>Can {app} run commands in this folder?</h2>
      <p className="path">{folder}</p>
      <div className="first">
        <p>The first command it wants to run{subfolder && <>, in <span className="path">{subfolder}</span></>}:</p>
        <pre>{command}</pre>
      </div>
      <CommandWarning app={app} />
      {message}
      <div className="actions">
        <Button onClick={onLater}>Decide later</Button>
        <Button disabled={!ready} work={() => answer(false)}>Don't allow</Button>
        <Button kind="primary" disabled={!ready} work={() => answer(true)}>Allow</Button>
      </div>
    </dialog>
  );
}

/** Shown everywhere a user can allow commands, so nobody allows them without knowing this. */
export function CommandWarning({ app }: { app: string }) {
  return <p>If you allow this, {app} can run <strong>any command</strong> without asking again. A command can also change or delete files outside this folder.</p>;
}
