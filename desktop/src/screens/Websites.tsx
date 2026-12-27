import { useEffect, useState } from "react";
import type { ScreenProps } from "../App";
import { type Browser, engine, pickFolder, type Site } from "../engine";
import { Button, Confirm, CopyButton, Icon, Notice, Screen, Segments, Switch, useWork } from "../ui";

export function Websites({ state, reload, go }: ScreenProps) {
  const { browser } = state;
  const { run, message } = useWork(reload);
  const isOff = browser.status === "off" || browser.status === "failed";
  return (
    <Screen
      title="Websites"
      intro="Let Claude, ChatGPT or Gemini in your browser read folders you choose. They can never run commands or change files."
      actions={!isOff && <Button work={() => run(engine.browserOff)}>{browser.status === "on" ? "Turn off" : "Stop"}</Button>}
    >
      {message}
      {browser.status === "failed" && <Notice kind="bad"><p>{browser.problem}</p></Notice>}
      {isOff && <Start browser={browser} run={run} go={go} />}
      {browser.status === "installing" && <Installing browser={browser} />}
      {browser.status === "starting" && (
        <Notice>
          {browser.kind === "tailscale"
            ? <p>Turning on. The first time, Tailscale opens a page in your browser. Say yes there, then come back here.</p>
            : <p>Turning on. This can take up to a minute.</p>}
        </Notice>
      )}
      {browser.status === "on" && <Pairing state={state} run={run} />}
      <Connected state={state} run={run} />
    </Screen>
  );
}

type Run = (work: () => Promise<unknown>) => Promise<boolean>;
type Way = "now" | "daily" | "own";

function Start({ browser, run, go }: { browser: Browser; run: Run; go: ScreenProps["go"] }) {
  const [way, setWay] = useState<Way>(browser.kind === "tailscale" ? "daily" : browser.kind === "own" ? "own" : "now");
  const [address, setAddress] = useState("");
  const choice = (value: Way, title: string, text: string) => (
    <label className="choice">
      <input type="radio" name="way" checked={way === value} onChange={() => setWay(value)} />
      <span><strong>{title}</strong><br />{text}</span>
    </label>
  );
  return (
    <form className="tunnel" onSubmit={(event) => event.preventDefault()}>
      <Notice>
        <p><strong>Do you use Claude?</strong> The Claude Desktop app is easier. It works with ToolDock without these steps.</p>
        <Button onClick={() => go("AI apps")}>Open AI apps</Button>
      </Notice>
      <fieldset>
        <legend>How do you want to use it?</legend>
        {choice("now", "Try it now", "No account needed. You get a new web address each time you turn it on, so you add ToolDock to the website again. It uses Cloudflare, which could technically read what is sent.")}
        {choice("daily", "Use it every day", "A few steps the first time. Then the address stays the same. It uses Tailscale, which needs a free account and cannot read your documents.")}
        {choice("own", "I have my own web address", `For experts. Send it to http://127.0.0.1:${browser.own_port}`)}
      </fieldset>
      <Notice>What a website reads is sent to that company and kept under its own rules. It works only while ToolDock is open.</Notice>
      {way === "now" && (
        <div className="panel">
          {browser.installed.cloudflare ? (
            <div className="actions"><Button kind="primary" work={() => run(() => engine.browserOn("cloudflare", ""))}>Turn on</Button></div>
          ) : (
            <>
              <p>ToolDock downloads Cloudflare's free program (up to 60 MB) and checks that it is the real one. Cloudflare's terms apply.</p>
              <div className="actions"><Button kind="primary" work={() => run(() => engine.installTunnel("cloudflare"))}>Download and turn on</Button></div>
            </>
          )}
        </div>
      )}
      {way === "daily" && <DailySteps run={run} />}
      {way === "own" && (
        <div className="panel">
          <label className="field">
            Your https address
            <input type="url" value={address} placeholder="https://docs.example.com" onChange={(event) => setAddress(event.target.value)} />
          </label>
          <div className="actions"><Button kind="primary" disabled={!address} work={() => run(() => engine.browserOn("own", address))}>Turn on</Button></div>
        </div>
      )}
    </form>
  );
}

/** Install, sign in, turn on. Checks every few seconds, so the next step appears by itself. */
function DailySteps({ run }: { run: Run }) {
  const [step, setStep] = useState<"install" | "sign_in" | "ready" | null>(null);
  useEffect(() => {
    let current = true;
    let timer: ReturnType<typeof setTimeout>;
    const check = async () => {
      const answer = await engine.tailscaleStep().catch(() => null);
      if (!current) return;
      if (answer) setStep(answer.step);
      timer = setTimeout(check, 3000);
    };
    void check();
    return () => { current = false; clearTimeout(timer); };
  }, []);
  if (!step) return <div className="panel"><p role="status">Looking for Tailscale…</p></div>;
  const at = ["install", "sign_in", "ready"].indexOf(step);
  const done = (number: number) => at > number && <span className="done"><Icon name="good" /> Done</span>;
  return (
    <ol className="panel steps">
      <li aria-current={at === 0 ? "step" : undefined}>
        <p><strong>Install Tailscale</strong> {done(0)}</p>
        {at === 0 && (
          <>
            <p>Windows may ask for your permission.</p>
            <div className="actions">
              <Button kind="primary" work={() => run(() => engine.installTunnel("tailscale"))}>Install Tailscale</Button>
              <Button work={() => run(() => engine.openSite("tailscale"))}>Download it myself</Button>
            </div>
          </>
        )}
      </li>
      <li aria-current={at === 1 ? "step" : undefined}>
        <p><strong>Sign in to Tailscale</strong> {done(1)}</p>
        {at === 1 && (
          <>
            <p>A page opens in your browser. Sign in or make a free account there. ToolDock never sees your password.</p>
            <div className="actions"><Button kind="primary" work={() => run(engine.tailscaleSignIn)}>Sign in</Button></div>
          </>
        )}
      </li>
      <li aria-current={at === 2 ? "step" : undefined}>
        <p><strong>Turn it on</strong></p>
        {at === 2 && <div className="actions"><Button kind="primary" work={() => run(() => engine.browserOn("tailscale", ""))}>Turn on</Button></div>}
      </li>
    </ol>
  );
}

function Installing({ browser }: { browser: Browser }) {
  if (browser.kind === "tailscale") {
    return <Notice><p>Installing Tailscale. Windows may ask for your permission. This can take a few minutes.</p></Notice>;
  }
  return (
    <div className="panel">
      <label htmlFor="download">Downloading Cloudflare's program: {browser.progress}%</label>
      <progress id="download" max={100} value={browser.progress} />
    </div>
  );
}

const SITES = [["claude", "Claude"], ["chatgpt", "ChatGPT"], ["gemini", "Gemini"]] as const;
type WebSite = Exclude<Site, "tailscale">;

function Pairing({ state, run }: { state: ScreenProps["state"]; run: Run }) {
  const { browser } = state;
  const [folders, setFolders] = useState<string[]>([]);
  const [site, setSite] = useState<WebSite>("claude");
  const minutes = useMinutesLeft(browser.pairing?.expires);
  // Folders that local apps already use are offered, but never chosen in advance.
  const offered = [...new Set([...state.folders.map((folder) => folder.path), ...folders])];
  if (browser.pairing) {
    const title = SITES.find(([name]) => name === site)![1];
    const address = <div className="picked"><code>{browser.address}</code><CopyButton text={browser.address} /></div>;
    return (
      <div className="panel">
        <h2>Add ToolDock to the website</h2>
        <Segments label="Website" options={SITES} value={site} onChange={setSite} />
        {site === "chatgpt" && <Notice kind="warning">OpenAI offers this for ChatGPT Business, Enterprise and Edu.</Notice>}
        {site === "gemini" && <Notice kind="warning">Google offers this only to some personal accounts, in the US and in English.</Notice>}
        <ol className="steps">
          <li>
            <p>Open {site === "claude" ? "the connector page of Claude" : title} and sign in.</p>
            <Button work={() => run(() => engine.openSite(site))}>Open {title}</Button>
          </li>
          {site === "claude" && <li><p>Click <strong>+ Add</strong>, then <strong>Add custom connector</strong>.</p></li>}
          {site === "chatgpt" && <li><p>Open <strong>Plugins</strong>, click the plus button, then <strong>Add custom MCP server</strong>. Name it ToolDock.</p></li>}
          {site === "gemini" && <li><p>In the settings, open <strong>Connected Apps</strong> and add a custom app.</p></li>}
          <li>
            <p>Copy this address and paste it there:</p>
            {address}
            {site !== "gemini" && <p>If it asks how to sign in, choose <strong>OAuth</strong>{site === "claude" && <> and <strong>Automatic registration</strong></>}.</p>}
          </li>
          <li>
            <p>Finish there and click <strong>Connect</strong>. A ToolDock page opens. Type this code on it:</p>
            {browser.kind === "cloudflare" && <p>If the page is not found, wait two minutes and try again. New addresses can take a moment.</p>}
            <p className="code" aria-label={browser.pairing.code.split("").join(" ")}>{browser.pairing.code}</p>
            <p>It works once{minutes !== null && `, for ${minutes} more ${minutes === 1 ? "minute" : "minutes"}`}. Never give it to anyone.</p>
          </li>
        </ol>
        <p className="fine">Websites change often, so the words there can be a little different.</p>
        <div className="actions"><Button work={() => run(engine.cancelPairing)}>Cancel</Button></div>
      </div>
    );
  }
  return (
    <div className="panel">
      <Notice kind="good">It is on.{browser.kind === "cloudflare" && " Keep ToolDock open. If you turn it off, you get a new address next time."}</Notice>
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
        <Button kind="primary" disabled={!folders.length} work={() => run(() => engine.pair(folders))}>Next</Button>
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
      {status !== "on" && <p>They cannot read anything while this is off.</p>}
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
                  <p>It loses access right away. To use it again, you have to add it again.</p>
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
