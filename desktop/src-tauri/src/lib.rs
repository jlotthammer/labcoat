mod backend;
mod recent;

use std::{
    path::{Path, PathBuf},
    sync::Mutex,
    time::{SystemTime, UNIX_EPOCH},
};

use backend::{start_backend, BackendProcess};
use recent::{normalize_recents, RecentRepository, RecentRepositoryView};
use serde::Serialize;
use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem, Submenu},
    AppHandle, Manager, State, Url, WebviewWindow,
};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_store::StoreExt;

const RECENTS_KEY: &str = "recent_repositories";
const RECENTS_CAPACITY: usize = 10;
const OPEN_MENU_ID: &str = "open_repository";
const CLOSE_MENU_ID: &str = "close_repository";

struct DesktopState {
    backend: Mutex<Option<BackendProcess>>,
    switch_lock: tokio::sync::Mutex<()>,
    launcher_url: Url,
    last_error: Mutex<Option<String>>,
}

impl DesktopState {
    fn new(launcher_url: Url) -> Self {
        Self {
            backend: Mutex::new(None),
            switch_lock: tokio::sync::Mutex::new(()),
            launcher_url,
            last_error: Mutex::new(None),
        }
    }
}

impl Drop for DesktopState {
    fn drop(&mut self) {
        if let Ok(backend) = self.backend.get_mut() {
            if let Some(process) = backend.take() {
                if let Err(error) = process.kill() {
                    eprintln!("failed to stop Labcoat backend during desktop shutdown: {error}");
                }
            }
        }
    }
}

#[derive(Debug, Serialize)]
struct DesktopSnapshot {
    recent_repositories: Vec<RecentRepositoryView>,
    active_repository: Option<String>,
    backend_ready: bool,
    last_error: Option<String>,
}

#[derive(Debug, Serialize)]
struct OpenRepositoryResult {
    repository: String,
    url: String,
}

fn validate_repository(path: &Path) -> Result<PathBuf, String> {
    if !path.is_dir() {
        return Err(format!("Repository folder does not exist: {}", path.display()));
    }
    if !path.join("notes").is_dir() {
        return Err(format!(
            "This does not appear to be a Labcoat repository. Expected a notes/ directory inside {}",
            path.display()
        ));
    }
    path.canonicalize()
        .map_err(|error| format!("Could not resolve repository path {}: {error}", path.display()))
}

fn now_unix_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis()
        .try_into()
        .unwrap_or(u64::MAX)
}

fn load_recents(app: &AppHandle) -> Vec<RecentRepository> {
    let Ok(store) = app.store("settings.json") else {
        return Vec::new();
    };
    store
        .get(RECENTS_KEY)
        .and_then(|value| serde_json::from_value::<Vec<RecentRepository>>(value).ok())
        .map(|values| normalize_recents(values, RECENTS_CAPACITY))
        .unwrap_or_default()
}

fn record_recent(app: &AppHandle, path: &Path) -> Result<(), String> {
    let mut entries = load_recents(app);
    entries.push(RecentRepository {
        path: path.to_string_lossy().into_owned(),
        name: path
            .file_name()
            .map(|value| value.to_string_lossy().into_owned())
            .unwrap_or_else(|| path.to_string_lossy().into_owned()),
        last_opened_unix_ms: now_unix_ms(),
    });
    let entries = normalize_recents(entries, RECENTS_CAPACITY);
    let store = app.store("settings.json").map_err(|error| error.to_string())?;
    store.set(
        RECENTS_KEY,
        serde_json::to_value(entries).map_err(|error| error.to_string())?,
    );
    store.save().map_err(|error| error.to_string())
}

fn set_last_error(state: &DesktopState, value: Option<String>) {
    if let Ok(mut last_error) = state.last_error.lock() {
        *last_error = value;
    }
}

fn take_backend(state: &DesktopState) -> Result<Option<BackendProcess>, String> {
    state
        .backend
        .lock()
        .map_err(|_| "Desktop backend state lock is poisoned".to_string())
        .map(|mut backend| backend.take())
}

fn put_backend(state: &DesktopState, backend: BackendProcess) -> Result<(), String> {
    state
        .backend
        .lock()
        .map_err(|_| "Desktop backend state lock is poisoned".to_string())?
        .replace(backend);
    Ok(())
}

async fn ensure_backend(app: &AppHandle, state: &DesktopState) -> Result<BackendProcess, String> {
    if let Some(backend) = take_backend(state)? {
        return Ok(backend);
    }
    start_backend(app).await
}

#[tauri::command]
async fn prepare_backend(app: AppHandle, state: State<'_, DesktopState>) -> Result<(), String> {
    let _switch_guard = state.switch_lock.lock().await;
    if state
        .backend
        .lock()
        .map_err(|_| "Desktop backend state lock is poisoned".to_string())?
        .is_some()
    {
        return Ok(());
    }

    match start_backend(&app).await {
        Ok(backend) => {
            put_backend(&state, backend)?;
            set_last_error(&state, None);
            Ok(())
        }
        Err(error) => {
            set_last_error(&state, Some(error.clone()));
            Err(error)
        }
    }
}

async fn open_repository_impl(
    app: &AppHandle,
    window: &WebviewWindow,
    state: &DesktopState,
    requested_path: PathBuf,
) -> Result<OpenRepositoryResult, String> {
    let _switch_guard = state.switch_lock.lock().await;
    let repository = validate_repository(&requested_path)?;
    let mut backend = match ensure_backend(app, state).await {
        Ok(backend) => backend,
        Err(error) => {
            set_last_error(state, Some(error.clone()));
            return Err(error);
        }
    };

    let ready = match backend.open_repository(&repository).await {
        Ok(ready) => ready,
        Err(error) => {
            let message = error.message;
            if error.fatal {
                let _ = backend.kill();
            } else if let Err(lock_error) = put_backend(state, backend) {
                set_last_error(state, Some(lock_error.clone()));
                return Err(lock_error);
            }
            set_last_error(state, Some(message.clone()));
            return Err(message);
        }
    };

    let parsed_url = match Url::parse(&ready.url) {
        Ok(value) => value,
        Err(error) => {
            let message = format!("Backend returned an invalid local URL: {error}");
            let _ = put_backend(state, backend);
            set_last_error(state, Some(message.clone()));
            return Err(message);
        }
    };

    put_backend(state, backend)?;

    if let Err(error) = window.navigate(parsed_url) {
        let message = format!("Could not navigate Labcoat to the repository: {error}");
        set_last_error(state, Some(message.clone()));
        return Err(message);
    }

    if let Err(error) = record_recent(app, &repository) {
        eprintln!("failed to save recent repository: {error}");
    }
    set_last_error(state, None);

    Ok(OpenRepositoryResult {
        repository: repository.to_string_lossy().into_owned(),
        url: ready.url,
    })
}

#[tauri::command]
fn desktop_state(app: AppHandle, state: State<'_, DesktopState>) -> DesktopSnapshot {
    let (active_repository, backend_ready) = state
        .backend
        .lock()
        .ok()
        .map(|backend| {
            let repository = backend.as_ref().and_then(|process| {
                process
                    .repository
                    .as_ref()
                    .map(|path| path.to_string_lossy().into_owned())
            });
            (repository, backend.is_some())
        })
        .unwrap_or((None, false));
    let last_error = state.last_error.lock().ok().and_then(|value| value.clone());
    let recent_repositories = load_recents(&app)
        .into_iter()
        .map(RecentRepositoryView::from)
        .collect();
    DesktopSnapshot {
        recent_repositories,
        active_repository,
        backend_ready,
        last_error,
    }
}

#[tauri::command]
async fn choose_repository(app: AppHandle) -> Result<Option<String>, String> {
    let picked = app.dialog().file().blocking_pick_folder();
    picked
        .map(|path| {
            path.into_path()
                .map(|value| value.to_string_lossy().into_owned())
                .map_err(|error| error.to_string())
        })
        .transpose()
}

#[tauri::command]
async fn open_repository(
    app: AppHandle,
    window: WebviewWindow,
    state: State<'_, DesktopState>,
    path: String,
) -> Result<OpenRepositoryResult, String> {
    open_repository_impl(&app, &window, &state, PathBuf::from(path)).await
}

#[tauri::command]
async fn show_launcher(
    window: WebviewWindow,
    state: State<'_, DesktopState>,
) -> Result<(), String> {
    let _switch_guard = state.switch_lock.lock().await;
    window
        .navigate(state.launcher_url.clone())
        .map_err(|error| error.to_string())?;

    let Some(mut backend) = take_backend(&state)? else {
        set_last_error(&state, None);
        return Ok(());
    };

    match backend.close_repository().await {
        Ok(()) => {
            put_backend(&state, backend)?;
            set_last_error(&state, None);
            Ok(())
        }
        Err(error) => {
            let message = error.message;
            if error.fatal {
                let _ = backend.kill();
            } else {
                put_backend(&state, backend)?;
            }
            set_last_error(&state, Some(message.clone()));
            Err(message)
        }
    }
}

async fn choose_and_open(app: AppHandle) -> Result<(), String> {
    let picked = app.dialog().file().blocking_pick_folder();
    let Some(path) = picked else {
        return Ok(());
    };
    let path = path.into_path().map_err(|error| error.to_string())?;
    let window = app
        .get_webview_window("main")
        .ok_or_else(|| "Main Labcoat window is unavailable".to_string())?;
    let state = app.state::<DesktopState>();
    open_repository_impl(&app, &window, &state, path).await?;
    Ok(())
}

fn build_menu(app: &AppHandle) -> tauri::Result<Menu<tauri::Wry>> {
    let open = MenuItem::with_id(
        app,
        OPEN_MENU_ID,
        "Open Labcoat Repository…",
        true,
        Some("CmdOrCtrl+O"),
    )?;
    let close = MenuItem::with_id(
        app,
        CLOSE_MENU_ID,
        "Close Repository",
        true,
        None::<&str>,
    )?;
    let separator = PredefinedMenuItem::separator(app)?;
    let quit = PredefinedMenuItem::quit(app, None)?;
    let file = Submenu::with_items(app, "File", true, &[&open, &close, &separator, &quit])?;
    Menu::with_items(app, &[&file])
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_store::Builder::default().build())
        .menu(build_menu)
        .on_menu_event(|app, event| match event.id().as_ref() {
            OPEN_MENU_ID => {
                let app = app.clone();
                tauri::async_runtime::spawn(async move {
                    if let Err(error) = choose_and_open(app.clone()).await {
                        eprintln!("could not open Labcoat repository: {error}");
                        let state = app.state::<DesktopState>();
                        set_last_error(&state, Some(error));
                    }
                });
            }
            CLOSE_MENU_ID => {
                let app = app.clone();
                tauri::async_runtime::spawn(async move {
                    if let Some(window) = app.get_webview_window("main") {
                        let state = app.state::<DesktopState>();
                        if let Err(error) = show_launcher(window, state).await {
                            eprintln!("could not return to Labcoat launcher: {error}");
                        }
                    }
                });
            }
            _ => {}
        })
        .setup(|app| {
            let window = app
                .get_webview_window("main")
                .ok_or_else(|| {
                    std::io::Error::new(
                        std::io::ErrorKind::NotFound,
                        "Main Labcoat window was not created",
                    )
                })?;
            let launcher_url = window.url()?;
            app.manage(DesktopState::new(launcher_url));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            desktop_state,
            prepare_backend,
            choose_repository,
            open_repository,
            show_launcher
        ])
        .run(tauri::generate_context!())
        .expect("error while running Labcoat desktop application");
}
