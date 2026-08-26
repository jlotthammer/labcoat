from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import json
from pathlib import Path
import socket
import sys
from typing import Any

import uvicorn

from labcoat.app import create_app
from labcoat.store import LabcoatValidationError


def _emit(event: dict[str, object]) -> None:
    print(json.dumps(event, separators=(",", ":")), flush=True)


def _bind_loopback(host: str) -> socket.socket:
    """Bind an ephemeral loopback port. Each repository gets its own server, so
    the port is never a caller's choice."""
    if host != "127.0.0.1":
        raise ValueError("desktop backend must bind to 127.0.0.1")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, 0))
    sock.listen(socket.SOMAXCONN)
    sock.setblocking(False)
    return sock


@dataclass
class RunningRepositoryServer:
    server: uvicorn.Server
    task: asyncio.Task[None]
    sock: socket.socket
    url: str
    repository: Path

    async def stop(self) -> None:
        self.server.should_exit = True
        try:
            await asyncio.wait_for(self.task, timeout=5.0)
        except TimeoutError:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        finally:
            try:
                self.sock.close()
            except OSError:
                pass


async def _start_repository_server(
    repository: Path,
    *,
    host: str,
    poll_interval: float,
    reload_debounce: float,
) -> RunningRepositoryServer:
    # Parsing/validation is synchronous and can be non-trivial for large histories.
    # Keep it off the event loop so control I/O and the existing repository remain responsive.
    app = await asyncio.to_thread(
        create_app,
        repository,
        poll_interval=poll_interval,
        reload_debounce=reload_debounce,
    )
    sock = _bind_loopback(host)
    actual_port = int(sock.getsockname()[1])
    config = uvicorn.Config(
        app,
        host=host,
        port=actual_port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve(sockets=[sock]))

    while not server.started and not task.done():
        await asyncio.sleep(0.01)
    if task.done() and not server.started:
        try:
            await task
        except BaseException as exc:  # noqa: BLE001 - serialized at process boundary
            raise RuntimeError(str(exc)) from exc
        raise RuntimeError("repository server exited before readiness")

    return RunningRepositoryServer(
        server=server,
        task=task,
        sock=sock,
        url=f"http://{host}:{actual_port}",
        repository=repository.resolve(),
    )


def _parse_command(line: str) -> dict[str, Any]:
    payload = json.loads(line)
    if not isinstance(payload, dict):
        raise ValueError("desktop command must be a JSON object")
    return payload


async def _serve_host(
    *,
    host: str,
    poll_interval: float,
    reload_debounce: float,
) -> int:
    current: RunningRepositoryServer | None = None
    _emit({"event": "host-ready"})

    try:
        while True:
            line = await asyncio.to_thread(sys.stdin.readline)
            if line == "":
                break
            if not line.strip():
                continue

            try:
                command = _parse_command(line)
                kind = command.get("command")
                request_id = str(command.get("request_id", ""))

                if kind == "open":
                    repository = Path(str(command["repository"])).expanduser().resolve()
                    # Reload policy belongs to each repository server, not to
                    # this host: the host is started once and reused for the
                    # app's whole lifetime, so a value fixed at spawn would
                    # outlive every later change to the preference. The command
                    # line supplies the default for a direct run.
                    poll = float(command.get("poll_interval", poll_interval))
                    debounce = float(command.get("reload_debounce", reload_debounce))
                    try:
                        replacement = await _start_repository_server(
                            repository,
                            host=host,
                            poll_interval=poll,
                            reload_debounce=debounce,
                        )
                    except (LabcoatValidationError, OSError, ValueError, RuntimeError) as exc:
                        _emit(
                            {
                                "event": "repository-error",
                                "request_id": request_id,
                                "message": str(exc),
                            }
                        )
                        continue

                    previous = current
                    current = replacement
                    _emit(
                        {
                            "event": "repository-ready",
                            "request_id": request_id,
                            "url": replacement.url,
                            "repository": str(replacement.repository),
                        }
                    )
                    if previous is not None:
                        await previous.stop()
                    continue

                if kind == "close":
                    if current is not None:
                        await current.stop()
                        current = None
                    _emit({"event": "repository-closed", "request_id": request_id})
                    continue

                _emit(
                    {
                        "event": "command-error",
                        "request_id": request_id,
                        "message": f"unsupported desktop command: {kind!r}",
                    }
                )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                _emit({"event": "command-error", "request_id": "", "message": str(exc)})
    finally:
        if current is not None:
            await current.stop()
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="labcoat-backend")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--poll-interval", type=float, default=0.35)
    parser.add_argument("--reload-debounce", type=float, default=0.12)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    return asyncio.run(
        _serve_host(
            host=args.host,
            poll_interval=args.poll_interval,
            reload_debounce=args.reload_debounce,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
