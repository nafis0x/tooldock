//! The desktop window, tray icon and notifications. All real work happens in the engine.

mod engine;

use std::{collections::HashSet, fs, sync::Mutex};

use engine::{Engine, Event, engine_command};
use serde::Serialize;
use serde_json::Value;
use tauri::{
    AppHandle, Emitter, Manager, RunEvent, State, UserAttentionType, WindowEvent,
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_notification::NotificationExt;
use tauri_plugin_updater::{Error as UpdateError, Update, UpdaterExt};

/// Questions the user was already told about.
#[derive(Default)]
struct Announced(Mutex<HashSet<i64>>);

#[tauri::command]
async fn ask_engine(
    engine: State<'_, &'static Engine>,
    action: String,
    arguments: Value,
) -> Result<Value, ()> {
    Ok(engine.ask(action, arguments).await)
}

#[tauri::command]
async fn restart_engine(engine: State<'_, &'static Engine>) -> Result<(), ()> {
    engine.restart();
    Ok(())
}

#[tauri::command]
async fn pick_folder(app: AppHandle) -> Option<String> {
    let window = app.get_webview_window("main")?;
    let folder = app.dialog().file().set_parent(&window).blocking_pick_folder()?;
    Some(folder.to_string())
}

#[derive(Serialize)]
struct NewVersion {
    version: String,
    notes: String,
}

const NO_ANSWER: &str =
    "ToolDock could not look for a new version. Check your internet connection and try again.";

/// Asks GitHub for a newer version. The updater only accepts files signed with ToolDock's key.
async fn newer(app: &AppHandle) -> Result<Option<Update>, String> {
    let handle = app.clone();
    let updater = app
        .updater_builder()
        // The installer starts right after this, and it cannot replace an engine that runs.
        .on_before_exit(move || handle.state::<&'static Engine>().close())
        .build()
        .map_err(|_| NO_ANSWER.to_owned())?;
    match updater.check().await {
        Ok(update) => Ok(update),
        Err(UpdateError::ReleaseNotFound) => Ok(None), // Nothing was released yet.
        Err(_) => Err(NO_ANSWER.to_owned()),
    }
}

#[tauri::command]
async fn find_update(app: AppHandle) -> Result<Option<NewVersion>, String> {
    let update = newer(&app).await?;
    Ok(update.map(|update| NewVersion {
        version: update.version.clone(),
        notes: update.body.clone().unwrap_or_default(),
    }))
}

/// Downloads and installs the newest version. On Windows, this ends the app, and the installer
/// opens it again.
#[tauri::command]
async fn install_update(app: AppHandle) -> Result<(), String> {
    let Some(update) = newer(&app).await? else { return Ok(()) };
    let (progress, mut received, mut shown) = (app.clone(), 0, 101);
    let done = update
        .download_and_install(
            move |part, size| {
                received += part as u64;
                let percent = size.map_or(0, |size| (100 * received / size.max(1)).min(100));
                if percent != shown {
                    shown = percent;
                    let _ = progress.emit("update-progress", percent);
                }
            },
            || {},
        )
        .await;
    done.map_err(|_| "The update could not be installed. Nothing was changed. Try again later.")?;
    app.restart()
}

fn show_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn on_engine_event(app: &AppHandle, event: Event) {
    match event {
        Event::Changed(waiting) => {
            announce(app, &waiting);
            let _ = app.emit("changed", ());
        }
        Event::Restarted => {
            let _ = app.emit("changed", ());
        }
        Event::Failed => {
            let _ = app.emit("engine-failed", ());
        }
    }
}

/// Tells the user about new questions when the window is not in front.
fn announce(app: &AppHandle, waiting: &[Value]) {
    if let Some(tray) = app.tray_by_id("main") {
        let text = match waiting.len() {
            0 => "ToolDock".to_owned(),
            1 => "ToolDock: 1 question is waiting".to_owned(),
            count => format!("ToolDock: {count} questions are waiting"),
        };
        let _ = tray.set_tooltip(Some(text));
    }
    let ids: HashSet<i64> = waiting.iter().filter_map(|item| item["id"].as_i64()).collect();
    let announced = app.state::<Announced>();
    let mut announced = announced.0.lock().unwrap();
    let new: Vec<&Value> = waiting
        .iter()
        .filter(|item| item["id"].as_i64().is_some_and(|id| !announced.contains(&id)))
        .collect();
    // An answered request may be asked again later under the same number.
    *announced = ids;
    let Some(window) = app.get_webview_window("main") else { return };
    if new.is_empty() || window.is_focused().unwrap_or(false) {
        return;
    }
    let _ = window.request_user_attention(Some(UserAttentionType::Informational));
    let who = new[0]["app"].as_str().unwrap_or("An AI app");
    let (title, body) = if new.len() == 1 {
        let folder = new[0]["folder"].as_str().unwrap_or_default();
        (format!("{who} wants to run commands"), format!("Open ToolDock to answer. Folder: {folder}"))
    } else {
        ("AI apps want to run commands".to_owned(), format!("{} questions are waiting. Open ToolDock to answer.", new.len()))
    };
    let _ = app.notification().builder().title(title).body(body).show();
}

/// Closing the window keeps ToolDock in the tray. The first time, say so.
fn explain_tray_once(app: &AppHandle) {
    let Ok(folder) = app.path().app_local_data_dir() else { return };
    let marker = folder.join("tray-explained");
    if marker.exists() || fs::create_dir_all(&folder).and_then(|()| fs::write(&marker, "")).is_err() {
        return;
    }
    let _ = app
        .notification()
        .builder()
        .title("ToolDock is still running")
        .body("It stays in the tray so it can ask you when an AI app needs a yes. Right-click its icon to quit.")
        .show();
}

fn add_tray(app: &AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, "open", "Open ToolDock", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
    TrayIconBuilder::with_id("main")
        .icon(app.default_window_icon().expect("the app has an icon").clone())
        .tooltip("ToolDock")
        .menu(&Menu::with_items(app, &[&open, &quit])?)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "quit" => app.exit(0),
            _ => show_window(app),
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_window(tray.app_handle());
            }
        })
        .build(app)?;
    Ok(())
}

pub fn run() {
    let app = tauri::Builder::default()
        // This must come first, so a second start only brings the window forward.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| show_window(app)))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(Announced::default())
        .invoke_handler(tauri::generate_handler![
            ask_engine,
            restart_engine,
            pick_folder,
            find_update,
            install_update
        ])
        .setup(|app| {
            add_tray(app.handle())?;
            let handle = app.handle().clone();
            let engine = Engine::new(
                engine_command(app.path().resource_dir().ok()),
                Box::new(move |event| on_engine_event(&handle, event)),
            );
            app.manage(engine);
            engine.start();
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
                explain_tray_once(window.app_handle());
            }
        })
        .build(tauri::generate_context!())
        .expect("failed to start ToolDock");
    app.run(|app, event| match event {
        RunEvent::Exit => app.state::<&'static Engine>().close(),
        #[cfg(target_os = "macos")]
        RunEvent::Reopen { .. } => show_window(app),
        _ => {}
    });
}
