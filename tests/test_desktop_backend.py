from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx


ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = ROOT / "examples" / "synthetic-repo"


def _env() -> dict[str, str]:
    env = os.environ.copy()
    current = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{ROOT / 'src'}{os.pathsep}{current}" if current else str(ROOT / "src")
    return env


def _start(repository: Path) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "labcoat.desktop_backend",
            str(repository),
            "--port",
            "0",
            "--poll-interval",
            "0.05",
            "--reload-debounce",
            "0.01",
        ],
        cwd=ROOT,
        env=_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_desktop_backend_emits_error_for_invalid_repository(tmp_path: Path):
    proc = _start(tmp_path)
    try:
        assert proc.stdout is not None
        line = proc.stdout.readline().strip()
        event = json.loads(line)
        assert event["event"] == "error"
        assert "notes" in event["message"].lower()
        assert proc.wait(timeout=5) != 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)


def test_desktop_backend_announces_bound_ephemeral_url_and_serves_health():
    proc = _start(SYNTHETIC)
    try:
        assert proc.stdout is not None
        line = proc.stdout.readline().strip()
        event = json.loads(line)
        assert event["event"] == "ready"
        assert event["repository"] == str(SYNTHETIC.resolve())
        assert event["url"].startswith("http://127.0.0.1:")
        assert not event["url"].endswith(":0")

        deadline = time.monotonic() + 5
        while True:
            try:
                response = httpx.get(f"{event['url']}/api/health", timeout=0.5)
                if response.status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() >= deadline:
                raise AssertionError("desktop backend never became healthy")
            time.sleep(0.05)

        payload = response.json()
        assert payload["ok"] is True
        assert payload["experiments"] == 14
        assert payload["live_reload"] is True
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
