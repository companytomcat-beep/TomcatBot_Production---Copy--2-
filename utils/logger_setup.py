import logging
import os
from logging import StreamHandler, FileHandler, Formatter

try:
    from colorama import Fore, Style, init as _color_init
    _color_init(autoreset=True)
    COLORAMA_AVAILABLE = True
except Exception:
    COLORAMA_AVAILABLE = False


LOG_FORMAT = "%(asctime)s | %(levelname)s | %(module)s | %(message)s"


class _ColorFormatter(Formatter):
    LEVEL_COLORS = {
        'DEBUG': '\x1b[36m',  # cyan
        'INFO': '\x1b[32m',   # green
        'WARNING': '\x1b[33m',# yellow
        'ERROR': '\x1b[31m',  # red
        'CRITICAL': '\x1b[41m' # red background
    }

    def format(self, record):
        msg = super().format(record)
        if not COLORAMA_AVAILABLE:
            return msg
        color = self.LEVEL_COLORS.get(record.levelname, '')
        reset = '\x1b[0m'
        return f"{color}{msg}{reset}"


def setup_logging(log_level=logging.INFO, logfile_path=None):
    """Configure root logger with console and file handlers."""
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)

    # avoid duplicate handlers
    if logger.handlers:
        for h in list(logger.handlers):
            logger.removeHandler(h)

    # Console handler
    ch = StreamHandler()
    ch.setLevel(log_level)
    fmt = _ColorFormatter(LOG_FORMAT)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # File handler
    if logfile_path is None:
        base = os.path.dirname(os.path.dirname(__file__))
        logs_dir = os.path.join(base, 'logs')
        os.makedirs(logs_dir, exist_ok=True)
        logfile_path = os.path.join(logs_dir, 'tomcat.log')
    fh = FileHandler(logfile_path, encoding='utf-8')
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(Formatter(LOG_FORMAT))
    logger.addHandler(fh)

    return logger
