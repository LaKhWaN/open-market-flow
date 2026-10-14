import asyncio

from omf.config.schema import ScoringConfig
from omf.engine.types import Breadth, MarketSnapshot
from omf.runtime.events import Broadcaster
from omf.runtime.state import RunnerState
from tests.fixtures.synthetic import ts


def snap(hhmm: str) -> MarketSnapshot:
    return MarketSnapshot(
        as_of=ts(hhmm),
        mode="live",
        breadth=Breadth(up=0, down=0, unchanged=0, bullish=0, bearish=0, choppy=0, majority="mixed"),
        sectors=[],
        bullish=[],
        bearish=[],
        map=[],
        banned=[],
        excluded={},
    )


async def test_subscription_registered_before_first_await() -> None:
    hub: Broadcaster[int] = Broadcaster()
    sub = hub.subscribe()
    hub.publish(1)  # published before anyone awaited: must not be lost
    hub.publish(2)
    assert [await sub.__anext__(), await sub.__anext__()] == [1, 2]
    sub.close()
    assert hub.subscriber_count == 0


async def test_slow_subscriber_drops_oldest() -> None:
    hub: Broadcaster[int] = Broadcaster(maxsize=2)
    sub = hub.subscribe()
    for i in range(5):
        hub.publish(i)
    assert [await sub.__anext__(), await sub.__anext__()] == [3, 4]


async def test_close_ends_iteration() -> None:
    hub: Broadcaster[int] = Broadcaster()
    sub = hub.subscribe()
    received: list[int] = []

    async def consume() -> None:
        async for item in sub:
            received.append(item)

    task = asyncio.create_task(consume())
    hub.publish(7)
    await asyncio.sleep(0)
    hub.close()
    await asyncio.wait_for(task, 1)
    assert received == [7]


def test_runner_state_record_keeps_latest_and_configs() -> None:
    state = RunnerState(source="live")
    cfg = ScoringConfig()
    state.record(snap("09:17"), cfg)
    state.record(snap("09:16"), cfg)  # out of order (seek): latest stays 09:17
    assert state.latest is not None and state.latest.as_of == ts("09:17")
    assert state.snapshot_at(ts("09:16")) is not None
    assert state.config_at(ts("09:16")) is cfg
    assert state.snapshot_at(ts("09:18")) is None
