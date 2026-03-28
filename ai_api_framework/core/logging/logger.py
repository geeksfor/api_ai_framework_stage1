from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger

from ai_api_framework.core.config.settings import AppSettings


def init_logger(settings: AppSettings):
    '''
    因为 loguru 的 logger 是全局对象，如果之前已经配置过一次，再重复添加，就可能出现：
    控制台重复打印
    文件重复写入
    '''
    logger.remove()

    outputs_dir = Path(settings.outputs_dir)
    outputs_dir.mkdir(parents=True, exist_ok=True)
    log_file = outputs_dir / settings.logging.file_name

    logger.add(
        sys.stdout,
        level=settings.logging.level.upper(),
        format="<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>",
        enqueue=False,
        backtrace=False,
        diagnose=False,
    )
    logger.add(
        str(log_file),
        level=settings.logging.level.upper(),
        rotation="10 MB",
        retention=5,
        encoding="utf-8",
        enqueue=False,
        backtrace=False,
        diagnose=False,
    )
    return logger
