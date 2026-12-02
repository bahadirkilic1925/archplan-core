"""Çizim dili (stil kataloğu): katman adı, kalem, renk, yazı ölçüleri. Geometri içermez."""
from __future__ import annotations

from pathlib import Path

import yaml

_YOL = Path(__file__).resolve().parent / "katalog.yaml"


def yukle() -> dict:
    return yaml.safe_load(_YOL.read_text(encoding="utf-8"))


def katman(stil: dict, grup: str, anahtar: str) -> tuple[str, int, int]:
    k = stil[grup]["katmanlar"][anahtar]
    return str(k["ad"]), int(k["lw"]), int(k["renk"])
