//! AI apps start this small program instead of ToolDock itself.
//!
//! An update replaces ToolDock, but never this program while it runs. So an open chat stays
//! connected: this program waits until the new ToolDock is there and then continues with it.
//! It only passes messages on. All permissions are checked by ToolDock.

mod bridge;

use std::{env, io, path::PathBuf, process::ExitCode};

fn main() -> ExitCode {
    let arguments: Vec<String> = env::args().skip(1).collect();
    let value = |name: &str| {
        arguments.iter().position(|word| word == name).and_then(|at| arguments.get(at + 1)).cloned()
    };
    let (Some(connection), Some(engine)) = (value("--connection"), value("--engine")) else {
        eprintln!("ToolDock starts this program for your AI apps. Open ToolDock instead.");
        return ExitCode::from(2);
    };
    // This program sits in <data>/connect/<its own ID>/.
    let home = env::current_exe().ok().and_then(|path| path.parent().map(PathBuf::from));
    let home = home.unwrap_or_default();
    let data = home.parent().and_then(|path| path.parent()).map(PathBuf::from).unwrap_or_default();
    let id = home.file_name().map(|name| name.to_string_lossy().into_owned()).unwrap_or_default();
    bridge::run(
        bridge::Options {
            command: vec![engine, "serve".into(), "--connection".into(), connection],
            helper_id: id,
            updating: data.join("updating"),
            answers: home.join("answers.json"),
            patience: bridge::PATIENCE,
        },
        io::stdin(),
        io::stdout(),
    );
    ExitCode::SUCCESS
}
