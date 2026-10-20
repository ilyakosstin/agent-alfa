"""Парсер PDF на MinerU 4 с двумя режимами.

    --mode native  -- нативные модели MinerU (tier basic: layout/таблицы/формулы/OCR на ONNX, CPU).
                      Внешних запросов нет.
    --mode vlm     -- VLM по OpenAI-совместимому API (routerai.ru): tier standard, MinerU
                      шлёт страницы на model.vlm.server_url вместо локального движка.

Результат для каждого PDF в <out>/<mode>/<stem>/:
    document.md      -- текст в Markdown
    middle_json.json, structured_content.json, model_output.json -- структура и сырой вывод MinerU
    images/*.jpg     -- вырезанные изображения/графики/таблицы

Запуск:  python parser.py --mode native|vlm [-o каталог_результата] PATH [PATH ...]
Пример:  python parser.py --mode vlm a.pdf b.pdf ../analit
"""
import argparse
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
BIN = Path(sys.executable).parent  # mineru-kit лежит рядом с python из этого venv

# анализ изображений (описания диаграмм/картинок) MinerU включает только на effort=xhigh, то есть tier advanced
TIERS = {"native": "basic", "vlm": "advanced"} # it was standard


def build_env(mode: str) -> dict[str, str]:
    load_dotenv(HERE / ".env")
    env = os.environ.copy()
    env["MINERU_HOME"] = str(HERE / ".mineru_home")  # конфиг и модели храним внутри bank_parser2
    if mode == "vlm":
        api_key = os.getenv("ROUTERAI_API_KEY")
        if not api_key:
            sys.exit("ROUTERAI_API_KEY не задан в bank_parser2/.env")
        env["MINERU_MODEL_VLM_SERVER_URL"] = os.getenv("ROUTERAI_BASE_URL", "https://routerai.ru/api/v1")
        env["MINERU_MODEL_VLM_API_KEY"] = api_key
        env["MINERU_MODEL_VLM_MODEL"] = os.getenv("VLM_MODEL", "qwen/qwen3-vl-30b-a3b-instruct")
        # старые переменные конфликтуют с model.vlm.* и валят запуск
        env.pop("MINERU_VL_API_KEY", None)
        env.pop("MINERU_VL_MODEL_NAME", None)
    else:
        for k in [k for k in env if k.startswith("MINERU_MODEL_VLM_")]:
            del env[k]  # в native-режиме внешний VLM не должен подхватиться случайно
    return env


def process_pdf(pdf: Path, mode: str, out_root: Path, env: dict[str, str]) -> bool:
    out = out_root / mode / pdf.stem
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [str(BIN / "mineru-kit"), "parse", str(pdf), "--tier", TIERS[mode], "-f", "zip", "-o", tmp]
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
        if proc.returncode != 0:
            print(f"{pdf.name}: ОШИБКА\n{proc.stderr[-1500:]}", file=sys.stderr)
            return False
        zips = list(Path(tmp).rglob("*.zip"))
        if not zips:
            print(f"{pdf.name}: MinerU не вернул zip", file=sys.stderr)
            return False
        with zipfile.ZipFile(zips[0]) as z:
            z.extractall(out)
    md = out / "markdown.md"
    if md.exists():
        md.rename(out / "document.md")
    n_img = len(list((out / "images").glob("*"))) if (out / "images").exists() else 0
    n_chars = len((out / "document.md").read_text(encoding="utf-8")) if (out / "document.md").exists() else 0
    print(f"{pdf.name}: режим={mode}, tier={TIERS[mode]}, символов: {n_chars}, изображений: {n_img}")
    return True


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
        if p.stem in by_stem:  # результат кладётся в папку по имени файла, одинаковые имена затёрли бы друг друга
            sys.exit(f"Одинаковое имя файла: {by_stem[p.stem]} и {p}")
        by_stem[p.stem] = p
    return list(pdfs)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--mode", choices=sorted(TIERS), required=True, help="native -- нативные модели, vlm -- VLM на routerai")
    ap.add_argument("paths", nargs="+", metavar="PATH", help="PDF-файлы и/или каталоги с PDF (каталоги обходятся рекурсивно)")
    ap.add_argument("-o", "--out", default=str(HERE / "output"), help="каталог результата")
    args = ap.parse_args()

    pdfs = collect_pdfs(args.paths)
    env = build_env(args.mode)
    results = [process_pdf(p, args.mode, Path(args.out), env) for p in pdfs]
    if not all(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
