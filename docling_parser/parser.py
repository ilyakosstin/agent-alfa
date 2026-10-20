"""Парсер PDF на docling с VLM Qwen3-VL через OpenAI-совместимый API (routerai.ru).

Используется VlmPipeline: страница рендерится в картинку, VLM возвращает
Markdown, docling собирает из него DoclingDocument. Layout/OCR-модели docling
в этом пайплайне не запускаются.

Результат для каждого PDF в <out>/<stem>/:
    document.md      -- текст документа в Markdown
    document.json    -- DoclingDocument (структура, страницы)
    pages/pNNN.png   -- изображения страниц
    images/*.png     -- встроенные изображения документа (если есть)

Запуск:  python parser.py [-d каталог_с_pdf] [-o каталог_результата]
"""
import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import VlmPipelineOptions
from docling.datamodel.pipeline_options_vlm_model import ApiVlmOptions, ResponseFormat
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.pipeline.vlm_pipeline import VlmPipeline

HERE = Path(__file__).resolve().parent

PROMPT = (
    "Convert this page to markdown. Do not miss any text and only output the bare markdown! "
    "Preserve headings, lists and tables (as markdown tables). Keep the original language. "
    "For charts and figures, write a short description with the key numbers, titles and axis labels."
)


def build_converter() -> DocumentConverter:
    load_dotenv(HERE / ".env")
    api_key = os.getenv("ROUTERAI_API_KEY")
    if not api_key:
        sys.exit("ROUTERAI_API_KEY не задан в bank_parser/.env")
    base_url = os.getenv("ROUTERAI_BASE_URL", "https://routerai.ru/api/v1").rstrip("/")
    model = os.getenv("VLM_MODEL", "qwen/qwen3-vl-30b-a3b-instruct")

    vlm_options = ApiVlmOptions(
        url=f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        params={"model": model, "max_tokens": 4096},
        prompt=PROMPT,
        response_format=ResponseFormat.MARKDOWN,
        scale=2.0,
        timeout=180,
        temperature=0.0,
    )
    pipeline_options = VlmPipelineOptions(
        enable_remote_services=True,  # без этого docling не пустит запросы к API
        vlm_options=vlm_options,
        generate_page_images=True,
        generate_picture_images=True,
    )
    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline, pipeline_options=pipeline_options
            )
        }
    )


def process_pdf(converter: DocumentConverter, pdf_path: Path, out_root: Path) -> None:
    out = out_root / pdf_path.stem
    (out / "pages").mkdir(parents=True, exist_ok=True)
    (out / "images").mkdir(exist_ok=True)

    result = converter.convert(pdf_path)
    doc = result.document

    (out / "document.md").write_text(doc.export_to_markdown(), encoding="utf-8")
    doc.save_as_json(out / "document.json")

    for page_no, page in doc.pages.items():
        if page.image is not None and page.image.pil_image is not None:
            page.image.pil_image.save(out / "pages" / f"p{page_no:03d}.png")

    n_pics = 0
    for pic in doc.pictures:
        img = pic.get_image(doc)
        if img is not None:
            n_pics += 1
            img.save(out / "images" / f"picture_{n_pics:03d}.png")

    print(f"{pdf_path.name}: {len(doc.pages)} стр., картинок: {n_pics}, статус: {result.status.value}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("-d", "--dir", nargs="?", default=str(HERE), help="каталог с PDF (по умолчанию bank_parser)")
    ap.add_argument("-o", "--out", default=str(HERE / "output"), help="каталог результата")
    args = ap.parse_args()

    pdfs = sorted(Path(args.dir).rglob("*.pdf"))
    if not pdfs:
        sys.exit(f"В {args.dir} нет PDF-файлов")
    
    converter = build_converter()
    
    for pdf in pdfs:
        process_pdf(converter, pdf, Path(args.out))


if __name__ == "__main__":
    main()
