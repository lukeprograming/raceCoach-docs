"""
RaceCoach — configuração central de logging.

Log file : ~/.local/share/racecoach/racecoach.log  (rotativo 2 MB × 3)
Console  : INFO e acima
Arquivo  : DEBUG e acima (tudo)

Uso em qualquer módulo:
    from log_setup import get_logger
    log = get_logger("NomeDoModulo")
    log.info("Container iniciado.")
    log.warning("GPU indisponível — usando CPU.")
    log.error("Erro ao conectar: %s", err)
"""

import logging
import os
from logging.handlers import RotatingFileHandler

LOG_DIR  = os.path.expanduser("~/.local/share/racecoach")
LOG_FILE = os.path.join(LOG_DIR, "racecoach.log")
_FMT     = "%(asctime)s [%(name)-12s] %(levelname)-7s %(message)s"
_DFMT    = "%Y-%m-%d %H:%M:%S"

_configured = False


def _configure():
    global _configured
    if _configured:
        return
    _configured = True

    os.makedirs(LOG_DIR, exist_ok=True)

    root = logging.getLogger("racecoach")
    root.setLevel(logging.DEBUG)
    if root.handlers:
        return  # já configurado (evita duplicatas em reloads)

    # Arquivo rotativo: 2 MB × 3 backups → ~6 MB total
    fh = RotatingFileHandler(
        LOG_FILE, maxBytes=2_097_152, backupCount=3, encoding="utf-8"
    )
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(_FMT, _DFMT))
    root.addHandler(fh)

    # Console — INFO e acima (não polui com DEBUG)
    sh = logging.StreamHandler()
    sh.setLevel(logging.INFO)
    sh.setFormatter(logging.Formatter(_FMT, _DFMT))
    root.addHandler(sh)


def get_logger(name: str) -> logging.Logger:
    """Retorna logger filho de 'racecoach' com o nome indicado."""
    _configure()
    return logging.getLogger(f"racecoach.{name}")
