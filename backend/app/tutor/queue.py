"""Cola acotada FIFO y control de contrapresión para inferencias del tutor."""
import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from time import perf_counter
from uuid import UUID


class QueueFullError(Exception):
    """La cola acotada alcanzó su límite máximo de espera."""


class QueueTimeoutError(Exception):
    """El turno superó el tiempo máximo permitido en espera."""


class QueueActorBusyError(Exception):
    """El mismo usuario ya tiene una solicitud activa o en cola."""


class QueueCancelledError(Exception):
    """La solicitud fue cancelada o desconectada mientras esperaba."""


@dataclass
class _Ticket:
    turn_id: UUID
    actor_id: UUID
    mode: str
    enqueued_at: float
    cancelled: bool = False


@dataclass(frozen=True)
class QueueLease:
    waited_ms: int
    outcome: str
    position: int
    depth: int
    mode: str
    _release: Callable[[], Awaitable[None]] = field(repr=False)

    async def release(self) -> None:
        await self._release()


class InferenceQueue:
    """Coordina un número acotado de inferencias simultáneas y espera FIFO limitada."""

    def __init__(self, limit: int, max_waiting: int, timeout_seconds: float) -> None:
        self.limit = max(1, limit)
        self.max_waiting = max(1, max_waiting)
        self.timeout_seconds = max(1.0, timeout_seconds)
        self._cond = asyncio.Condition()
        self._active: dict[UUID, str] = {}
        self._waiting: deque[_Ticket] = deque()
        self._actors: set[UUID] = set()

    def snapshot(self) -> dict[str, int]:
        active_modes = list(self._active.values())
        waiting_modes = [t.mode for t in self._waiting if not t.cancelled]
        return {
            "active": len(self._active),
            "queued": len(waiting_modes),
            "concurrency_limit": self.limit,
            "queue_limit": self.max_waiting,
            "student_active": sum(m != "laboratory" for m in active_modes),
            "lab_active": sum(m == "laboratory" for m in active_modes),
            "student_queued": sum(m != "laboratory" for m in waiting_modes),
            "lab_queued": sum(m == "laboratory" for m in waiting_modes),
        }

    async def _release(self, turn_id: UUID, actor_id: UUID) -> None:
        async with self._cond:
            self._active.pop(turn_id, None)
            self._actors.discard(actor_id)
            self._cond.notify_all()

    async def acquire(
        self,
        *,
        turn_id: UUID,
        actor_id: UUID,
        mode: str,
        allow_queue: bool = True,
        timeout_seconds: float | None = None,
        on_queued: Callable[[], Awaitable[None]] | None = None,
        can_continue: Callable[[], Awaitable[bool]] | None = None,
    ) -> QueueLease:
        start = perf_counter()
        max_wait = self.timeout_seconds if timeout_seconds is None else timeout_seconds

        async with self._cond:
            if actor_id in self._actors:
                raise QueueActorBusyError("actor_busy")
            if len(self._active) < self.limit and not self._waiting:
                self._active[turn_id] = mode
                self._actors.add(actor_id)
                return QueueLease(
                    waited_ms=0, outcome="immediate", position=0, depth=0, mode=mode,
                    _release=lambda: self._release(turn_id, actor_id),
                )
            if not allow_queue or len(self._waiting) >= self.max_waiting:
                raise QueueFullError("queue_full")
            ticket = _Ticket(turn_id=turn_id, actor_id=actor_id, mode=mode, enqueued_at=start)
            self._waiting.append(ticket)
            self._actors.add(actor_id)
            position = len(self._waiting)
            depth = position

        try:
            if on_queued is not None:
                await on_queued()
            deadline = start + max_wait
            while True:
                async with self._cond:
                    while self._waiting and self._waiting[0].cancelled:
                        self._waiting.popleft()
                    if self._waiting and self._waiting[0] is ticket and len(self._active) < self.limit:
                        self._waiting.popleft()
                        self._active[turn_id] = mode
                        waited = round((perf_counter() - start) * 1000)
                        return QueueLease(
                            waited_ms=waited, outcome="queued", position=position, depth=depth, mode=mode,
                            _release=lambda: self._release(turn_id, actor_id),
                        )
                    remaining = deadline - perf_counter()
                    if remaining <= 0:
                        raise QueueTimeoutError("queue_timeout")
                    step = min(0.4, remaining)
                    try:
                        await asyncio.wait_for(self._cond.wait(), timeout=step)
                    except TimeoutError:
                        pass
                if can_continue is not None and not await can_continue():
                    raise QueueCancelledError("cancelled")
        except BaseException:
            async with self._cond:
                ticket.cancelled = True
                try:
                    self._waiting.remove(ticket)
                except ValueError:
                    pass
                self._actors.discard(actor_id)
                self._cond.notify_all()
            raise
