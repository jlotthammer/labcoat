#!/usr/bin/env python3
"""Smoke-test the backend executable from a finished macOS Labcoat.app bundle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import selectors
import subprocess
import sys
import time
from urllib.request import urlopen


def find_backend(app: Path) -> Path:
    macos = app / "Contents" / "MacOS"
    exact = macos / "labcoat-backend"
    if exact.is_file():
        return exact
    matches = sorted(macos.glob("labcoat-backend*"))
    if not matches:
        raise RuntimeError(f"bundled backend not found under {macos}")
    return matches[0]


def codesign_details(path: Path) -> str:
    result = subprocess.run(
        ["codesign", "-dv", "--verbose=4", str(path)],
        text=True,
        capture_output=True,
        check=False,
    )
    return (result.stdout + result.stderr).strip()


def has_hardened_runtime(details: str) -> bool:
    for line in details.splitlines():
        if "CodeDirectory" in line and "flags=" in line:
            return "runtime" in line.lower()
    raise RuntimeError("codesign output did not contain a CodeDirectory flags line")


def read_control_event(process: subprocess.Popen[str], timeout: float) -> dict[str, object]:
    if process.stdout is None:
        raise RuntimeError("backend stdout pipe was not created")
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            stderr = process.stderr.read() if process.stderr else ""
            raise RuntimeError(
                f"backend exited before readiness with code {process.returncode}\n{stderr.strip()}"
            )
        events = selector.select(timeout=min(0.25, max(0.0, deadline - time.monotonic())))
        if not events:
            continue
        line = process.stdout.readline()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"backend emitted non-JSON control output: {line!r}") from exc
        return event
    raise RuntimeError(f"backend did not emit a readiness event within {timeout:.1f}s")


def check_shell_starts(app: Path, seconds: float = 8.0) -> None:
    """Launch the Tauri shell and require that it stays up.

    This test previously exercised only the Python sidecar, so a panic in the
    shell -- for instance reading plugin state before the plugin is managed --
    produced a bundle that built, smoke-tested and shipped, then exited 101 the
    moment a user opened it.
    """
    binary = app / "Contents" / "MacOS" / "labcoat-desktop"
    if not binary.is_file():
        raise RuntimeError(f"shell binary missing: {binary}")
    process = subprocess.Popen(
        [str(binary)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        # Still running after the grace period is the passing case.
        process.terminate()
        try:
            process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        print(f"shell stayed up for {seconds:.0f}s: ok")
        return
    raise RuntimeError(
        f"shell exited early with code {process.returncode}\n"
        f"stdout:\n{stdout.strip()}\nstderr:\n{stderr.strip()}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("app", type=Path)
    parser.add_argument("repository", type=Path)
    parser.add_argument("--expect-hardened", choices=("yes", "no"), default="no")
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)

    app = args.app.resolve()
    repository = args.repository.resolve()
    backend = find_backend(app)

    details = codesign_details(backend)
    hardened = has_hardened_runtime(details)
    expected = args.expect_hardened == "yes"
    if hardened != expected:
        raise RuntimeError(
            f"unexpected hardened-runtime state for {backend}: expected {expected}, got {hardened}\n{details}"
        )

    check_shell_starts(app)

    process = subprocess.Popen(
        [str(backend), "--host", "127.0.0.1", "--port", "0"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        event = read_control_event(process, args.timeout)
        if event.get("event") != "host-ready":
            raise RuntimeError(f"backend host did not report ready: {event}")
        if process.stdin is None:
            raise RuntimeError("backend stdin pipe was not created")
        request_id = "bundle-smoke"
        process.stdin.write(
            json.dumps({
                "command": "open",
                "request_id": request_id,
                "repository": str(repository),
            })
            + "\n"
        )
        process.stdin.flush()
        event = read_control_event(process, args.timeout)
        if event.get("event") != "repository-ready":
            raise RuntimeError(f"backend did not report repository-ready: {event}")
        if event.get("request_id") != request_id:
            raise RuntimeError(f"backend returned wrong request id: {event}")
        url = str(event["url"])
        with urlopen(f"{url}/api/health", timeout=5.0) as response:
            health = json.load(response)
        if not health.get("ok") or int(health.get("experiments", 0)) < 1:
            raise RuntimeError(f"unexpected health response: {health}")
        print(json.dumps({
            "ok": True,
            "app": str(app),
            "backend": str(backend),
            "hardened_runtime": hardened,
            "experiments": health["experiments"],
        }))
        return 0
    finally:
        if process.poll() is None:
            if process.stdin is not None:
                process.stdin.close()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
