"""Постобработка JSON opendataloader-pdf → чистый Markdown для news_parser и RAG.

Что убирается:
- логотипы (картинки с описанием `LOGO`, «буква А», «логотип», крошечные картинки) — без них не появляются «А»;
- текст внутри области графика (подписи осей, значения, легенда — это текстовый слой PDF поверх картинки)
  и короткие подписи вплотную к графику; сам график остаётся одной строкой — описанием от VLM;
- блок о правах и неразглашении («исключительной собственностью», «Все права защищены» …) и всё после него
  на последней странице; колонтитулы;
- ошибки OCR: латиница-двойник детерминированно, остальное — быстрой LLM с проверкой (см. ocr_fix.py).

Результат в <out>/ для каждого <имя>.json:
    <имя>.md          — чистый Markdown
    <имя>.blocks.jsonl — те же блоки построчно: kind, text, page, headings (путь заголовков) — вход для RAG
    <имя>.clean.json  — статистика очистки (что и сколько удалено, исправления OCR, стоимость LLM)

Запуск:  python postprocess.py [-o каталог] [--no-llm] JSON|каталог [...]
Пример:  python postprocess.py -o clean output/
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ocr_fix import LAT2CYR, FixReport, fix_homoglyphs, llm_fix

HERE = Path(__file__).resolve().parent

LOGO_ALT = re.compile(r"^\s*LOGO\b|логотип|эмблем|букв[аыуой]\s+[«\"]?[AА]\b", re.I)
MIN_IMAGE_AREA = 6000          # pt²: меньше — иконка/логотип
CHART_MARGIN = 28              # pt: подписи осей и легенда обычно лежат вплотную к картинке
BOX_TOLERANCE = 4

DISCLAIMER = [re.compile(p, re.I) for p in (
    r"исключительной\s+собственностью",
    r"несанкционированн\w*\s+копировани",
    r"вс[еe]\s+права\s+защищены",
    r"генеральная\s+лицензия\s+(ЦБ|Банка\s+России)",
    r"не\s+является\s+(индивидуальной\s+)?инвестиционной\s+рекомендаци",
    r"не\s+является\s+(офертой|предложением|рекламой)",
    r"предназначен\w*\s.{0,60}для\s+распространения",
    r"исключительно\s+для\s+информационных\s+целей",
    r"не\s+нес[её]т\s+ответственност",
    r"дисклейм",
)]
DISCLAIMER_SECTION = re.compile(r"дисклейм|раскрытие\s+информации|важная\s+информация", re.I)
# Подписи, которые оставляем даже рядом с графиком
KEEP_NEAR_CHART = re.compile(r"^(Рис\.?|Рисунок|График|Таблица|Источник|Примечание|Диаграмма)", re.I)
LABEL_LIKE = re.compile(r"^[\s\d.,:;%+\-–—()/|*]*$")      # только числа и знаки
DATE_LIKE = re.compile(r"^\W*(\d{1,2}[./-]\d{1,2}([./-]\d{2,4})?|[а-яa-z]{3,4}\.?\s*[-'’]?\s*\d{2,4})\W*$", re.I)


@dataclass
class Stats:
    elements: int = 0
    logos: int = 0
    small_images: int = 0
    chart_text_inside: int = 0
    chart_labels_near: int = 0
    disclaimer: int = 0
    page_furniture: int = 0
    stray_letters: int = 0
    duplicate_images: int = 0
    empty: int = 0
    ocr: dict = field(default_factory=dict)


def text_of(el: dict) -> str:
    if el.get("content"):
        return str(el["content"])
    parts = []
    for key in ("kids", "list items", "rows", "cells"):
        for k in el.get(key) or []:
            t = text_of(k)
            if t:
                parts.append(t)
    return " ".join(parts)


def area(b: list[float]) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def inside(b: list[float], box: list[float], tol: float = BOX_TOLERANCE) -> bool:
    return b[0] >= box[0] - tol and b[2] <= box[2] + tol and b[1] >= box[1] - tol and b[3] <= box[3] + tol


def near(b: list[float], box: list[float], margin: float = CHART_MARGIN) -> bool:
    return inside(b, [box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin], 0)


def label_like(text: str) -> bool:
    t = text.strip()
    if not t:
        return True
    if LABEL_LIKE.match(t) or DATE_LIKE.match(t):
        return True
    return len(t) <= 40 and len(t.split()) <= 5 and not t.endswith((".", "!", "?")) and not KEEP_NEAR_CHART.match(t)


def is_disclaimer(text: str) -> bool:
    # OCR часто пишет такие блоки латиницей-двойником («Bce права защuщены») — сверяем по кириллической версии
    t = text.translate(LAT2CYR)
    return any(p.search(t) for p in DISCLAIMER)


def _norm(text: str) -> str:
    return re.sub(r"[\W\d_]+", " ", text.translate(LAT2CYR).lower()).strip()


def running_texts(kids: list[dict], pages: int) -> set[str]:
    """Короткие тексты, повторяющиеся на большинстве страниц, — колонтитулы («Центр макроэкономического анализа»)."""
    if pages < 2:
        return set()
    seen: dict[str, set[int]] = {}
    for k in kids:
        if k.get("type") in ("paragraph", "heading"):
            t = _norm(text_of(k))
            if t and len(t) <= 80:
                seen.setdefault(t, set()).add(k.get("page number") or 0)
    return {t for t, ps in seen.items() if len(ps) >= max(2, (pages + 1) // 2)}


def flatten(kids: list[dict]) -> list[dict]:
    """Верхний уровень документа; вложенные секции (если есть) разворачиваются."""
    out = []
    for k in kids:
        if k.get("type") in ("section", "group", "text block") and k.get("kids"):
            out += flatten(k["kids"])
        else:
            out.append(k)
    return out


def clean_elements(doc: dict, stats: Stats) -> list[dict]:
    kids = flatten(doc.get("kids") or [])
    stats.elements = len(kids)
    last_page = doc.get("number of pages") or max((k.get("page number") or 1 for k in kids), default=1)

    charts: dict[int, list[list[float]]] = {}
    for k in kids:
        if k.get("type") == "image" and k.get("bounding box"):
            alt = k.get("alt") or ""
            if LOGO_ALT.search(alt) or area(k["bounding box"]) < MIN_IMAGE_AREA:
                continue
            charts.setdefault(k.get("page number") or 0, []).append(k["bounding box"])

    furniture = running_texts(kids, last_page)
    out: list[dict] = []
    disclaimer_started = False
    alts: set[str] = set()
    kept_furniture: set[str] = set()
    for k in kids:
        t, page, box = k.get("type"), k.get("page number") or 0, k.get("bounding box")
        if t in ("header", "footer"):
            stats.page_furniture += 1
            continue
        if t == "image":
            alt = (k.get("alt") or "").strip()
            if disclaimer_started:
                stats.disclaimer += 1
                continue
            if LOGO_ALT.search(alt):
                stats.logos += 1
                continue
            if not box or area(box) < MIN_IMAGE_AREA or not alt:
                stats.small_images += 1
                continue
            if alt in alts:
                stats.duplicate_images += 1
                continue
            alts.add(alt)
            out.append(k)
            continue
        text = text_of(k).strip()
        if not text:
            stats.empty += 1
            continue
        if len(text) <= 2:                      # «А» логотипа в текстовом слое
            stats.stray_letters += 1
            continue
        if t == "heading" and DISCLAIMER_SECTION.search(text.translate(LAT2CYR)):
            disclaimer_started = True           # «Контакты и дисклеймер» — дальше до конца документа служебное
        if disclaimer_started or (page == last_page and is_disclaimer(text)):
            disclaimer_started = True
            stats.disclaimer += 1
            continue
        if is_disclaimer(text):
            stats.disclaimer += 1
            continue
        nt = _norm(text)
        if nt in furniture:
            # первое вхождение на первой странице — это обычно название документа, его оставляем
            if not (page == 1 and nt not in kept_furniture):
                stats.page_furniture += 1
                continue
            kept_furniture.add(nt)
        if box and t != "table":
            boxes = charts.get(page, [])
            if any(inside(box, c) for c in boxes):
                stats.chart_text_inside += 1
                continue
            if t != "heading" and any(near(box, c) for c in boxes) and label_like(text):
                stats.chart_labels_near += 1
                continue
        out.append(k)
    return out


# --- Markdown ------------------------------------------------------------------------

def _cell_text(cell: dict) -> str:
    return " ".join(text_of(cell).split()).replace("|", "/")


def render_table(el: dict) -> str:
    rows = el.get("rows") or []
    grid = [[_cell_text(c) for c in (r.get("cells") or [])] for r in rows]
    grid = [r for r in grid if any(r)]
    if not grid:
        return text_of(el)
    width = max(len(r) for r in grid)
    grid = [r + [""] * (width - len(r)) for r in grid]
    lines = ["| " + " | ".join(grid[0]) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(r) + " |" for r in grid[1:]]
    return "\n".join(lines)


def render(elements: list[dict]) -> list[tuple[str, str]]:
    """→ [(kind, markdown)]; kind: heading | text | list | table | image — нужен, чтобы OCR-фикс не трогал картинки."""
    return [(k, md) for k, md, _ in render_with_pages(elements)]


def render_with_pages(elements: list[dict]) -> list[tuple[str, str, int | None]]:
    blocks = []
    for el in elements:
        t, page = el.get("type"), el.get("page number")
        before = len(blocks)
        if t == "heading":
            level = min(int(el.get("heading level") or 1), 6)
            blocks.append(("heading", "#" * level + " " + " ".join(text_of(el).split())))
        elif t == "image":
            alt = " ".join((el.get("alt") or "").split()).replace("]", ")")
            blocks.append(("image", f"![{alt}](<{el.get('source', '')}>)"))
        elif t == "list":
            items = [" ".join(text_of(i).split()) for i in el.get("list items") or []]
            blocks.append(("list", "\n".join(f"- {i}" for i in items if i)))
        elif t == "table":
            blocks.append(("table", render_table(el)))
        else:
            blocks.append(("text", " ".join(text_of(el).split())))
        if len(blocks) > before:
            blocks[-1] = (*blocks[-1], page)
    return [b for b in blocks if b[1].strip()]


def llm_client():
    from openai import OpenAI

    key = os.getenv("LLM_API_KEY")
    if not key:
        return None, None
    base = os.getenv("LLM_API_BASE_URL", "https://changellenge.up.railway.app/v1")
    return OpenAI(base_url=base, api_key=key, timeout=120, max_retries=1), os.getenv("LLM_FAST_MODEL",
                                                                                   "google/gemma-4-26b-a4b-it")


def process(path: Path, out_dir: Path, use_llm: bool) -> Stats:
    doc = json.loads(path.read_text("utf-8"))
    stats = Stats()
    blocks = render_with_pages(clean_elements(doc, stats))
    report = FixReport()
    texts = []
    for kind, md, _ in blocks:
        if kind in ("text", "heading", "list", "table"):
            md, n = fix_homoglyphs(md)
            report.homoglyphs += n
        texts.append(md)
    if use_llm:
        client, model = llm_client()
        if client is None:
            print("LLM_API_KEY не задан — исправление OCR через LLM пропущено", file=sys.stderr)
        else:
            idx = [i for i, b in enumerate(blocks) if b[0] in ("text", "heading", "list")]
            fixed = llm_fix([texts[i] for i in idx], client, model, report)
            for i, t in zip(idx, fixed):
                texts[i] = t
    stats.ocr = asdict(report)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{path.stem}.md").write_text("\n\n".join(texts) + "\n", "utf-8")
    with (out_dir / f"{path.stem}.blocks.jsonl").open("w", encoding="utf-8") as f:
        path_h: list[str] = []
        for (kind, _, page), md in zip(blocks, texts):
            if kind == "heading":
                level = len(md) - len(md.lstrip("#"))
                path_h = path_h[: level - 1] + [md.lstrip("#").strip()]
            f.write(json.dumps({"kind": kind, "text": md, "page": page, "headings": list(path_h)},
                               ensure_ascii=False) + "\n")
    (out_dir / f"{path.stem}.clean.json").write_text(json.dumps(asdict(stats), ensure_ascii=False, indent=2), "utf-8")
    return stats


def main() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv(HERE / ".env")
    except ImportError:
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("paths", nargs="+", metavar="PATH", help="JSON opendataloader-pdf и/или каталоги с ними")
    ap.add_argument("-o", "--out", default=str(HERE / "clean"), help="каталог результата")
    ap.add_argument("--no-llm", action="store_true", help="без LLM: только детерминированная очистка")
    args = ap.parse_args()
    files: list[Path] = []
    for raw in args.paths:
        p = Path(raw)
        files += sorted(x for x in p.glob("*.json") if not x.name.endswith(".clean.json")) if p.is_dir() else [p]
    for f in files:
        s = process(f, Path(args.out), not args.no_llm)
        o = s.ocr
        print(f"{f.name}: логотипов {s.logos}, текста в графиках {s.chart_text_inside}+{s.chart_labels_near}, "
              f"дисклеймер {s.disclaimer}, OCR: двойники {o['homoglyphs']}, LLM {o['llm_fixes']}"
              f"/{o['suspicious']} (отклонено {len(o['rejected'])}, {o['cost_rub']:.3f} ₽)")


if __name__ == "__main__":
    main()
