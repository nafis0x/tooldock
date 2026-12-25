import { useEffect, useState } from "react";
import type { ScreenProps } from "../App";
import { type Browser, engine, pickFolder, type TunnelKind } from "../engine";
import { Button, Confirm, CopyButton, Icon, Notice, Screen, Switch, useWork } from "../ui";

export function Websites({ state, reload }: ScreenProps) {
  const { browser } = state;
  const { run, message } = useWork(reload);
  const isOn = browser.status === "on";
  return (
    <Screen
      title="Websites"
      intro="Let Claude, ChatGPT or Gemini in the browser read folders you choose. They can never run commands or change files."
      actions={browser.status !== "off" && browser.status !== "failed" && (
        <Button work={() => run(engine.browserOff)}>Turn off</Button>
      )}
    >
      {message}
      {browser.status === "failed" && <Notice kind="bad"><p>{browser.problem}</p></Notice>}
      {(browser.status === "off" || browser.status === "failed") && <TunnelChoice browser={browser} run={run} />}
      {browser.status === "starting" && <Notice>Starting the tunnel. This can take up to a minute.</Notice>}
      {isOn && <Pairing state={state} run={run} />}
      <Connected state={state} run={run} />
    </Screen>
  );
}

type Run = (work: () => Promise<unknown>) => Promise<boolean>;

function TunnelChoice({ browser, run }: { browser: Browser; run: Run }) {
  const [kind, setKind] = useState<TunnelKind>(browser.kind || "tailscale");
  const [address, setAddress] = useState("");
  const program = kind === "tailscale" ? "tailscale" : "cloudflared";
  const missing = kind !== "own" && !browser.installed[kind];
  const command = browser.install_commands[program];
  const choice = (value: TunnelKind, title: string, text: string) => (
    <label className="choice">
      <input type="radio" name="tunnel" checked={kind === value} onChange={() => setKind(value)} />
      <span><strong>{title}</strong><br />{text}</span>
    </label>
  );
  return (
    <form className="tunnel" onSubmit={(event) => event.preventDefault()}>
      <p>Websites reach this computer through a tunnel. It works only while ToolDock is open and this is on.</p>
      <fieldset>
        <legend>Which tunnel?</legend>
        {choice("tailscale", "Tailscale (recommended)", "Keeps the same address, and Tailscale cannot read your documents. Needs a free account.")}
        {choice("cloudflare", "Cloudflare quick tunnel", "Needs no account, but the address changes each time, so you add the website again. Cloudflare could technically read what is sent.")}
        {choice("own", "My own address", `For your own tunnel or server. Point it to http://127.0.0.1:${browser.own_port}`)}
      </fieldset>
      {kind === "own" && (
        <label className="field">
          Your https address
          <input type="url" value={address} placeholder="https://docs.example.com" onChange={(event) => setAddress(event.target.value)} />
        </label>
      )}
      {missing && (
        <Notice kind="warning">
          <p>{kind === "tailscale" ? "Tailscale is" : "Cloudflare's tunnel program is"} not installed.{command ? " Run this in a terminal, then turn on browser access:" : " Install it first."}</p>
          {command && <div className="picked"><code>{command}</code><CopyButton text={command} /></div>}
        </Notice>
      )}
      <Notice>What a website reads is sent to that company and kept under its own rules.</Notice>
      <div className="actions">
        <Button kind="primary" work={() => run(() => engine.browserOn(kind, address))}>Turn on browser access</Button>
      </div>
    </form>
  );
}

function Pairing({ state, run }: { state: ScreenProps["state"]; run: Run }) {
  const { browser } = state;
  const [folders, setFolders] = useState<string[]>([]);
  const minutes = useMinutesLeft(browser.pairing?.expires);
  // Folders that local apps already use are offered, but never chosen in advance.
  const offered = [...new Set([...state.folders.map((folder) => folder.path), ...folders])];
  if (browser.pairing) {
    return (
      <div className="panel">
        <h2>Finish on the website</h2>
        <ol className="steps">
          <li>
            <p>In Claude, ChatGPT or Gemini, open the connector settings and add a custom connector with this address:</p>
            <div className="picked"><code>{browser.address}</code><CopyButton text={browser.address} /></div>
          </li>
          <li>
            <p>Choose Connect there. A ToolDock page opens. Type this code on it:</p>
            {browser.kind === "cloudflare" && <p>If the page is not found, wait two minutes and try again. New addresses can take a moment.</p>}
            <p className="code" aria-label={browser.pairing.code.split("").join(" ")}>{browser.pairing.code}</p>
            <p>It works once{minutes !== null && `, for ${minutes} more ${minutes === 1 ? "minute" : "minutes"}`}. Never give it to anyone.</p>
          </li>
        </ol>
        <div className="actions"><Button work={() => run(engine.cancelPairing)}>Cancel</Button></div>
      </div>
    );
  }
  return (
    <div className="panel">
      <Notice kind="good">Browser access is on.{browser.kind === "cloudflare" && " This address changes when you turn it off."}</Notice>
      <h2>Connect a website</h2>
      <fieldset>
        <legend>Which folders can it read?</legend>
        {offered.map((folder) => (
          <label key={folder} className="choice">
            <input type="checkbox" checked={folders.includes(folder)}
              onChange={(event) => setFolders(event.target.checked ? [...folders, folder] : folders.filter((item) => item !== folder))} />
            <span className="path">{folder}</span>
          </label>
        ))}
        <div className="actions">
          <Button icon="folder" work={async () => {
            const picked = await pickFolder();
            if (picked && !folders.includes(picked)) setFolders([...folders, picked]);
          }}>Choose another folder</Button>
        </div>
      </fieldset>
      <div className="actions">
        <Button kind="primary" disabled={!folders.length} work={() => run(() => engine.pair(folders))}>Get a pairing code</Button>
      </div>
    </div>
  );
}

function Connected({ state, run }: { state: ScreenProps["state"]; run: Run }) {
  const [leaving, setLeaving] = useState<string | null>(null);
  const { websites, status } = state.browser;
  if (!websites.length) return null;
  return (
    <>
      <h2 className="section">Connected websites</h2>
      {status !== "on" && <p>They cannot reach this computer while browser access is off.</p>}
      <ul className="rows">
        {websites.map((site) => {
          const since = new Date(site.since).toLocaleDateString("en", { dateStyle: "medium" });
          const all = [...new Set([...site.folders, ...state.folders.map((folder) => folder.path)])].sort();
          return (
            <li key={site.id}>
              <div className="row">
                <div><h2>{site.title}</h2><p>Connected on {since}</p></div>
                <Button onClick={() => setLeaving(site.id)}>Disconnect</Button>
              </div>
              {leaving === site.id && (
                <Confirm yes={`Disconnect ${site.title}`} onYes={() => run(() => engine.disconnectWebsite(site.id)).then(() => setLeaving(null))} onNo={() => setLeaving(null)}>
                  <p>It loses access right away. To use it again, you need a new pairing code.</p>
                </Confirm>
              )}
              <table className="access">
                <thead><tr><th scope="col">Folder</th><th scope="col">Read documents</th></tr></thead>
                <tbody>
                  {all.map((folder) => (
                    <tr key={folder}>
                      <th scope="row" className="path">{folder}</th>
                      <td><Switch label={`${site.title} can read ${folder}`} checked={site.folders.includes(folder)}
                        onChange={(on) => void run(() => engine.setWebsiteFolder(site.id, folder, on))} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!all.length && <p><Icon name="folder" /> It has no folders.</p>}
            </li>
          );
        })}
      </ul>
    </>
  );
}

function useMinutesLeft(expires: number | undefined): number | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(timer);
  }, []);
  return expires === undefined ? null : Math.min(10, Math.max(1, Math.ceil((expires * 1000 - now) / 60000)));
}
