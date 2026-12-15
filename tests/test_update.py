import os
import subprocess
import tempfile
import unittest
from datetime import datetime
from unittest.mock import call, patch

from google_scholar_crawler import update


class UpdateTests(unittest.TestCase):
    @patch('subprocess.run')
    @patch('subprocess.check_output')
    def test_shanghai_day(self, read, fetch):
        read.return_value = b'{"updated":"2026-12-14T16:01:00+00:00","citedby":0}'
        self.assertTrue(update.published_today(datetime(2026, 12, 15, tzinfo=update.SHANGHAI)))
        self.assertFalse(update.published_today(datetime(2026, 12, 16, tzinfo=update.SHANGHAI)))
        read.return_value = b'{}'
        self.assertFalse(update.published_today(datetime.now(update.SHANGHAI)))

    @patch.object(update, 'published_today', return_value=True)
    @patch('subprocess.run')
    def test_skip_only_scheduled(self, run, published):
        with tempfile.NamedTemporaryFile() as output, patch.dict(
                os.environ, GITHUB_EVENT_NAME='schedule', GITHUB_OUTPUT=output.name):
            update.main()
            run.assert_not_called()
            self.assertEqual(output.read(), b'skipped=true\n')
            os.environ['GITHUB_EVENT_NAME'] = 'workflow_dispatch'
            run.return_value.returncode = 0
            update.main()
            run.assert_called_once()

    @patch.dict(os.environ, GITHUB_EVENT_NAME='push')
    @patch('time.sleep')
    @patch('subprocess.run')
    def test_retries(self, run, sleep):
        run.side_effect = [subprocess.CompletedProcess([], os.EX_TEMPFAIL),
                           subprocess.TimeoutExpired([], 240), subprocess.CompletedProcess([], 0)]
        update.main()
        self.assertEqual(sleep.call_args_list, [call(60), call(180)])

    @patch.dict(os.environ, GITHUB_EVENT_NAME='push')
    @patch('time.sleep')
    @patch('subprocess.run')
    def test_failure_limits(self, run, sleep):
        for code, attempts in [(1, 1), (os.EX_TEMPFAIL, 3)]:
            run.reset_mock()
            run.return_value.returncode = code
            with self.assertRaises(SystemExit):
                update.main()
            self.assertEqual(run.call_count, attempts)
