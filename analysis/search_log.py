"""Отчёт по журналу работающего сервиса: SQLite читается в DuckDB, запросы лежат в analysis/sql/log_*.sql.

python -m analysis.search_log data/runtime/analytics.db
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import duckdb
import pandas as pd

SQL = Path(__file__).parent / "sql"
TABLES = ("search_events", "clicks", "gap_labels")
REPORTS = {
    "log_daily": "Воронка поиска по дням",
    "log_reformulations": "Запросы, после которых ищут другими словами",
    "log_gaps": "Чего не нашли",
}


def load(db: Path) -> duckdb.DuckDBPyConnection:
    """Журнал открывается только на чтение: сервис может писать в него в это же время."""
    if not db.exists():
        raise FileNotFoundError(db)
    src = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
    con = duckdb.connect()
    try:
        for t in TABLES:
            con.register(f"_{t}", pd.read_sql_query(f"SELECT * FROM {t}", src))
        con.execute("""
            CREATE TABLE search_events AS SELECT event_id::VARCHAR AS event_id, ts::VARCHAR AS ts,
                session_id::VARCHAR AS session_id, source::VARCHAR AS source, query::VARCHAR AS query,
                status::VARCHAR AS status, n_results::INT AS n_results, top_title::VARCHAR AS top_title,
                latency_ms::DOUBLE AS latency_ms FROM _search_events;
            CREATE TABLE clicks AS SELECT event_id::VARCHAR AS event_id, position::INT AS position,
                block::VARCHAR AS block FROM _clicks;
            CREATE TABLE gap_labels AS SELECT query::VARCHAR AS query, label::VARCHAR AS label FROM _gap_labels;
        """)
    finally:
        src.close()
    return con


def run(con: duckdb.DuckDBPyConnection, name: str) -> pd.DataFrame:
    return con.execute((SQL / f"{name}.sql").read_text(encoding="utf-8")).df()


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    con = load(Path(sys.argv[1]))
    for name, title in REPORTS.items():
        df = run(con, name)
        print(f"\n{title}\n{df.to_string(index=False) if len(df) else 'нет данных'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
