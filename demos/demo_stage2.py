from __future__ import annotations

from pprint import pprint

from ai_api_framework.core.config.settings import load_settings
from ai_api_framework.core.logging.logger import init_logger
from ai_api_framework.stage2.pipeline import Stage2Pipeline



def main() -> None:
    settings = load_settings()
    logger = init_logger(settings)
    logger.info("Starting stage2 demo...")

    pipeline = Stage2Pipeline(settings)
    result = pipeline.run("swagger/examples/demo_openapi.json")
    pprint(result)
    logger.info("Stage2 demo completed")


if __name__ == "__main__":
    main()
