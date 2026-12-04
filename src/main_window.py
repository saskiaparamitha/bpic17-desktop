"""
Antarmuka GUI utama aplikasi desktop BPIC17 (Fitur F01–F07).

Mengintegrasikan modul Anggota 1–4 tanpa menulis ulang logika analisis di GUI:
- Impor & validasi XES (src/data_loader.py)
- Overview & statistik dasar (src/overview.py)
- Exercise 11.7 A–E (src/analysis_117.py)
- Exercise 11.15 & 11.18 (src/analysis_115_118.py)
- Exercise 11.22 (src/analysis_1122.py)
- Ekspor CSV (src/exporter.py)
- Background threading (src/workers.py) dan Case Explorer (src/case_explorer.py)
"""

from __future__ import annotations

import platform
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pm4py
import PySide6
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.case_explorer import CaseExplorerWidget
from src.contracts import AnalysisResult
from src.event_log_filter import EventLogFilterWidget
from src.exporter import build_summary_rows
from src.overview import format_timestamp
from src.petri_net_visualizer import PetriNetVisualizerWidget
from src.workers import AnalysisWorker, ExportWorker, LoadXesWorker

APP_TITLE = "BPIC17 Event Log Analyzer — Process Mining (Bab 11 FBPM)"

_STYLESHEET = """
* {
    font-family: "Segoe UI", Arial, sans-serif;
    color: #0F172A;
}
QMainWindow, QDialog {
    background-color: #F1F5F9;
    color: #0F172A;
}
QLabel, QCheckBox, QGroupBox {
    color: #0F172A;
}
QLineEdit, QTextEdit, QComboBox {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 5px 8px;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}
QTabWidget::pane {
    border: 1px solid #CBD5E1;
    background-color: #FFFFFF;
    border-radius: 6px;
}
QTabBar::tab {
    background-color: #E2E8F0;
    color: #334155;
    padding: 7px 14px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 4px;
}
QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #0F172A;
    font-weight: bold;
}
#Sidebar {
    background-color: #0F172A;
    color: #E2E8F0;
    border: none;
    font-size: 13px;
    padding: 8px 4px;
}
#Sidebar::item {
    padding: 11px 14px;
    margin: 2px 6px;
    border-radius: 6px;
    color: #CBD5E1;
}
#Sidebar::item:selected {
    background-color: #2563EB;
    color: #FFFFFF;
    font-weight: bold;
}
#Sidebar::item:hover:!selected {
    background-color: #1E293B;
}
#TopBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #CBD5E1;
}
#CardFrame {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
}
#InfoBanner {
    background-color: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 6px;
    padding: 8px 12px;
    color: #1E3A8A;
}
#WarnBanner {
    background-color: #FEF3C7;
    border: 1px solid #FDE68A;
    border-radius: 6px;
    padding: 8px 12px;
    color: #78350F;
}
#ErrorBanner {
    background-color: #FEE2E2;
    border: 1px solid #FECACA;
    border-radius: 6px;
    padding: 8px 12px;
    color: #991B1B;
}
#SubtleMeta {
    color: #475569;
    font-size: 12px;
}
#KpiValue {
    font-size: 20px;
    font-weight: bold;
    color: #0F172A;
}
#KpiTitle {
    font-size: 12px;
    color: #475569;
}
QPushButton {
    padding: 6px 14px;
    border-radius: 6px;
    border: 1px solid #CBD5E1;
    background-color: #FFFFFF;
    color: #0F172A;
}
QPushButton:hover {
    background-color: #F8FAFC;
    border-color: #94A3B8;
}
QPushButton:disabled {
    background-color: #E2E8F0;
    color: #94A3B8;
}
QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #1D4ED8;
    font-weight: bold;
}
QPushButton#PrimaryBtn:hover {
    background-color: #1D4ED8;
}
QPushButton#PrimaryBtn:disabled {
    background-color: #93C5FD;
    border-color: #93C5FD;
}
QPushButton#DangerBtn {
    background-color: #FFFFFF;
    color: #B91C1C;
    border: 1px solid #FCA5A5;
}
QPushButton#DangerBtn:hover {
    background-color: #FEF2F2;
}
QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFC;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    gridline-color: #E2E8F0;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}
QTableWidget::item {
    padding: 4px 6px;
}
QTableWidget::item:selected {
    background-color: #DBEAFE;
    color: #0F172A;
}
QHeaderView::section {
    background-color: #F8FAFC;
    color: #334155;
    padding: 6px;
    border: none;
    border-bottom: 1px solid #CBD5E1;
    border-right: 1px solid #E2E8F0;
    font-weight: bold;
}
"""


def _make_kpi_card(title: str, initial_value: str = "-") -> tuple[QFrame, QLabel]:
    """Membuat widget kartu KPI standar dengan judul dan nilai."""
    card = QFrame()
    card.setObjectName("CardFrame")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(12, 10, 12, 10)
    layout.setSpacing(4)

    title_lbl = QLabel(title)
    title_lbl.setObjectName("KpiTitle")
    value_lbl = QLabel(initial_value)
    value_lbl.setObjectName("KpiValue")
    value_lbl.setWordWrap(True)

    layout.addWidget(title_lbl)
    layout.addWidget(value_lbl)
    return card, value_lbl


def _configure_readonly_table(table: QTableWidget) -> None:
    """Mengatur properti tabel baca-saja yang konsisten di seluruh halaman."""
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.setAlternatingRowColors(True)


def _selected_first_col_text(table: QTableWidget) -> str | None:
    """Mengambil teks kolom pertama dari baris yang sedang dipilih pada tabel."""
    row = table.currentRow()
    if row < 0:
        return None
    item = table.item(row, 0)
    return item.text() if item else None


class AboutDialog(QDialog):
    """Dialog About berisi versi Python, PM4Py, dan dependensi utama untuk reproduksibilitas."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About — BPIC17 Event Log Analyzer")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("Aplikasi Desktop Analisis Event Log BPIC17")
        font = QFont()
        font.setPointSize(12)
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)

        desc = QLabel(
            "Menjawab Latihan Bab 11 FBPM (Exercise 11.7 A–E, 11.15, 11.18, dan 11.22) "
            "secara dinamis dari berkas XES tanpa angka jawaban statis (hard-code), "
            "lengkap dengan penelusuran Case Explorer dan ekspor CSV."
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        env_box = QGroupBox("Versi Environment & Dependensi Utama")
        env_layout = QGridLayout(env_box)
        versions = [
            ("Python", platform.python_version()),
            ("PM4Py", getattr(pm4py, "__version__", "unknown")),
            ("pandas", getattr(pd, "__version__", "unknown")),
            ("PySide6", getattr(PySide6, "__version__", "unknown")),
            ("Sistem Operasi", f"{platform.system()} {platform.release()}"),
        ]
        for row_idx, (pkg, ver) in enumerate(versions):
            lbl_pkg = QLabel(f"{pkg}:")
            lbl_pkg.setStyleSheet("font-weight: bold;")
            env_layout.addWidget(lbl_pkg, row_idx, 0)
            env_layout.addWidget(QLabel(ver), row_idx, 1)
        layout.addWidget(env_box)

        scope_lbl = QLabel(
            "Ruang lingkup Tahap 1: Analisis event log, filtering, agregasi level case, "
            "case evidence, dan ekspor CSV (tidak termasuk process discovery)."
        )
        scope_lbl.setWordWrap(True)
        scope_lbl.setObjectName("SubtleMeta")
        layout.addWidget(scope_lbl)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class MainWindow(QMainWindow):
    """Jendela utama aplikasi desktop BPIC17."""

    PAGE_DATASET = 0
    PAGE_OVERVIEW = 1
    PAGE_117 = 2
    PAGE_115_118 = 3
    PAGE_1122 = 4
    PAGE_EXPLORER = 5
    PAGE_EXPORT = 6
    PAGE_PETRI_NET = 7
    PAGE_FILTER = 8

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1240, 800)
        self.setMinimumSize(1024, 680)
        self.setStyleSheet(_STYLESHEET)

        # State aplikasi
        self._loaded_info: dict[str, Any] | None = None
        self._overview_data: dict[str, Any] | None = None
        self._overview_cases: list[dict[str, Any]] = []
        self._analysis_results: dict[str, AnalysisResult] = {}
        self._petri_net_results: dict[str, dict[str, Any]] = {}
        self._active_worker: Any = None
        self._current_117_code: str = "11.7A"

        self._setup_ui()
        self._update_action_states()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Top Bar
        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(14, 10, 14, 10)
        top_layout.setSpacing(10)

        self.active_dataset_label = QLabel("Dataset aktif: belum ada file XES dimuat")
        bold_font = QFont()
        bold_font.setBold(True)
        self.active_dataset_label.setFont(bold_font)
        top_layout.addWidget(self.active_dataset_label, stretch=1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(180)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        top_layout.addWidget(self.progress_bar)

        self.status_badge = QLabel("Siap")
        self.status_badge.setObjectName("SubtleMeta")
        top_layout.addWidget(self.status_badge)

        self.btn_open_xes_top = QPushButton("Buka File XES...")
        self.btn_open_xes_top.setObjectName("PrimaryBtn")
        self.btn_open_xes_top.clicked.connect(self.choose_and_load_xes)
        top_layout.addWidget(self.btn_open_xes_top)

        self.btn_run_all = QPushButton("Jalankan Semua Analisis")
        self.btn_run_all.setObjectName("PrimaryBtn")
        self.btn_run_all.clicked.connect(lambda: self.run_analysis("all"))
        top_layout.addWidget(self.btn_run_all)

        self.btn_reset_all = QPushButton("Reset Hasil")
        self.btn_reset_all.setObjectName("DangerBtn")
        self.btn_reset_all.clicked.connect(self.reset_all_analyses)
        top_layout.addWidget(self.btn_reset_all)

        self.btn_about = QPushButton("About")
        self.btn_about.clicked.connect(self.show_about_dialog)
        top_layout.addWidget(self.btn_about)

        outer.addWidget(top_bar)

        # Body: Sidebar + Stacked Pages
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.sidebar = QListWidget()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(235)
        self.sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        nav_items = [
            "1. Dataset & Status",
            "2. Overview Log",
            "3. Exercise 11.7 (A–E)",
            "4. Exercise 11.15 & 11.18",
            "5. Exercise 11.22",
            "6. Case Explorer",
            "7. Ekspor CSV",
            "8. Visualisasi Petri Net",
            "9. Filter Event Log",
        ]
        for label in nav_items:
            self.sidebar.addItem(QListWidgetItem(label))
        self.sidebar.setCurrentRow(0)
        self.sidebar.currentRowChanged.connect(self._on_nav_changed)
        body.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_dataset_page())
        self.stack.addWidget(self._build_overview_page())
        self.stack.addWidget(self._build_117_page())
        self.stack.addWidget(self._build_115_118_page())
        self.stack.addWidget(self._build_1122_page())
        self.stack.addWidget(self._build_explorer_page())
        self.stack.addWidget(self._build_export_page())
        self.stack.addWidget(self._build_petri_net_page())
        self.stack.addWidget(self._build_filter_page())

        stack_wrapper = QWidget()
        stack_layout = QVBoxLayout(stack_wrapper)
        stack_layout.setContentsMargins(16, 16, 16, 16)
        stack_layout.addWidget(self.stack)
        body.addWidget(stack_wrapper, stretch=1)

        outer.addLayout(body, stretch=1)

    def _build_dataset_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)

        # Header aksi pilih file
        pick_card = QFrame()
        pick_card.setObjectName("CardFrame")
        pick_layout = QHBoxLayout(pick_card)
        pick_layout.setContentsMargins(14, 12, 14, 12)
        pick_layout.setSpacing(10)

        self.dataset_path_edit = QLineEdit()
        self.dataset_path_edit.setReadOnly(True)
        self.dataset_path_edit.setPlaceholderText(
            "Pilih file .xes (mis. data/BPI Challenge 2017.xes)..."
        )
        pick_layout.addWidget(self.dataset_path_edit, stretch=1)

        self.btn_pick_file = QPushButton("Pilih & Muat File XES...")
        self.btn_pick_file.setObjectName("PrimaryBtn")
        self.btn_pick_file.clicked.connect(self.choose_and_load_xes)
        pick_layout.addWidget(self.btn_pick_file)

        layout.addWidget(pick_card)

        self.dataset_error_banner = QLabel("")
        self.dataset_error_banner.setObjectName("ErrorBanner")
        self.dataset_error_banner.setWordWrap(True)
        self.dataset_error_banner.setVisible(False)
        layout.addWidget(self.dataset_error_banner)

        # KPI Cards
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        c1, self.ds_status_val = _make_kpi_card("Status Impor", "Belum Dimuat")
        c2, self.ds_cases_val = _make_kpi_card("Total Case", "-")
        c3, self.ds_events_val = _make_kpi_card("Total Event", "-")
        c4, self.ds_opt_val = _make_kpi_card("Lifecycle & Resource", "-")
        for card in (c1, c2, c3, c4):
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        # Atribut & Log Aktivitas
        mid_split = QSplitter(Qt.Orientation.Horizontal)

        attr_card = QFrame()
        attr_card.setObjectName("CardFrame")
        attr_layout = QVBoxLayout(attr_card)
        attr_layout.setContentsMargins(12, 10, 12, 10)
        attr_title = QLabel("Validasi & Daftar Atribut XES")
        attr_title.setStyleSheet("font-weight: bold;")
        attr_layout.addWidget(attr_title)

        self.attr_summary_label = QLabel(
            "Atribut wajib: Case ID, concept:name, time:timestamp.\n"
            "Atribut opsional: lifecycle:transition, org:resource."
        )
        self.attr_summary_label.setWordWrap(True)
        attr_layout.addWidget(self.attr_summary_label)

        self.attr_table = QTableWidget(0, 2)
        self.attr_table.setHorizontalHeaderLabels(["Level", "Nama Atribut"])
        _configure_readonly_table(self.attr_table)
        self.attr_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.attr_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        attr_layout.addWidget(self.attr_table)
        mid_split.addWidget(attr_card)

        log_card = QFrame()
        log_card.setObjectName("CardFrame")
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(12, 10, 12, 10)
        log_title = QLabel("Jejak Proses & Pesan Aplikasi")
        log_title.setStyleSheet("font-weight: bold;")
        log_layout.addWidget(log_title)

        self.process_log_box = QTextEdit()
        self.process_log_box.setReadOnly(True)
        log_layout.addWidget(self.process_log_box)
        mid_split.addWidget(log_card)

        mid_split.setSizes([540, 480])
        layout.addWidget(mid_split, stretch=1)
        return page

    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)

        # Kontrol satuan & ketelitian (F02)
        ctrl_card = QFrame()
        ctrl_card.setObjectName("CardFrame")
        ctrl_layout = QHBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(12, 8, 12, 8)
        ctrl_layout.setSpacing(12)

        ctrl_layout.addWidget(QLabel("Satuan Durasi:"))
        self.unit_combo = QComboBox()
        self.unit_combo.addItem("Hari (days)", "days")
        self.unit_combo.addItem("Jam (hours)", "hours")
        self.unit_combo.currentIndexChanged.connect(self._refresh_overview_display)
        ctrl_layout.addWidget(self.unit_combo)

        ctrl_layout.addWidget(QLabel("Ketelitian Desimal:"))
        self.precision_combo = QComboBox()
        for dec in (1, 2, 4, 6):
            self.precision_combo.addItem(f"{dec} desimal", dec)
        self.precision_combo.setCurrentIndex(2)  # default 4 desimal
        self.precision_combo.currentIndexChanged.connect(self._refresh_overview_display)
        ctrl_layout.addWidget(self.precision_combo)

        ctrl_layout.addStretch(1)
        self.btn_ov_open_explorer = QPushButton("Buka Case Terpilih di Case Explorer")
        self.btn_ov_open_explorer.clicked.connect(self._open_selected_overview_case)
        ctrl_layout.addWidget(self.btn_ov_open_explorer)
        layout.addWidget(ctrl_card)

        # KPI Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        c1, self.ov_cases_val = _make_kpi_card("Total Case Unik", "-")
        c2, self.ov_events_val = _make_kpi_card("Total Event", "-")
        c3, self.ov_range_val = _make_kpi_card("Rentang Waktu Log", "-")
        c4, self.ov_mean_val = _make_kpi_card("Rata-rata Cycle Time", "-")
        for card in (c1, c2, c3, c4):
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        # Split: Frekuensi aktivitas vs Daftar Case & Durasi
        splitter = QSplitter(Qt.Orientation.Horizontal)

        act_card = QFrame()
        act_card.setObjectName("CardFrame")
        act_layout = QVBoxLayout(act_card)
        act_layout.setContentsMargins(10, 10, 10, 10)
        act_lbl = QLabel("Frekuensi Aktivitas (concept:name)")
        act_lbl.setStyleSheet("font-weight: bold;")
        act_layout.addWidget(act_lbl)

        self.ov_activity_table = QTableWidget(0, 3)
        self.ov_activity_table.setHorizontalHeaderLabels(["Aktivitas", "Jumlah", "Persentase"])
        _configure_readonly_table(self.ov_activity_table)
        self.ov_activity_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.ov_activity_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.ov_activity_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.ResizeToContents
        )
        act_layout.addWidget(self.ov_activity_table)
        splitter.addWidget(act_card)

        cases_card = QFrame()
        cases_card.setObjectName("CardFrame")
        cases_layout = QVBoxLayout(cases_card)
        cases_layout.setContentsMargins(10, 10, 10, 10)

        cases_top = QHBoxLayout()
        cases_lbl = QLabel("Daftar Kasus & Durasi per Kasus")
        cases_lbl.setStyleSheet("font-weight: bold;")
        cases_top.addWidget(cases_lbl)
        self.ov_case_search = QLineEdit()
        self.ov_case_search.setPlaceholderText("Cari Case ID...")
        self.ov_case_search.textChanged.connect(self._refresh_overview_case_table)
        cases_top.addWidget(self.ov_case_search, stretch=1)
        cases_layout.addLayout(cases_top)

        self.ov_case_table = QTableWidget(0, 5)
        self.ov_case_table.setHorizontalHeaderLabels(
            ["Case ID", "Event", "Waktu Awal", "Waktu Akhir", "Durasi"]
        )
        _configure_readonly_table(self.ov_case_table)
        self.ov_case_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Interactive
        )
        self.ov_case_table.setColumnWidth(0, 175)
        for col in (1, 2, 3, 4):
            self.ov_case_table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.ov_case_table.doubleClicked.connect(
            lambda _: self._open_selected_overview_case()
        )
        cases_layout.addWidget(self.ov_case_table)
        splitter.addWidget(cases_card)

        splitter.setSizes([380, 620])
        layout.addWidget(splitter, stretch=1)
        return page

    def _build_117_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        # Action Bar
        action_bar = QHBoxLayout()
        self.btn_run_117 = QPushButton("Jalankan / Re-run Exercise 11.7 (A–E)")
        self.btn_run_117.setObjectName("PrimaryBtn")
        self.btn_run_117.clicked.connect(lambda: self.run_analysis("11.7"))
        action_bar.addWidget(self.btn_run_117)

        self.btn_reset_117 = QPushButton("Reset 11.7")
        self.btn_reset_117.setObjectName("DangerBtn")
        self.btn_reset_117.clicked.connect(
            lambda: self.reset_exercise_group(["11.7A", "11.7B", "11.7C", "11.7D", "11.7E"])
        )
        action_bar.addWidget(self.btn_reset_117)

        action_bar.addStretch(1)
        self.btn_117_open_case = QPushButton("Buka Rincian Case di Case Explorer")
        self.btn_117_open_case.clicked.connect(self._open_selected_117_case)
        action_bar.addWidget(self.btn_117_open_case)
        layout.addLayout(action_bar)

        info = QLabel(
            "Perbedaan aturan: 11.7 C (O_Accepted) & 11.7 D (O_Refused) memakai filter "
            "CONTAINS (boleh tumpang tindih / tidak saling eksklusif), sedangkan 11.7 E "
            "memakai filter ENDPOINT (event paling akhir trace harus O_Cancelled). "
            "Mean cycle time dihitung dari trace asli utuh tanpa menghapus event."
        )
        info.setObjectName("InfoBanner")
        info.setWordWrap(True)
        layout.addWidget(info)

        # Tabel Ringkasan 11.7 A-E
        self.table_117_summary = QTableWidget(5, 6)
        self.table_117_summary.setHorizontalHeaderLabels(
            [
                "Kode",
                "Pertanyaan / Kategori",
                "Jenis Filter",
                "Jumlah Case",
                "Denominator (Total)",
                "Mean Cycle Time (hari)",
            ]
        )
        _configure_readonly_table(self.table_117_summary)
        self.table_117_summary.setFixedHeight(195)
        self.table_117_summary.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        for col in (0, 2, 3, 4, 5):
            self.table_117_summary.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table_117_summary.itemSelectionChanged.connect(self._on_117_summary_selected)
        layout.addWidget(self.table_117_summary)

        # Detail sub-soal terpilih
        detail_card = QFrame()
        detail_card.setObjectName("CardFrame")
        detail_layout = QVBoxLayout(detail_card)
        detail_layout.setContentsMargins(12, 10, 12, 10)
        detail_layout.setSpacing(8)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("Sub-soal aktif:"))
        self.combo_117_sub = QComboBox()
        for code in ("11.7A", "11.7B", "11.7C", "11.7D", "11.7E"):
            self.combo_117_sub.addItem(code, code)
        self.combo_117_sub.currentIndexChanged.connect(self._on_117_combo_changed)
        filter_row.addWidget(self.combo_117_sub)

        self.search_117_case = QLineEdit()
        self.search_117_case.setPlaceholderText("Cari Case ID terpilih...")
        self.search_117_case.textChanged.connect(self._refresh_117_case_table)
        filter_row.addWidget(self.search_117_case, stretch=1)
        detail_layout.addLayout(filter_row)

        self.rule_117_label = QLabel("Jalankan analisis 11.7 untuk melihat aturan dan daftar case.")
        self.rule_117_label.setWordWrap(True)
        self.rule_117_label.setObjectName("SubtleMeta")
        detail_layout.addWidget(self.rule_117_label)

        self.table_117_cases = QTableWidget(0, 6)
        self.table_117_cases.setHorizontalHeaderLabels(
            [
                "Case ID",
                "Jumlah Event",
                "Cycle Time (hari)",
                "Matched Events",
                "Aktivitas Akhir",
                "Rentang Waktu",
            ]
        )
        _configure_readonly_table(self.table_117_cases)
        self.table_117_cases.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        for col in (1, 2, 3, 4, 5):
            self.table_117_cases.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table_117_cases.doubleClicked.connect(lambda _: self._open_selected_117_case())
        detail_layout.addWidget(self.table_117_cases)

        layout.addWidget(detail_card, stretch=1)
        return page

    def _build_115_118_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        action_bar = QHBoxLayout()
        self.btn_run_115_118 = QPushButton("Jalankan / Re-run Exercise 11.15 & 11.18")
        self.btn_run_115_118.setObjectName("PrimaryBtn")
        self.btn_run_115_118.clicked.connect(lambda: self.run_analysis("11.15_11.18"))
        action_bar.addWidget(self.btn_run_115_118)

        self.btn_reset_115_118 = QPushButton("Reset 11.15 & 11.18")
        self.btn_reset_115_118.setObjectName("DangerBtn")
        self.btn_reset_115_118.clicked.connect(
            lambda: self.reset_exercise_group(["11.15", "11.18"])
        )
        action_bar.addWidget(self.btn_reset_115_118)

        action_bar.addStretch(1)
        self.btn_115_open_case = QPushButton("Buka Rincian Case di Case Explorer")
        self.btn_115_open_case.clicked.connect(self._open_selected_115_118_case)
        action_bar.addWidget(self.btn_115_open_case)
        layout.addLayout(action_bar)

        info = QLabel(
            "Identifikasi Lifecycle & Resource: Hanya event 'W_Assess Potential Fraud' "
            "(case-insensitive) dengan lifecycle:transition == 'complete' yang dihitung; "
            "tahap schedule/start/abort diabaikan. Pada 11.18, resource kosong/None/NaN/null "
            "ditolak secara eksplisit agar tidak dianggap sebagai resource yang sama."
        )
        info.setObjectName("InfoBanner")
        info.setWordWrap(True)
        layout.addWidget(info)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        c1, self.val_115_count = _make_kpi_card("Exercise 11.15 (Repeated Complete ≥ 2×)", "-")
        c2, self.val_118_count = _make_kpi_card("Exercise 11.18 (Same Resource ≥ 2×)", "-")
        kpi_row.addWidget(c1)
        kpi_row.addWidget(c2)
        layout.addLayout(kpi_row)

        self.tabs_115_118 = QTabWidget()

        # Tab 11.15
        tab_115, self.rule_115_label, self.table_115_cases, self.table_115_evidence = (
            self._create_115_118_subtab(
                case_headers=[
                    "Case ID",
                    "Jumlah Complete",
                    "Complete Pertama",
                    "Complete Terakhir",
                    "Daftar Resource",
                ],
                double_click_cb=self._open_selected_115_118_case,
            )
        )
        self.tabs_115_118.addTab(tab_115, "Exercise 11.15 (Repeated Complete)")

        # Tab 11.18
        tab_118, self.rule_118_label, self.table_118_cases, self.table_118_evidence = (
            self._create_115_118_subtab(
                case_headers=[
                    "Case ID",
                    "Jumlah Complete",
                    "Resource Berulang (ID & Jumlah)",
                    "Seluruh Resource Complete",
                ],
                double_click_cb=self._open_selected_115_118_case,
            )
        )
        self.tabs_115_118.addTab(tab_118, "Exercise 11.18 (Same Resource)")

        layout.addWidget(self.tabs_115_118, stretch=1)
        return page

    def _create_115_118_subtab(
        self,
        case_headers: list[str],
        double_click_cb: Any,
    ) -> tuple[QWidget, QLabel, QTableWidget, QTableWidget]:
        tab = QWidget()
        vlayout = QVBoxLayout(tab)
        vlayout.setSpacing(8)

        rule_lbl = QLabel("Belum dijalankan.")
        rule_lbl.setWordWrap(True)
        rule_lbl.setObjectName("SubtleMeta")
        vlayout.addWidget(rule_lbl)

        splitter = QSplitter(Qt.Orientation.Vertical)

        case_table = QTableWidget(0, len(case_headers))
        case_table.setHorizontalHeaderLabels(case_headers)
        _configure_readonly_table(case_table)
        case_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for col in range(1, len(case_headers)):
            case_table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)
        case_table.doubleClicked.connect(lambda _: double_click_cb())
        splitter.addWidget(case_table)

        ev_table = QTableWidget(0, 7)
        ev_table.setHorizontalHeaderLabels(
            [
                "Case ID",
                "Pos",
                "Aktivitas",
                "Timestamp",
                "Lifecycle",
                "Resource",
                "Keterangan Bukti",
            ]
        )
        _configure_readonly_table(ev_table)
        for col in (0, 1, 3, 4, 5):
            ev_table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        ev_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        ev_table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        splitter.addWidget(ev_table)

        splitter.setSizes([240, 260])
        vlayout.addWidget(splitter, stretch=1)
        return tab, rule_lbl, case_table, ev_table

    def _build_1122_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        action_bar = QHBoxLayout()
        self.btn_run_1122 = QPushButton("Jalankan / Re-run Exercise 11.22")
        self.btn_run_1122.setObjectName("PrimaryBtn")
        self.btn_run_1122.clicked.connect(lambda: self.run_analysis("11.22"))
        action_bar.addWidget(self.btn_run_1122)

        self.btn_reset_1122 = QPushButton("Reset 11.22")
        self.btn_reset_1122.setObjectName("DangerBtn")
        self.btn_reset_1122.clicked.connect(lambda: self.reset_exercise_group(["11.22"]))
        action_bar.addWidget(self.btn_reset_1122)

        action_bar.addStretch(1)
        self.btn_1122_open_case = QPushButton("Buka Timeline Case di Case Explorer")
        self.btn_1122_open_case.clicked.connect(self._open_selected_1122_case)
        action_bar.addWidget(self.btn_1122_open_case)
        layout.addLayout(action_bar)

        info = QLabel(
            "Aturan Eventually Follows (Level Case/Trace): Memilih case yang memiliki "
            "minimal satu O_Cancelled diikuti O_Accepted pada posisi lebih akhir (i < j). "
            "Event penyela di antara keduanya diperbolehkan, dan aturan ini berbeda dari "
            "11.7 E (event terakhir O_Cancelled)."
        )
        info.setObjectName("InfoBanner")
        info.setWordWrap(True)
        layout.addWidget(info)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        c1, self.val_1122_count = _make_kpi_card("Case Memenuhi Pola", "-")
        c2, self.val_1122_denom = _make_kpi_card("Denominator (Total Case Aktif)", "-")
        c3, self.val_1122_pct = _make_kpi_card("Persentase Case", "-")
        c4, self.val_1122_pairs = _make_kpi_card("Total Pasangan Pembukti", "-")
        for card in (c1, c2, c3, c4):
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        self.rule_1122_label = QLabel("Belum dijalankan.")
        self.rule_1122_label.setWordWrap(True)
        self.rule_1122_label.setObjectName("SubtleMeta")
        layout.addWidget(self.rule_1122_label)

        splitter = QSplitter(Qt.Orientation.Vertical)

        self.table_1122_cases = QTableWidget(0, 6)
        self.table_1122_cases.setHorizontalHeaderLabels(
            [
                "Case ID",
                "Jumlah Pasangan",
                "Posisi Cancelled",
                "Posisi Accepted",
                "Cancelled Pertama",
                "Accepted Pertama",
            ]
        )
        _configure_readonly_table(self.table_1122_cases)
        self.table_1122_cases.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        for col in range(1, 6):
            self.table_1122_cases.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table_1122_cases.doubleClicked.connect(lambda _: self._open_selected_1122_case())
        splitter.addWidget(self.table_1122_cases)

        self.table_1122_evidence = QTableWidget(0, 8)
        self.table_1122_evidence.setHorizontalHeaderLabels(
            [
                "Case ID",
                "Pair ID",
                "Role",
                "Posisi Trace",
                "Aktivitas",
                "Timestamp",
                "Resource",
                "Keterangan Urutan",
            ]
        )
        _configure_readonly_table(self.table_1122_evidence)
        for col in (0, 1, 2, 3, 4, 5, 6):
            self.table_1122_evidence.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table_1122_evidence.horizontalHeader().setSectionResizeMode(
            7, QHeaderView.ResizeMode.Stretch
        )
        splitter.addWidget(self.table_1122_evidence)

        splitter.setSizes([250, 270])
        layout.addWidget(splitter, stretch=1)
        return page

    def _build_explorer_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.case_explorer = CaseExplorerWidget()
        layout.addWidget(self.case_explorer)
        return page

    def _build_export_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)

        dir_card = QFrame()
        dir_card.setObjectName("CardFrame")
        dir_layout = QHBoxLayout(dir_card)
        dir_layout.setContentsMargins(12, 10, 12, 10)
        dir_layout.setSpacing(10)

        dir_layout.addWidget(QLabel("Folder Output CSV:"))
        self.export_dir_edit = QLineEdit(str(Path("exports").resolve()))
        dir_layout.addWidget(self.export_dir_edit, stretch=1)

        self.btn_browse_export = QPushButton("Pilih Folder...")
        self.btn_browse_export.clicked.connect(self._choose_export_dir)
        dir_layout.addWidget(self.btn_browse_export)

        self.btn_export_csv = QPushButton("Ekspor CSV (Ringkasan & Case Evidence)")
        self.btn_export_csv.setObjectName("PrimaryBtn")
        self.btn_export_csv.clicked.connect(self.export_to_csv)
        dir_layout.addWidget(self.btn_export_csv)

        layout.addWidget(dir_card)

        self.export_status_banner = QLabel(
            "Belum ada hasil analisis siap ekspor. Jalankan analisis terlebih dahulu."
        )
        self.export_status_banner.setObjectName("WarnBanner")
        self.export_status_banner.setWordWrap(True)
        layout.addWidget(self.export_status_banner)

        preview_card = QFrame()
        preview_card.setObjectName("CardFrame")
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(12, 10, 12, 10)
        preview_title = QLabel("Pratinjau Ringkasan Hasil yang Akan Diekspor (bpic17_summary.csv)")
        preview_title.setStyleSheet("font-weight: bold;")
        preview_layout.addWidget(preview_title)

        self.export_preview_table = QTableWidget(0, 7)
        self.export_preview_table.setHorizontalHeaderLabels(
            [
                "exercise_code",
                "rule_description",
                "case_count",
                "total_cases",
                "mean_cycle_time_days",
                "percentage",
                "denominator",
            ]
        )
        _configure_readonly_table(self.export_preview_table)
        self.export_preview_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        for col in (0, 2, 3, 4, 5, 6):
            self.export_preview_table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        preview_layout.addWidget(self.export_preview_table)
        layout.addWidget(preview_card, stretch=1)

        return page

    def _build_petri_net_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            "F10 menerima objek hasil discovery dari Anggota 2/3. "
            "Halaman ini tidak menjalankan ulang Alpha Miner atau Inductive Miner."
        )
        intro.setObjectName("InfoBanner")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.petri_net_visualizer = PetriNetVisualizerWidget()
        self.petri_net_visualizer.render_failed.connect(
            lambda message: self._append_log(f"ERROR render Petri Net: {message}")
        )
        layout.addWidget(self.petri_net_visualizer, stretch=1)
        return page

    def _build_filter_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            "Filter event log general-purpose berdasarkan aktivitas, case ID, "
            "atribut event, dan rentang waktu tanpa mengubah event log asli."
        )
        intro.setObjectName("InfoBanner")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.event_log_filter = EventLogFilterWidget()
        layout.addWidget(self.event_log_filter, stretch=1)
        return page

    def set_petri_net_result(
        self,
        result: dict[str, Any],
        algorithm: str | None = None,
    ) -> bool:
        """Terima dan tampilkan satu hasil discovery ``net``, ``im``, ``fm``."""
        label = algorithm or str(result.get("algorithm") or "Petri Net")
        self._petri_net_results[label] = result
        self.sidebar.setCurrentRow(self.PAGE_PETRI_NET)
        return self.petri_net_visualizer.set_discovery_result(result, label)

    def set_petri_net_results(self, results: dict[str, dict[str, Any]]) -> None:
        """Simpan beberapa hasil discovery; tampilkan model pertama yang valid."""
        self._petri_net_results = dict(results)
        for algorithm, result in results.items():
            if self.set_petri_net_result(result, algorithm):
                return

    # ------------------------------------------------------------------
    # Logging & State Helpers
    # ------------------------------------------------------------------

    def _append_log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.process_log_box.append(f"[{timestamp}] {message}")

    def _set_busy(self, busy: bool, status_text: str = "") -> None:
        if busy:
            self.progress_bar.setRange(0, 0)
            self.progress_bar.setVisible(True)
            self.status_badge.setText(status_text or "Memproses...")
        else:
            self.progress_bar.setRange(0, 1)
            self.progress_bar.setValue(1)
            self.progress_bar.setVisible(False)
            self.status_badge.setText(status_text or "Siap")
        self._update_action_states(busy=busy)

    def _update_action_states(self, busy: bool = False) -> None:
        has_log = self._loaded_info is not None
        has_results = len(self._analysis_results) > 0

        self.btn_open_xes_top.setEnabled(not busy)
        self.btn_pick_file.setEnabled(not busy)
        self.btn_run_all.setEnabled(has_log and not busy)
        self.btn_reset_all.setEnabled(has_results and not busy)

        self.btn_run_117.setEnabled(has_log and not busy)
        self.btn_reset_117.setEnabled(
            any(k.startswith("11.7") for k in self._analysis_results) and not busy
        )
        self.btn_run_115_118.setEnabled(has_log and not busy)
        self.btn_reset_115_118.setEnabled(
            any(k in self._analysis_results for k in ("11.15", "11.18")) and not busy
        )
        self.btn_run_1122.setEnabled(has_log and not busy)
        self.btn_reset_1122.setEnabled("11.22" in self._analysis_results and not busy)
        self.btn_export_csv.setEnabled(has_results and not busy)

    def _on_nav_changed(self, row: int) -> None:
        if 0 <= row < self.stack.count():
            self.stack.setCurrentIndex(row)

    # ------------------------------------------------------------------
    # Dataset Loading (F01 & F02)
    # ------------------------------------------------------------------

    def choose_and_load_xes(self) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        start_dir = str(Path("data").resolve()) if Path("data").is_dir() else str(Path.cwd())
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Pilih Berkas Event Log XES",
            start_dir,
            "Event Log XES (*.xes);;Semua Berkas (*.*)",
        )
        if file_path:
            self.load_xes_file(file_path)

    def load_xes_file(self, file_path: str | Path) -> None:
        """Memuat berkas XES di background thread dan membersihkan hasil lama."""
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        # Pembersihan hasil lama otomatis sebelum memuat file baru
        self._clear_all_state_for_new_file()
        self.dataset_path_edit.setText(str(file_path))
        self._append_log(f"Memulai impor berkas: {file_path}")
        self._set_busy(True, "Mengimpor XES...")

        worker = LoadXesWorker(file_path, parent=self)
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_load_succeeded)
        worker.failed.connect(self._on_load_failed)
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def _clear_all_state_for_new_file(self) -> None:
        self._loaded_info = None
        self._overview_data = None
        self._overview_cases = []
        self._analysis_results = {}
        self._petri_net_results = {}
        self.dataset_error_banner.setVisible(False)
        self.dataset_error_banner.setText("")
        self.active_dataset_label.setText("Dataset aktif: memuat berkas...")
        self.ds_status_val.setText("Memuat...")
        self.ds_cases_val.setText("-")
        self.ds_events_val.setText("-")
        self.ds_opt_val.setText("-")
        self.attr_table.setRowCount(0)

        self.case_explorer.clear()
        self._clear_overview_ui()
        self._refresh_117_ui()
        self._refresh_115_118_ui()
        self._refresh_1122_ui()
        self._refresh_export_ui()
        self.petri_net_visualizer.clear_model()
        self.event_log_filter.clear()

    def _on_worker_status(self, msg: str) -> None:
        self.status_badge.setText(msg)
        self._append_log(msg)

    def _on_worker_finished(self) -> None:
        worker = self._active_worker
        self._active_worker = None
        if worker is not None:
            worker.deleteLater()
        self._set_busy(False, "Siap")

    def _on_load_succeeded(self, payload: dict[str, Any]) -> None:
        loaded = payload["loaded"]
        overview = payload["overview"]
        overview_cases = payload["overview_cases"]

        self._loaded_info = loaded
        self._overview_data = overview
        self._overview_cases = overview_cases
        self.event_log_filter.set_dataframe(loaded.get("dataframe"))

        self.dataset_error_banner.setVisible(False)
        self.active_dataset_label.setText(
            f"Dataset aktif: {loaded['file_name']} | "
            f"{loaded['total_cases']:,} case | {loaded['total_events']:,} event"
        )
        self.ds_status_val.setText(loaded["status"])
        self.ds_cases_val.setText(f"{loaded['total_cases']:,}")
        self.ds_events_val.setText(f"{loaded['total_events']:,}")

        opt = loaded.get("optional_attributes_detected", [])
        lc_ok = "Ya" if "lifecycle:transition" in opt else "Tidak"
        res_ok = "Ya" if "org:resource" in opt else "Tidak"
        self.ds_opt_val.setText(f"lifecycle: {lc_ok} | resource: {res_ok}")

        self.attr_summary_label.setText(
            f"File: {loaded['file_path']}\n"
            f"Atribut wajib tervalidasi (Case ID, concept:name, time:timestamp). "
            f"Atribut opsional terdeteksi: {', '.join(opt) if opt else 'tidak ada'}."
        )

        attr_rows: list[tuple[str, str]] = [
            ("Trace", attr) for attr in loaded.get("trace_attributes", [])
        ] + [
            ("Event", attr) for attr in loaded.get("event_attributes", [])
        ]
        self.attr_table.setRowCount(len(attr_rows))
        for idx, (level, attr_name) in enumerate(attr_rows):
            self.attr_table.setItem(idx, 0, QTableWidgetItem(level))
            self.attr_table.setItem(idx, 1, QTableWidgetItem(attr_name))

        self.case_explorer.set_event_log(loaded["event_log"], overview_cases)
        self._refresh_overview_display()
        self._refresh_export_ui()
        self._append_log(
            f"Berhasil memuat {loaded['file_name']}: "
            f"{loaded['total_cases']:,} case, {loaded['total_events']:,} event."
        )

    def _on_load_failed(self, error_msg: str) -> None:
        self._loaded_info = None
        self._overview_data = None
        self._overview_cases = []
        self.active_dataset_label.setText("Dataset aktif: gagal memuat berkas")
        self.ds_status_val.setText("Gagal")
        self.dataset_error_banner.setText(f"Gagal memuat XES: {error_msg}")
        self.dataset_error_banner.setVisible(True)
        self._append_log(f"ERROR impor XES: {error_msg}")
        QMessageBox.critical(self, "Kesalahan Impor XES", error_msg)

    # ------------------------------------------------------------------
    # Overview Display
    # ------------------------------------------------------------------

    def _clear_overview_ui(self) -> None:
        self.ov_cases_val.setText("-")
        self.ov_events_val.setText("-")
        self.ov_range_val.setText("-")
        self.ov_mean_val.setText("-")
        self.ov_activity_table.setRowCount(0)
        self.ov_case_table.setRowCount(0)

    def _format_duration(self, days: float | None) -> str:
        if days is None:
            return "-"
        unit = self.unit_combo.currentData()
        dec = int(self.precision_combo.currentData() or 4)
        if unit == "hours":
            return f"{days * 24.0:.{dec}f} jam"
        return f"{days:.{dec}f} hari"

    def _refresh_overview_display(self) -> None:
        ov = self._overview_data
        if ov is None:
            self._clear_overview_ui()
            return

        self.ov_cases_val.setText(f"{ov['total_cases']:,}")
        self.ov_events_val.setText(f"{ov['total_events']:,}")
        start_str = format_timestamp(ov["start_time"]) if ov["start_time"] else "-"
        end_str = format_timestamp(ov["end_time"]) if ov["end_time"] else "-"
        self.ov_range_val.setText(f"{start_str[:10]} s.d. {end_str[:10]}")
        self.ov_mean_val.setText(self._format_duration(ov.get("mean_cycle_time_days")))

        freq = ov.get("activity_frequency", {})
        total_events = ov.get("total_events") or 1
        self.ov_activity_table.setRowCount(len(freq))
        for idx, (act, count) in enumerate(freq.items()):
            pct = (count / total_events) * 100.0
            self.ov_activity_table.setItem(idx, 0, QTableWidgetItem(str(act)))
            self.ov_activity_table.setItem(idx, 1, QTableWidgetItem(f"{count:,}"))
            self.ov_activity_table.setItem(idx, 2, QTableWidgetItem(f"{pct:.2f}%"))

        self._refresh_overview_case_table()

    def _refresh_overview_case_table(self) -> None:
        query = self.ov_case_search.text().strip().casefold()
        rows = (
            [r for r in self._overview_cases if query in r["case_id"].casefold()]
            if query
            else self._overview_cases
        )
        visible = rows[:2000]
        self.ov_case_table.setUpdatesEnabled(False)
        self.ov_case_table.setRowCount(len(visible))
        for idx, row in enumerate(visible):
            self.ov_case_table.setItem(idx, 0, QTableWidgetItem(row["case_id"]))
            self.ov_case_table.setItem(idx, 1, QTableWidgetItem(str(row["event_count"])))
            self.ov_case_table.setItem(idx, 2, QTableWidgetItem(row["start_time"]))
            self.ov_case_table.setItem(idx, 3, QTableWidgetItem(row["end_time"]))
            self.ov_case_table.setItem(
                idx, 4, QTableWidgetItem(self._format_duration(row["duration_days"]))
            )
        self.ov_case_table.setUpdatesEnabled(True)

    # ------------------------------------------------------------------
    # Running & Resetting Analyses (F03–F07)
    # ------------------------------------------------------------------

    def run_analysis(self, scope: str = "all") -> None:
        if self._loaded_info is None:
            QMessageBox.warning(
                self,
                "Dataset Belum Dimuat",
                "Muat file XES terlebih dahulu sebelum menjalankan analisis.",
            )
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        self._append_log(f"Menjalankan analisis (scope={scope})...")
        self._set_busy(True, f"Analisis ({scope})...")

        worker = AnalysisWorker(self._loaded_info["event_log"], scope=scope, parent=self)
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_analysis_succeeded)
        worker.failed.connect(self._on_analysis_failed)
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def _on_analysis_succeeded(self, payload: dict[str, Any]) -> None:
        new_results: dict[str, AnalysisResult] = payload["results"]
        self._analysis_results.update(new_results)
        self.case_explorer.set_analysis_results(self._analysis_results)
        self._refresh_117_ui()
        self._refresh_115_118_ui()
        self._refresh_1122_ui()
        self._refresh_export_ui()
        codes = ", ".join(new_results.keys())
        self._append_log(f"Analisis selesai untuk: {codes}")

    def _on_analysis_failed(self, error_msg: str) -> None:
        self._append_log(f"ERROR analisis: {error_msg}")
        QMessageBox.critical(self, "Kesalahan Analisis", error_msg)

    def reset_exercise_group(self, codes: list[str]) -> None:
        """Menghapus hasil analisis tertentu tanpa menutup berkas XES."""
        removed = [c for c in codes if c in self._analysis_results]
        for code in removed:
            del self._analysis_results[code]
        self.case_explorer.set_analysis_results(self._analysis_results)
        self._refresh_117_ui()
        self._refresh_115_118_ui()
        self._refresh_1122_ui()
        self._refresh_export_ui()
        self._update_action_states()
        if removed:
            self._append_log(f"Hasil analisis di-reset: {', '.join(removed)}")

    def reset_all_analyses(self) -> None:
        """Mereset seluruh hasil analisis tanpa perlu membuka ulang file XES."""
        self._analysis_results.clear()
        self._petri_net_results.clear()
        self.petri_net_visualizer.clear_model()
        self.event_log_filter.clear()
        self.case_explorer.clear_results()
        self._refresh_117_ui()
        self._refresh_115_118_ui()
        self._refresh_1122_ui()
        self._refresh_export_ui()
        self._update_action_states()
        self._append_log("Seluruh hasil analisis telah di-reset (dataset tetap aktif).")

    # ------------------------------------------------------------------
    # Render 11.7 (F03)
    # ------------------------------------------------------------------

    def _refresh_117_ui(self) -> None:
        meta = [
            ("11.7A", "Jumlah keseluruhan case unik", "All Unique Cases"),
            ("11.7B", "Rata-rata cycle time seluruh case", "All Unique Cases"),
            ("11.7C", "Successful cases (memuat O_Accepted)", "Contains"),
            ("11.7D", "Unsuccessful cases (memuat O_Refused)", "Contains (non-eksklusif)"),
            ("11.7E", "Canceled cases (event akhir O_Cancelled)", "Endpoint (Last Event)"),
        ]
        for row_idx, (code, label, ftype) in enumerate(meta):
            res = self._analysis_results.get(code)
            self.table_117_summary.setItem(row_idx, 0, QTableWidgetItem(code))
            self.table_117_summary.setItem(row_idx, 1, QTableWidgetItem(label))
            self.table_117_summary.setItem(row_idx, 2, QTableWidgetItem(ftype))
            if res:
                s = res["summary"]
                self.table_117_summary.setItem(
                    row_idx, 3, QTableWidgetItem(f"{s['case_count']:,}")
                )
                self.table_117_summary.setItem(
                    row_idx, 4, QTableWidgetItem(f"{s['total_cases']:,}")
                )
                self.table_117_summary.setItem(
                    row_idx, 5, QTableWidgetItem(f"{s['mean_cycle_time_days']:.4f}")
                )
            else:
                for col in (3, 4, 5):
                    self.table_117_summary.setItem(row_idx, col, QTableWidgetItem("-"))

        self._refresh_117_case_table()

    def _on_117_summary_selected(self) -> None:
        code = _selected_first_col_text(self.table_117_summary)
        if not code:
            return
        self._current_117_code = code
        idx = self.combo_117_sub.findData(code)
        if idx >= 0:
            self.combo_117_sub.blockSignals(True)
            self.combo_117_sub.setCurrentIndex(idx)
            self.combo_117_sub.blockSignals(False)
        self._refresh_117_case_table()

    def _on_117_combo_changed(self) -> None:
        code = self.combo_117_sub.currentData()
        if code:
            self._current_117_code = str(code)
            self._refresh_117_case_table()

    def _refresh_117_case_table(self) -> None:
        res = self._analysis_results.get(self._current_117_code)
        if not res:
            self.rule_117_label.setText(
                f"[{self._current_117_code}] Belum ada hasil. Klik 'Jalankan / Re-run Exercise 11.7'."
            )
            self.table_117_cases.setRowCount(0)
            return

        s = res["summary"]
        self.rule_117_label.setText(
            f"[{res['exercise_code']}] {res['rule_description']} | "
            f"Terpilih: {s['case_count']:,} dari {s['total_cases']:,} case "
            f"({s['percentage']:.2f}%) | Mean: {s['mean_cycle_time_days']:.4f} hari"
        )

        query = self.search_117_case.text().strip().casefold()
        per_case = res.get("per_case", [])
        if query:
            per_case = [pc for pc in per_case if query in str(pc["case_id"]).casefold()]

        visible = per_case[:2000]
        self.table_117_cases.setUpdatesEnabled(False)
        self.table_117_cases.setRowCount(len(visible))
        for idx, pc in enumerate(visible):
            self.table_117_cases.setItem(idx, 0, QTableWidgetItem(str(pc["case_id"])))
            self.table_117_cases.setItem(idx, 1, QTableWidgetItem(str(pc["event_count"])))
            self.table_117_cases.setItem(
                idx, 2, QTableWidgetItem(f"{pc['cycle_time_days']:.4f}")
            )
            self.table_117_cases.setItem(
                idx, 3, QTableWidgetItem(str(pc.get("matched_event_count", "-")))
            )
            self.table_117_cases.setItem(
                idx, 4, QTableWidgetItem(str(pc.get("last_activity", "-")))
            )
            self.table_117_cases.setItem(
                idx, 5, QTableWidgetItem(f"{pc['start_time']} -> {pc['end_time']}")
            )
        self.table_117_cases.setUpdatesEnabled(True)

    # ------------------------------------------------------------------
    # Render 11.15 & 11.18 (F04 & F05)
    # ------------------------------------------------------------------

    def _refresh_115_118_ui(self) -> None:
        res_115 = self._analysis_results.get("11.15")
        if res_115:
            s = res_115["summary"]
            self.val_115_count.setText(
                f"{s['case_count']:,} / {s['total_cases']:,} ({s['percentage']:.4f}%)"
            )
            self.rule_115_label.setText(
                f"[11.15] {res_115['rule_description']} | "
                f"Denominator: {s['total_cases']:,} case"
            )
            per_case = res_115.get("per_case", [])
            self.table_115_cases.setRowCount(len(per_case))
            for idx, pc in enumerate(per_case):
                self.table_115_cases.setItem(idx, 0, QTableWidgetItem(str(pc["case_id"])))
                self.table_115_cases.setItem(idx, 1, QTableWidgetItem(str(pc["complete_count"])))
                self.table_115_cases.setItem(idx, 2, QTableWidgetItem(str(pc["first_complete"])))
                self.table_115_cases.setItem(idx, 3, QTableWidgetItem(str(pc["last_complete"])))
                res_list = ", ".join(str(r) for r in pc.get("resources", []))
                self.table_115_cases.setItem(idx, 4, QTableWidgetItem(res_list))
            self._populate_evidence_table(self.table_115_evidence, res_115.get("evidence", []))
        else:
            self.val_115_count.setText("-")
            self.rule_115_label.setText("Belum dijalankan.")
            self.table_115_cases.setRowCount(0)
            self.table_115_evidence.setRowCount(0)

        res_118 = self._analysis_results.get("11.18")
        if res_118:
            s = res_118["summary"]
            self.val_118_count.setText(
                f"{s['case_count']:,} / {s['total_cases']:,} ({s['percentage']:.4f}%)"
            )
            self.rule_118_label.setText(
                f"[11.18] {res_118['rule_description']} | "
                f"Kandidat 11.15: {s.get('candidate_cases_115', '-')} | "
                f"Denominator: {s['total_cases']:,} case"
            )
            per_case = res_118.get("per_case", [])
            self.table_118_cases.setRowCount(len(per_case))
            for idx, pc in enumerate(per_case):
                self.table_118_cases.setItem(idx, 0, QTableWidgetItem(str(pc["case_id"])))
                self.table_118_cases.setItem(idx, 1, QTableWidgetItem(str(pc["complete_count"])))
                rep = ", ".join(
                    f"{res} ({cnt}x)" for res, cnt in pc.get("repeated_resources", {}).items()
                )
                self.table_118_cases.setItem(idx, 2, QTableWidgetItem(rep))
                res_list = ", ".join(str(r) for r in pc.get("resources", []))
                self.table_118_cases.setItem(idx, 3, QTableWidgetItem(res_list))
            self._populate_evidence_table(self.table_118_evidence, res_118.get("evidence", []))
        else:
            self.val_118_count.setText("-")
            self.rule_118_label.setText("Belum dijalankan.")
            self.table_118_cases.setRowCount(0)
            self.table_118_evidence.setRowCount(0)

    def _populate_evidence_table(
        self, table: QTableWidget, evidence: list[dict[str, Any]]
    ) -> None:
        visible = evidence[:2000]
        table.setRowCount(len(visible))
        for idx, ev in enumerate(visible):
            table.setItem(idx, 0, QTableWidgetItem(str(ev.get("case_id", ""))))
            table.setItem(idx, 1, QTableWidgetItem(str(ev.get("event_index", ""))))
            table.setItem(idx, 2, QTableWidgetItem(str(ev.get("concept:name", ""))))
            table.setItem(idx, 3, QTableWidgetItem(str(ev.get("time:timestamp", ""))))
            table.setItem(
                idx,
                4,
                QTableWidgetItem(str(ev.get("lifecycle:transition") or "-")),
            )
            table.setItem(idx, 5, QTableWidgetItem(str(ev.get("org:resource") or "-")))
            table.setItem(idx, 6, QTableWidgetItem(str(ev.get("evidence_note", ""))))

    # ------------------------------------------------------------------
    # Render 11.22 (F06)
    # ------------------------------------------------------------------

    def _refresh_1122_ui(self) -> None:
        res = self._analysis_results.get("11.22")
        if not res:
            self.val_1122_count.setText("-")
            self.val_1122_denom.setText("-")
            self.val_1122_pct.setText("-")
            self.val_1122_pairs.setText("-")
            self.rule_1122_label.setText("Belum dijalankan.")
            self.table_1122_cases.setRowCount(0)
            self.table_1122_evidence.setRowCount(0)
            return

        s = res["summary"]
        self.val_1122_count.setText(f"{s['case_count']:,}")
        self.val_1122_denom.setText(f"{s['denominator']:,}")
        self.val_1122_pct.setText(f"{s['percentage']:.4f}%")
        self.val_1122_pairs.setText(f"{s.get('pair_count', 0):,}")
        self.rule_1122_label.setText(
            f"[11.22] {res['rule_description']} | "
            f"Terpilih: {s['case_count']:,} dari denominator {s['denominator']:,} case "
            f"({s['percentage']:.4f}%)"
        )

        per_case = res.get("per_case", [])
        visible_cases = per_case[:2000]
        self.table_1122_cases.setRowCount(len(visible_cases))
        for idx, pc in enumerate(visible_cases):
            self.table_1122_cases.setItem(idx, 0, QTableWidgetItem(str(pc["case_id"])))
            self.table_1122_cases.setItem(idx, 1, QTableWidgetItem(str(pc["pair_count"])))
            self.table_1122_cases.setItem(
                idx, 2, QTableWidgetItem(str(pc["cancelled_positions"]))
            )
            self.table_1122_cases.setItem(
                idx, 3, QTableWidgetItem(str(pc["accepted_positions"]))
            )
            self.table_1122_cases.setItem(
                idx, 4, QTableWidgetItem(str(pc["first_cancelled"]))
            )
            self.table_1122_cases.setItem(
                idx, 5, QTableWidgetItem(str(pc["first_accepted"]))
            )

        evidence = res.get("evidence", [])
        visible_ev = evidence[:2000]
        self.table_1122_evidence.setRowCount(len(visible_ev))
        for idx, ev in enumerate(visible_ev):
            self.table_1122_evidence.setItem(idx, 0, QTableWidgetItem(str(ev.get("case_id", ""))))
            self.table_1122_evidence.setItem(idx, 1, QTableWidgetItem(str(ev.get("pair_id", ""))))
            self.table_1122_evidence.setItem(idx, 2, QTableWidgetItem(str(ev.get("role", ""))))
            self.table_1122_evidence.setItem(
                idx, 3, QTableWidgetItem(str(ev.get("event_index", "")))
            )
            self.table_1122_evidence.setItem(
                idx, 4, QTableWidgetItem(str(ev.get("concept:name", "")))
            )
            self.table_1122_evidence.setItem(
                idx, 5, QTableWidgetItem(str(ev.get("time:timestamp", "")))
            )
            self.table_1122_evidence.setItem(
                idx, 6, QTableWidgetItem(str(ev.get("org:resource") or "-"))
            )
            self.table_1122_evidence.setItem(
                idx, 7, QTableWidgetItem(str(ev.get("evidence_note", "")))
            )

    # ------------------------------------------------------------------
    # Jump to Case Explorer
    # ------------------------------------------------------------------

    def _jump_to_case_explorer(self, case_id: str | None, exercise_code: str | None) -> None:
        if not case_id:
            QMessageBox.information(
                self,
                "Pilih Case",
                "Pilih salah satu baris Case ID pada tabel terlebih dahulu.",
            )
            return
        self.sidebar.setCurrentRow(self.PAGE_EXPLORER)
        self.case_explorer.open_case(case_id, exercise_code=exercise_code)

    def _open_selected_overview_case(self) -> None:
        cid = _selected_first_col_text(self.ov_case_table)
        self._jump_to_case_explorer(cid, None)

    def _open_selected_117_case(self) -> None:
        cid = _selected_first_col_text(self.table_117_cases)
        self._jump_to_case_explorer(cid, self._current_117_code)

    def _open_selected_115_118_case(self) -> None:
        active_tab = self.tabs_115_118.currentIndex()
        if active_tab == 0:
            cid = _selected_first_col_text(self.table_115_cases) or _selected_first_col_text(
                self.table_115_evidence
            )
            self._jump_to_case_explorer(cid, "11.15")
        else:
            cid = _selected_first_col_text(self.table_118_cases) or _selected_first_col_text(
                self.table_118_evidence
            )
            self._jump_to_case_explorer(cid, "11.18")

    def _open_selected_1122_case(self) -> None:
        cid = _selected_first_col_text(self.table_1122_cases) or _selected_first_col_text(
            self.table_1122_evidence
        )
        self._jump_to_case_explorer(cid, "11.22")

    # ------------------------------------------------------------------
    # CSV Export (F07)
    # ------------------------------------------------------------------

    def _choose_export_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Pilih Folder Tujuan Ekspor CSV",
            self.export_dir_edit.text() or str(Path.cwd()),
        )
        if chosen:
            self.export_dir_edit.setText(chosen)

    def _refresh_export_ui(self) -> None:
        if not self._analysis_results:
            self.export_status_banner.setObjectName("WarnBanner")
            self.export_status_banner.setStyleSheet("")
            self.export_status_banner.setText(
                "Belum ada hasil analisis siap ekspor. Jalankan analisis terlebih dahulu."
            )
            self.export_preview_table.setRowCount(0)
            return

        expected = {"11.7A", "11.7B", "11.7C", "11.7D", "11.7E", "11.15", "11.18", "11.22"}
        missing = sorted(expected - set(self._analysis_results.keys()))
        if missing:
            self.export_status_banner.setText(
                f"Tersedia {len(self._analysis_results)} hasil analisis. "
                f"Belum dijalankan: {', '.join(missing)}. Anda tetap bisa mengekspor hasil yang ada "
                "atau klik 'Jalankan Semua Analisis' terlebih dahulu."
            )
        else:
            self.export_status_banner.setText(
                "Seluruh 8 butir analisis (11.7 A–E, 11.15, 11.18, 11.22) siap diekspor ke CSV."
            )

        rows = build_summary_rows(self._analysis_results)
        cols = [
            "exercise_code",
            "rule_description",
            "case_count",
            "total_cases",
            "mean_cycle_time_days",
            "percentage",
            "denominator",
        ]
        self.export_preview_table.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            for c_idx, key in enumerate(cols):
                val = row.get(key)
                text = "" if val is None else str(val)
                self.export_preview_table.setItem(r_idx, c_idx, QTableWidgetItem(text))

    def export_to_csv(self) -> None:
        if not self._analysis_results:
            QMessageBox.warning(
                self,
                "Tidak Ada Hasil",
                "Jalankan setidaknya satu analisis sebelum mengekspor ke CSV.",
            )
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        output_dir = self.export_dir_edit.text().strip() or "exports"
        self._append_log(f"Mengekspor hasil ke folder: {output_dir}")
        self._set_busy(True, "Mengekspor CSV...")

        worker = ExportWorker(dict(self._analysis_results), output_dir, parent=self)
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_export_succeeded)
        worker.failed.connect(self._on_export_failed)
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def _on_export_succeeded(self, paths: dict[str, Path]) -> None:
        summary_path = paths["summary"]
        evidence_path = paths["case_evidence"]
        msg = (
            f"Ekspor CSV berhasil:\n"
            f"- Summary: {summary_path}\n"
            f"- Case Evidence: {evidence_path}"
        )
        self.export_status_banner.setText(msg)
        self._append_log(f"CSV diekspor: {summary_path} & {evidence_path}")
        QMessageBox.information(self, "Ekspor CSV Berhasil", msg)

    def _on_export_failed(self, error_msg: str) -> None:
        self._append_log(f"ERROR ekspor CSV: {error_msg}")
        QMessageBox.critical(self, "Kesalahan Ekspor CSV", error_msg)

    # ------------------------------------------------------------------
    # Dialogs & Cleanup
    # ------------------------------------------------------------------

    def show_about_dialog(self) -> None:
        AboutDialog(self).exec()

    def closeEvent(self, event: Any) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            self._active_worker.wait(3000)
        super().closeEvent(event)
