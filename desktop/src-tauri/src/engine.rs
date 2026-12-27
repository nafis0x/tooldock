//! Runs the Python engine and matches its answers to the window's requests.

use std::{
    collections::HashMap,
    io::{BufRead, BufReader, Write},
    path::PathBuf,
    process::{Child, ChildStdin, Command, Stdio},
    sync::Mutex,
    thread,
    time::{Duration, Instant},
};

use serde_json::{Value, json};
use tokio::sync::oneshot;

/// A second crash within this time means that restarting does not help.
const RESTART_AGAIN_AFTER: Duration = Duration::from_secs(60);

/// What the engine tells the app without being asked.
pub enum Event {
    /// Something changed. Holds the commands that wait for an answer.
    Changed(Vec<Value>),
    Restarted,
    Failed,
}

type Listener = Box<dyn Fn(Event) + Send + Sync>;

pub struct Engine {
    command: Vec<String>,
    listener: Listener,
    inner: Mutex<Inner>,
}

#[derive(Default)]
struct Inner {
    child: Option<Child>,
    input: Option<ChildStdin>,
    waiting: HashMap<u64, oneshot::Sender<Value>>,
    last_id: u64,
    /// Counts starts, so an old reader cannot report on a newer engine.
    generation: u64,
    last_crash: Option<Instant>,
    closing: bool,
}

impl Engine {
    pub fn new(command: Vec<String>, listener: Listener) -> &'static Self {
        // The engine lives as long as the app, and its reader threads need it that long.
        Box::leak(Box::new(Self { command, listener, inner: Mutex::default() }))
    }

    pub fn start(&'static self) {
        let mut inner = self.inner.lock().unwrap();
        inner.generation += 1;
        let generation = inner.generation;
        let mut command = Command::new(&self.command[0]);
        command
            .args(&self.command[1..])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        }
        match command.spawn() {
            Ok(mut child) => {
                inner.input = child.stdin.take();
                let output = child.stdout.take().expect("stdout is piped");
                inner.child = Some(child);
                drop(inner);
                thread::spawn(move || {
                    for line in BufReader::new(output).lines() {
                        let Ok(line) = line else { break };
                        self.receive(&line);
                    }
                    self.ended(generation);
                });
            }
            Err(_) => {
                drop(inner);
                (self.listener)(Event::Failed);
            }
        }
    }

    /// Starts again after a failure, because the user asked for it.
    pub fn restart(&'static self) {
        {
            let mut inner = self.inner.lock().unwrap();
            inner.last_crash = None;
            inner.generation += 1;
            stop(&mut inner);
        }
        self.start();
    }

    /// Stops the engine because the app closes.
    pub fn close(&self) {
        let mut inner = self.inner.lock().unwrap();
        inner.closing = true;
        stop(&mut inner);
    }

    /// Sends one request and waits for the answer with the same number.
    pub async fn ask(&self, action: String, arguments: Value) -> Value {
        let answer = {
            let mut inner = self.inner.lock().unwrap();
            inner.last_id += 1;
            let id = inner.last_id;
            let (sender, receiver) = oneshot::channel();
            let request = json!({ "id": id, "action": action, "arguments": arguments });
            let sent = inner
                .input
                .as_mut()
                .is_some_and(|input| writeln!(input, "{request}").and_then(|()| input.flush()).is_ok());
            if sent {
                inner.waiting.insert(id, sender);
            }
            receiver
        };
        // A dropped sender means that the engine ended before it could answer.
        answer.await.unwrap_or_else(|_| {
            json!({ "ok": false, "error": {
                "code": "ENGINE_STOPPED",
                "message": "ToolDock's engine stopped before it could answer. Please try again.",
                "retryable": true,
            }})
        })
    }

    fn receive(&self, line: &str) {
        let Ok(message) = serde_json::from_str::<Value>(line) else { return };
        if let Some(id) = message["id"].as_u64() {
            let sender = self.inner.lock().unwrap().waiting.remove(&id);
            if let Some(sender) = sender {
                let _ = sender.send(message);
            }
        } else if message["event"] == "changed" {
            let waiting = message["waiting"].as_array().cloned().unwrap_or_default();
            (self.listener)(Event::Changed(waiting));
        }
    }

    fn ended(&'static self, generation: u64) {
        let try_again = {
            let mut inner = self.inner.lock().unwrap();
            if inner.closing || inner.generation != generation {
                return;
            }
            stop(&mut inner);
            let crashed_before =
                inner.last_crash.is_some_and(|last| last.elapsed() < RESTART_AGAIN_AFTER);
            inner.last_crash = Some(Instant::now());
            !crashed_before
        };
        if try_again {
            self.start();
            (self.listener)(Event::Restarted);
        } else {
            (self.listener)(Event::Failed);
        }
    }
}

fn stop(inner: &mut Inner) {
    inner.input = None;
    inner.waiting.clear();
    if let Some(mut child) = inner.child.take() {
        let _ = child.kill();
        let _ = child.wait();
    }
}

/// Finds the engine: the packaged one, or the project's Python during development.
pub fn engine_command(resources: Option<PathBuf>) -> Vec<String> {
    let name = if cfg!(windows) { "tooldock-engine.exe" } else { "tooldock-engine" };
    let packaged = resources.unwrap_or_default().join("engine").join(name);
    let text = |path: PathBuf| path.to_string_lossy().trim_start_matches(r"\\?\").to_owned();
    if cfg!(debug_assertions) && !packaged.is_file() {
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../.venv");
        let python = root.join(if cfg!(windows) { "Scripts/python.exe" } else { "bin/python" });
        return [text(python).as_str(), "-P", "-m", "tooldock", "desktop-worker"]
            .map(str::to_owned)
            .to_vec();
    }
    vec![text(packaged), "desktop-worker".to_owned()]
}

#[cfg(test)]
mod tests {
    use std::sync::{Arc, mpsc};

    use super::*;

    fn engine(script: &str) -> (&'static Engine, mpsc::Receiver<&'static str>) {
        let (sender, receiver) = mpsc::channel();
        let sender = Arc::new(Mutex::new(sender));
        let python = if cfg!(windows) { "python" } else { "python3" };
        let command = [python, "-u", "-c", script].map(str::to_owned).to_vec();
        let engine = Engine::new(
            command,
            Box::new(move |event| {
                let name = match event {
                    Event::Changed(_) => "changed",
                    Event::Restarted => "restarted",
                    Event::Failed => "failed",
                };
                let _ = sender.lock().unwrap().send(name);
            }),
        );
        engine.start();
        (engine, receiver)
    }

    const ECHO: &str = "import sys, json
for line in sys.stdin:
    r = json.loads(line)
    if r['action'] == 'die': sys.exit(1)
    if r['action'] == 'noise': print('not json'); print(json.dumps({'event': 'changed', 'waiting': [1]}))
    print(json.dumps({'id': r['id'], 'ok': True, 'data': r['action']}))";

    fn ask(engine: &'static Engine, action: &str) -> Value {
        tauri::async_runtime::block_on(engine.ask(action.to_owned(), json!({})))
    }

    #[test]
    fn answers_reach_the_right_request() {
        let (engine, events) = engine(ECHO);
        let threads: Vec<_> = (0..20)
            .map(|n| thread::spawn(move || (n, ask(engine, &format!("a{n}")))))
            .collect();
        for thread in threads {
            let (n, answer) = thread.join().unwrap();
            assert_eq!(answer["data"], format!("a{n}"));
        }
        assert_eq!(ask(engine, "noise")["ok"], true);
        assert_eq!(events.recv_timeout(Duration::from_secs(5)).unwrap(), "changed");
        engine.close();
        assert_eq!(ask(engine, "late")["ok"], false);
    }

    #[test]
    fn a_crash_fails_the_request_and_restarts_once() {
        let (engine, events) = engine(ECHO);
        let answer = ask(engine, "die");
        assert_eq!(answer["error"]["code"], "ENGINE_STOPPED");
        assert_eq!(events.recv_timeout(Duration::from_secs(5)).unwrap(), "restarted");
        assert_eq!(ask(engine, "hello")["data"], "hello");
        assert_eq!(ask(engine, "die")["ok"], false);
        assert_eq!(events.recv_timeout(Duration::from_secs(5)).unwrap(), "failed");
        assert_eq!(ask(engine, "hello")["ok"], false);
        engine.restart();
        assert_eq!(ask(engine, "hello")["data"], "hello");
        engine.close();
    }

    #[test]
    fn a_missing_engine_is_reported() {
        let (sender, events) = mpsc::channel();
        let sender = Mutex::new(sender);
        let engine = Engine::new(
            vec!["no-such-engine".to_owned()],
            Box::new(move |event| {
                let _ = sender.lock().unwrap().send(matches!(event, Event::Failed));
            }),
        );
        engine.start();
        assert!(events.recv_timeout(Duration::from_secs(5)).unwrap());
        assert_eq!(ask(engine, "hello")["ok"], false);
    }
}
