from __future__ import annotations

import unittest

from app.worker import WorkerSettings


class WorkerScheduleTests(unittest.TestCase):
    def test_moment_cron_jobs_are_registered(self) -> None:
        names = {job.name for job in WorkerSettings.cron_jobs}

        self.assertIn("queue_daily_feed_batch", names)
        self.assertIn("publish_scheduled_feed_actions", names)
