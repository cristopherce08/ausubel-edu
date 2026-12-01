import asyncio
from pathlib import Path
import sys
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.tutor.queue import (  # noqa: E402
    InferenceQueue, QueueActorBusyError, QueueCancelledError, QueueFullError, QueueTimeoutError,
)


def test_queue_fifo_backpressure_cancellation_and_actor_limit():
    async def run():
        queue = InferenceQueue(limit=2, max_waiting=2, timeout_seconds=2.0)
        a1, a2, a3, a4, a5 = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
        t1, t2, t3, t4, t5 = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()

        l1 = await queue.acquire(turn_id=t1, actor_id=a1, mode="student")
        l2 = await queue.acquire(turn_id=t2, actor_id=a2, mode="laboratory")
        assert l1.outcome == "immediate" and l2.outcome == "immediate"
        snap = queue.snapshot()
        assert snap["active"] == 2 and snap["student_active"] == 1 and snap["lab_active"] == 1

        with pytest.raises(QueueActorBusyError):
            await queue.acquire(turn_id=uuid4(), actor_id=a1, mode="student")

        queued_events = []

        async def notify(tag):
            queued_events.append(tag)

        task3 = asyncio.create_task(queue.acquire(
            turn_id=t3, actor_id=a3, mode="student", on_queued=lambda: notify("t3"),
        ))
        await asyncio.sleep(0.05)
        task4 = asyncio.create_task(queue.acquire(
            turn_id=t4, actor_id=a4, mode="laboratory", on_queued=lambda: notify("t4"),
        ))
        await asyncio.sleep(0.05)
        assert queued_events == ["t3", "t4"]
        assert queue.snapshot()["queued"] == 2

        with pytest.raises(QueueFullError):
            await queue.acquire(turn_id=t5, actor_id=a5, mode="student")

        await l1.release()
        l3 = await task3
        assert l3.outcome == "queued" and l3.position == 1

        await l2.release()
        l4 = await task4
        assert l4.outcome == "queued" and l4.position == 2

        await l3.release()
        await l4.release()
        assert queue.snapshot()["active"] == 0 and queue.snapshot()["queued"] == 0

    asyncio.run(run())


def test_queue_timeout_and_disconnect_cleanup():
    async def run():
        queue = InferenceQueue(limit=1, max_waiting=2, timeout_seconds=0.3)
        a1, a2, a3 = uuid4(), uuid4(), uuid4()
        l1 = await queue.acquire(turn_id=uuid4(), actor_id=a1, mode="student")

        with pytest.raises(QueueTimeoutError):
            await queue.acquire(turn_id=uuid4(), actor_id=a2, mode="student", timeout_seconds=0.15)
        assert queue.snapshot()["queued"] == 0

        async def cancelled_check():
            return False

        with pytest.raises(QueueCancelledError):
            await queue.acquire(
                turn_id=uuid4(), actor_id=a3, mode="student", timeout_seconds=2.0,
                can_continue=cancelled_check,
            )
        assert queue.snapshot()["queued"] == 0
        await l1.release()

    asyncio.run(run())
