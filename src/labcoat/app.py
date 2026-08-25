from __future__ import annotations

import asyncio
import re
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Aliased: `from __future__ import annotations` already binds the bare name.
from . import annotations as annotations_module
from .live import LabcoatEvent, LiveLabcoat
from .models import is_uri


STATIC_DIR = Path(__file__).parent / "static"


class AnnotationInput(BaseModel):
    body: str = Field(min_length=1)
    scope: str = ""


# Definition forms across the languages Labcoat repositories actually contain.
# Line numbers are deliberately not stored in notes because they drift, so the
# symbol is resolved to a line at click time instead.
_DEFINITION = (
    r"^\s*(?:async\s+)?(?:def|class|fn|function|struct|enum|interface|type)\s+{name}\b",
    r"^\s*(?:export\s+)?(?:const|let|var)\s+{name}\b",
    r"^\s*{name}\s*\(\s*\)\s*\{{",
)


def find_symbol_line(path: Path, symbol: str) -> int | None:
    """First line defining `symbol`, or None when it cannot be located."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    patterns = [re.compile(p.format(name=re.escape(symbol))) for p in _DEFINITION]
    for number, line in enumerate(text.splitlines(), start=1):
        if any(pattern.match(line) for pattern in patterns):
            return number
    return None


def create_app(
    repository_root: Path | str,
    *,
    poll_interval: float = 0.35,
    reload_debounce: float = 0.12,
) -> FastAPI:
    live = LiveLabcoat(
        repository_root,
        poll_interval=poll_interval,
        reload_debounce=reload_debounce,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await live.start()
        try:
            yield
        finally:
            await live.stop()

    app = FastAPI(title="Labcoat", version="0.8.8", lifespan=lifespan)
    app.state.live = live

    def store():
        return live.store

    @app.get("/api/health")
    def health():
        current = store()
        return {
            "ok": True,
            "repository_root": str(current.repository_root),
            "experiments": len(current.experiments),
            "warnings": [],
            "warnings_deferred": True,
            "revision": live.revision,
            "reload_error": live.reload_error,
            "live_reload": True,
        }

    @app.get("/api/events")
    async def events(request: Request):
        queue = live.subscribe()

        async def stream():
            try:
                yield LabcoatEvent(
                    "labcoat-ready",
                    {
                        "revision": live.revision,
                        "experiments": len(store().experiments),
                        "reload_error": live.reload_error,
                    },
                ).sse()
                while True:
                    if await request.is_disconnected():
                        return
                    try:
                        event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    except TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    yield event.sse()
            finally:
                live.unsubscribe(queue)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/graph")
    def graph():
        return store().graph().model_dump(mode="json")

    @app.get("/api/experiments")
    def experiments():
        return [
            note.model_dump(mode="json", by_alias=True)
            for note in store().experiments
        ]

    @app.get("/api/experiments/{experiment_id}")
    def experiment(experiment_id: str):
        current = store()
        note = current.by_id.get(experiment_id)
        if note is None:
            raise HTTPException(status_code=404, detail="Experiment not found")
        payload = note.model_dump(mode="json", by_alias=True)
        payload["children"] = current.children[experiment_id]
        payload["depth"] = current.depth[experiment_id]
        return payload

    @app.get("/api/files")
    def files():
        return {
            path: [item.model_dump(mode="json") for item in items]
            for path, items in store().files.items()
        }

    @app.get("/api/directions")
    def directions():
        return store().directions

    @app.get("/api/export")
    def export():
        # Initial UI bootstrap intentionally skips filesystem existence warnings.
        # Missing code/artifact references are advisory and can be expensive on
        # networked repositories; structural note/lineage validation already ran.
        return store().export(include_derived=False).model_dump(mode="json", by_alias=True)

    @app.get("/api/warnings")
    def warnings():
        return {"warnings": store().warnings}

    @app.get("/api/preregistration")
    def preregistration():
        # Deferred like warnings: it walks git history, and the answer is a mark
        # on the note rather than anything the first paint needs.
        return {"preregistration": store().preregistration}

    @app.get("/api/source-link")
    def source_link(path: str, editor: str = "vscode"):
        current = store()
        candidate = (current.repository_root / path).resolve()
        try:
            candidate.relative_to(current.repository_root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Path escapes repository") from exc
        if editor not in {"vscode", "cursor"}:
            raise HTTPException(status_code=400, detail="Unsupported editor")
        scheme = "vscode" if editor == "vscode" else "cursor"
        return {"url": f"{scheme}://file/{quote(str(candidate))}"}

    @app.post("/api/open-in-editor")
    def open_in_editor(path: str, editor: str = "vscode", symbol: str | None = None):
        """Hand a repository path to the OS so the editor opens it.

        The frontend used to navigate to a vscode:// URL itself, which works in a
        browser but not in the desktop shell: the main window runs on this
        server's origin, so it has no Tauri IPC, and the webview drops an
        unhandled scheme. Doing it here works in both, with no shell plugin.

        Only a path is accepted, never a URL -- the scheme is constructed from a
        validated repo-relative path, so this cannot be used to launch arbitrary
        handlers.
        """
        current = store()
        if editor not in {"vscode", "cursor"}:
            raise HTTPException(status_code=400, detail="Unsupported editor")
        if is_uri(path):
            raise HTTPException(status_code=400, detail="Expected a repository path, not a URI")
        candidate = (current.repository_root / path).resolve()
        try:
            candidate.relative_to(current.repository_root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Path escapes repository") from exc
        if not candidate.exists():
            raise HTTPException(status_code=404, detail="Path not found")

        target = quote(str(candidate))
        if symbol and candidate.is_file():
            line = find_symbol_line(candidate, symbol)
            # Column 1 keeps the editor from guessing; a missing symbol falls
            # back to opening the file rather than jumping somewhere wrong.
            if line is not None:
                target = f"{target}:{line}:1"
        url = f"{editor}://file/{target}"
        opener = {"darwin": ["open"], "win32": ["cmd", "/c", "start", ""]}.get(
            sys.platform, ["xdg-open"]
        )
        try:
            finished = subprocess.run([*opener, url], capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError) as exc:
            raise HTTPException(status_code=500, detail=f"could not launch editor: {exc}") from exc
        if finished.returncode != 0:
            detail = (finished.stderr or finished.stdout).strip() or f"exit {finished.returncode}"
            raise HTTPException(status_code=502, detail=f"editor did not open: {detail}")
        return {"opened": url}

    @app.get("/api/file")
    def repository_file(path: str):
        current = store()
        if is_uri(path):
            raise HTTPException(
                status_code=400,
                detail="External artifact URIs are references, not repository files",
            )
        candidate = (current.repository_root / path).resolve()
        try:
            candidate.relative_to(current.repository_root)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Path escapes repository") from exc
        # The schema tells authors to record a containing directory rather than
        # enumerating shards, so directories must be browsable, not 404.
        if candidate.is_dir():
            entries = sorted(
                (
                    {
                        "name": child.name,
                        "path": str(child.relative_to(current.repository_root)),
                        "is_dir": child.is_dir(),
                        "bytes": child.stat().st_size if child.is_file() else None,
                    }
                    for child in candidate.iterdir()
                ),
                key=lambda item: (not item["is_dir"], item["name"]),
            )
            return {"kind": "directory", "path": path, "entries": entries}
        if not candidate.is_file():
            raise HTTPException(status_code=404, detail="File not found")
        return FileResponse(candidate)

    def _known_experiment(experiment_id: str):
        """Annotations attach to real experiments only.

        This also keeps the write surface closed: an id that is not a loaded note
        can never become a file name.
        """
        note = store().by_id.get(experiment_id)
        if note is None:
            raise HTTPException(status_code=404, detail="Experiment not found")
        return note

    @app.get("/api/annotations/{experiment_id}")
    def annotations_for(experiment_id: str):
        _known_experiment(experiment_id)
        root = store().repository_root
        return annotations_module.read_experiment(root, experiment_id).as_payload()

    @app.post("/api/annotations/{experiment_id}")
    def add_annotation(experiment_id: str, payload: AnnotationInput):
        _known_experiment(experiment_id)
        root = store().repository_root
        try:
            annotations_module.append_annotation(
                root, experiment_id, payload.body, payload.scope
            )
        except annotations_module.AnnotationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        # Read back rather than echoing the input: the file is the source of
        # truth, and the caller needs the derived open/resolved split anyway.
        return annotations_module.read_experiment(root, experiment_id).as_payload()

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    return app
