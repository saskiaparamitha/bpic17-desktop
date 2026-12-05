"""
Entry point aplikasi desktop Process Mining Workbench (General-Purpose ala Disco).

Jalankan langsung dari root repository tanpa mengubah source code:
    python main.py
"""

from __future__ import annotations

import sys

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from src.main_window import APP_TITLE, MainWindow


def _apply_light_palette(app: QApplication) -> None:
    """
    Mengunci gaya Fusion dan palet warna terang agar teks tetap terbaca jelas
    saat sistem operasi (mis. Windows 11) memakai Dark Mode.
    """
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#F1F5F9"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#F8FAFC"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#0F172A"))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2563EB"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#64748B"))
    app.setPalette(palette)


def main() -> int:
    """Menginisialisasi QApplication dan menampilkan MainWindow."""
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    _apply_light_palette(app)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
