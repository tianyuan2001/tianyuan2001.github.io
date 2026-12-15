"""Run scheduled Scholar updates once per Shanghai day, with bounded retries."""
import json
import os
from datetime import datetime
from pathlib import Path
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo('Asia/Shanghai')


def published_today(now):
    try:
        subprocess.run(['git', 'fetch', '--depth=1', 'origin', 'refs/heads/google-scholar-stats'],
                       check=True, timeout=45)
        data = json.loads(subprocess.check_output(['git', 'show', 'FETCH_HEAD:gs_data.json']))
        updated = datetime.fromisoformat(data['updated'])
        return (updated.tzinfo is not None and updated.astimezone(SHANGHAI).date() == now.date()
                and type(data['citedby']) is int and data['citedby'] >= 0)
    except (subprocess.SubprocessError, KeyError, ValueError, TypeError) as exc:
        print(f'Could not verify previous update, proceeding with fetch: {exc}', flush=True)
        return False


def main():
    if os.getenv('GITHUB_EVENT_NAME') == 'schedule' and published_today(datetime.now(SHANGHAI)):
        print('Already published today. Skipping scheduled fetch.')
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            print('skipped=true', file=output)
        return

    # Start a fresh crawler each time so scholarly resets its session and retry state.
    for attempt, delay in enumerate((0, 60, 180), start=1):
        if delay:
            print(f'Retrying in {delay} seconds.', flush=True)
            time.sleep(delay)
        print(f'Scholar fetch attempt {attempt}/3', flush=True)
        try:
            result = subprocess.run([sys.executable, str(Path(__file__).with_name('main.py'))],
                                    timeout=240)
        except subprocess.TimeoutExpired:
            print('Scholar fetch timed out.', flush=True)
            continue
        if result.returncode == 0:
            return
        if result.returncode != os.EX_TEMPFAIL:
            raise SystemExit(result.returncode)
    raise SystemExit('Scholar unavailable after 3 attempts. Keeping previous data.')


if __name__ == '__main__':
    main()
