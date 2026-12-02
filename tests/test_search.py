"""Проверки на собранном индексе: python -m pytest -q (нужен data/index, см. README)."""

from __future__ import annotations

from pathlib import Path

import pytest

from smartsearch.catalog import base_title
from smartsearch.text import normalize, switch_layout

ROOT = Path(__file__).resolve().parents[1]
HAS_INDEX = (ROOT / "data/index/products.parquet").exists()


def test_base_title_drops_variant_and_vendor_alias():
    assert base_title("МТС Линк (Webinar Group) МТС Линк Стандарт (лицензия), на 1 год") == "МТС Линк Стандарт"
    assert base_title("AnyDesk (лицензия на 1 год), Solo") == "AnyDesk"
    assert base_title("Kaspersky Small Office Security новая лицензия на 5 ПК") == "Kaspersky Small Office Security"


def test_layout_and_normalize():
    assert switch_layout("fcnhf") == "астра"
    assert normalize("Ёлка «Про»") == "елка про"


@pytest.fixture(scope="module")
def search():
    if not HAS_INDEX:
        pytest.skip("индекс не собран")
    from smartsearch.index import SearchIndex
    from smartsearch.search import SmartSearch

    return SmartSearch(SearchIndex.load(ROOT / "data/index"), ROOT / "data/synonyms.json")


@pytest.mark.parametrize("query", ["astra linux", "мтс", "абракадабра", "anydesk", "сервер"])
def test_at_least_four_items(search, query):
    assert len(search.search(query, use_llm=False)["items"]) >= 4


def test_server_means_hardware_and_software_context(search):
    hw = search.search("сервер", use_llm=False)
    assert hw["understanding"]["intent"] == "hardware"
    assert hw["items"][0]["kind"] == "оборудование"
    sw = search.search("по для сервера", use_llm=False)
    assert sw["understanding"]["intent"] == "software"
    assert all(it["kind"] == "ПО" for it in sw["items"][:4])


@pytest.mark.parametrize("query,expected", [
    ("винда", "windows"), ("мдаемон", "mdaemon"), ("астра линукс", "astra linux"), ("fcnhf kbyerc", "astra linux"),
])
def test_jargon_typos_layout(search, query, expected):
    assert expected in search.search(query, use_llm=False)["items"][0]["title"].lower()


def test_upsell_blocks(search):
    r = search.search("astra linux", use_llm=False)
    assert r["bundles"] and all(b["items"] for b in r["bundles"])


def test_suggest_while_typing(search):
    r = search.suggest("мдаем")
    assert r["products"] and "mdaemon" in r["products"][0]["title"].lower()


def test_absent_product_gets_alternatives(search):
    r = search.search("teamviewer", use_llm=False)
    assert r["status"] == "absent" and r["understanding"]["absent"]["name"] == "TeamViewer"
    assert any("anydesk" in it["title"].lower() for it in r["items"][:4])


def test_domestic_filter(search):
    r = search.search("российский антивирус", use_llm=False)
    assert "dr.web" in r["items"][0]["title"].lower() or "kaspersky" in r["items"][0]["title"].lower()


def test_verified_recommendations_have_sources(search):
    r = search.search("astra linux", use_llm=False)
    verified = [x for b in r["bundles"] for x in b["items"] if x.get("fact")]
    assert verified and all(x["fact"]["url"].startswith("https://") for x in verified)


def test_registry_badge(search):
    r = search.search("astra linux", use_llm=False)
    assert any(b["type"] == "registry" for b in r["items"][0]["badges"])


def test_filters_and_sort(search):
    r = search.search("антивирь", use_llm=False, filters={"domestic": True, "sort": "price_asc"})
    prices = [it["price_from"] for it in r["items"]]
    assert len(r["items"]) >= 4 and prices == sorted(prices)
    assert r["facets"]["kind"]["software"] > 0


def test_results_explain_why(search):
    r = search.search("fcnhf kbyerc", use_llm=False)
    assert "исправлена раскладка клавиатуры" in r["items"][0]["why"]


def test_analytics_summary_by_source(tmp_path):
    from smartsearch.analytics import Analytics

    an = Analytics(tmp_path / "a.db")
    for src in ("demo", "replay"):
        res = {"query": "x", "status": "ok", "confidence": 1.0, "llm_used": False, "latency_ms": 1.0,
               "items": [{"product_id": 1, "title": "t", "category": "c"}],
               "understanding": {"normalized": "x", "expanded": "x", "corrections": {}, "intent": "any", "rewritten_by_llm": ""}}
        an.log_search(res, None, source=src)
    assert an.summary("replay")["totals"]["searches"] == 1 and an.summary()["totals"]["searches"] == 2
