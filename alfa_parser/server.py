"""Hybrid-сервер opendataloader-pdf, у которого описание изображений делает VLM через OpenAI-совместимый API.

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
    "Изображение из аналитического отчёта банка. Отвечай ТОЛЬКО на русском языке, одним абзацем, без markdown. "
    "Если это логотип, эмблема, декоративный элемент или фото без данных — ответь ровно словом LOGO. "
    "Если это график или диаграмма: 1) заголовок (как на изображении, если есть) и что показано, с единицами; "
    "2) какие ряды сравниваются; 3) основной тренд или вывод одним-двумя предложениями и 2–3 самых важных значения "
    "(последнее, максимум/минимум). НЕ перечисляй подписи осей, все точки, даты и цвета линий. "
    "Если это таблица: перепиши её содержимое строками «показатель: значения». "
    "Используй только то, что видно на изображении: не додумывай годы, значения и подписи, "
    "которых на нём нет (если у оси даты без года, год не указывай)."
)


def main() -> None:
    load_dotenv(HERE / ".env")
    # По умолчанию — LLM API кейса (Qwen3-VL из списка разрешённых моделей); ROUTERAI_* оставлены для совместимости
    api_key = os.getenv("VLM_API_KEY") or os.getenv("ROUTERAI_API_KEY")
    if not api_key:
        sys.exit("VLM_API_KEY не задан в bank_parser3/.env")
    base_url = (os.getenv("VLM_API_BASE_URL") or os.getenv("ROUTERAI_BASE_URL")
                or "https://changellenge.up.railway.app/v1").rstrip("/")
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
                params={"model": model, "max_tokens": 400, "temperature": 0.0},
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
