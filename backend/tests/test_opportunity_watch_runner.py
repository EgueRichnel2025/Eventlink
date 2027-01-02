"""Startup guards and lifecycle tests for the singleton watch worker."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.workers import opportunity_watch_runner as runner


@pytest.mark.parametrize(
    ("setting", "value", "message"),
    [
        (
            "OPPORTUNITY_WATCH_MONITOR_ENABLED",
            False,
            "OPPORTUNITY_WATCH_MONITOR_ENABLED",
        ),
        (
            "OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED",
            False,
            "OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED",
        ),
        ("OPPORTUNITY_AGENT_SERVICE_TOKEN", "", "OPPORTUNITY_AGENT_SERVICE_TOKEN"),
        ("OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS", 299, "at least 300"),
    ],
)
def test_worker_rejects_unsafe_configuration_before_connecting(
    monkeypatch, setting, value, message
):
    async def run_test():
        monkeypatch.setattr(runner.settings, "OPPORTUNITY_WATCH_MONITOR_ENABLED", True)
        monkeypatch.setattr(
            runner.settings, "OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED", True
        )
        monkeypatch.setattr(
            runner.settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "test-token"
        )
        monkeypatch.setattr(
            runner.settings, "OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS", 300
        )
        monkeypatch.setattr(runner.settings, setting, value)
        connect = AsyncMock()
        monkeypatch.setattr(runner, "connect_to_mongo", connect)

        with pytest.raises(RuntimeError, match=message):
            await runner.run()

        connect.assert_not_awaited()

    asyncio.run(run_test())


def test_worker_runs_a_cycle_and_closes_mongo_on_cancellation(monkeypatch):
    async def run_test():
        monkeypatch.setattr(runner.settings, "OPPORTUNITY_WATCH_MONITOR_ENABLED", True)
        monkeypatch.setattr(
            runner.settings, "OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED", True
        )
        monkeypatch.setattr(
            runner.settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "test-token"
        )
        monkeypatch.setattr(
            runner.settings, "OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS", 300
        )

        connect = AsyncMock()
        close = AsyncMock()
        get_database = MagicMock(return_value=object())
        init_firebase = MagicMock()
        monitor = MagicMock()
        monitor.run_once = AsyncMock(return_value={"checked": 2})
        monitor_type = MagicMock(return_value=monitor)

        async def stop_after_cycle(_seconds):
            raise asyncio.CancelledError

        monkeypatch.setattr(runner, "connect_to_mongo", connect)
        monkeypatch.setattr(runner, "close_mongo_connection", close)
        monkeypatch.setattr(runner, "get_database", get_database)
        monkeypatch.setattr(runner, "init_firebase", init_firebase)
        monkeypatch.setattr(runner, "OpportunityWatchMonitor", monitor_type)
        monkeypatch.setattr(runner.asyncio, "sleep", stop_after_cycle)

        with pytest.raises(asyncio.CancelledError):
            await runner.run()

        connect.assert_awaited_once()
        init_firebase.assert_called_once()
        monitor_type.assert_called_once()
        monitor.run_once.assert_awaited_once()
        close.assert_awaited_once()

    asyncio.run(run_test())


def test_worker_once_runs_one_cycle_and_closes_mongo(monkeypatch):
    async def run_test():
        monkeypatch.setattr(runner.settings, "OPPORTUNITY_WATCH_MONITOR_ENABLED", True)
        monkeypatch.setattr(
            runner.settings, "OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED", True
        )
        monkeypatch.setattr(
            runner.settings, "OPPORTUNITY_AGENT_SERVICE_TOKEN", "test-token"
        )
        monkeypatch.setattr(
            runner.settings, "OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS", 21600
        )

        connect = AsyncMock()
        close = AsyncMock()
        get_database = MagicMock(return_value=object())
        monitor = MagicMock()
        monitor.run_once = AsyncMock(return_value={"checked": 0})
        monitor_type = MagicMock(return_value=monitor)

        monkeypatch.setattr(runner, "connect_to_mongo", connect)
        monkeypatch.setattr(runner, "close_mongo_connection", close)
        monkeypatch.setattr(runner, "get_database", get_database)
        monkeypatch.setattr(runner, "init_firebase", MagicMock())
        monkeypatch.setattr(runner, "OpportunityWatchMonitor", monitor_type)

        await runner.run(once=True)

        connect.assert_awaited_once()
        monitor.run_once.assert_awaited_once()
        close.assert_awaited_once()

    asyncio.run(run_test())


def test_main_exposes_one_shot_mode(monkeypatch):
    captured = {}

    async def fake_run(*, once=False):
        captured["once"] = once

    real_asyncio_run = asyncio.run
    monkeypatch.setattr(runner, "run", fake_run)
    monkeypatch.setattr(runner.asyncio, "run", real_asyncio_run)

    runner.main(["--once"])

    assert captured["once"] is True
