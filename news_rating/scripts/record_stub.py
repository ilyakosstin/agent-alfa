"""Копирует кэш ответов LLM прогона в mock/llm_stub для офлайн-повтора (режим replay): тесты и демо без токенов.
python scripts/record_stub.py <каталог llm_cache> [...]  — несколько каталогов объединяются; тексты запросов усекаются."""
import json
import shutil
import sys
from pathlib import Path

DST = Path(__file__).resolve().parents[1] / "mock" / "llm_stub"
DST.mkdir(parents=True, exist_ok=True)
n = 0
for src in map(Path, sys.argv[1:]):
    for f in src.glob("*.json"):
        d = json.loads(f.read_text("utf-8"))
        d["system"] = d.get("system", "")[:200]
        d["user"] = d.get("user", "")[:1200]
        (DST / f.name).write_text(json.dumps(d, ensure_ascii=False), "utf-8")
        n += 1
print(f"записано {n} ответов в {DST}; размер {sum(p.stat().st_size for p in DST.glob('*.json')) // 1024} КБ")
