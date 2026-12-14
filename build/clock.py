"""El reloj de la capilla: starts build-pages on time (run by .github/workflows/clock.yml).

GitHub runs the 20-minute schedule of build-pages only a few times a day (scheduled runs are best effort and get
dropped under load), so agenda changes and La Hoja articles reached the site hours late. This script sleeps until
each tick and starts build-pages with workflow_dispatch (the one event a GITHUB_TOKEN may trigger):

- every 20 minutes, at :03, :23 and :43 (the cadence build-pages was designed for);
- the minute an article of La Hoja is due (build/content/hoja/*.json, Europe/Madrid), so it goes out on time.

A job may run 6 hours at most: after BUDGET it starts the next clock run, which takes over (the workflow's
concurrency lets only one clock run at a time). Standard library only (Python 3.12 of the runner), no checkout of
secrets, nothing written to the repo.

    python3 build/clock.py            # what the workflow runs (needs GH_TOKEN, GITHUB_REPOSITORY)
    python3 build/clock.py --plan     # print the next ticks and exit (no dispatch)
"""
import argparse
import datetime as dt
import os
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hoja as hj  # noqa: E402
import site_guard as sg  # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")
MINUTES = (3, 23, 43)                       # periodic rebuilds, as in build-pages.yml's schedule
ARTICLE_DELAY = dt.timedelta(seconds=20)    # start just after the article's minute: it is due from HH:MM:00
BUDGET = dt.timedelta(hours=5, minutes=40)  # then hand over to the next clock run (job limit: 6 h)


def article_times(content_dir=hj.CONTENT, now=None):
    """Due datetimes (Madrid) of the valid, visible La Hoja articles not yet due, soonest first."""
    now = now or dt.datetime.now(MADRID)
    _, later = hj.load(content_dir, now.date(), False, sg.leak_hit)
    out = []
    for _aid, day, hm in later:
        h, m = map(int, hm.split(":"))
        d = dt.date.fromisoformat(day)
        out.append(dt.datetime(d.year, d.month, d.day, h, m, tzinfo=MADRID) + ARTICLE_DELAY)
    return sorted(t for t in out if t > now)


def next_periodic(now):
    """The first :03/:23/:43 strictly after now."""
    base = now.replace(second=0, microsecond=0)
    for add in range(0, 61):
        t = base + dt.timedelta(minutes=add)
        if t > now and t.minute in MINUTES:
            return t
    raise AssertionError("unreachable")


def plan(now, until, articles):
    """Every tick in (now, until]: periodic ticks and article times, soonest first, without duplicates closer than a
    minute (an article due at 19:23 needs one rebuild, not two)."""
    ticks, t = [], next_periodic(now)
    while t <= until:
        ticks.append((t, "every 20 min"))
        t = next_periodic(t)
    ticks += [(a, "La Hoja") for a in articles if now < a <= until]
    ticks.sort()
    out = []
    for t, why in ticks:
        if out and t - out[-1][0] < dt.timedelta(minutes=1):
            if why == "La Hoja":
                out[-1] = (max(t, out[-1][0]), "La Hoja")
            continue
        out.append((t, why))
    return out


def dispatch(workflow):
    repo = os.environ["GITHUB_REPOSITORY"]
    for attempt in range(4):
        r = subprocess.run(["gh", "api", "-X", "POST", f"repos/{repo}/actions/workflows/{workflow}/dispatches",
                            "-f", "ref=main"], capture_output=True, text=True)
        if r.returncode == 0:
            print(f"  -> {workflow} started", flush=True)
            return True
        print(f"  ! {workflow}: {r.stderr.strip() or r.stdout.strip()} (attempt {attempt + 1})", flush=True)
        time.sleep(15 * (attempt + 1))
    print(f"::warning::could not start {workflow}", flush=True)
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true", help="print the ticks of the next run and exit")
    a = ap.parse_args()
    start = dt.datetime.now(MADRID)
    until = start + BUDGET
    ticks = plan(start, until, article_times(now=start))
    print(f"clock {start:%Y-%m-%d %H:%M} -> {until:%H:%M} (Europe/Madrid): {len(ticks)} rebuild(s)", flush=True)
    for t, why in ticks:
        print(f"  {t:%a %d %H:%M:%S}  {why}", flush=True)
    if a.plan:
        return 0
    for t, why in ticks:
        wait = (t - dt.datetime.now(MADRID)).total_seconds()
        if wait > 0:
            time.sleep(wait)
        print(f"{dt.datetime.now(MADRID):%H:%M:%S} {why}", flush=True)
        dispatch("build-pages.yml")
    # the next run takes over (concurrency cancels this one, which has nothing left to do)
    return 0 if dispatch("clock.yml") else 1


if __name__ == "__main__":
    sys.exit(main())
