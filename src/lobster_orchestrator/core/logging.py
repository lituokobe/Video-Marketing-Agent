from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
import os
from threading import RLock

from lobster_orchestrator.core.settings import DEFAULT_LOG_PATH


_CONFIGURED = False


def _resolve_log_directory(raw_path: Path) -> Path:
    resolved = raw_path.expanduser()
    if resolved.suffix:
        return resolved.parent
    return resolved


class DailyFileHandler(logging.Handler):
    def __init__(self, log_dir: Path, encoding: str = "utf-8") -> None:
        super().__init__()
        self.log_dir = log_dir
        self.encoding = encoding
        self._lock = RLock()
        self._current_date = ""
        self._stream = None
        self._open_stream()

    def _daily_path(self) -> Path:
        stamp = datetime.now().strftime("%Y%m%d")
        return self.log_dir / f"{stamp}.log"

    def _open_stream(self) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        path = self._daily_path()
        self._stream = path.open("a", encoding=self.encoding)
        self._current_date = datetime.now().strftime("%Y%m%d")

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            now_date = datetime.now().strftime("%Y%m%d")
            with self._lock:
                if self._stream is None or self._current_date != now_date:
                    if self._stream is not None:
                        self._stream.close()
                    self._open_stream()
                if self._stream is not None:
                    self._stream.write(msg + "\n")
                    self._stream.flush()
        except Exception:
            self.handleError(record)

    def close(self) -> None:
        with self._lock:
            if self._stream is not None:
                self._stream.close()
                self._stream = None
        super().close()


def configure_logging() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return

    level_name = os.getenv("LOBSTER_LOG_LEVEL", "INFO").upper()
    log_level = getattr(logging, level_name, logging.INFO)
    log_path = Path(os.getenv("LOBSTER_LOG_PATH", str(DEFAULT_LOG_PATH))).expanduser()

    root = logging.getLogger()
    root.setLevel(log_level)
    root.handlers.clear()

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.setLevel(log_level)
    root.addHandler(stream_handler)

    try:
        log_dir = _resolve_log_directory(log_path)
        file_handler = DailyFileHandler(log_dir=log_dir, encoding="utf-8")
        file_handler.setFormatter(formatter)
        file_handler.setLevel(log_level)
        root.addHandler(file_handler)
    except OSError:
        root.warning("日志文件不可用，路径=%s，已降级为仅控制台输出", log_path)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(name)


def log_business(logger: logging.Logger, message: str, *args: object) -> None:
    logger.info("[业务] " + message, *args)


def log_db_read(logger: logging.Logger, message: str, *args: object) -> None:
    logger.info("[读库] " + message, *args)


def log_db_write(logger: logging.Logger, message: str, *args: object) -> None:
    logger.info("[写库] " + message, *args)


def log_db_audit(logger: logging.Logger, message: str, *args: object) -> None:
    logger.info("[审计] " + message, *args)
