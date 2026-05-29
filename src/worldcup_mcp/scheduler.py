"""Periodic data refresh.

Two ways to keep the index fresh:

1. Embedded: the MCP server starts a background scheduler when the
   ``WORLDCUP_REFRESH_HOURS`` env var is set (see :func:`start_background_scheduler`).
2. Standalone daemon: ``python -m worldcup_mcp.scheduler --hours 12`` runs a
   blocking loop, handy under systemd or a container.

For a plain OS cron job you don't need this module at all -- just schedule
``python -m worldcup_mcp.ingest`` (see scripts/refresh.sh).
"""

from __future__ import annotations

import argparse
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.blocking import BlockingScheduler

from . import ingest

log = logging.getLogger("worldcup_mcp.scheduler")

_background: BackgroundScheduler | None = None


def _job() -> None:
    try:
        summary = ingest.refresh()
        log.info("Scheduled refresh complete: %s", summary)
    except Exception:
        log.exception("Scheduled refresh failed")


def start_background_scheduler(hours: float) -> BackgroundScheduler:
    """Start (once) a non-blocking scheduler that refreshes every `hours`."""
    global _background
    if _background is not None:
        return _background
    sched = BackgroundScheduler(daemon=True)
    sched.add_job(_job, "interval", hours=hours, id="worldcup_refresh")
    sched.start()
    _background = sched
    return sched


def main() -> None:
    parser = argparse.ArgumentParser(description="Run periodic World Cup data refresh.")
    parser.add_argument("--hours", type=float, default=12.0,
                        help="Refresh interval in hours (default: 12).")
    parser.add_argument("--run-now", action="store_true",
                        help="Run one refresh immediately before scheduling.")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.run_now:
        _job()

    sched = BlockingScheduler()
    sched.add_job(_job, "interval", hours=args.hours, id="worldcup_refresh")
    log.info("Scheduler started; refreshing every %s hour(s). Ctrl-C to stop.", args.hours)
    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler stopped.")


if __name__ == "__main__":
    main()
