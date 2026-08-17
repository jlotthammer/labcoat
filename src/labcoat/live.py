from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .store import LabcoatStore, LabcoatValidationError


@dataclass(frozen=True)
class LabcoatEvent:
    event: str
    data: dict[str, Any]

    def sse(self) -> str:
        return f"event: {self.event}\ndata: {json.dumps(self.data, separators=(',', ':'))}\n\n"


class LiveLabcoat:
    """Own the current valid LabcoatStore and reload it when Labcoat notes change."""

    def __init__(
        self,
        repository_root: Path | str,
        *,
        poll_interval: float = 0.35,
        reload_debounce: float = 0.12,
    ) -> None:
        self.repository_root = Path(repository_root).resolve()
        self.poll_interval = poll_interval
        self.reload_debounce = reload_debounce
        self.store = LabcoatStore.load(self.repository_root)
        self.revision = 0
        self.reload_error: str | None = None
        self._fingerprint = self._note_fingerprint()
        self._subscribers: set[asyncio.Queue[LabcoatEvent]] = set()
        self._watch_task: asyncio.Task[None] | None = None
        self._stopping = asyncio.Event()

    def _note_fingerprint(self) -> tuple[tuple[str, int, int], ...]:
        notes_root = self.repository_root / "notes"
        entries: list[tuple[str, int, int]] = []
        for path in sorted(notes_root.glob("**/*.md")):
            if path.name == "README.md" or "artifacts" in path.parts:
                continue
            try:
                stat = path.stat()
            except FileNotFoundError:
                continue
            entries.append(
                (str(path.relative_to(self.repository_root)), stat.st_mtime_ns, stat.st_size)
            )
        return tuple(entries)

    async def start(self) -> None:
        if self._watch_task is None:
            self._stopping.clear()
            self._watch_task = asyncio.create_task(self._watch_loop(), name="labcoat-note-watch")

    async def stop(self) -> None:
        self._stopping.set()
        task = self._watch_task
        self._watch_task = None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def _watch_loop(self) -> None:
        while not self._stopping.is_set():
            await asyncio.sleep(self.poll_interval)
            fingerprint = self._note_fingerprint()
            if fingerprint == self._fingerprint:
                continue
            self._fingerprint = fingerprint
            if self.reload_debounce:
                await asyncio.sleep(self.reload_debounce)
                newer = self._note_fingerprint()
                if newer != self._fingerprint:
                    self._fingerprint = newer
            await self.reload()

    async def reload(self) -> bool:
        """Build a fresh store and atomically publish it only if validation succeeds."""
        try:
            next_store = LabcoatStore.load(self.repository_root)
        except LabcoatValidationError as exc:
            self.reload_error = str(exc)
            await self._publish(
                LabcoatEvent(
                    "labcoat-error",
                    {
                        "revision": self.revision,
                        "error": self.reload_error,
                    },
                )
            )
            return False

        self.store = next_store
        self.revision += 1
        self.reload_error = None
        await self._publish(
            LabcoatEvent(
                "labcoat-updated",
                {
                    "revision": self.revision,
                    "experiments": len(next_store.experiments),
                    "warnings_deferred": True,
                },
            )
        )
        return True

    def subscribe(self) -> asyncio.Queue[LabcoatEvent]:
        queue: asyncio.Queue[LabcoatEvent] = asyncio.Queue(maxsize=8)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[LabcoatEvent]) -> None:
        self._subscribers.discard(queue)

    async def _publish(self, event: LabcoatEvent) -> None:
        for queue in tuple(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass
