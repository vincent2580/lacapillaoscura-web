"""build/clock.py: the ticks that start build-pages (every 20 min + the minute a La Hoja article is due)."""
import datetime as dt
import json

import clock as ck  # noqa: E402

M = ck.MADRID


def t(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=M)


def test_next_periodic_is_strictly_after_now():
    assert ck.next_periodic(t("2026-12-15 10:45:10")) == t("2026-12-15 11:03")
    assert ck.next_periodic(t("2026-12-15 11:03:00")) == t("2026-12-15 11:23")
    assert ck.next_periodic(t("2026-12-15 23:50:00")) == t("2026-12-16 00:03")


def test_plan_adds_article_minutes_and_merges_near_duplicates():
    arts = [t("2026-12-15 19:30:20"), t("2026-12-15 20:23:20"), t("2026-12-16 10:00:20")]
    p = ck.plan(t("2026-12-15 19:00"), t("2026-12-15 20:40"), arts)
    assert [(x.strftime("%H:%M:%S"), why) for x, why in p] == [
        ("19:03:00", "every 20 min"), ("19:23:00", "every 20 min"), ("19:30:20", "La Hoja"),
        ("19:43:00", "every 20 min"), ("20:03:00", "every 20 min"), ("20:23:20", "La Hoja")]


def test_article_times_only_future_visible_valid(tmp_path):
    def art(aid, day, hm, **kw):
        a = {"id": aid, "date": day, "time": hm, "kind": "nota", "title": f"Hoja {aid}", "dek": "",
             "blocks": [{"t": "texto", "text": "Texto."}], **kw}
        (tmp_path / f"{aid}.json").write_text(json.dumps(a), encoding="utf-8")
    art("ya-salio", "2026-12-14", "10:00")
    art("martes", "2026-12-15", "19:30")
    art("oculta", "2026-12-16", "19:30", hidden=True)
    art("rota", "2026-12-17", "25:30")
    assert ck.article_times(tmp_path, t("2026-12-14 12:00")) == [t("2026-12-15 19:30:20")]


def test_budget_fits_a_github_hosted_job():
    assert ck.BUDGET < dt.timedelta(hours=6) - dt.timedelta(minutes=10)
