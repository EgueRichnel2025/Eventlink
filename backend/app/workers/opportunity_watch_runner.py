"""Singleton background process for periodic official-page follow checks.

Run from ``backend/`` with ``python -m app.workers.opportunity_watch_runner``.
Keep exactly one instance enabled per EventLink deployment.
"""

import argparse
import asyncio
import logging

from app.config.settings import settings
from app.database.mongodb import close_mongo_connection, connect_to_mongo, get_database
from app.services.notification_service import init_firebase
from app.services.opportunity_watch_monitor import OpportunityWatchMonitor

logger = logging.getLogger("eventlink.opportunity_watch_runner")


async def run(*, once: bool = False) -> None:
    """Run one monitoring cycle or schedule cycles until shutdown."""
    if not settings.OPPORTUNITY_WATCH_MONITOR_ENABLED:
        raise RuntimeError(
            "OPPORTUNITY_WATCH_MONITOR_ENABLED must be true for this worker."
        )
    if not settings.OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED:
        raise RuntimeError(
            "OPPORTUNITY_AGENT_OFFICIAL_PAGE_INSPECTION_ENABLED must be true for monitoring."
        )
    if not settings.OPPORTUNITY_AGENT_SERVICE_TOKEN:
        raise RuntimeError(
            "OPPORTUNITY_AGENT_SERVICE_TOKEN is required by the monitor worker."
        )
    if settings.OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS < 300:
        raise RuntimeError(
            "The opportunity watch interval must be at least 300 seconds."
        )

    await connect_to_mongo()
    init_firebase()
    monitor = OpportunityWatchMonitor(get_database())
    try:
        while True:
            counts = await monitor.run_once()
            logger.info("Opportunity watch cycle completed: %s", counts)
            if once:
                return
            await asyncio.sleep(settings.OPPORTUNITY_WATCH_MONITOR_INTERVAL_SECONDS)
    finally:
        await close_mongo_connection()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="EventLink opportunity watch monitor")
    parser.add_argument(
        "--once",
        action="store_true",
        help="run one monitoring cycle and exit (for cron or systemd timers)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run(once=args.once))


if __name__ == "__main__":
    main()
