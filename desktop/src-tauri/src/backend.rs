use std::{
    ffi::OsString,
    path::{Path, PathBuf},
    sync::atomic::{AtomicU64, Ordering},
    time::Duration,
};

use serde::Deserialize;
use serde_json::json;
use tauri::{async_runtime::Receiver, AppHandle};
use tauri_plugin_shell::{
    process::{CommandChild, CommandEvent},
    ShellExt,
};

const READY_TIMEOUT: Duration = Duration::from_secs(20);
static REQUEST_COUNTER: AtomicU64 = AtomicU64::new(1);

#[derive(Debug, Deserialize, PartialEq, Eq)]
#[serde(tag = "event", rename_all = "kebab-case")]
pub enum BackendEvent {
    HostReady,
    RepositoryReady {
        request_id: String,
        url: String,
        repository: String,
    },
    RepositoryError {
        request_id: String,
        message: String,
    },
    RepositoryClosed {
        request_id: String,
    },
    CommandError {
        request_id: String,
        message: String,
    },
}

#[derive(Debug)]
pub struct BackendRequestError {
    pub message: String,
    pub fatal: bool,
}

impl BackendRequestError {
    fn rejected(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
            fatal: false,
        }
    }

    fn fatal(message: impl Into<String>) -> Self {
        Self {
            message: message.into(),
            fatal: true,
        }
    }
}

#[derive(Debug)]
pub struct RepositoryReady {
    pub url: String,
    pub repository: PathBuf,
}

#[derive(Debug)]
pub struct BackendProcess {
    child: CommandChild,
    rx: Receiver<CommandEvent>,
    pub repository: Option<PathBuf>,
}

impl BackendProcess {
    pub fn kill(self) -> Result<(), String> {
        self.child.kill().map_err(|error| error.to_string())
    }

    fn write_command(&mut self, payload: serde_json::Value) -> Result<(), BackendRequestError> {
        let mut bytes = serde_json::to_vec(&payload)
            .map_err(|error| BackendRequestError::fatal(error.to_string()))?;
        bytes.push(b'\n');
        self.child
            .write(&bytes)
            .map_err(|error| BackendRequestError::fatal(format!("failed to write to Labcoat backend: {error}")))
    }

    pub async fn open_repository(
        &mut self,
        repository: &Path,
        profile: &str,
    ) -> Result<RepositoryReady, BackendRequestError> {
        let request_id = REQUEST_COUNTER.fetch_add(1, Ordering::Relaxed).to_string();
        self.write_command(open_command(&request_id, repository, profile))?;

        let result = tokio::time::timeout(READY_TIMEOUT, async {
            let mut stderr = String::new();
            loop {
                match self.rx.recv().await {
                    Some(CommandEvent::Stdout(line)) => {
                        let event = parse_backend_event(&line)
                            .map_err(BackendRequestError::fatal)?;
                        match event {
                            BackendEvent::RepositoryReady {
                                request_id: returned,
                                url,
                                repository: reported,
                            } if returned == request_id => {
                                let reported_path = PathBuf::from(reported);
                                if reported_path != repository {
                                    return Err(BackendRequestError::fatal(format!(
                                        "Labcoat backend reported a different repository: expected {}, got {}",
                                        repository.display(),
                                        reported_path.display()
                                    )));
                                }
                                return Ok(RepositoryReady {
                                    url,
                                    repository: reported_path,
                                });
                            }
                            BackendEvent::RepositoryError {
                                request_id: returned,
                                message,
                            } if returned == request_id => {
                                return Err(BackendRequestError::rejected(message));
                            }
                            BackendEvent::CommandError {
                                request_id: returned,
                                message,
                            } if returned.is_empty() || returned == request_id => {
                                return Err(BackendRequestError::rejected(message));
                            }
                            _ => {}
                        }
                    }
                    Some(CommandEvent::Stderr(line)) => {
                        let text = String::from_utf8_lossy(&line);
                        eprintln!("[labcoat-backend] {text}");
                        if stderr.len() < 16_384 {
                            stderr.push_str(&text);
                            if !text.ends_with('\n') {
                                stderr.push('\n');
                            }
                        }
                    }
                    Some(CommandEvent::Error(message)) => {
                        return Err(BackendRequestError::fatal(with_stderr(message, &stderr)));
                    }
                    Some(CommandEvent::Terminated(payload)) => {
                        return Err(BackendRequestError::fatal(with_stderr(
                            format!(
                                "Labcoat backend terminated (code: {:?}, signal: {:?})",
                                payload.code, payload.signal
                            ),
                            &stderr,
                        )));
                    }
                    None => {
                        return Err(BackendRequestError::fatal(with_stderr(
                            "Labcoat backend closed its event stream",
                            &stderr,
                        )));
                    }
                    _ => {}
                }
            }
        })
        .await;

        match result {
            Ok(Ok(ready)) => {
                self.repository = Some(ready.repository.clone());
                Ok(ready)
            }
            Ok(Err(error)) => Err(error),
            Err(_) => Err(BackendRequestError::fatal(format!(
                "Labcoat repository did not become ready within {} seconds",
                READY_TIMEOUT.as_secs()
            ))),
        }
    }

    pub async fn close_repository(&mut self) -> Result<(), BackendRequestError> {
        if self.repository.is_none() {
            return Ok(());
        }
        let request_id = REQUEST_COUNTER.fetch_add(1, Ordering::Relaxed).to_string();
        self.write_command(json!({"command": "close", "request_id": request_id}))?;

        let result = tokio::time::timeout(READY_TIMEOUT, async {
            loop {
                match self.rx.recv().await {
                    Some(CommandEvent::Stdout(line)) => match parse_backend_event(&line)
                        .map_err(BackendRequestError::fatal)?
                    {
                        BackendEvent::RepositoryClosed { request_id: returned }
                            if returned == request_id => return Ok(()),
                        BackendEvent::CommandError {
                            request_id: returned,
                            message,
                        } if returned.is_empty() || returned == request_id => {
                            return Err(BackendRequestError::rejected(message));
                        }
                        _ => {}
                    },
                    Some(CommandEvent::Stderr(line)) => {
                        eprintln!("[labcoat-backend] {}", String::from_utf8_lossy(&line));
                    }
                    Some(CommandEvent::Error(message)) => {
                        return Err(BackendRequestError::fatal(message));
                    }
                    Some(CommandEvent::Terminated(payload)) => {
                        return Err(BackendRequestError::fatal(format!(
                            "Labcoat backend terminated (code: {:?}, signal: {:?})",
                            payload.code, payload.signal
                        )));
                    }
                    None => return Err(BackendRequestError::fatal("Labcoat backend event stream closed")),
                    _ => {}
                }
            }
        })
        .await;

        match result {
            Ok(Ok(())) => {
                self.repository = None;
                Ok(())
            }
            Ok(Err(error)) => Err(error),
            Err(_) => Err(BackendRequestError::fatal("Labcoat backend close timed out")),
        }
    }
}

pub fn parse_backend_event(bytes: &[u8]) -> Result<BackendEvent, String> {
    let line = std::str::from_utf8(bytes).map_err(|error| error.to_string())?;
    serde_json::from_str(line.trim()).map_err(|error| format!("invalid backend control event: {error}"))
}

fn with_stderr(message: impl Into<String>, stderr: &str) -> String {
    let message = message.into();
    let stderr = stderr.trim();
    if stderr.is_empty() {
        message
    } else {
        format!("{message}\n\nBackend stderr:\n{stderr}")
    }
}

/// Poll interval and debounce for a named profile.
pub fn reload_timings(profile: &str) -> (f64, f64) {
    match profile {
        "responsive" => (0.15, 0.06),
        "network" => (1.5, 0.4),
        _ => (0.35, 0.12),
    }
}

/// The `open` payload. Timings travel per repository rather than as spawn
/// arguments: the host process is started once and reused for the app's whole
/// lifetime, so a spawn argument froze the preference at first launch and the
/// menu appeared to do nothing. Each repository server is built per `open`,
/// which is the scope where the choice is actually still open.
fn open_command(request_id: &str, repository: &Path, profile: &str) -> serde_json::Value {
    let (poll, debounce) = reload_timings(profile);
    json!({
        "command": "open",
        "request_id": request_id,
        "repository": repository.to_string_lossy(),
        "poll_interval": poll,
        "reload_debounce": debounce,
    })
}

fn desktop_args() -> Vec<OsString> {
    // No --port: the host binds an ephemeral port per repository and reports it.
    // No timings: they belong to each repository server, not to the host.
    vec![OsString::from("--host"), OsString::from("127.0.0.1")]
}

fn development_args() -> Vec<OsString> {
    let mut args = vec![
        OsString::from("run"),
        OsString::from("--no-sync"),
        OsString::from("python"),
        OsString::from("-m"),
        OsString::from("labcoat.desktop_backend"),
    ];
    args.extend(desktop_args());
    args
}

pub async fn start_backend(app: &AppHandle) -> Result<BackendProcess, String> {
    let dev_mode = std::env::var_os("LABCOAT_DESKTOP_DEV_BACKEND").is_some();

    let (mut rx, child) = if dev_mode {
        let project_root = std::env::var_os("LABCOAT_DESKTOP_PROJECT_ROOT")
            .map(PathBuf::from)
            .ok_or_else(|| {
                "LABCOAT_DESKTOP_PROJECT_ROOT is required in desktop development mode".to_string()
            })?;
        let uv = std::env::var_os("LABCOAT_DESKTOP_UV").unwrap_or_else(|| OsString::from("uv"));
        app.shell()
            .command(uv)
            .args(development_args())
            .current_dir(project_root)
            .spawn()
            .map_err(|error| format!("failed to start development Labcoat backend: {error}"))?
    } else {
        app.shell()
            .sidecar("labcoat-backend")
            .map_err(|error| format!("failed to resolve bundled Labcoat backend: {error}"))?
            .args(desktop_args())
            .spawn()
            .map_err(|error| format!("failed to start bundled Labcoat backend: {error}"))?
    };

    let ready = tokio::time::timeout(READY_TIMEOUT, async {
        let mut startup_stderr = String::new();
        loop {
            match rx.recv().await {
                Some(CommandEvent::Stdout(line)) => {
                    if parse_backend_event(&line)? == BackendEvent::HostReady {
                        return Ok::<_, String>(());
                    }
                }
                Some(CommandEvent::Stderr(line)) => {
                    let text = String::from_utf8_lossy(&line);
                    eprintln!("[labcoat-backend] {text}");
                    if startup_stderr.len() < 16_384 {
                        startup_stderr.push_str(&text);
                        if !text.ends_with('\n') {
                            startup_stderr.push('\n');
                        }
                    }
                }
                Some(CommandEvent::Error(message)) => {
                    return Err(with_stderr(message, &startup_stderr));
                }
                Some(CommandEvent::Terminated(payload)) => {
                    return Err(with_stderr(
                        format!(
                            "Labcoat backend terminated before host readiness (code: {:?}, signal: {:?})",
                            payload.code, payload.signal
                        ),
                        &startup_stderr,
                    ));
                }
                None => {
                    return Err(with_stderr(
                        "Labcoat backend closed its event stream before host readiness",
                        &startup_stderr,
                    ));
                }
                _ => {}
            }
        }
    })
    .await;

    match ready {
        Ok(Ok(())) => Ok(BackendProcess {
            child,
            rx,
            repository: None,
        }),
        Ok(Err(error)) => {
            let _ = child.kill();
            Err(error)
        }
        Err(_) => {
            let _ = child.kill();
            Err(format!(
                "Labcoat backend did not warm up within {} seconds",
                READY_TIMEOUT.as_secs()
            ))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_host_ready_handshake() {
        assert_eq!(
            parse_backend_event(br#"{"event":"host-ready"}"#).unwrap(),
            BackendEvent::HostReady
        );
    }

    #[test]
    fn parses_repository_ready_handshake() {
        let event = parse_backend_event(
            br#"{"event":"repository-ready","request_id":"7","url":"http://127.0.0.1:4567","repository":"/tmp/repo"}"#,
        )
        .unwrap();
        assert_eq!(
            event,
            BackendEvent::RepositoryReady {
                request_id: "7".into(),
                url: "http://127.0.0.1:4567".into(),
                repository: "/tmp/repo".into()
            }
        );
    }

    #[test]
    fn parses_repository_error_handshake() {
        let event = parse_backend_event(
            br#"{"event":"repository-error","request_id":"8","message":"bad notes"}"#,
        )
        .unwrap();
        assert_eq!(
            event,
            BackendEvent::RepositoryError {
                request_id: "8".into(),
                message: "bad notes".into()
            }
        );
    }

    #[test]
    fn rejects_non_json_stdout() {
        assert!(parse_backend_event(b"ordinary log text").is_err());
    }

    #[test]
    fn the_chosen_reload_profile_reaches_every_open() {
        // It reached nothing: desktop_args() hardcoded "balanced". Then it
        // reached only the first spawn, which outlives every later choice.
        for (profile, poll, debounce) in [
            ("responsive", 0.15, 0.06),
            ("balanced", 0.35, 0.12),
            ("network", 1.5, 0.4),
        ] {
            let payload = open_command("1", Path::new("/tmp/repo"), profile);
            assert_eq!(payload["poll_interval"], poll);
            assert_eq!(payload["reload_debounce"], debounce);
        }
    }

    #[test]
    fn an_unknown_profile_falls_back_to_balanced() {
        let payload = open_command("1", Path::new("/tmp/repo"), "nonsense");
        assert_eq!(payload["poll_interval"], 0.35);
    }

    #[test]
    fn open_carries_the_request_id_and_repository() {
        let payload = open_command("7", Path::new("/tmp/repo"), "balanced");
        assert_eq!(payload["command"], "open");
        assert_eq!(payload["request_id"], "7");
        assert_eq!(payload["repository"], "/tmp/repo");
    }

    #[test]
    fn the_host_gets_no_port_and_no_timings() {
        // Port is the host's to choose; timings are each repository's.
        let args = desktop_args();
        for flag in ["--port", "--poll-interval", "--reload-debounce"] {
            assert!(!args.iter().any(|a| a == flag), "{flag} should not be a spawn argument");
        }
    }
}
