"""Geometría del escritorio virtual, sin enumerar ventanas ni leer contenido."""

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

MONITOR_DEFAULTTONEAREST = 2


@dataclass(frozen=True)
class WorkArea:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    def fit(self, x: int, y: int, w: int, h: int) -> tuple[int, int]:
        """Mantiene el panel en el monitor elegido, también con coordenadas negativas."""

        return (
            max(self.left, min(x, self.right - w)),
            max(self.top, min(y, self.bottom - h)),
        )


class _MonitorInfo(ctypes.Structure):
    """Estructura MONITORINFO de Win32 (incluye el área sin barra de tareas)."""

    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _windows_work_area(x: int, y: int) -> WorkArea | None:
    try:
        # Windows devuelve coordenadas absolutas del escritorio virtual.
        loader = getattr(ctypes, "WinDLL", None)
        if loader is None:
            return None
        api = loader("user32", use_last_error=True)
        from_point, get_info = api.MonitorFromPoint, api.GetMonitorInfoW
        from_point.argtypes = [wintypes.POINT, wintypes.DWORD]
        from_point.restype = wintypes.HANDLE
        get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MonitorInfo)]
        get_info.restype = wintypes.BOOL
        monitor = from_point(wintypes.POINT(x, y), MONITOR_DEFAULTTONEAREST)
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if monitor and get_info(monitor, ctypes.byref(info)):
            work = info.rcWork
            area = WorkArea(work.left, work.top, work.right, work.bottom)
            if area.width > 0 and area.height > 0:
                return area
    except (OSError, AttributeError):
        return None
    return None


def work_area(x: int, y: int, fallback: WorkArea) -> WorkArea:
    """Usa el monitor Windows más cercano o las dimensiones de pantalla de Tk."""

    if os.name == "nt":
        return _windows_work_area(x, y) or fallback
    return fallback


def absolute_geometry(width: int, height: int, x: int, y: int) -> str:
    """El prefijo + mantiene las coordenadas absolutas incluso en formato +-N."""

    return f"{width}x{height}+{x}+{y}"
