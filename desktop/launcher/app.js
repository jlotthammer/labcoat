(() => {
  const invoke = window.__TAURI__.core.invoke;
  const openButton = document.getElementById("open-repository");
  const recentList = document.getElementById("recent-list");
  const recentCount = document.getElementById("recent-count");
  const empty = document.getElementById("no-recents");
  const clearAll = document.getElementById("clear-recents");
  const status = document.getElementById("status");
  const errorBox = document.getElementById("error");

  let busy = false;

  function setBusy(value, message = "") {
    busy = value;
    openButton.disabled = value;
    document.querySelectorAll(".recent-row").forEach((button) => {
      button.disabled = value || button.dataset.available !== "true";
    });
    status.textContent = message;
  }

  function showError(message) {
    errorBox.textContent = message || "Could not open this Labcoat repository.";
    errorBox.hidden = false;
  }

  function clearError() {
    errorBox.textContent = "";
    errorBox.hidden = true;
  }

  async function openPath(path, name) {
    if (busy) return;
    clearError();
    setBusy(true, `Opening ${name || path}…`);
    try {
      await invoke("open_repository", { path });
      // Rust navigates this WebView after the replacement backend is ready.
    } catch (error) {
      showError(String(error));
      setBusy(false, "");
    }
  }

  async function chooseAndOpen() {
    if (busy) return;
    clearError();
    setBusy(true, "Choose a repository folder…");
    try {
      const path = await invoke("choose_repository");
      if (!path) {
        setBusy(false, "");
        return;
      }
      await openPathAfterPicker(path);
    } catch (error) {
      showError(String(error));
      setBusy(false, "");
    }
  }

  async function openPathAfterPicker(path) {
    status.textContent = "Validating Labcoat notes and opening repository…";
    try {
      await invoke("open_repository", { path });
    } catch (error) {
      showError(String(error));
      setBusy(false, "");
    }
  }

  function renderRecents(repositories) {
    recentList.replaceChildren();
    recentCount.textContent = repositories.length ? String(repositories.length) : "";
    empty.hidden = repositories.length !== 0;
    recentList.hidden = repositories.length === 0;

    repositories.forEach((repository) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "recent-row";
      button.dataset.available = String(repository.available);
      button.disabled = !repository.available || busy;

      const copy = document.createElement("span");
      copy.className = "repo-copy";
      const name = document.createElement("span");
      name.className = "repo-name";
      name.textContent = repository.name;
      const path = document.createElement("span");
      path.className = "repo-path";
      path.textContent = repository.path;
      copy.append(name, path);

      const action = document.createElement("span");
      action.className = `repo-action${repository.available ? "" : " unavailable"}`;
      action.textContent = repository.available ? "Open →" : "Unavailable";

      button.append(copy, action);
      if (repository.available) {
        button.addEventListener("click", () => openPath(repository.path, repository.name));
      }

      const forget = document.createElement("button");
      forget.type = "button";
      forget.className = "repo-forget";
      forget.title = `Remove ${repository.name} from recents`;
      forget.setAttribute("aria-label", `Remove ${repository.name} from recents`);
      forget.textContent = "×";
      forget.disabled = busy;
      forget.addEventListener("click", async () => {
        clearError();
        try {
          const state = await invoke("forget_repository", { path: repository.path });
          renderRecents(state.recent_repositories || []);
        } catch (problem) {
          showError(String(problem));
        }
      });

      // Row and remove control are siblings: a <button> inside a <button> is
      // invalid markup and the inner click would never fire.
      const row = document.createElement("div");
      row.className = "recent-row-wrap";
      row.append(button, forget);
      recentList.append(row);
    });

    clearAll.hidden = repositories.length === 0;
    clearAll.disabled = busy;
  }

  clearAll.addEventListener("click", async () => {
    clearError();
    try {
      const state = await invoke("clear_recent_repositories");
      renderRecents(state.recent_repositories || []);
    } catch (problem) {
      showError(String(problem));
    }
  });

  async function initialize() {
    clearError();
    try {
      const state = await invoke("desktop_state");
      renderRecents(state.recent_repositories || []);

      // Acting on the preference is what makes the menu toggle mean something.
      // Guarded on backend_ready and availability so a stale or unreachable
      // path leaves the user at the launcher instead of a failed auto-open.
      if (state.reopen_last_repository && !state.active_repository) {
        const target = (state.recent_repositories || []).find((repo) => repo.available);
        if (target) {
          openPath(target.path, target.name);
          return;
        }
      }
      if (state.last_error) showError(state.last_error);
      if (!state.backend_ready) {
        status.textContent = "Preparing Labcoat…";
        invoke("prepare_backend")
          .then(() => { if (!busy) status.textContent = ""; })
          .catch((error) => { if (!busy) showError(String(error)); });
      }
    } catch (error) {
      showError(`Could not initialize Labcoat: ${error}`);
    }
  }

  openButton.addEventListener("click", chooseAndOpen);
  initialize();
})();
