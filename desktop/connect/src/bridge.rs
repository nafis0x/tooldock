//! Passes messages between the AI app and ToolDock, and starts ToolDock again when it ends.
//!
//! Messages are JSON, one per line, as the Model Context Protocol describes for local servers.

use std::{
    collections::{HashMap, HashSet},
    fs,
    io::{BufRead, BufReader, Read, Write},
    path::PathBuf,
    process::{Child, ChildStdin, Command, Stdio},
    sync::mpsc::{Receiver, RecvTimeoutError, Sender, channel},
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

use serde_json::{Map, Value, json};

/// AI apps give up on a call after about a minute. Answer before that.
pub const PATIENCE: Duration = Duration::from_secs(40);
const FIRST_RETRY: Duration = Duration::from_millis(300);
const LAST_RETRY: Duration = Duration::from_secs(5);
/// An update that was stopped in the middle must not block ToolDock forever.
const LONGEST_UPDATE: Duration = Duration::from_secs(600);
/// These answers are the same every time for one version of ToolDock, so they can be remembered.
const REMEMBERED: [&str; 3] = ["server/discover", "initialize", "tools/list"];
const OWN_ID: &str = "tooldock-connect";

pub struct Options {
    /// How to start ToolDock. The first word is the program.
    pub command: Vec<String>,
    /// Tells ToolDock which helper this is, so it knows when the AI app needs a restart.
    pub helper_id: String,
    /// The installer keeps this file while it replaces ToolDock.
    pub updating: PathBuf,
    /// Where the remembered answers are kept.
    pub answers: PathBuf,
    pub patience: Duration,
}

enum Event {
    FromApp(String),
    AppClosed,
    FromEngine(u32, String),
    EngineClosed(u32),
}

struct Engine {
    child: Child,
    input: ChildStdin,
    started: Instant,
    /// False while a restarted ToolDock has not been introduced to the AI app yet.
    ready: bool,
}

struct Bridge<W: Write> {
    options: Options,
    output: W,
    events: Sender<Event>,
    engine: Option<Engine>,
    /// Counts starts, so the end of an old ToolDock is not taken for the end of the new one.
    start: u32,
    retry_at: Option<Instant>,
    retry_after: Duration,
    /// The AI app's own introduction. A restarted ToolDock gets it again.
    introduction: Option<Value>,
    /// Requests that ToolDock is working on.
    sent: HashMap<String, Value>,
    /// Requests that wait for a restarted ToolDock.
    waiting: Vec<(Instant, Value)>,
    /// Requests that already got a remembered answer.
    answered: HashSet<String>,
    remembered: Remembered,
}

/// Passes messages until the AI app closes the connection.
pub fn run(options: Options, input: impl Read + Send + 'static, output: impl Write) {
    let (events, received) = channel();
    let from_app = events.clone();
    thread::spawn(move || {
        for line in lines(input) {
            if from_app.send(Event::FromApp(line)).is_err() {
                return;
            }
        }
        let _ = from_app.send(Event::AppClosed);
    });
    let mut bridge = Bridge {
        remembered: Remembered::load(&options),
        options,
        output,
        events,
        engine: None,
        start: 0,
        retry_at: None,
        retry_after: FIRST_RETRY,
        introduction: None,
        sent: HashMap::new(),
        waiting: Vec::new(),
        answered: HashSet::new(),
    };
    bridge.start_engine();
    bridge.follow(&received);
    bridge.close();
}

fn lines(input: impl Read) -> impl Iterator<Item = String> {
    BufReader::new(input)
        .split(b'\n')
        .map_while(Result::ok)
        .map(|line| String::from_utf8_lossy(&line).trim_end_matches('\r').to_owned())
        .filter(|line| !line.trim().is_empty())
}

impl<W: Write> Bridge<W> {
    fn follow(&mut self, received: &Receiver<Event>) {
        loop {
            let event = match self.next_deadline() {
                Some(at) => received.recv_timeout(at.saturating_duration_since(Instant::now())),
                None => received.recv().map_err(|_| RecvTimeoutError::Disconnected),
            };
            match event {
                Ok(Event::FromApp(line)) => self.from_app(line),
                Ok(Event::FromEngine(start, line)) if start == self.start => self.from_engine(line),
                Ok(Event::EngineClosed(start)) if start == self.start => self.engine_ended(),
                Ok(Event::FromEngine(..) | Event::EngineClosed(..)) => {}
                Ok(Event::AppClosed) | Err(RecvTimeoutError::Disconnected) => return,
                Err(RecvTimeoutError::Timeout) => {}
            }
            self.do_what_is_due();
        }
    }

    fn next_deadline(&self) -> Option<Instant> {
        let oldest = self.waiting.first().map(|(since, _)| *since + self.options.patience);
        [self.retry_at, oldest].into_iter().flatten().min()
    }

    fn do_what_is_due(&mut self) {
        let now = Instant::now();
        if self.retry_at.is_some_and(|at| at <= now) {
            self.start_engine();
        }
        let patience = self.options.patience;
        let (late, waiting) = std::mem::take(&mut self.waiting)
            .into_iter()
            .partition(|(since, _)| now.duration_since(*since) >= patience);
        self.waiting = waiting;
        let late: Vec<(Instant, Value)> = late;
        for (_, request) in late {
            self.refuse(&request, "ToolDock is not running right now. Ask the user to open ToolDock, then try again.");
        }
    }

    // ToolDock itself

    fn start_engine(&mut self) {
        self.retry_at = None;
        if is_updating(&self.options.updating) {
            return self.retry_later();
        }
        let mut command = Command::new(&self.options.command[0]);
        command
            .args(&self.options.command[1..])
            .env("TOOLDOCK_HELPER", &self.options.helper_id)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x0800_0000); // No console window.
        }
        let Ok(mut child) = command.spawn() else { return self.retry_later() };
        self.start += 1;
        let start = self.start;
        let output = child.stdout.take().expect("stdout is a pipe");
        let input = child.stdin.take().expect("stdin is a pipe");
        let events = self.events.clone();
        thread::spawn(move || {
            for line in lines(output) {
                if events.send(Event::FromEngine(start, line)).is_err() {
                    return;
                }
            }
            let _ = events.send(Event::EngineClosed(start));
        });
        let ready = self.introduction.is_none();
        self.engine = Some(Engine { child, input, started: Instant::now(), ready });
        if let Some(mut hello) = self.introduction.clone() {
            hello["id"] = json!(OWN_ID);
            self.to_engine(&hello.to_string());
        } else {
            self.send_waiting();
        }
    }

    fn retry_later(&mut self) {
        self.retry_at = Some(Instant::now() + self.retry_after);
        self.retry_after = (self.retry_after * 2).min(LAST_RETRY);
    }

    fn engine_ended(&mut self) {
        if let Some(mut engine) = self.engine.take() {
            let _ = engine.child.wait();
            if engine.started.elapsed() > Duration::from_secs(10) {
                self.retry_after = FIRST_RETRY;
            }
        }
        for (_, request) in std::mem::take(&mut self.sent) {
            if request["method"] == "tools/call" {
                // It may have started already. Doing it twice could cause harm, so the AI decides.
                self.refuse(&request, "ToolDock was restarted while it worked on this, for example for an update. Commands were stopped. Check the result, then try again.");
            } else {
                self.waiting.push((Instant::now(), request));
            }
        }
        self.retry_later();
    }

    fn close(&mut self) {
        let Some(Engine { mut child, input, .. }) = self.engine.take() else { return };
        drop(input); // ToolDock ends when nobody can talk to it anymore.
        let deadline = Instant::now() + Duration::from_secs(5);
        while Instant::now() < deadline {
            if !matches!(child.try_wait(), Ok(None)) {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        let _ = child.kill();
        let _ = child.wait();
    }

    fn to_engine(&mut self, line: &str) {
        if let Some(engine) = &mut self.engine {
            // If this fails, ToolDock has ended, and its reader will say so.
            let _ = writeln!(engine.input, "{line}").and_then(|()| engine.input.flush());
        }
    }

    fn send_waiting(&mut self) {
        for (_, request) in std::mem::take(&mut self.waiting) {
            self.request(request);
        }
    }

    fn request(&mut self, request: Value) {
        if self.engine.as_ref().is_some_and(|engine| engine.ready) {
            self.to_engine(&request.to_string());
            self.sent.insert(request["id"].to_string(), request);
        } else {
            self.waiting.push((Instant::now(), request));
        }
    }

    fn from_engine(&mut self, line: String) {
        let Ok(message) = serde_json::from_str::<Value>(&line) else { return };
        if message["id"] == OWN_ID && message.get("method").is_none() {
            return self.introduced(&message);
        }
        let id = message["id"].to_string();
        if message.get("method").is_none() && let Some(request) = self.sent.remove(&id) {
            self.remembered.keep(&request, &message);
            if self.answered.remove(&id) {
                return; // The AI app already has this answer.
            }
        }
        self.to_app(&line);
    }

    /// A restarted ToolDock knows the AI app now, so the work can continue.
    fn introduced(&mut self, hello: &Value) {
        self.to_engine(r#"{"jsonrpc":"2.0","method":"notifications/initialized"}"#);
        if let Some(engine) = &mut self.engine {
            engine.ready = true;
        }
        self.remembered = Remembered::load(&self.options);
        // If the AI app still waits for its own introduction, this is the answer. A second one
        // would make ToolDock start over.
        let (hellos, waiting) = std::mem::take(&mut self.waiting)
            .into_iter()
            .partition(|(_, request)| request["method"] == "initialize");
        self.waiting = waiting;
        let hellos: Vec<(Instant, Value)> = hellos;
        for (_, request) in hellos {
            self.remembered.keep(&request, hello);
            if !self.answered.remove(&request["id"].to_string()) {
                let mut answer = hello.clone();
                answer["id"] = request["id"].clone();
                self.to_app(&answer.to_string());
            }
        }
        self.send_waiting();
        // An update may have brought new tools.
        self.to_app(r#"{"jsonrpc":"2.0","method":"notifications/tools/list_changed"}"#);
    }

    // The AI app

    fn from_app(&mut self, line: String) {
        let Ok(message) = serde_json::from_str::<Value>(&line) else {
            return self.to_engine(&line); // ToolDock explains what is wrong with it.
        };
        if message.get("id").is_none() || message.get("method").is_none() {
            // A restarted ToolDock gets its own introduction, and old news does not matter to it.
            if self.engine.as_ref().is_some_and(|engine| engine.ready) {
                self.to_engine(&line);
            }
            return;
        }
        if message["method"] == "initialize" {
            self.introduction = Some(message.clone());
        }
        if let Some(answer) = self.remembered.answer(&message) {
            self.to_app(&answer.to_string());
            self.answered.insert(message["id"].to_string());
        }
        self.request(message);
    }

    fn refuse(&mut self, request: &Value, why: &str) {
        if self.answered.remove(&request["id"].to_string()) {
            return;
        }
        let answer = if request["method"] == "tools/call" {
            let error = json!({ "ok": false, "error": { "code": "RESTARTED", "message": why, "retryable": true } });
            json!({ "jsonrpc": "2.0", "id": request["id"], "result": {
                "content": [{ "type": "text", "text": error.to_string() }], "isError": true,
            }})
        } else {
            json!({ "jsonrpc": "2.0", "id": request["id"], "error": { "code": -32603, "message": why } })
        };
        self.to_app(&answer.to_string());
    }

    fn to_app(&mut self, line: &str) {
        let _ = writeln!(self.output, "{line}").and_then(|()| self.output.flush());
    }
}

fn is_updating(marker: &PathBuf) -> bool {
    let Ok(changed) = fs::metadata(marker).and_then(|file| file.modified()) else { return false };
    // A clock that was set back must not block ToolDock either.
    SystemTime::now().duration_since(changed).is_ok_and(|age| age < LONGEST_UPDATE)
}

/// Answers from the last time this version of ToolDock ran. ToolDock needs a second or more to
/// start. With these, the AI app sees the tools at once and does not give up.
struct Remembered {
    path: PathBuf,
    version: String,
    answers: Map<String, Value>,
}

impl Remembered {
    fn load(options: &Options) -> Self {
        let version = fs::metadata(&options.command[0])
            .ok()
            .and_then(|file| {
                let changed = file.modified().ok()?.duration_since(UNIX_EPOCH).ok()?;
                Some(format!("{}-{}", file.len(), changed.as_millis()))
            })
            .unwrap_or_default();
        let saved = fs::read_to_string(&options.answers)
            .ok()
            .and_then(|text| serde_json::from_str::<Value>(&text).ok())
            .filter(|saved| !version.is_empty() && saved["version"] == version.as_str());
        let answers = saved.and_then(|saved| saved["answers"].as_object().cloned());
        Self { path: options.answers.clone(), version, answers: answers.unwrap_or_default() }
    }

    /// Different protocol versions get different answers. Later pages of a list are never kept.
    fn name(request: &Value) -> Option<String> {
        let method = request["method"].as_str().filter(|method| REMEMBERED.contains(method))?;
        let protocol = request["params"]["protocolVersion"].as_str().unwrap_or_default();
        let has_page = request["params"].get("cursor").is_some_and(|cursor| !cursor.is_null());
        (!has_page).then(|| format!("{method} {protocol}"))
    }

    fn answer(&self, request: &Value) -> Option<Value> {
        let mut answer = self.answers.get(&Self::name(request)?)?.clone();
        answer["id"] = request["id"].clone();
        Some(answer)
    }

    fn keep(&mut self, request: &Value, answer: &Value) {
        let Some(name) = Self::name(request) else { return };
        // ToolDock does not know every question of newer AI apps, and that stays so. Any other
        // problem may be gone the next time.
        if answer.get("error").is_some() && request["method"] != "server/discover" {
            return;
        }
        let mut answer = answer.clone();
        answer["id"] = Value::Null;
        if self.version.is_empty() || self.answers.get(&name) == Some(&answer) {
            return;
        }
        self.answers.insert(name, answer);
        let text = json!({ "version": self.version, "answers": self.answers }).to_string();
        // Several chats may save at once. A whole file replaces a whole file.
        let new = self.path.with_extension(format!("{}.new", std::process::id()));
        if fs::write(&new, text).is_ok() && fs::rename(&new, &self.path).is_err() {
            let _ = fs::remove_file(&new);
        }
    }
}

#[cfg(test)]
mod tests {
    use std::io::{PipeWriter, pipe};

    use super::*;

    /// A stand-in for ToolDock. It writes down every start and every message.
    const TOOLDOCK: &str = r#"
import sys, json, os, time
here = sys.argv[1]
def note(text):
    with open(here + "/notes.txt", "a") as file: file.write(text + "\n")
note("start " + os.environ["TOOLDOCK_HELPER"])
if os.path.exists(here + "/dies-at-once"): os.remove(here + "/dies-at-once"); sys.exit(1)
known = False
for line in sys.stdin:
    message = json.loads(line); method = message.get("method"); note(method)
    if method == "notifications/initialized": known = True
    if "id" not in message: continue
    if method == "initialize" and os.path.exists(here + "/dies-in-hello"): os.remove(here + "/dies-in-hello"); sys.exit(1)
    if method == "tools/call" and message["params"]["name"] == "crash": sys.exit(1)
    if method == "tools/call" and not known: answer = {"error": {"code": 1, "message": "no hello"}}
    elif method == "server/discover": answer = {"error": {"code": -32601, "message": "unknown"}}
    else: answer = {"result": {"method": method, "version": open(here + "/version").read()}}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], **answer}), flush=True)
note("end")
"#;

    struct App {
        folder: PathBuf,
        input: Option<PipeWriter>,
        output: Receiver<Value>,
        helper: thread::JoinHandle<()>,
    }

    fn folder(name: &str) -> PathBuf {
        let folder = std::env::temp_dir().join(format!("tooldock-connect-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&folder);
        fs::create_dir_all(&folder).unwrap();
        fs::write(folder.join("tooldock.py"), TOOLDOCK).unwrap();
        fs::write(folder.join("version"), "1").unwrap();
        folder
    }

    fn connect(folder: &PathBuf, patience: Duration) -> App {
        // The full path, because the helper looks at the file to see which version it is.
        let name = if cfg!(windows) { "python" } else { "python3" };
        let asked = Command::new(name).args(["-c", "import sys; print(sys.executable)"]).output();
        let python = String::from_utf8(asked.unwrap().stdout).unwrap().trim().to_owned();
        let text = |path: PathBuf| path.to_string_lossy().into_owned();
        let options = Options {
            command: vec![python, "-u".into(), text(folder.join("tooldock.py")), text(folder.clone())],
            helper_id: "h1".into(),
            updating: folder.join("updating"),
            answers: folder.join("answers.json"),
            patience,
        };
        let (from_app, input) = pipe().unwrap();
        let (from_helper, output) = pipe().unwrap();
        let (send, receive) = channel();
        thread::spawn(move || {
            for line in lines(from_helper) {
                let _ = send.send(serde_json::from_str(&line).unwrap());
            }
        });
        let helper = thread::spawn(move || run(options, from_app, output));
        App { folder: folder.clone(), input: Some(input), output: receive, helper }
    }

    impl App {
        fn say(&mut self, message: Value) {
            writeln!(self.input.as_mut().unwrap(), "{message}").unwrap();
        }
        fn ask(&mut self, id: u32, method: &str, params: Value) {
            self.say(json!({ "jsonrpc": "2.0", "id": id, "method": method, "params": params }));
        }
        fn hear(&self) -> Value {
            self.output.recv_timeout(Duration::from_secs(15)).expect("the helper says something")
        }
        fn hello(&mut self) {
            self.ask(1, "initialize", json!({ "protocolVersion": "1" }));
            assert_eq!(self.hear()["result"]["method"], "initialize");
            self.say(json!({ "jsonrpc": "2.0", "method": "notifications/initialized" }));
        }
        fn call(&mut self, id: u32, tool: &str) {
            self.ask(id, "tools/call", json!({ "name": tool }));
        }
        fn notes(&self) -> String {
            fs::read_to_string(self.folder.join("notes.txt")).unwrap_or_default()
        }
        fn count(&self, note: &str) -> usize {
            self.notes().lines().filter(|line| *line == note).count()
        }
        fn close(mut self) -> PathBuf {
            drop(self.input.take());
            self.helper.join().unwrap();
            assert!(self.output.recv_timeout(Duration::from_secs(5)).is_err(), "nothing more to say");
            self.folder
        }
    }

    #[test]
    fn passes_messages_on_and_ends_with_the_app() {
        let mut app = connect(&folder("simple"), PATIENCE);
        app.hello();
        app.call(2, "x");
        let answer = app.hear();
        assert_eq!((&answer["id"], &answer["result"]["method"]), (&json!(2), &json!("tools/call")));
        assert_eq!(app.count("start h1"), 1);
        let folder = app.close();
        assert_eq!(fs::read_to_string(folder.join("notes.txt")).unwrap().lines().last(), Some("end"));
    }

    #[test]
    fn a_restart_keeps_the_chat_and_never_repeats_a_call() {
        let mut app = connect(&folder("restart"), PATIENCE);
        app.hello();
        app.call(2, "crash");
        let refused = app.hear();
        assert_eq!((&refused["id"], &refused["result"]["isError"]), (&json!(2), &json!(true)));
        assert!(refused["result"]["content"][0]["text"].as_str().unwrap().contains("RESTARTED"));
        app.call(3, "x"); // Sent while ToolDock is away.
        assert_eq!(app.hear()["method"], "notifications/tools/list_changed");
        assert_eq!(app.hear()["result"]["method"], "tools/call");
        assert_eq!((app.count("start h1"), app.count("tools/call"), app.count("initialize")), (2, 2, 2));
        app.close();
    }

    #[test]
    fn waits_for_an_update_and_uses_the_new_version() {
        let folder = folder("update");
        let mut app = connect(&folder, PATIENCE);
        app.hello();
        fs::write(folder.join("updating"), "").unwrap();
        app.call(2, "crash");
        app.hear();
        app.call(3, "x");
        thread::sleep(Duration::from_secs(2));
        assert_eq!(app.count("start h1"), 1, "ToolDock must not start during an update");
        fs::write(folder.join("version"), "2").unwrap();
        fs::remove_file(folder.join("updating")).unwrap();
        assert_eq!(app.hear()["method"], "notifications/tools/list_changed");
        assert_eq!(app.hear()["result"]["version"], "2");
        app.close();
    }

    #[test]
    fn a_call_does_not_wait_forever() {
        let folder = folder("patience");
        let mut app = connect(&folder, Duration::from_secs(1));
        app.hello();
        fs::write(folder.join("updating"), "").unwrap();
        app.call(2, "crash");
        app.hear();
        app.call(3, "x");
        app.ask(4, "ping", json!({}));
        let call = app.hear();
        assert!(call["result"]["content"][0]["text"].as_str().unwrap().contains("open ToolDock"));
        assert_eq!(app.hear()["error"]["code"], -32603);
        assert_eq!(app.count("tools/call"), 1);
        app.close();
    }

    #[test]
    fn remembers_the_tools_so_the_next_chat_starts_at_once() {
        let folder = folder("remember");
        let mut app = connect(&folder, PATIENCE);
        app.ask(9, "server/discover", json!({}));
        assert_eq!(app.hear()["error"]["code"], -32601);
        app.hello();
        app.ask(2, "tools/list", json!({}));
        assert_eq!(app.hear()["result"]["method"], "tools/list");
        app.close();
        // ToolDock cannot answer now, but the AI app gets the known answers, with its own numbers.
        fs::write(folder.join("updating"), "").unwrap();
        let mut app = connect(&folder, PATIENCE);
        let began = Instant::now();
        app.ask(9, "server/discover", json!({}));
        assert_eq!(app.hear()["error"]["code"], -32601);
        app.hello();
        app.ask(7, "tools/list", json!({}));
        assert_eq!(app.hear()["id"], 7);
        assert!(began.elapsed() < Duration::from_secs(1));
        app.call(8, "x");
        fs::remove_file(folder.join("updating")).unwrap();
        // The real ToolDock hears it all too, and nothing is answered twice.
        let mut heard = vec![app.hear(), app.hear()];
        heard.retain(|message| message.get("method").is_none());
        assert_eq!((heard.len(), &heard[0]["id"]), (1, &json!(8)));
        assert_eq!(app.count("tools/list"), 2);
        app.ask(10, "tools/list", json!({ "cursor": "2" }));
        assert_eq!(app.hear()["id"], 10);
        app.close();
        // Another version of ToolDock does not use the old answers.
        let old = fs::read_to_string(folder.join("answers.json")).unwrap();
        fs::write(folder.join("answers.json"), old.replace("\"version\":\"", "\"version\":\"x")).unwrap();
        fs::write(folder.join("version"), "3").unwrap();
        let mut app = connect(&folder, PATIENCE);
        app.ask(1, "tools/list", json!({}));
        assert_eq!(app.hear()["result"]["version"], "3");
        app.close();
    }

    #[test]
    fn problems_at_the_start_are_survived() {
        for trouble in ["dies-at-once", "dies-in-hello"] {
            let folder = folder(trouble);
            fs::write(folder.join(trouble), "").unwrap();
            let mut app = connect(&folder, PATIENCE);
            app.ask(1, "initialize", json!({ "protocolVersion": "1" }));
            let mut heard = app.hear();
            if heard.get("method").is_some() {
                heard = app.hear();
            }
            assert_eq!((&heard["id"], &heard["result"]["method"]), (&json!(1), &json!("initialize")), "{trouble}");
            app.say(json!({ "jsonrpc": "2.0", "method": "notifications/initialized" }));
            app.call(2, "x");
            let answer = loop {
                let message = app.hear();
                if message.get("method").is_none() {
                    break message;
                }
            };
            assert_eq!(answer["result"]["method"], "tools/call", "{trouble}: {}", app.notes());
            app.close();
        }
    }

    #[test]
    fn an_old_update_mark_is_ignored() {
        let mark = folder("mark").join("updating");
        assert!(!is_updating(&mark));
        fs::write(&mark, "").unwrap();
        assert!(is_updating(&mark));
        let old = SystemTime::now() - Duration::from_secs(700);
        fs::File::options().write(true).open(&mark).unwrap().set_modified(old).unwrap();
        assert!(!is_updating(&mark));
    }
}
