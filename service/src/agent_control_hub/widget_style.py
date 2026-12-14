"""Paleta y escala lógica del panel de escritorio."""

from dataclasses import dataclass

BG = "#101927"
CARD = "#162131"
BORDER = "#263246"
TEXT = "#E6EDF9"
MUTED = "#8C9BB2"
BLUE = "#79B7FF"
GREEN = "#4EE0A4"
YELLOW = "#F9C977"
RED = "#FF858D"
PURPLE = "#A78BFA"
ORANGE = "#FFAA73"
TRACK = "#2D3C50"
CONTROL = "#213249"
FONT = "Segoe UI"

DEFAULT_WIDTH = 390
MIN_WIDTH = 340
MAX_WIDTH = 540
DEFAULT_HEIGHT = 530
MIN_HEIGHT = 160
MAX_HEIGHT = 860


@dataclass(frozen=True)
class Metrics:
    """Tk escala las fuentes; escalamos por separado los tamaños en píxeles."""

    scale: float

    def px(self, value: int) -> int:
        return max(1, round(value * self.scale))
