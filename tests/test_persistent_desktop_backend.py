from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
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


def _start_host() -> subprocess.Popen[str]:
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "labcoat.desktop_backend",
            "--host",
            "127.0.0.1",
            "--poll-interval",
            "0.05",
            "--reload-debounce",
            "0.01",
        ],
        cwd=ROOT,
        env=_env(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )


def _event(proc: subprocess.Popen[str], expected: str, timeout: float = 8.0) -> dict:
    assert proc.stdout is not None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                stderr = proc.stderr.read() if proc.stderr else ""
                raise AssertionError(f"host exited {proc.returncode}: {stderr}")
            continue
        payload = json.loads(line)
        if payload.get("event") == expected:
            return payload
    raise AssertionError(f"never received {expected}")


def _send(proc: subprocess.Popen[str], payload: dict) -> None:
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()


def _health(url: str) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            response = httpx.get(f"{url}/api/health", timeout=0.5)
            if response.status_code == 200:
                return response.json()
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    raise AssertionError("backend never became healthy")



def _stop(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=1)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def test_one_desktop_host_switches_repositories_without_restarting(tmp_path: Path):
    second = tmp_path / "second-repo"
    shutil.copytree(SYNTHETIC, second)

    proc = _start_host()
    try:
        _event(proc, "host-ready")
        pid = proc.pid

        _send(proc, {"command": "open", "request_id": "one", "repository": str(SYNTHETIC)})
        first = _event(proc, "repository-ready")
        assert first["request_id"] == "one"
        assert first["repository"] == str(SYNTHETIC.resolve())
        assert first["url"].startswith("http://127.0.0.1:")
        assert _health(first["url"])["repository_root"] == str(SYNTHETIC.resolve())

        _send(proc, {"command": "open", "request_id": "two", "repository": str(second)})
        second_event = _event(proc, "repository-ready")
        assert second_event["request_id"] == "two"
        assert second_event["repository"] == str(second.resolve())
        assert proc.pid == pid
        assert _health(second_event["url"])["repository_root"] == str(second.resolve())
    finally:
        _stop(proc)


def test_invalid_switch_keeps_last_valid_repository(tmp_path: Path):
    proc = _start_host()
    try:
        _event(proc, "host-ready")
        _send(proc, {"command": "open", "request_id": "good", "repository": str(SYNTHETIC)})
        ready = _event(proc, "repository-ready")
        before = _health(ready["url"])

        invalid = tmp_path / "not-labcoat"
        invalid.mkdir()
        _send(proc, {"command": "open", "request_id": "bad", "repository": str(invalid)})
        error = _event(proc, "repository-error")
        assert error["request_id"] == "bad"
        assert "notes" in error["message"].lower()

        after = _health(ready["url"])
        assert after["repository_root"] == before["repository_root"]
    finally:
        _stop(proc)


def test_open_may_carry_its_own_reload_policy(tmp_path: Path):
    """The shell sends timings per repository, because the host outlives the
    preference. A value it cannot read must be refused, not silently defaulted:
    a silent default is how a chosen profile disappears."""
    host = _start_host()
    try:
        _event(host, "host-ready")

        _send(host, {"command": "open", "request_id": "1",
                     "repository": str(SYNTHETIC),
                     "poll_interval": 0.05, "reload_debounce": 0.01})
        assert _event(host, "repository-ready")["request_id"] == "1"

        _send(host, {"command": "open", "request_id": "2",
                     "repository": str(SYNTHETIC),
                     "poll_interval": "not a number"})
        assert _event(host, "command-error")
    finally:
        _stop(host)
