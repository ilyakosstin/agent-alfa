"""Hybrid-сервер opendataloader-pdf, у которого описание изображений делает ваш VLM на routerai.ru.

Штатный `opendataloader-pdf-hybrid --enrich-picture-description` описывает картинки локальной
SmolVLM-256M. Здесь `create_converter` сервера оборачивается: после штатной сборки конвертера
в его опции подставляется PictureDescriptionApiOptions (OpenAI-совместимый API) и включается
enable_remote_services. Локальная SmolVLM при этом не загружается.

Все аргументы командной строки передаются штатному серверу как есть (--port, --host, --ocr-lang,
--enrich-picture-description, --picture-area-threshold ...). Запуск обычно через server.sh.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent

PROMPT = (
    "Изображение из аналитического отчёта банка. Отвечай ТОЛЬКО на русском языке, "
    "названия рядов и подписей оставляй как на изображении. "
    "Если это график или диаграмма: укажи заголовок, тип графика, подписи осей и единицы измерения, "
    "названия рядов из легенды, ключевые значения и основной тренд. "
    "Если это таблица: перепиши её содержимое. "
    "Если это логотип или фото: опиши одной фразой. "
    "Используй только то, что видно на изображении: не додумывай годы, значения и подписи, "
    "которых на нём нет (если у оси даты без года, год не указывай)."
)


def main() -> None:
    load_dotenv(HERE / ".env")
    api_key = os.getenv("ROUTERAI_API_KEY")
    if not api_key:
        sys.exit("ROUTERAI_API_KEY не задан в bank_parser3/.env")
    base_url = os.getenv("ROUTERAI_BASE_URL", "https://routerai.ru/api/v1").rstrip("/")
    model = os.getenv("VLM_MODEL", "qwen/qwen3-vl-30b-a3b-instruct")

    from docling.datamodel.pipeline_options import PictureDescriptionApiOptions
    from docling.datamodel.base_models import InputFormat
    from opendataloader_pdf import hybrid_server

    original_create_converter = hybrid_server.create_converter

    def create_converter(*args, **kwargs):
        converter = original_create_converter(*args, **kwargs)
        if kwargs.get("enrich_picture_description"):
            options = converter.format_to_options[InputFormat.PDF].pipeline_options
            options.enable_remote_services = True  # без этого docling не пустит запросы к API
            options.picture_description_options = PictureDescriptionApiOptions(
                url=f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                params={"model": model, "max_tokens": 1024, "temperature": 0.0},
                prompt=kwargs.get("picture_description_prompt") or PROMPT,
                timeout=180,
                concurrency=4,
                picture_area_threshold=kwargs.get("picture_area_threshold", 0.0),
            )
        return converter

    # create_app и профильные конвертеры ищут create_converter в глобалах модуля при вызове
    hybrid_server.create_converter = create_converter
    hybrid_server.main()


if __name__ == "__main__":
    main()
