"""Application entrypoint with Windows High-DPI awareness."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk

from src.gui.app import DuplicateReclaimerApp


def enable_windows_high_dpi() -> None:
    """Enable per-monitor / system DPI awareness on Windows 10/11."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> None:
    """Launch the Duplicate File Finder & Space Reclamation Engine studio."""
    enable_windows_high_dpi()
    root = tk.Tk()
    DuplicateReclaimerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
