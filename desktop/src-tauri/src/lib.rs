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
    menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem, Submenu},
    AppHandle, Manager, State, Url, WebviewWindow,
};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_store::StoreExt;

const RECENTS_KEY: &str = "recent_repositories";
const CLEAR_RECENTS_MENU_ID: &str = "clear_recents";
const SETTINGS_STORE: &str = "settings.json";

/// Menu-backed preferences. The Tauri store owns them because two of them are
/// needed before any backend exists, so the backend cannot be the source of
/// truth. Values reach the UI by being passed to the backend at spawn.
const EDITOR_KEY: &str = "editor";
const THEME_KEY: &str = "theme";
const REOPEN_KEY: &str = "reopen_last_repository";
const RELOAD_KEY: &str = "reload_profile";

const EDITORS: [(&str, &str); 2] = [("vscode", "Visual Studio Code"), ("cursor", "Cursor")];
const THEMES: [(&str, &str); 3] = [("system", "Match System"), ("light", "Light"), ("dark", "Dark")];
const RELOAD_PROFILES: [(&str, &str); 3] = [
    ("responsive", "Responsive"),
    ("balanced", "Balanced"),
    ("network", "Network-friendly"),
];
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
    reopen_last_repository: bool,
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

pub fn setting(app: &AppHandle, key: &str, fallback: &str) -> String {
    app.store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(key))
        .and_then(|value| value.as_str().map(str::to_owned))
        .unwrap_or_else(|| fallback.to_owned())
}

pub fn setting_bool(app: &AppHandle, key: &str, fallback: bool) -> bool {
    app.store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(key))
        .and_then(|value| value.as_bool())
        .unwrap_or(fallback)
}

fn write_setting(app: &AppHandle, key: &str, value: serde_json::Value) {
    match app.store(SETTINGS_STORE) {
        Ok(store) => {
            store.set(key, value);
            if let Err(error) = store.save() {
                eprintln!("could not persist {key}: {error}");
            }
        }
        Err(error) => eprintln!("could not open settings store: {error}"),
    }
}

fn clear_recents_impl(app: &AppHandle) -> Result<(), String> {
    let store = app.store(SETTINGS_STORE).map_err(|error| error.to_string())?;
    store.set(RECENTS_KEY, serde_json::Value::Array(Vec::new()));
    store.save().map_err(|error| error.to_string())
}

fn forget_recent(app: &AppHandle, path: &str) -> Result<(), String> {
    let remaining: Vec<RecentRepository> = load_recents(app)
        .into_iter()
        .filter(|entry| entry.path != path)
        .collect();
    let store = app.store(SETTINGS_STORE).map_err(|error| error.to_string())?;
    store.set(
        RECENTS_KEY,
        serde_json::to_value(remaining).map_err(|error| error.to_string())?,
    );
    store.save().map_err(|error| error.to_string())
}

fn load_recents(app: &AppHandle) -> Vec<RecentRepository> {
    let Ok(store) = app.store(SETTINGS_STORE) else {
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
    let store = app.store(SETTINGS_STORE).map_err(|error| error.to_string())?;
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

fn reload_profile(app: &AppHandle) -> String {
    setting(app, RELOAD_KEY, "balanced")
}

async fn ensure_backend(app: &AppHandle, state: &DesktopState) -> Result<BackendProcess, String> {
    if let Some(backend) = take_backend(state)? {
        return Ok(backend);
    }
    start_backend(app, &reload_profile(app)).await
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

    match start_backend(&app, &reload_profile(&app)).await {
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

    // Editor and appearance only affect the served UI, and the main window runs
    // on the backend's origin where Tauri IPC is unavailable. Passing them as
    // query parameters on the URL we already navigate to avoids threading them
    // through create_app and every backend call site.
    let ready_url = {
        let editor = setting(app, EDITOR_KEY, "vscode");
        let theme = setting(app, THEME_KEY, "system");
        match Url::parse_with_params(&ready.url, &[("editor", editor.as_str()), ("theme", theme.as_str())]) {
            Ok(url) => url.to_string(),
            Err(_) => ready.url.clone(),
        }
    };
    let parsed_url = match Url::parse(&ready_url) {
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
        reopen_last_repository: setting_bool(&app, REOPEN_KEY, false),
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

fn radio_group(
    app: &AppHandle,
    prefix: &str,
    options: &[(&str, &str)],
    current: &str,
) -> tauri::Result<Vec<CheckMenuItem<tauri::Wry>>> {
    options
        .iter()
        .map(|(value, label)| {
            CheckMenuItem::with_id(
                app,
                format!("{prefix}:{value}"),
                *label,
                true,
                *value == current,
                None::<&str>,
            )
        })
        .collect()
}

/// Menu state, read from the store only where that is safe.
///
/// `Builder::menu` runs before plugin state is managed, so reading the store
/// there panics ("state() called before manage()"). The menu is therefore built
/// from defaults first and refreshed from the store in `setup`.
struct MenuPrefs {
    editor: String,
    theme: String,
    reload: String,
    reopen: bool,
}

impl MenuPrefs {
    fn defaults() -> Self {
        Self {
            editor: "vscode".into(),
            theme: "system".into(),
            reload: "balanced".into(),
            reopen: false,
        }
    }

    fn from_store(app: &AppHandle) -> Self {
        Self {
            editor: setting(app, EDITOR_KEY, "vscode"),
            theme: setting(app, THEME_KEY, "system"),
            reload: setting(app, RELOAD_KEY, "balanced"),
            reopen: setting_bool(app, REOPEN_KEY, false),
        }
    }
}

fn refresh_menu(app: &AppHandle) {
    match build_menu(app, &MenuPrefs::from_store(app)) {
        Ok(menu) => {
            if let Err(error) = app.set_menu(menu) {
                eprintln!("could not refresh the Labcoat menu: {error}");
            }
        }
        Err(error) => eprintln!("could not rebuild the Labcoat menu: {error}"),
    }
}

#[tauri::command]
fn forget_repository(
    app: AppHandle,
    state: State<'_, DesktopState>,
    path: String,
) -> Result<DesktopSnapshot, String> {
    forget_recent(&app, &path)?;
    Ok(desktop_state(app, state))
}

#[tauri::command]
fn clear_recent_repositories(
    app: AppHandle,
    state: State<'_, DesktopState>,
) -> Result<DesktopSnapshot, String> {
    clear_recents_impl(&app)?;
    Ok(desktop_state(app, state))
}

fn build_menu(app: &AppHandle, prefs: &MenuPrefs) -> tauri::Result<Menu<tauri::Wry>> {
    let open = MenuItem::with_id(
        app,
        OPEN_MENU_ID,
        "Open Labcoat Repository…",
        true,
        Some("CmdOrCtrl+O"),
    )?;
    let close = MenuItem::with_id(app, CLOSE_MENU_ID, "Close Repository", true, None::<&str>)?;
    let clear_recents = MenuItem::with_id(
        app,
        CLEAR_RECENTS_MENU_ID,
        "Clear Recent Repositories",
        true,
        None::<&str>,
    )?;

    // macOS puts the application menu first; without it there is no About or
    // Hide, and without an Edit menu the webview gets no Cmd+C/V at all.
    let app_menu = Submenu::with_items(
        app,
        "Labcoat",
        true,
        &[
            &PredefinedMenuItem::about(app, None, None)?,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::hide(app, None)?,
            &PredefinedMenuItem::hide_others(app, None)?,
            &PredefinedMenuItem::show_all(app, None)?,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::quit(app, None)?,
        ],
    )?;

    let file = Submenu::with_items(
        app,
        "File",
        true,
        &[
            &open,
            &close,
            &PredefinedMenuItem::separator(app)?,
            &clear_recents,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::close_window(app, None)?,
        ],
    )?;

    let edit = Submenu::with_items(
        app,
        "Edit",
        true,
        &[
            &PredefinedMenuItem::undo(app, None)?,
            &PredefinedMenuItem::redo(app, None)?,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::cut(app, None)?,
            &PredefinedMenuItem::copy(app, None)?,
            &PredefinedMenuItem::paste(app, None)?,
            &PredefinedMenuItem::select_all(app, None)?,
        ],
    )?;

    let editors = radio_group(app, EDITOR_KEY, &EDITORS, &prefs.editor)?;
    let themes = radio_group(app, THEME_KEY, &THEMES, &prefs.theme)?;
    let reloads = radio_group(app, RELOAD_KEY, &RELOAD_PROFILES, &prefs.reload)?;
    let reopen = CheckMenuItem::with_id(
        app,
        REOPEN_KEY,
        "Reopen Last Repository on Launch",
        true,
        prefs.reopen,
        None::<&str>,
    )?;

    let editor_menu = Submenu::with_items(
        app,
        "Open Code In",
        true,
        &editors.iter().map(|item| item as &dyn tauri::menu::IsMenuItem<tauri::Wry>).collect::<Vec<_>>(),
    )?;
    let theme_menu = Submenu::with_items(
        app,
        "Appearance",
        true,
        &themes.iter().map(|item| item as &dyn tauri::menu::IsMenuItem<tauri::Wry>).collect::<Vec<_>>(),
    )?;
    let reload_menu = Submenu::with_items(
        app,
        "Live Reload",
        true,
        &reloads.iter().map(|item| item as &dyn tauri::menu::IsMenuItem<tauri::Wry>).collect::<Vec<_>>(),
    )?;

    // Appearance and editor choice reach the UI through the backend's spawn
    // arguments, so they take effect the next time a repository is opened.
    let settings = Submenu::with_items(
        app,
        "Settings",
        true,
        &[&editor_menu, &theme_menu, &reload_menu, &PredefinedMenuItem::separator(app)?, &reopen],
    )?;

    let view = Submenu::with_items(
        app,
        "Window",
        true,
        &[
            &PredefinedMenuItem::minimize(app, None)?,
            &PredefinedMenuItem::maximize(app, None)?,
            &PredefinedMenuItem::separator(app)?,
            &PredefinedMenuItem::fullscreen(app, None)?,
        ],
    )?;

    Menu::with_items(app, &[&app_menu, &file, &edit, &settings, &view])
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_store::Builder::default().build())
        .menu(|app| build_menu(app, &MenuPrefs::defaults()))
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
            CLEAR_RECENTS_MENU_ID => {
                if let Err(error) = clear_recents_impl(app) {
                    eprintln!("could not clear recent repositories: {error}");
                }
            }
            REOPEN_KEY => {
                let next = !setting_bool(app, REOPEN_KEY, false);
                write_setting(app, REOPEN_KEY, serde_json::Value::Bool(next));
                refresh_menu(app);
            }
            other => {
                // Radio groups are encoded as "<key>:<value>" so one arm serves
                // every preference group instead of one arm per option.
                if let Some((key, value)) = other.split_once(':') {
                    if [EDITOR_KEY, THEME_KEY, RELOAD_KEY].contains(&key) {
                        write_setting(app, key, serde_json::Value::String(value.to_owned()));
                        refresh_menu(app);
                    }
                }
            }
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
            // Plugin state exists by now, so the persisted preferences can be
            // read and the menu's checkmarks made truthful.
            refresh_menu(&app.handle().clone());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            desktop_state,
            prepare_backend,
            choose_repository,
            open_repository,
            show_launcher,
            forget_repository,
            clear_recent_repositories
        ])
        .run(tauri::generate_context!())
        .expect("error while running Labcoat desktop application");
}
