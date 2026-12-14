"""Presencia local en Windows: solo nombres de ejecutables, sin sesiones ni credenciales."""

import ctypes
import os
from collections.abc import Set
from ctypes import wintypes

# agy.exe y los procesos genéricos del IDE no demuestran que Antigravity o
# la extensión Copilot estén abiertos.
EXECUTABLES = {
    "codex": frozenset({"codex.exe"}),
    "cursor": frozenset({"cursor.exe"}),
    "claude": frozenset({"claude.exe"}),
    "qwen-code": frozenset({"qwen.exe"}),
    "hermes": frozenset({"hermes.exe"}),
    "antigravity": frozenset({"antigravity.exe"}),
    # La aplicación oficial de escritorio usa github.exe; la CLI, copilot.exe.
    "copilot": frozenset({"github.exe", "copilot.exe"}),
}
KNOWN_NAMES = frozenset().union(*EXECUTABLES.values())
TH32CS_SNAPPROCESS = 0x00000002
ERROR_NO_MORE_FILES = 18


class _ProcessEntry(ctypes.Structure):
    """Estructura PROCESSENTRY32W del inventario de procesos de Win32."""

    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def _external_names(entries: list[tuple[int, int, str]], own_pid: int) -> frozenset[str]:
    """Omite los procesos del widget, incluido el app-server que abre para medir."""

    children: dict[int, list[int]] = {}
    for pid, parent, _ in entries:
        children.setdefault(parent, []).append(pid)
    own = {own_pid}
    pending = [own_pid]
    while pending:
        for pid in children.get(pending.pop(), ()):
            if pid not in own:
                own.add(pid)
                pending.append(pid)
    return frozenset(
        exe.casefold()
        for pid, _, exe in entries
        if pid not in own and exe.casefold() in KNOWN_NAMES
    )


def read_windows_processes() -> frozenset[str] | None:
    """Lee ejecutables reconocidos, o None cuando Win32 no pudo comprobarlos."""

    if os.name != "nt":
        return None
    try:
        # Declarar los tipos evita truncar handles en Windows de 64 bits.
        loader = getattr(ctypes, "WinDLL", None)
        last_error = getattr(ctypes, "get_last_error", None)
        if loader is None or last_error is None:
            return None
        kernel = loader("kernel32", use_last_error=True)
        create = kernel.CreateToolhelp32Snapshot
        create.argtypes = [wintypes.DWORD, wintypes.DWORD]
        create.restype = wintypes.HANDLE
        first, move_next = kernel.Process32FirstW, kernel.Process32NextW
        for read in (first, move_next):
            read.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
            read.restype = wintypes.BOOL
        close = kernel.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close.restype = wintypes.BOOL
        handle = create(TH32CS_SNAPPROCESS, 0)
        if handle in (None, ctypes.c_void_p(-1).value):
            return None
        try:
            entry = _ProcessEntry()
            entry.dwSize = ctypes.sizeof(entry)
            if not first(handle, ctypes.byref(entry)):
                return None
            entries = []
            while True:
                entries.append((entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile))
                if not move_next(handle, ctypes.byref(entry)):
                    break
            if last_error() != ERROR_NO_MORE_FILES:
                return None
            return _external_names(entries, os.getpid())
        finally:
            close(handle)
    except (OSError, AttributeError):
        return None


def application_is_open(platform_id: str, processes: Set[str] | None) -> bool | None:
    """Distingue aplicación detectada, no detectada y monitor no disponible."""

    names = EXECUTABLES.get(platform_id)
    if processes is None or names is None:
        return None
    detected = not names.isdisjoint(processes)
    # Node wrappers do not have a dedicated process name; absence is inconclusive.
    return None if not detected and platform_id in {"claude", "qwen-code"} else detected
