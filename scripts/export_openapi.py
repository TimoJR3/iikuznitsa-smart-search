"""Выгружает контракт API в docs/openapi.json, чтобы его можно было читать без запуска сервиса.

python scripts/export_openapi.py          ->  docs/openapi.json
python scripts/export_openapi.py --check  ->  код выхода 1, если файл разошёлся с кодом
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402

TARGET = ROOT / "docs/openapi.json"


def main() -> int:
    spec = json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"
    if "--check" in sys.argv[1:]:
        fresh = TARGET.exists() and TARGET.read_text(encoding="utf-8") == spec
        if not fresh:
            print("docs/openapi.json разошёлся с кодом: запустите python scripts/export_openapi.py")
        return int(not fresh)
    TARGET.write_text(spec, encoding="utf-8", newline="\n")
    print(f"Готово: {TARGET.relative_to(ROOT)}, путей: {len(app.openapi()['paths'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
