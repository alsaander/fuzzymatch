import logging
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from app.ingestion.runner import run_all_ingesters

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


def start_scheduler() -> None:
    hour = int(settings.ingestion_schedule_hour)
    minute = int(settings.ingestion_schedule_minute)

    logger.info("scheduling daily ingestion at %02d:%02d UTC", hour, minute)

    scheduler.add_job(
        run_all_ingesters,
        CronTrigger(hour=hour, minute=minute, timezone="UTC"),
        id="daily_ingestion",
        replace_existing=True,
    )

    scheduler.start()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
