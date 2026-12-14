"""Статистика, SQL-отчёты и журнал: проверки на примерах с заранее известным ответом."""

from __future__ import annotations

import sys

import pytest

duckdb = pytest.importorskip("duckdb")
import pandas as pd  # noqa: E402

from analysis import evaluation, search_log  # noqa: E402
from analysis.stats import mcnemar_exact, paired_diff_ci, sample_size, wilson  # noqa: E402
from smartsearch.analytics import Analytics  # noqa: E402


def test_wilson_matches_reference():
    # Newcombe 1998, таблица I: 81 из 263 -> 0,2553…0,3662
    assert wilson(81, 263) == pytest.approx((0.2553, 0.3662), abs=1e-4)
    assert wilson(10, 10)[1] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        wilson(3, 2)


def test_mcnemar_exact():
    assert mcnemar_exact(16, 0) == pytest.approx(2 * 0.5**16)
    assert mcnemar_exact(1, 0) == 1.0
    assert mcnemar_exact(0, 0) == 1.0


def test_paired_difference_matches_reference():
    # Newcombe 1998, метод 10 для таблицы 36/12/2/0 -> 0,2 (0,0569…0,3404)
    assert paired_diff_ci(36, 12, 2, 0) == pytest.approx((0.2, 0.0569, 0.3404), abs=1e-4)


def test_sample_size():
    assert sample_size(0.10, 0.12) == 3841
    assert sample_size(0.10, 0.11) > 3 * sample_size(0.10, 0.12)
    with pytest.raises(ValueError):
        sample_size(0.1, 0.1)


def test_every_query_type_has_a_group():
    con = evaluation.connect()
    assert con.execute("SELECT count(*) FROM fact_eval WHERE query_group IS NULL").fetchone()[0] == 0
    assert con.execute("SELECT count(*), count(DISTINCT query_id) FROM fact_eval").fetchone() == (52, 26)


def test_summary_agrees_with_evaluation_report():
    """Те же доли, что печатает scripts/evaluate.py в eval/results.md, но посчитанные в SQL."""
    rows = {(r["sample"], r["engine"]): r for r in evaluation.query(evaluation.connect(), "eval_summary")}
    df = pd.read_csv(evaluation.ROOT / "eval/results.csv")
    assert rows[("all", "smart")]["hit1"] == df["smart_hit1"].sum()
    assert rows[("all", "baseline")]["hit4"] == df["base_hit4"].sum()
    assert rows[("all", "baseline")]["empty_results"] == (df["base_n"] == 0).sum()


def test_committed_report_is_current(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["evaluation", "--check"])
    assert evaluation.main() == 0


def _result(query: str, status: str = "ok", n: int = 4) -> dict:
    items = [{"product_id": i, "title": f"товар {i}", "category": "c"} for i in range(n)]
    return {"query": query, "status": status, "confidence": 1.0, "llm_used": False, "latency_ms": 100.0, "items": items,
            "understanding": {"normalized": query, "expanded": query, "corrections": {}, "intent": "any",
                              "rewritten_by_llm": ""}}


@pytest.fixture
def log(tmp_path):
    """Две сессии: в первой человек переформулировал запрос и кликнул, во второй не нашёл товар и ушёл."""
    an = Analytics(tmp_path / "log.db")
    rows = [("a", "Винда", "weak", "10:00:00"), ("a", "windows 11", "ok", "10:01:00"), ("a", "офис", "ok", "10:30:00"),
            ("b", "zoom", "absent", "11:00:00"), ("b", "zoom", "absent", "11:00:30")]
    ids = []
    for session, q, status, t in rows:
        eid = an.log_search(_result(q, status), session)
        an.db.execute("UPDATE search_events SET ts = ? WHERE event_id = ?", (f"2026-12-01 {t}", eid))
        ids.append(eid)
    an.log_click(ids[1], 1, 2, "results")
    an.log_click(ids[1], 7, 1, "bundle")
    replay = an.log_search(_result("прогон"), "replay", source="replay")
    an.label_gap("zoom", "catalog_gap")
    an.db.commit()
    return an, tmp_path / "log.db", replay


def test_log_funnel_excludes_replay(log):
    _, path, _ = log
    day = search_log.run(search_log.load(path), "log_daily").iloc[0]
    assert (day["searches"], day["visitors"]) == (5, 2)
    assert day["confident_share"] == 0.4 and day["ctr"] == 0.2 and day["upsell_ctr"] == 0.2
    assert day["median_click_position"] == 2


def test_log_reformulations(log):
    _, path, _ = log
    df = search_log.run(search_log.load(path), "log_reformulations")
    # «винда» -> «windows 11» за минуту. Повтор «zoom» тем же текстом и поиск «офис» после клика не считаются.
    assert df[["query", "reformulated", "usual_next_query"]].values.tolist() == [["винда", 1, "windows 11"]]


def test_log_gaps(log):
    _, path, _ = log
    df = search_log.run(search_log.load(path), "log_gaps")
    assert df[["query", "label", "searches"]].values.tolist() == [["zoom", "catalog_gap", 2], ["винда", "unlabelled", 1]]
    assert df["cumulative_share"].tolist() == [0.667, 1.0]


def test_ctr_counts_clicks_of_selected_source_only(log):
    an, _, _ = log
    assert an.summary("demo")["totals"]["ctr"] == 0.2
    assert an.summary("demo")["totals"]["clicks_from_recommendations"] == 1
    assert an.summary("replay")["totals"]["ctr"] == 0
    assert an.summary("replay")["totals"]["clicks_from_recommendations"] == 0
