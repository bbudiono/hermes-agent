"""Regression tests for reaping the shutdown/reconnect waiter tasks (repo_ecosystem_agents#1739).

``MCPServerTask``'s two wait loops cancel their leftover waiter tasks in a
``finally:`` block. When that block runs during loop teardown, the loop is
already closed, so ``t.cancel()`` -> ``call_soon`` -> ``_check_closed`` raised
``RuntimeError: Event loop is closed``. The guard only wrapped ``await t``, so
``hermes chat -q`` exited non-zero after posting a review and the review
wrapper scored the verdict as missing.
"""

from __future__ import annotations

import asyncio

from tools.mcp_tool import _cancel_waiters


class _ClosedLoop:
    def is_closed(self) -> bool:
        return True


class _WaiterOnClosedLoop:
    """A pending waiter whose loop is gone: cancelling it raises, as the real one does."""

    cancelled = False

    def done(self) -> bool:
        return False

    def get_loop(self):
        return _ClosedLoop()

    def cancel(self):
        self.cancelled = True
        raise RuntimeError("Event loop is closed")


def test_waiter_on_closed_loop_is_left_alone():
    waiter = _WaiterOnClosedLoop()
    asyncio.run(_cancel_waiters(waiter))  # must not raise
    assert waiter.cancelled is False


def test_pending_waiter_is_cancelled_and_reaped():
    async def scenario():
        waiter = asyncio.ensure_future(asyncio.Event().wait())
        await _cancel_waiters(waiter)
        return waiter

    waiter = asyncio.run(scenario())
    assert waiter.cancelled()


def test_finished_waiter_is_untouched():
    async def scenario():
        event = asyncio.Event()
        event.set()
        waiter = asyncio.ensure_future(event.wait())
        await waiter
        await _cancel_waiters(waiter)
        return waiter

    waiter = asyncio.run(scenario())
    assert waiter.done() and not waiter.cancelled()
