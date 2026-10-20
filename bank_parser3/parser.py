"""Парсер PDF на opendataloader-pdf (hybrid-режим) с описанием изображений через VLM.

Перед запуском поднимите сервер:  ./server.sh
Сервер распознаёт страницы (docling + OCR) и описывает картинки/диаграммы вашей моделью на
routerai.ru; Java-клиент opendataloader-pdf собирает итоговые файлы.

Результат в <out>/ для каждого PDF:
    <имя>.json   -- структура с bbox, типами элементов и описаниями картинок
    <имя>.md     -- текст в Markdown
    <имя>_images/ -- извлечённые изображения

Запуск:  python parser.py [-o каталог_результата] [--url URL_сервера] PATH [PATH ...]
Пример:  python parser.py a.pdf b.pdf ../analit
"""
import argparse
import sys
import urllib.request
from pathlib import Path

import opendataloader_pdf

HERE = Path(__file__).resolve().parent


def collect_pdfs(paths: list[str]) -> list[Path]:
    pdfs: dict[Path, None] = {}  # dict сохраняет порядок и убирает дубли
    for raw in paths:
        p = Path(raw).expanduser().resolve()
        if p.is_dir():
            found = sorted(p.rglob("*.pdf"))
            if not found:
                print(f"{raw}: в каталоге нет PDF-файлов", file=sys.stderr)
            pdfs.update(dict.fromkeys(found))
        elif p.is_file() and p.suffix.lower() == ".pdf":
            pdfs[p] = None
        else:
            sys.exit(f"{raw}: не PDF-файл и не каталог")
    if not pdfs:
        sys.exit("Нет PDF-файлов для обработки")

    by_stem: dict[str, Path] = {}
    for p in pdfs:
        if p.stem in by_stem:  # файлы пишутся в один каталог по имени, одинаковые имена затёрли бы друг друга
            sys.exit(f"Одинаковое имя файла: {by_stem[p.stem]} и {p}")
        by_stem[p.stem] = p
    return list(pdfs)


def check_server(url: str) -> None:
    try:
        with urllib.request.urlopen(f"{url.rstrip('/')}/health", timeout=5) as r:
            if r.status != 200:
                raise OSError(f"HTTP {r.status}")
    except OSError as e:
        sys.exit(f"Сервер {url} недоступен ({e}). Запустите ./server.sh")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("paths", nargs="+", metavar="PATH", help="PDF-файлы и/или каталоги с PDF (каталоги обходятся рекурсивно)")
    ap.add_argument("-o", "--out", default=str(HERE / "output"), help="каталог результата")
    ap.add_argument("--url", default="http://127.0.0.1:5003", help="адрес hybrid-сервера (по умолчанию http://127.0.0.1:5003, как в server.sh)")
    args = ap.parse_args()

    pdfs = collect_pdfs(args.paths)
    check_server(args.url)
    Path(args.out).mkdir(parents=True, exist_ok=True)

    # Один вызов на все файлы: каждый convert() запускает JVM, поэтому батчим.
    opendataloader_pdf.convert(
        input_path=[str(p) for p in pdfs],
        output_dir=args.out,
        format="json,markdown",
        hybrid="docling-fast",
        hybrid_mode="full",  # full обязателен: иначе enrich (описания картинок) не применяется
        hybrid_url=args.url,
        hybrid_timeout="900000",  # мс; описание картинок через внешний API может занять время
        image_output="external",
        image_format="png",
    )
    for p in pdfs:
        print(f"{p.name}: готово -> {args.out}/{p.stem}.json, {p.stem}.md")


if __name__ == "__main__":
    main()
