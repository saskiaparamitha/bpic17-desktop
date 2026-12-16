"""
Antarmuka GUI utama Process Mining Workbench (General-Purpose ala Fluxicon Disco).

Struktur Navigasi Sidebar Kiri (tanpa tab bernomor Exercise):
1. Dataset & Konfigurasi (F08: Impor XES/XES.GZ, Validasi & Pemetaan Atribut, Preprocessing/Subset)
2. Process Map           (Directly-Follows Map Frequency & Performance + Slider Abstraksi ala Disco)
3. Statistics            (KPI Cases + Denominator, Mean/Median Duration, Activities, Resources, Lifecycle)
4. Cases & Variants      (Daftar Variants + Case Explorer + Highlight Event Bukti Filter)
5. Filter Log            (6 Mode Filter Case-Level Asli Disco + Rantai Filter + Snapshot Eksperimen)
6. Ekspor Data           (Ekspor CSV Ringkasan & Case Evidence sesuai dataset/filter aktif)
7. Process Discovery & Petri Net (F09 Alpha & Inductive Miner + F10 Visualisasi Petri Net)
8. Soundness & Kualitas Model    (F11 Soundness + F12 Fitness, Precision, Generalization, Simplicity)
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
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
    QSpinBox,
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
from src.contracts import (
    AnalysisResult,
    FilterRule,
    ModelEvaluationResult,
    PreparedLogInfo,
    create_filter_rule,
)
from src.disco_filters import (
    FILTER_TYPE_LABELS,
    _parse_numeric_value,
    describe_filter_rule,
)
from src.exporter import build_summary_rows, sanitize_file_prefix
from src.inductive_miner import InductiveMinerWorker
from src.model_evaluation import (
    build_interpretation_notes,
    export_evaluation_csv,
)
from src.overview import format_timestamp
from src.petri_net_visualizer import PetriNetVisualizerWidget
from src.preprocessing import get_environment_info
from src.process_map import ProcessMapWidget
from src.workers import (
    AlphaMinerWorker,
    DiscoFilterWorker,
    ExportWorker,
    ExportXesWorker,
    HeuristicMinerWorker,
    LoadXesWorker,
    ModelEvaluationWorker,
    PrepareLogWorker,
)

APP_TITLE = "Process Mining Workbench — Event Log Analyzer (PM4Py)"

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
QLineEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateTimeEdit {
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
#SidebarContainer {
    background-color: #0F172A;
}
#SidebarTitle {
    color: #F8FAFC;
    font-size: 14px;
    font-weight: bold;
    padding: 12px 14px 4px 14px;
}
#SidebarSubtitle {
    color: #94A3B8;
    font-size: 11px;
    padding: 0px 14px 10px 14px;
}
#Sidebar {
    background-color: #0F172A;
    color: #E2E8F0;
    border: none;
    font-size: 13px;
    padding: 4px 4px;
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
#SidebarSummaryBox {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 8px;
    margin: 10px;
    padding: 10px;
}
#SidebarSummaryTitle {
    color: #93C5FD;
    font-size: 11px;
    font-weight: bold;
}
#SidebarSummaryBody {
    color: #E2E8F0;
    font-size: 11px;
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
#ModeBadgeFull {
    background-color: #DCFCE7;
    color: #166534;
    border: 1px solid #86EFAC;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: bold;
}
#ModeBadgeActive {
    background-color: #FEF3C7;
    color: #92400E;
    border: 1px solid #FCD34D;
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: bold;
}
#SubtleMeta {
    color: #475569;
    font-size: 12px;
}
#KpiValue {
    font-size: 19px;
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
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.setAlternatingRowColors(True)


def _selected_first_col_text(table: QTableWidget) -> str | None:
    row = table.currentRow()
    if row < 0:
        return None
    item = table.item(row, 0)
    return item.text() if item else None


class AboutDialog(QDialog):
    """Dialog About general-purpose berisi versi Python, PM4Py, dependensi, dan Graphviz."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"About — {APP_TITLE}")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("Process Mining Desktop Workbench (PM4Py)")
        font = QFont()
        font.setPointSize(12)
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)

        desc = QLabel(
            "Aplikasi desktop process mining bersifat general-purpose terinspirasi Fluxicon Disco. "
            "Mendukung sembarang berkas event log XES/XES.GZ (mis. BPIC17, Sepsis Cases, dll.) "
            "dengan fitur Impor & Preprocessing Konsisten, Process Map (DFG), Statistics, "
            "Cases & Variants Explorer, 6 Mode Filter Case-Level, dan Ekspor CSV."
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        env_info = get_environment_info()
        env_box = QGroupBox("Versi Environment & Dependensi Utama")
        env_layout = QGridLayout(env_box)
        rows = [
            ("Python", env_info["python"]),
            ("PM4Py", env_info["pm4py"]),
            ("pandas", env_info["pandas"]),
            ("PySide6", env_info["pyside6"]),
            ("Graphviz (dot)", env_info["graphviz_dot"]),
            ("Sistem Operasi", env_info["os"]),
        ]
        for idx, (pkg, ver) in enumerate(rows):
            lbl_pkg = QLabel(f"{pkg}:")
            lbl_pkg.setStyleSheet("font-weight: bold;")
            val_lbl = QLabel(ver)
            val_lbl.setWordWrap(True)
            env_layout.addWidget(lbl_pkg, idx, 0)
            env_layout.addWidget(val_lbl, idx, 1)
        layout.addWidget(env_box)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class MainWindow(QMainWindow):
    """Jendela utama aplikasi desktop Process Mining bergaya Fluxicon Disco (Sidebar 6 Menu)."""

    PAGE_DATASET = 0
    PAGE_MAP = 1
    PAGE_STATISTICS = 2
    PAGE_CASES = 3
    PAGE_FILTER = 4
    PAGE_EXPORT = 5
    PAGE_PETRI_NET = 6
    PAGE_EVALUATION = 7

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 820)
        self.setMinimumSize(1060, 700)
        self.setStyleSheet(_STYLESHEET)

        # State inti aplikasi
        self._loaded_info: dict[str, Any] | None = None
        self._prepared_info: PreparedLogInfo | None = None
        self._active_event_log: Any = None
        self._overview_data: dict[str, Any] | None = None
        self._overview_cases: list[dict[str, Any]] = []
        self._variants: list[dict[str, Any]] = []
        self._dfg_stats: dict[str, Any] | None = None
        self._petri_net_results: dict[str, dict[str, Any]] = {}
        self._evaluation_results: dict[str, ModelEvaluationResult] = {}

        # State filter & snapshot ekspor
        self._pending_filter_rules: list[FilterRule] = []
        self._applied_filter_rules: list[FilterRule] = []
        self._active_filter_result: AnalysisResult | None = None
        self._saved_snapshots: dict[str, AnalysisResult] = {}
        self._snapshot_counter: int = 0
        self._active_worker: Any = None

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

        self.mode_badge = QLabel("Belum Dimuat")
        self.mode_badge.setObjectName("ModeBadgeFull")
        self.mode_badge.setVisible(False)
        top_layout.addWidget(self.mode_badge)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(170)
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

        self.btn_reset_filter_top = QPushButton("Reset Filter")
        self.btn_reset_filter_top.setObjectName("DangerBtn")
        self.btn_reset_filter_top.clicked.connect(self.reset_filters)
        top_layout.addWidget(self.btn_reset_filter_top)

        self.btn_about = QPushButton("About")
        self.btn_about.clicked.connect(self.show_about_dialog)
        top_layout.addWidget(self.btn_about)

        outer.addWidget(top_bar)

        # Body: Sidebar Kiri + Stacked Pages
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        sidebar_wrap = QFrame()
        sidebar_wrap.setObjectName("SidebarContainer")
        sidebar_wrap.setFixedWidth(245)
        sb_v = QVBoxLayout(sidebar_wrap)
        sb_v.setContentsMargins(0, 0, 0, 0)
        sb_v.setSpacing(2)

        sb_title = QLabel("Process Mining")
        sb_title.setObjectName("SidebarTitle")
        sb_sub = QLabel("General-Purpose Workbench")
        sb_sub.setObjectName("SidebarSubtitle")
        sb_v.addWidget(sb_title)
        sb_v.addWidget(sb_sub)

        self.sidebar = QListWidget()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        nav_items = [
            "1. Dataset & Konfigurasi",
            "2. Process Map",
            "3. Statistics",
            "4. Cases & Variants",
            "5. Filter Log",
            "6. Ekspor Data",
            "7. Process Discovery & Petri Net",
            "8. Soundness & Kualitas Model",
        ]
        for label in nav_items:
            self.sidebar.addItem(QListWidgetItem(label))
        self.sidebar.setCurrentRow(0)
        self.sidebar.currentRowChanged.connect(self._on_nav_changed)
        sb_v.addWidget(self.sidebar, stretch=1)

        # Kotak Ringkasan Status di Bawah Sidebar (mirip info ringkas Disco)
        summary_box = QFrame()
        summary_box.setObjectName("SidebarSummaryBox")
        sum_v = QVBoxLayout(summary_box)
        sum_v.setContentsMargins(8, 8, 8, 8)
        sum_v.setSpacing(4)
        sum_title = QLabel("RINGKASAN LOG AKTIF")
        sum_title.setObjectName("SidebarSummaryTitle")
        self.sidebar_summary_label = QLabel(
            "Cases : -\nEvents: -\nMean  : -\nFilter: 0 aturan"
        )
        self.sidebar_summary_label.setObjectName("SidebarSummaryBody")
        self.sidebar_summary_label.setWordWrap(True)
        sum_v.addWidget(sum_title)
        sum_v.addWidget(self.sidebar_summary_label)
        sb_v.addWidget(summary_box)

        body.addWidget(sidebar_wrap)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_dataset_page())
        self.stack.addWidget(self._build_map_page())
        self.stack.addWidget(self._build_statistics_page())
        self.stack.addWidget(self._build_cases_page())
        self.stack.addWidget(self._build_filter_page())
        self.stack.addWidget(self._build_export_page())
        self.stack.addWidget(self._build_petri_net_page())
        self.stack.addWidget(self._build_evaluation_page())

        stack_wrapper = QWidget()
        stack_layout = QVBoxLayout(stack_wrapper)
        stack_layout.setContentsMargins(16, 16, 16, 16)
        stack_layout.addWidget(self.stack)
        body.addWidget(stack_wrapper, stretch=1)

        outer.addLayout(body, stretch=1)

    # ------------------------------------------------------------------
    # Page 1: Dataset & Konfigurasi (F08)
    # ------------------------------------------------------------------

    def _build_dataset_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)

        # Pemilih File XES / XES.GZ
        pick_card = QFrame()
        pick_card.setObjectName("CardFrame")
        pick_layout = QHBoxLayout(pick_card)
        pick_layout.setContentsMargins(14, 12, 14, 12)
        pick_layout.setSpacing(10)

        self.dataset_path_edit = QLineEdit()
        self.dataset_path_edit.setReadOnly(True)
        self.dataset_path_edit.setPlaceholderText(
            "Pilih berkas event log (.xes atau .xes.gz) dari komputer Anda..."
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

        # KPI Cards (F08 wajib menampilkan jumlah case, event, aktivitas, dan status)
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        c1, self.ds_status_val = _make_kpi_card("Status Impor", "Belum Dimuat")
        c2, self.ds_cases_val = _make_kpi_card("Total Case Unik", "-")
        c3, self.ds_events_val = _make_kpi_card("Total Event", "-")
        c4, self.ds_activities_val = _make_kpi_card("Aktivitas Unik", "-")
        c5, self.ds_opt_val = _make_kpi_card("Lifecycle & Resource", "-")
        for card in (c1, c2, c3, c4, c5):
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        # Konfigurasi Preprocessing Konsisten & Mode Subset (Titik Serah-Terima Anggota 1)
        prep_card = QFrame()
        prep_card.setObjectName("CardFrame")
        prep_layout = QHBoxLayout(prep_card)
        prep_layout.setContentsMargins(14, 10, 14, 10)
        prep_layout.setSpacing(12)

        prep_layout.addWidget(QLabel("Cakupan Preprocessing Log:"))
        self.subset_check = QCheckBox("Gunakan Subset Case Konsisten (opsional)")
        self.subset_check.toggled.connect(self._on_subset_toggled)
        prep_layout.addWidget(self.subset_check)

        self.subset_limit_spin = QSpinBox()
        self.subset_limit_spin.setRange(1, 500000)
        self.subset_limit_spin.setValue(500)
        self.subset_limit_spin.setSuffix(" case pertama")
        self.subset_limit_spin.setEnabled(False)
        prep_layout.addWidget(self.subset_limit_spin)

        self.btn_apply_prep = QPushButton("Terapkan Preprocessing")
        self.btn_apply_prep.clicked.connect(self.apply_preprocessing_settings)
        prep_layout.addWidget(self.btn_apply_prep)
        prep_layout.addStretch(1)
        layout.addWidget(prep_card)

        self.prep_info_banner = QLabel(
            "Urutan event dinormalisasi secara stabil (time:timestamp, urutan asli XES) agar "
            "konsisten untuk seluruh fitur Statistics, Process Map, Filter, dan Process Discovery."
        )
        self.prep_info_banner.setObjectName("InfoBanner")
        self.prep_info_banner.setWordWrap(True)
        layout.addWidget(self.prep_info_banner)

        # Split: Pemetaan & Daftar Atribut vs Jejak Proses
        mid_split = QSplitter(Qt.Orientation.Horizontal)

        attr_card = QFrame()
        attr_card.setObjectName("CardFrame")
        attr_layout = QVBoxLayout(attr_card)
        attr_layout.setContentsMargins(12, 10, 12, 10)
        attr_title = QLabel("Pemetaan Atribut Inti & Daftar Atribut XES")
        attr_title.setStyleSheet("font-weight: bold;")
        attr_layout.addWidget(attr_title)

        self.attr_summary_label = QLabel(
            "Atribut wajib: Case ID, concept:name, time:timestamp.\n"
            "Atribut tambahan: lifecycle:transition, org:resource / org:group."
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

        mid_split.setSizes([540, 460])
        layout.addWidget(mid_split, stretch=1)
        return page

    # ------------------------------------------------------------------
    # Page 2: Process Map (Gaya Tab Map Disco)
    # ------------------------------------------------------------------

    def _build_map_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.process_map_widget = ProcessMapWidget()
        layout.addWidget(self.process_map_widget)
        return page

    # ------------------------------------------------------------------
    # Page 3: Statistics (Gaya Tab Statistics Disco)
    # ------------------------------------------------------------------

    def _build_statistics_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        # Kontrol Satuan Waktu & Ketelitian
        ctrl_card = QFrame()
        ctrl_card.setObjectName("CardFrame")
        ctrl_layout = QHBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(12, 8, 12, 8)
        ctrl_layout.setSpacing(12)

        ctrl_layout.addWidget(QLabel("Satuan Durasi:"))
        self.unit_combo = QComboBox()
        self.unit_combo.addItem("Hari (days)", "days")
        self.unit_combo.addItem("Jam (hours)", "hours")
        self.unit_combo.addItem("Menit (minutes)", "minutes")
        self.unit_combo.currentIndexChanged.connect(self._refresh_statistics_display)
        ctrl_layout.addWidget(self.unit_combo)

        ctrl_layout.addWidget(QLabel("Ketelitian Desimal:"))
        self.precision_combo = QComboBox()
        for dec in (1, 2, 4, 6):
            self.precision_combo.addItem(f"{dec} desimal", dec)
        self.precision_combo.setCurrentIndex(2)
        self.precision_combo.currentIndexChanged.connect(self._refresh_statistics_display)
        ctrl_layout.addWidget(self.precision_combo)

        ctrl_layout.addStretch(1)
        self.btn_stat_open_filter = QPushButton("Atur Filter Log...")
        self.btn_stat_open_filter.clicked.connect(
            lambda: self.sidebar.setCurrentRow(self.PAGE_FILTER)
        )
        ctrl_layout.addWidget(self.btn_stat_open_filter)

        self.btn_stat_open_case = QPushButton("Buka Case Terpilih di Cases")
        self.btn_stat_open_case.clicked.connect(self._open_selected_statistics_case)
        ctrl_layout.addWidget(self.btn_stat_open_case)
        layout.addWidget(ctrl_card)

        self.stat_context_banner = QLabel(
            "Menampilkan statistik global event log. Gunakan menu 5. Filter Log untuk menyaring kasus sesuai kebutuhan."
        )
        self.stat_context_banner.setObjectName("InfoBanner")
        self.stat_context_banner.setWordWrap(True)
        layout.addWidget(self.stat_context_banner)

        # KPI Cards (termasuk Denominator & Persentase + Mean/Median Duration)
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        c1, self.st_cases_val = _make_kpi_card("Cases Aktif / Denominator", "-")
        c2, self.st_events_val = _make_kpi_card("Total Events", "-")
        c3, self.st_acts_val = _make_kpi_card("Aktivitas Unik", "-")
        c4, self.st_mean_val = _make_kpi_card("Mean Case Duration", "-")
        c5, self.st_median_val = _make_kpi_card("Median Case Duration", "-")
        c6, self.st_range_val = _make_kpi_card("Timeframe Log", "-")
        for card in (c1, c2, c3, c4, c5, c6):
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        # Sub-tabs Statistik ala Disco
        self.stat_tabs = QTabWidget()

        # Sub-tab 1: Case Durations
        tab_cases = QWidget()
        tc_l = QVBoxLayout(tab_cases)
        tc_top = QHBoxLayout()
        tc_top.addWidget(QLabel("Cari Case ID:"))
        self.st_case_search = QLineEdit()
        self.st_case_search.setPlaceholderText("Ketik Case ID untuk menyaring tabel durasi...")
        self.st_case_search.textChanged.connect(self._refresh_statistics_case_table)
        tc_top.addWidget(self.st_case_search, stretch=1)
        tc_l.addLayout(tc_top)

        self.st_case_table = QTableWidget(0, 6)
        self.st_case_table.setHorizontalHeaderLabels(
            ["Case ID", "Events", "Waktu Awal", "Waktu Akhir", "Durasi Utuh", "Aktivitas Akhir"]
        )
        _configure_readonly_table(self.st_case_table)
        self.st_case_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        for col in (1, 2, 3, 4, 5):
            self.st_case_table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.st_case_table.doubleClicked.connect(
            lambda _: self._open_selected_statistics_case()
        )
        tc_l.addWidget(self.st_case_table)
        self.stat_tabs.addTab(tab_cases, "Case Durations")

        # Sub-tab 2: Activity Statistics
        tab_acts = QWidget()
        ta_l = QVBoxLayout(tab_acts)
        self.st_activity_table = QTableWidget(0, 5)
        self.st_activity_table.setHorizontalHeaderLabels(
            [
                "Aktivitas (concept:name)",
                "Event Frequency",
                "Event %",
                "Case Frequency",
                "Case Coverage %",
            ]
        )
        _configure_readonly_table(self.st_activity_table)
        self.st_activity_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        for col in (1, 2, 3, 4):
            self.st_activity_table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        ta_l.addWidget(self.st_activity_table)
        self.stat_tabs.addTab(tab_acts, "Activities")

        # Sub-tab 3: Resource / Group Statistics
        tab_res = QWidget()
        tr_l = QVBoxLayout(tab_res)
        self.st_resource_hint = QLabel("Atribut resource/group yang terdeteksi: -")
        self.st_resource_hint.setObjectName("SubtleMeta")
        tr_l.addWidget(self.st_resource_hint)
        self.st_resource_table = QTableWidget(0, 4)
        self.st_resource_table.setHorizontalHeaderLabels(
            ["Resource / Group", "Event Frequency", "Event %", "Case Frequency"]
        )
        _configure_readonly_table(self.st_resource_table)
        self.st_resource_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        for col in (1, 2, 3):
            self.st_resource_table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        tr_l.addWidget(self.st_resource_table)
        self.stat_tabs.addTab(tab_res, "Resources / Groups")

        # Sub-tab 4: Lifecycle Statistics
        tab_lc = QWidget()
        tl_l = QVBoxLayout(tab_lc)
        self.st_lifecycle_table = QTableWidget(0, 3)
        self.st_lifecycle_table.setHorizontalHeaderLabels(
            ["Lifecycle (lifecycle:transition)", "Event Frequency", "Persentase"]
        )
        _configure_readonly_table(self.st_lifecycle_table)
        self.st_lifecycle_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        for col in (1, 2):
            self.st_lifecycle_table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        tl_l.addWidget(self.st_lifecycle_table)
        self.stat_tabs.addTab(tab_lc, "Lifecycle")

        layout.addWidget(self.stat_tabs, stretch=1)
        return page

    # ------------------------------------------------------------------
    # Page 4: Cases & Variants (Gaya Tab Cases Disco)
    # ------------------------------------------------------------------

    def _build_cases_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.case_explorer = CaseExplorerWidget()
        layout.addWidget(self.case_explorer)
        return page

    # ------------------------------------------------------------------
    # Page 5: Filter Log (6 Mode Filter General-Purpose Asli Disco)
    # ------------------------------------------------------------------

    def _build_filter_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        intro = QLabel(
            "Filter Event Log bergaya Fluxicon Disco (Case-Level & Event-Level): menyaring log "
            "secara general-purpose berdasarkan atribut event, atribut case (termasuk rentang numerik), "
            "endpoints, follower/rework, performance, timeframe (zona waktu asli/UTC), atau variants. "
            "Anda dapat menumpuk beberapa aturan sekaligus dan mengekspor sublog ke format .xes."
        )
        intro.setObjectName("InfoBanner")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        split = QSplitter(Qt.Orientation.Horizontal)

        # Panel Kiri: Form Pembuat Aturan Filter
        builder_card = QFrame()
        builder_card.setObjectName("CardFrame")
        b_layout = QVBoxLayout(builder_card)
        b_layout.setContentsMargins(12, 12, 12, 12)
        b_layout.setSpacing(10)

        b_title = QLabel("Tambah Aturan Filter Baru")
        b_title.setStyleSheet("font-weight: bold;")
        b_layout.addWidget(b_title)

        type_row = QHBoxLayout()
        type_row.addWidget(QLabel("Jenis Filter:"))
        self.filter_type_combo = QComboBox()
        for key, lbl in FILTER_TYPE_LABELS.items():
            self.filter_type_combo.addItem(lbl, key)
        self.filter_type_combo.currentIndexChanged.connect(
            self._on_filter_type_changed
        )
        type_row.addWidget(self.filter_type_combo, stretch=1)
        b_layout.addLayout(type_row)

        self.filter_form_stack = QStackedWidget()
        self.filter_form_stack.addWidget(self._build_attr_filter_form())
        self.filter_form_stack.addWidget(self._build_case_attr_filter_form())
        self.filter_form_stack.addWidget(self._build_endpoints_filter_form())
        self.filter_form_stack.addWidget(self._build_follower_filter_form())
        self.filter_form_stack.addWidget(self._build_performance_filter_form())
        self.filter_form_stack.addWidget(self._build_timeframe_filter_form())
        self.filter_form_stack.addWidget(self._build_variation_filter_form())
        b_layout.addWidget(self.filter_form_stack, stretch=1)

        add_row = QHBoxLayout()
        self.btn_add_rule = QPushButton("+ Tambah ke Rantai Filter")
        self.btn_add_rule.setObjectName("PrimaryBtn")
        self.btn_add_rule.clicked.connect(self.add_current_filter_rule)
        add_row.addWidget(self.btn_add_rule)

        self.btn_apply_single_rule = QPushButton("Terapkan Aturan Ini Langsung")
        self.btn_apply_single_rule.clicked.connect(self.apply_single_current_rule)
        add_row.addWidget(self.btn_apply_single_rule)
        b_layout.addLayout(add_row)

        split.addWidget(builder_card)

        # Panel Kanan: Daftar Filter Aktif (Filter Stack) & Ringkasan Hasil
        stack_card = QFrame()
        stack_card.setObjectName("CardFrame")
        s_layout = QVBoxLayout(stack_card)
        s_layout.setContentsMargins(12, 12, 12, 12)
        s_layout.setSpacing(10)

        s_title = QLabel("Rantai Filter Aktif (Logical AND)")
        s_title.setStyleSheet("font-weight: bold;")
        s_layout.addWidget(s_title)

        self.filter_rules_list = QListWidget()
        self.filter_rules_list.setMinimumHeight(140)
        s_layout.addWidget(self.filter_rules_list, stretch=1)

        rule_btns = QHBoxLayout()
        self.btn_remove_rule = QPushButton("Hapus Aturan Terpilih")
        self.btn_remove_rule.clicked.connect(self.remove_selected_filter_rule)
        rule_btns.addWidget(self.btn_remove_rule)

        self.btn_apply_filters = QPushButton("Terapkan Rantai Filter")
        self.btn_apply_filters.setObjectName("PrimaryBtn")
        self.btn_apply_filters.clicked.connect(self.apply_pending_filters)
        rule_btns.addWidget(self.btn_apply_filters)

        self.btn_reset_filters = QPushButton("Reset Semua Filter")
        self.btn_reset_filters.setObjectName("DangerBtn")
        self.btn_reset_filters.clicked.connect(self.reset_filters)
        rule_btns.addWidget(self.btn_reset_filters)
        s_layout.addLayout(rule_btns)

        # Ringkasan Hasil Filter & Snapshot Eksperimen
        self.filter_result_banner = QLabel(
            "Belum ada filter diterapkan (menampilkan seluruh log aktif)."
        )
        self.filter_result_banner.setObjectName("InfoBanner")
        self.filter_result_banner.setWordWrap(True)
        s_layout.addWidget(self.filter_result_banner)

        snap_row = QHBoxLayout()
        self.snapshot_name_edit = QLineEdit()
        self.snapshot_name_edit.setPlaceholderText(
            "Label snapshot opsional (mis. Successful_Cases / Rework_Complete)..."
        )
        snap_row.addWidget(self.snapshot_name_edit, stretch=1)
        self.btn_save_snapshot = QPushButton("Simpan Snapshot ke Ekspor")
        self.btn_save_snapshot.clicked.connect(self.save_current_filter_snapshot)
        snap_row.addWidget(self.btn_save_snapshot)
        self.btn_export_xes_filter = QPushButton("Ekspor Log Aktif (.xes)...")
        self.btn_export_xes_filter.clicked.connect(lambda: self.export_active_log_to_xes())
        snap_row.addWidget(self.btn_export_xes_filter)
        s_layout.addLayout(snap_row)

        jump_row = QHBoxLayout()
        btn_go_stats = QPushButton("Lihat di Statistics →")
        btn_go_stats.clicked.connect(
            lambda: self.sidebar.setCurrentRow(self.PAGE_STATISTICS)
        )
        btn_go_cases = QPushButton("Periksa Bukti di Cases →")
        btn_go_cases.clicked.connect(
            lambda: self.sidebar.setCurrentRow(self.PAGE_CASES)
        )
        btn_go_map = QPushButton("Lihat di Process Map →")
        btn_go_map.clicked.connect(
            lambda: self.sidebar.setCurrentRow(self.PAGE_MAP)
        )
        jump_row.addWidget(btn_go_stats)
        jump_row.addWidget(btn_go_cases)
        jump_row.addWidget(btn_go_map)
        s_layout.addLayout(jump_row)

        split.addWidget(stack_card)
        split.setSizes([520, 520])
        layout.addWidget(split, stretch=1)
        return page

    def _build_attr_filter_form(self) -> QWidget:
        box = QWidget()
        form = QFormLayout(box)

        self.f_attr_scope = QComboBox()
        self.f_attr_scope.addItem(
            "Case-Level — Saring case, pertahankan seluruh event (trace utuh)", "case"
        )
        self.f_attr_scope.addItem(
            "Event-Level — Saring event di dalam trace (buang trace kosong)", "event"
        )
        self.f_attr_scope.currentIndexChanged.connect(self._on_attr_scope_changed)
        form.addRow("Level Filter:", self.f_attr_scope)

        self.f_attr_name = QComboBox()
        self.f_attr_name.currentIndexChanged.connect(self._refresh_attr_value_choices)
        form.addRow("Atribut Event:", self.f_attr_name)

        self.f_attr_mode = QComboBox()
        form.addRow("Mode Filter:", self.f_attr_mode)

        self.f_attr_match = QComboBox()
        self.f_attr_match.addItem("Exact Match (sama persis)", "exact")
        self.f_attr_match.addItem("Starts with (awalan / prefix, mis. A_)", "startswith")
        self.f_attr_match.addItem("Contains (mengandung teks)", "contains")
        form.addRow("Pencocokan Nilai:", self.f_attr_match)

        self.f_attr_value = QComboBox()
        self.f_attr_value.setEditable(True)
        if self.f_attr_value.lineEdit() is not None:
            self.f_attr_value.lineEdit().setPlaceholderText(
                "Pilih nilai atau ketik teks/prefix (pisahkan koma untuk beberapa nilai)..."
            )
        form.addRow("Nilai Atribut:", self.f_attr_value)

        self.f_attr_case_insensitive = QCheckBox(
            "Abaikan perbedaan huruf besar/kecil (case-insensitive)"
        )
        form.addRow("", self.f_attr_case_insensitive)

        self._on_attr_scope_changed()
        return box

    def _on_attr_scope_changed(self) -> None:
        scope = str(self.f_attr_scope.currentData() or "case")
        self.f_attr_mode.clear()
        if scope == "event":
            self.f_attr_mode.addItem(
                "Keep Events — Hanya pertahankan event yang cocok", "keep"
            )
            self.f_attr_mode.addItem(
                "Remove Events — Buang event yang cocok", "remove"
            )
        else:
            self.f_attr_mode.addItem(
                "Mandatory — Case memuat nilai ini (Contains)", "mandatory"
            )
            self.f_attr_mode.addItem(
                "Forbidden — Kecualikan case yang memuat nilai ini", "forbidden"
            )

    def _build_case_attr_filter_form(self) -> QWidget:
        box = QWidget()
        form = QFormLayout(box)

        self.f_case_attr_name = QComboBox()
        self.f_case_attr_name.currentIndexChanged.connect(self._refresh_case_attr_choices)
        form.addRow("Atribut Case (Trace):", self.f_case_attr_name)

        self.f_case_attr_hint = QLabel("Muat XES untuk mendeteksi atribut level case.")
        self.f_case_attr_hint.setObjectName("SubtleMeta")
        self.f_case_attr_hint.setWordWrap(True)
        form.addRow("Info Nilai:", self.f_case_attr_hint)

        self.f_case_attr_mode = QComboBox()
        self.f_case_attr_mode.addItem(
            "Rentang Numerik Inklusif (Min ≤ nilai ≤ Max)", "range"
        )
        self.f_case_attr_mode.addItem(
            "Kecualikan Rentang Numerik (di luar Min..Max)", "range_exclude"
        )
        self.f_case_attr_mode.addItem(
            "Teks / Kategori — Pertahankan (Keep)", "mandatory"
        )
        self.f_case_attr_mode.addItem(
            "Teks / Kategori — Kecualikan (Exclude)", "forbidden"
        )
        self.f_case_attr_mode.currentIndexChanged.connect(self._on_case_attr_mode_changed)
        form.addRow("Mode Filter:", self.f_case_attr_mode)

        self.f_case_use_min = QCheckBox("Batas Minimum (≥)")
        self.f_case_use_min.setChecked(True)
        self.f_case_min_val = QDoubleSpinBox()
        self.f_case_min_val.setRange(-1e12, 1e12)
        self.f_case_min_val.setDecimals(2)
        self.f_case_min_val.setValue(0.0)
        self.f_case_use_min.toggled.connect(self._on_case_attr_mode_changed)
        form.addRow(self.f_case_use_min, self.f_case_min_val)

        self.f_case_use_max = QCheckBox("Batas Maksimum (≤)")
        self.f_case_use_max.setChecked(True)
        self.f_case_max_val = QDoubleSpinBox()
        self.f_case_max_val.setRange(-1e12, 1e12)
        self.f_case_max_val.setDecimals(2)
        self.f_case_max_val.setValue(100000.0)
        self.f_case_use_max.toggled.connect(self._on_case_attr_mode_changed)
        form.addRow(self.f_case_use_max, self.f_case_max_val)

        self.f_case_attr_match = QComboBox()
        self.f_case_attr_match.addItem("Exact Match (sama persis)", "exact")
        self.f_case_attr_match.addItem("Starts with (awalan / prefix)", "startswith")
        self.f_case_attr_match.addItem("Contains (mengandung teks)", "contains")
        form.addRow("Pencocokan Teks:", self.f_case_attr_match)

        self.f_case_attr_value = QComboBox()
        self.f_case_attr_value.setEditable(True)
        form.addRow("Nilai Teks:", self.f_case_attr_value)

        self._on_case_attr_mode_changed()
        return box

    def _on_case_attr_mode_changed(self) -> None:
        mode = str(self.f_case_attr_mode.currentData() or "range")
        is_range = mode in ("range", "range_exclude")
        self.f_case_use_min.setEnabled(is_range)
        self.f_case_min_val.setEnabled(is_range and self.f_case_use_min.isChecked())
        self.f_case_use_max.setEnabled(is_range)
        self.f_case_max_val.setEnabled(is_range and self.f_case_use_max.isChecked())
        self.f_case_attr_match.setEnabled(not is_range)
        self.f_case_attr_value.setEnabled(not is_range)

    def _build_endpoints_filter_form(self) -> QWidget:
        box = QWidget()
        form = QFormLayout(box)
        self.f_ep_mode = QComboBox()
        self.f_ep_mode.addItem("Keep — Pertahankan case yang cocok", "keep")
        self.f_ep_mode.addItem("Remove — Buang case yang cocok", "remove")
        form.addRow("Mode Filter:", self.f_ep_mode)

        self.f_ep_start = QComboBox()
        form.addRow("Start Activity (Awal Trace):", self.f_ep_start)

        self.f_ep_end = QComboBox()
        form.addRow("End Activity (Akhir Trace):", self.f_ep_end)
        return box

    def _build_follower_filter_form(self) -> QWidget:
        box = QWidget()
        form = QFormLayout(box)
        self.f_fol_first = QComboBox()
        form.addRow("Aktivitas Pertama (A):", self.f_fol_first)

        self.f_fol_second = QComboBox()
        form.addRow("Aktivitas Berikutnya (B):", self.f_fol_second)

        self.f_fol_relation = QComboBox()
        self.f_fol_relation.addItem("Eventually follows (i < j, boleh ada event penyela)", "eventually")
        self.f_fol_relation.addItem("Directly follows (bersebelahan langsung)", "directly")
        form.addRow("Hubungan Urutan:", self.f_fol_relation)

        self.f_fol_lifecycle = QComboBox()
        form.addRow("Filter Lifecycle (opsional):", self.f_fol_lifecycle)

        self.f_fol_min_occ = QSpinBox()
        self.f_fol_min_occ.setRange(2, 100)
        self.f_fol_min_occ.setValue(2)
        self.f_fol_min_occ.setToolTip("Berlaku saat Aktivitas A == Aktivitas B (Rework / Pengulangan)")
        form.addRow("Min. Pengulangan (bila A = B):", self.f_fol_min_occ)

        self.f_fol_resource = QComboBox()
        self.f_fol_resource.addItem("Bebas (tidak membatasi resource)", "any")
        self.f_fol_resource.addItem("Same Resource (harus pelaksana identik, tolak kosong)", "same")
        self.f_fol_resource.addItem("Different Resource (pelaksana berbeda)", "different")
        form.addRow("Syarat Resource / Group:", self.f_fol_resource)
        return box

    def _build_performance_filter_form(self) -> QWidget:
        box = QWidget()
        form = QFormLayout(box)

        self.f_perf_use_min_dur = QCheckBox("Aktifkan batas minimum durasi (hari)")
        self.f_perf_min_dur = QDoubleSpinBox()
        self.f_perf_min_dur.setRange(0.0, 100000.0)
        self.f_perf_min_dur.setDecimals(2)
        self.f_perf_min_dur.setValue(45.0)
        form.addRow(self.f_perf_use_min_dur, self.f_perf_min_dur)

        self.f_perf_use_max_dur = QCheckBox("Aktifkan batas maksimum durasi (hari)")
        self.f_perf_max_dur = QDoubleSpinBox()
        self.f_perf_max_dur.setRange(0.0, 100000.0)
        self.f_perf_max_dur.setDecimals(2)
        self.f_perf_max_dur.setValue(30.0)
        form.addRow(self.f_perf_use_max_dur, self.f_perf_max_dur)

        self.f_perf_use_min_ev = QCheckBox("Aktifkan minimum jumlah event")
        self.f_perf_min_ev = QSpinBox()
        self.f_perf_min_ev.setRange(1, 100000)
        self.f_perf_min_ev.setValue(2)
        form.addRow(self.f_perf_use_min_ev, self.f_perf_min_ev)

        self.f_perf_use_max_ev = QCheckBox("Aktifkan maksimum jumlah event")
        self.f_perf_max_ev = QSpinBox()
        self.f_perf_max_ev.setRange(1, 100000)
        self.f_perf_max_ev.setValue(50)
        form.addRow(self.f_perf_use_max_ev, self.f_perf_max_ev)
        return box

    def _build_timeframe_filter_form(self) -> QWidget:
        box = QWidget()
        form = QFormLayout(box)
        self.f_tf_mode = QComboBox()
        self.f_tf_mode.addItem("Intersecting — Case beririsan rentang waktu", "intersecting")
        self.f_tf_mode.addItem("Contained — Seluruh event case berada di dalam rentang", "contained")
        self.f_tf_mode.addItem(
            "Started in — Event pertama di dalam rentang (semua event case dipertahankan)",
            "started_in",
        )
        self.f_tf_mode.addItem(
            "Finished in — Event terakhir di dalam rentang (semua event case dipertahankan)",
            "finished_in",
        )
        form.addRow("Mode Rentang:", self.f_tf_mode)

        self.f_tf_use_start = QCheckBox("Mulai Dari (≥):")
        self.f_tf_use_start.setChecked(True)
        self.f_tf_start = QDateTimeEdit()
        self.f_tf_start.setCalendarPopup(True)
        self.f_tf_start.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.f_tf_use_start.toggled.connect(self.f_tf_start.setEnabled)
        form.addRow(self.f_tf_use_start, self.f_tf_start)

        self.f_tf_use_end = QCheckBox("Sampai Dengan (≤):")
        self.f_tf_use_end.setChecked(True)
        self.f_tf_end = QDateTimeEdit()
        self.f_tf_end.setCalendarPopup(True)
        self.f_tf_end.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.f_tf_use_end.toggled.connect(self.f_tf_end.setEnabled)
        form.addRow(self.f_tf_use_end, self.f_tf_end)

        self.f_tf_orig_tz = QCheckBox(
            "Gunakan zona waktu asli event log (tanpa konversi UTC)"
        )
        self.f_tf_orig_tz.setChecked(True)
        form.addRow("", self.f_tf_orig_tz)
        return box

    def _build_variation_filter_form(self) -> QWidget:
        box = QWidget()
        form = QFormLayout(box)
        self.f_var_use_topk = QCheckBox("Ambil Top-K Variants teratas")
        self.f_var_use_topk.setChecked(True)
        self.f_var_topk = QSpinBox()
        self.f_var_topk.setRange(1, 10000)
        self.f_var_topk.setValue(5)
        form.addRow(self.f_var_use_topk, self.f_var_topk)

        self.f_var_case_ids = QLineEdit()
        self.f_var_case_ids.setPlaceholderText("Opsional: daftar Case ID dipisah koma...")
        form.addRow("Atau Case ID spesifik:", self.f_var_case_ids)
        return box

    # ------------------------------------------------------------------
    # Page 6: Ekspor Data (CSV Summary & Case Evidence)
    # ------------------------------------------------------------------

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

        self.btn_export_csv = QPushButton("Ekspor CSV (Summary & Case Evidence)")
        self.btn_export_csv.setObjectName("PrimaryBtn")
        self.btn_export_csv.clicked.connect(self.export_to_csv)
        dir_layout.addWidget(self.btn_export_csv)

        self.btn_export_xes = QPushButton("Ekspor Event Log Aktif (.xes)...")
        self.btn_export_xes.clicked.connect(lambda: self.export_active_log_to_xes())
        dir_layout.addWidget(self.btn_export_xes)
        layout.addWidget(dir_card)

        self.export_status_banner = QLabel(
            "Muat file XES untuk mengekspor ringkasan log aktif maupun snapshot filter."
        )
        self.export_status_banner.setObjectName("WarnBanner")
        self.export_status_banner.setWordWrap(True)
        layout.addWidget(self.export_status_banner)

        preview_card = QFrame()
        preview_card.setObjectName("CardFrame")
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(12, 10, 12, 10)

        hdr_row = QHBoxLayout()
        preview_title = QLabel("Pratinjau Ringkasan Hasil yang Akan Diekspor")
        preview_title.setStyleSheet("font-weight: bold;")
        hdr_row.addWidget(preview_title)
        hdr_row.addStretch(1)
        self.btn_clear_snapshots = QPushButton("Bersihkan Snapshot Tersimpan")
        self.btn_clear_snapshots.clicked.connect(self._clear_saved_snapshots)
        hdr_row.addWidget(self.btn_clear_snapshots)
        preview_layout.addLayout(hdr_row)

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

    # ------------------------------------------------------------------
    # Page 7: Process Discovery & Visualisasi Petri Net (F09 & F10)
    # ------------------------------------------------------------------

    def _build_petri_net_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        ctrl_card = QFrame()
        ctrl_card.setObjectName("CardFrame")
        ctrl_v = QVBoxLayout(ctrl_card)
        ctrl_v.setContentsMargins(12, 10, 12, 10)
        ctrl_v.setSpacing(8)

        btn_row = QHBoxLayout()
        self.btn_run_alpha = QPushButton("Jalankan Alpha Miner (Default)")
        self.btn_run_alpha.setObjectName("PrimaryBtn")
        self.btn_run_alpha.clicked.connect(self.run_alpha_discovery)
        btn_row.addWidget(self.btn_run_alpha)

        self.btn_run_inductive = QPushButton("Jalankan Inductive Miner (noise=0.0)")
        self.btn_run_inductive.setObjectName("PrimaryBtn")
        self.btn_run_inductive.clicked.connect(lambda: self.run_inductive_discovery(0.0))
        btn_row.addWidget(self.btn_run_inductive)

        btn_row.addSpacing(12)
        btn_row.addWidget(QLabel("Model Ditampilkan:"))
        self.discovery_model_combo = QComboBox()
        self.discovery_model_combo.setMinimumWidth(180)
        self.discovery_model_combo.currentTextChanged.connect(self._on_discovery_model_selected)
        btn_row.addWidget(self.discovery_model_combo)

        self.btn_clear_discovery = QPushButton("Reset Model")
        self.btn_clear_discovery.clicked.connect(self.clear_discovery_results)
        btn_row.addWidget(self.btn_clear_discovery)

        self.btn_go_eval = QPushButton("Evaluasi Model (F11–F12) →")
        self.btn_go_eval.clicked.connect(lambda: self.sidebar.setCurrentRow(self.PAGE_EVALUATION))
        btn_row.addWidget(self.btn_go_eval)
        btn_row.addStretch()
        ctrl_v.addLayout(btn_row)

        heur_row = QHBoxLayout()
        self.btn_run_heuristic = QPushButton("Jalankan Heuristic Miner")
        self.btn_run_heuristic.setObjectName("PrimaryBtn")
        self.btn_run_heuristic.clicked.connect(lambda: self.run_heuristic_discovery())
        heur_row.addWidget(self.btn_run_heuristic)

        heur_row.addSpacing(8)
        heur_row.addWidget(QLabel("Dependency:"))
        self.spin_heur_dep = QDoubleSpinBox()
        self.spin_heur_dep.setRange(0.0, 1.0)
        self.spin_heur_dep.setSingleStep(0.05)
        self.spin_heur_dep.setDecimals(2)
        self.spin_heur_dep.setValue(0.50)
        heur_row.addWidget(self.spin_heur_dep)

        heur_row.addWidget(QLabel("AND:"))
        self.spin_heur_and = QDoubleSpinBox()
        self.spin_heur_and.setRange(0.0, 1.0)
        self.spin_heur_and.setSingleStep(0.05)
        self.spin_heur_and.setDecimals(2)
        self.spin_heur_and.setValue(0.65)
        heur_row.addWidget(self.spin_heur_and)

        heur_row.addWidget(QLabel("Loop-2:"))
        self.spin_heur_loop2 = QDoubleSpinBox()
        self.spin_heur_loop2.setRange(0.0, 1.0)
        self.spin_heur_loop2.setSingleStep(0.05)
        self.spin_heur_loop2.setDecimals(2)
        self.spin_heur_loop2.setValue(0.50)
        heur_row.addWidget(self.spin_heur_loop2)

        heur_row.addStretch()
        ctrl_v.addLayout(heur_row)

        self.discovery_meta_label = QLabel(
            "Belum ada model discovery. Muat XES terlebih dahulu lalu jalankan Alpha Miner, "
            "Inductive Miner, atau Heuristic Miner pada event log aktif yang sama."
        )
        self.discovery_meta_label.setObjectName("SubtleMeta")
        self.discovery_meta_label.setWordWrap(True)
        self.discovery_meta_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ctrl_v.addWidget(self.discovery_meta_label)

        self.discovery_error_banner = QLabel("")
        self.discovery_error_banner.setObjectName("ErrorBanner")
        self.discovery_error_banner.setWordWrap(True)
        self.discovery_error_banner.setVisible(False)
        ctrl_v.addWidget(self.discovery_error_banner)

        layout.addWidget(ctrl_card)

        self.petri_net_visualizer = PetriNetVisualizerWidget()
        self.petri_net_visualizer.render_failed.connect(
            lambda message: self._append_log(f"ERROR render Petri Net: {message}")
        )
        layout.addWidget(self.petri_net_visualizer, stretch=1)
        return page

    def _compute_discovery_subset_flags(self) -> tuple[bool, str | None]:
        """Menentukan apakah event log yang dievaluasi merupakan subset/terfilter beserta labelnya."""
        if self._prepared_info is None:
            return False, None
        notes: list[str] = []
        if self._prepared_info.get("is_subset") and self._prepared_info.get("subset_note"):
            notes.append(str(self._prepared_info["subset_note"]))
        if self._applied_filter_rules:
            ov = self._overview_data or {}
            notes.append(
                f"Filter log aktif ({len(self._applied_filter_rules)} aturan, "
                f"{ov.get('total_cases', 0):,} case)"
            )
        if not notes:
            return False, None
        return True, " | ".join(notes)

    def _format_discovery_meta_text(self, result: Mapping[str, Any]) -> str:
        """Menyusun ringkasan metadata eksperimen untuk catatan F09/F10."""
        algo = result.get("algorithm", "-")
        params = result.get("parameters", {})
        cases = result.get("num_cases", "-")
        events = result.get("num_events", "-")
        pm4py_ver = result.get("pm4py_version", "-")
        sec = result.get("discovery_seconds")
        sec_txt = f"{float(sec):.4f} detik (tanpa impor & render)" if isinstance(sec, (int, float)) else "-"
        is_sub = bool(result.get("is_subset"))
        sub_note = result.get("subset_note") or "Subset aktif"
        scope_txt = f"Subset ({sub_note})" if is_sub else "Full Log"
        return (
            f"Algoritma: {algo} | Parameter: {params} | Data: {cases} cases, {events} events ({scope_txt}) | "
            f"PM4Py: {pm4py_ver} | Waktu discovery: {sec_txt}"
        )

    def _sync_discovery_combo(self, preferred_label: str | None = None) -> None:
        self.discovery_model_combo.blockSignals(True)
        try:
            self.discovery_model_combo.clear()
            for label in self._petri_net_results:
                self.discovery_model_combo.addItem(label)
            if preferred_label and preferred_label in self._petri_net_results:
                self.discovery_model_combo.setCurrentText(preferred_label)
        finally:
            self.discovery_model_combo.blockSignals(False)

    def _on_discovery_model_selected(self, label: str) -> None:
        if not label or label not in self._petri_net_results:
            return
        result = self._petri_net_results[label]
        self.discovery_error_banner.setVisible(False)
        self.discovery_meta_label.setText(self._format_discovery_meta_text(result))
        self.petri_net_visualizer.set_discovery_result(result, label)

    def run_alpha_discovery(self) -> None:
        """Menjalankan Alpha Miner (default) di background thread pada event log aktif."""
        if self._prepared_info is None or self._active_event_log is None:
            QMessageBox.warning(
                self, "Dataset Belum Dimuat", "Muat file XES terlebih dahulu sebelum menjalankan discovery."
            )
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        is_subset, subset_note = self._compute_discovery_subset_flags()
        self.discovery_error_banner.setVisible(False)
        self._append_log("Memulai Process Discovery: Alpha Miner (default)...")
        self._set_busy(True, "Menjalankan Alpha Miner...")

        worker = AlphaMinerWorker(
            self._active_event_log,
            is_subset=is_subset,
            subset_note=subset_note,
            parent=self,
        )
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_discovery_succeeded)
        worker.failed.connect(lambda err: self._on_discovery_failed("Alpha Miner", err))
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def run_heuristic_discovery(
        self,
        dependency_threshold: float | None = None,
        and_threshold: float | None = None,
        loop_two_threshold: float | None = None,
    ) -> None:
        """Menjalankan Heuristic Miner di background thread pada event log aktif."""
        if self._prepared_info is None or self._active_event_log is None:
            QMessageBox.warning(
                self, "Dataset Belum Dimuat", "Muat file XES terlebih dahulu sebelum menjalankan discovery."
            )
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        dep = self.spin_heur_dep.value() if dependency_threshold is None else dependency_threshold
        and_t = self.spin_heur_and.value() if and_threshold is None else and_threshold
        loop2 = self.spin_heur_loop2.value() if loop_two_threshold is None else loop_two_threshold

        is_subset, subset_note = self._compute_discovery_subset_flags()
        self.discovery_error_banner.setVisible(False)
        self._append_log(
            f"Memulai Process Discovery: Heuristic Miner (dep={dep:.2f}, and={and_t:.2f}, loop2={loop2:.2f})..."
        )
        self._set_busy(True, "Menjalankan Heuristic Miner...")

        worker = HeuristicMinerWorker(
            self._active_event_log,
            dependency_threshold=dep,
            and_threshold=and_t,
            loop_two_threshold=loop2,
            is_subset=is_subset,
            subset_note=subset_note,
            parent=self,
        )
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_discovery_succeeded)
        worker.failed.connect(lambda err: self._on_discovery_failed("Heuristic Miner", err))
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def run_inductive_discovery(self, noise_threshold: float = 0.0) -> None:
        """Menjalankan Inductive Miner (baseline noise_threshold=0.0) di background thread."""
        if self._prepared_info is None or self._active_event_log is None:
            QMessageBox.warning(
                self, "Dataset Belum Dimuat", "Muat file XES terlebih dahulu sebelum menjalankan discovery."
            )
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        is_subset, subset_note = self._compute_discovery_subset_flags()
        self.discovery_error_banner.setVisible(False)
        self._append_log(
            f"Memulai Process Discovery: Inductive Miner (noise_threshold={noise_threshold})..."
        )
        self._set_busy(True, "Menjalankan Inductive Miner...")

        worker = InductiveMinerWorker(
            self._active_event_log,
            noise_threshold=noise_threshold,
            is_subset=is_subset,
            subset_note=subset_note,
            parent=self,
        )
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_discovery_succeeded)
        worker.failed.connect(lambda err: self._on_discovery_failed("Inductive Miner", err))
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def _on_discovery_succeeded(self, result: dict[str, Any]) -> None:
        label = str(result.get("algorithm") or "Petri Net")
        self._evaluation_results.pop(label, None)
        ok = self.set_petri_net_result(result, label)
        if ok:
            self._append_log(
                f"{label} selesai ({result.get('num_cases', 0):,} case, "
                f"{result.get('num_events', 0):,} event, "
                f"{result.get('discovery_seconds', 0.0):.4f} detik)."
            )

    def _on_discovery_failed(self, algorithm_label: str, error_msg: str) -> None:
        # Pastikan hasil sebelumnya tidak ditampilkan seolah-olah hasil baru saat gagal
        self._petri_net_results.pop(algorithm_label, None)
        self._evaluation_results.pop(algorithm_label, None)
        self._sync_discovery_combo()
        self._sync_eval_combo()
        self._refresh_evaluation_display()
        if self._petri_net_results:
            fallback_label = self.discovery_model_combo.currentText()
            self._on_discovery_model_selected(fallback_label)
        else:
            self.petri_net_visualizer.clear_model()
            self.discovery_meta_label.setText(
                f"Discovery {algorithm_label} gagal. Tidak ada model aktif untuk ditampilkan."
            )

        msg = f"Discovery {algorithm_label} gagal: {error_msg}"
        self.discovery_error_banner.setText(msg)
        self.discovery_error_banner.setVisible(True)
        self._append_log(f"ERROR {msg}")
        self._update_action_states()

    def clear_discovery_results(self) -> None:
        """Membersihkan seluruh hasil discovery dan tampilan Petri net saat ini."""
        self._petri_net_results.clear()
        self._sync_discovery_combo()
        self.discovery_error_banner.setVisible(False)
        self.discovery_error_banner.setText("")
        self.discovery_meta_label.setText(
            "Belum ada model discovery. Muat XES terlebih dahulu lalu jalankan Alpha Miner "
            "atau Inductive Miner pada event log aktif yang sama."
        )
        self.petri_net_visualizer.clear_model()
        self.clear_evaluation_results()
        self._update_action_states()

    def get_discovery_results(self) -> dict[str, dict[str, Any]]:
        """Titik serah-terima untuk Anggota 5: mengembalikan seluruh hasil discovery tersimpan."""
        return dict(self._petri_net_results)

    def get_active_discovery_result(self) -> dict[str, Any] | None:
        """Titik serah-terima untuk Anggota 5: mengembalikan model discovery yang sedang aktif."""
        return self.petri_net_visualizer.get_active_model()

    def set_petri_net_result(
        self,
        result: dict[str, Any],
        algorithm: str | None = None,
    ) -> bool:
        """Terima dan tampilkan satu hasil discovery ``net``, ``im``, ``fm``."""
        label = algorithm or str(result.get("algorithm") or "Petri Net")
        self._petri_net_results[label] = result
        self._sync_discovery_combo(preferred_label=label)
        self._sync_eval_combo(preferred_label=label)
        self.discovery_error_banner.setVisible(False)
        self.discovery_meta_label.setText(self._format_discovery_meta_text(result))
        self.sidebar.setCurrentRow(self.PAGE_PETRI_NET)
        ok = self.petri_net_visualizer.set_discovery_result(result, label)
        self._update_action_states()
        return ok

    def set_petri_net_results(self, results: dict[str, dict[str, Any]]) -> None:
        """Simpan beberapa hasil discovery; tampilkan model pertama yang valid."""
        self._petri_net_results = dict(results)
        self._sync_discovery_combo()
        self._sync_eval_combo()
        for algorithm, result in results.items():
            if self.set_petri_net_result(result, algorithm):
                return

    # ------------------------------------------------------------------
    # Page 8: Soundness & Kualitas Model (F11–F12)
    # ------------------------------------------------------------------

    def _build_evaluation_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        ctrl_card = QFrame()
        ctrl_card.setObjectName("CardFrame")
        ctrl_v = QVBoxLayout(ctrl_card)
        ctrl_v.setContentsMargins(12, 10, 12, 10)
        ctrl_v.setSpacing(8)

        btn_row = QHBoxLayout()
        btn_row.addWidget(QLabel("Model Dievaluasi:"))
        self.eval_model_combo = QComboBox()
        self.eval_model_combo.setMinimumWidth(190)
        self.eval_model_combo.currentTextChanged.connect(self._on_eval_model_selected)
        btn_row.addWidget(self.eval_model_combo)

        self.btn_eval_selected = QPushButton("Evaluasi Model Dipilih")
        self.btn_eval_selected.setObjectName("PrimaryBtn")
        self.btn_eval_selected.clicked.connect(self.evaluate_selected_model)
        btn_row.addWidget(self.btn_eval_selected)

        self.btn_eval_all = QPushButton("Evaluasi Semua Model")
        self.btn_eval_all.setObjectName("PrimaryBtn")
        self.btn_eval_all.clicked.connect(self.evaluate_all_models_from_gui)
        btn_row.addWidget(self.btn_eval_all)

        self.btn_clear_eval = QPushButton("Reset Evaluasi")
        self.btn_clear_eval.clicked.connect(self.clear_evaluation_results)
        btn_row.addWidget(self.btn_clear_eval)

        self.btn_export_eval_csv = QPushButton("Ekspor Evaluasi (CSV)")
        self.btn_export_eval_csv.clicked.connect(self.export_evaluation_results_csv)
        btn_row.addWidget(self.btn_export_eval_csv)
        btn_row.addStretch()
        ctrl_v.addLayout(btn_row)

        self.eval_meta_label = QLabel(
            "Jalankan Alpha Miner atau Inductive Miner pada menu '7. Process Discovery & Petri Net' "
            "terlebih dahulu, lalu evaluasi Soundness & 4 metrik kualitas pada event log aktif yang sama."
        )
        self.eval_meta_label.setObjectName("SubtleMeta")
        self.eval_meta_label.setWordWrap(True)
        self.eval_meta_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ctrl_v.addWidget(self.eval_meta_label)

        self.eval_error_banner = QLabel("")
        self.eval_error_banner.setObjectName("ErrorBanner")
        self.eval_error_banner.setWordWrap(True)
        self.eval_error_banner.setVisible(False)
        ctrl_v.addWidget(self.eval_error_banner)
        layout.addWidget(ctrl_card)

        # 5 KPI Cards untuk model yang sedang dipilih (F11 Soundness + F12 4 Dimensi Kualitas)
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        c1, self.eval_soundness_val = _make_kpi_card("Soundness (F11)", "-")
        c2, self.eval_fitness_val = _make_kpi_card("Fitness (log_fitness)", "-")
        c3, self.eval_precision_val = _make_kpi_card("Precision (TBR)", "-")
        c4, self.eval_gen_val = _make_kpi_card("Generalization (TBR)", "-")
        c5, self.eval_simp_val = _make_kpi_card("Simplicity (Arc Degree)", "-")
        for card in (c1, c2, c3, c4, c5):
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        # Splitter vertikal: Tabel Perbandingan Model vs Diagnostik & Interpretasi
        splitter = QSplitter(Qt.Orientation.Vertical)

        comp_card = QFrame()
        comp_card.setObjectName("CardFrame")
        comp_v = QVBoxLayout(comp_card)
        comp_v.setContentsMargins(10, 10, 10, 10)
        comp_title = QLabel("Perbandingan Hasil Evaluasi Model (Alpha Miner vs Inductive Miner)")
        comp_title.setStyleSheet("font-weight: bold;")
        comp_v.addWidget(comp_title)

        self.table_eval_comparison = QTableWidget(0, 10)
        self.table_eval_comparison.setHorizontalHeaderLabels(
            [
                "Model",
                "Parameter",
                "Data (Cases / Events)",
                "Discovery (s)",
                "PM4Py",
                "Soundness",
                "Fitness",
                "Precision",
                "Generalization",
                "Simplicity",
            ]
        )
        _configure_readonly_table(self.table_eval_comparison)
        self.table_eval_comparison.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table_eval_comparison.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        for col in range(2, 10):
            self.table_eval_comparison.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table_eval_comparison.itemSelectionChanged.connect(self._on_eval_table_selected)
        comp_v.addWidget(self.table_eval_comparison)
        splitter.addWidget(comp_card)

        detail_card = QFrame()
        detail_card.setObjectName("CardFrame")
        detail_v = QVBoxLayout(detail_card)
        detail_v.setContentsMargins(10, 10, 10, 10)
        detail_title = QLabel("Diagnostik Soundness, Alasan N/A, & Catatan Interpretasi")
        detail_title.setStyleSheet("font-weight: bold;")
        detail_v.addWidget(detail_title)

        self.eval_details_box = QTextEdit()
        self.eval_details_box.setReadOnly(True)
        detail_v.addWidget(self.eval_details_box)
        splitter.addWidget(detail_card)

        splitter.setSizes([240, 270])
        layout.addWidget(splitter, stretch=1)
        return page

    def _sync_eval_combo(self, preferred_label: str | None = None) -> None:
        if not hasattr(self, "eval_model_combo"):
            return
        current = preferred_label or self.eval_model_combo.currentText()
        self.eval_model_combo.blockSignals(True)
        try:
            self.eval_model_combo.clear()
            for label in self._petri_net_results:
                self.eval_model_combo.addItem(label)
            if current and current in self._petri_net_results:
                self.eval_model_combo.setCurrentText(current)
        finally:
            self.eval_model_combo.blockSignals(False)
        self._refresh_evaluation_display()

    def _on_eval_model_selected(self, label: str) -> None:
        self._refresh_evaluation_display()

    def _on_eval_table_selected(self) -> None:
        label = _selected_first_col_text(self.table_eval_comparison)
        if label and label in self._petri_net_results:
            if self.eval_model_combo.currentText() != label:
                self.eval_model_combo.setCurrentText(label)

    def evaluate_selected_model(self) -> None:
        """Menjalankan evaluasi F11–F12 untuk model yang sedang dipilih di dropdown."""
        label = self.eval_model_combo.currentText().strip()
        if not label or label not in self._petri_net_results:
            QMessageBox.warning(
                self,
                "Model Belum Tersedia",
                "Jalankan Alpha Miner atau Inductive Miner terlebih dahulu.",
            )
            return
        self.evaluate_models([label])

    def evaluate_all_models_from_gui(self) -> None:
        """Menjalankan evaluasi F11–F12 untuk seluruh model discovery yang tersimpan."""
        if not self._petri_net_results:
            QMessageBox.warning(
                self,
                "Model Belum Tersedia",
                "Jalankan Alpha Miner atau Inductive Miner terlebih dahulu.",
            )
            return
        self.evaluate_models(list(self._petri_net_results.keys()))

    def evaluate_models(self, labels: list[str] | None = None) -> None:
        """Memulai ModelEvaluationWorker pada event log aktif yang sama dengan discovery."""
        if self._prepared_info is None or self._active_event_log is None:
            QMessageBox.warning(
                self,
                "Dataset Belum Dimuat",
                "Muat file XES terlebih dahulu sebelum menjalankan evaluasi model.",
            )
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        target_labels = labels or list(self._petri_net_results.keys())
        targets = {
            lbl: self._petri_net_results[lbl]
            for lbl in target_labels
            if lbl in self._petri_net_results
        }
        if not targets:
            QMessageBox.warning(
                self,
                "Model Tidak Ditemukan",
                "Belum ada hasil discovery yang siap dievaluasi.",
            )
            return

        self.eval_error_banner.setVisible(False)
        self._append_log(f"Memulai evaluasi Soundness & Kualitas Model: {', '.join(targets.keys())}...")
        self._set_busy(True, "Mengevaluasi model...")

        worker = ModelEvaluationWorker(targets, self._active_event_log, parent=self)
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_evaluation_succeeded)
        worker.failed.connect(self._on_evaluation_failed)
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def _on_evaluation_succeeded(self, evaluations: dict[str, ModelEvaluationResult]) -> None:
        self._evaluation_results.update(evaluations)
        self.eval_error_banner.setVisible(False)
        self._refresh_evaluation_display()
        self._update_action_states()
        for label, ev in evaluations.items():
            self._append_log(
                f"Evaluasi {label}: Soundness={ev['soundness']['display']}, "
                f"Fitness={ev['fitness']['display']}, Precision={ev['precision']['display']}, "
                f"Gen={ev['generalization']['display']}, Simp={ev['simplicity']['display']}"
            )

    def _on_evaluation_failed(self, error_msg: str) -> None:
        self.eval_error_banner.setText(f"Evaluasi model gagal: {error_msg}")
        self.eval_error_banner.setVisible(True)
        self._append_log(f"ERROR evaluasi model: {error_msg}")
        QMessageBox.critical(self, "Kesalahan Evaluasi Model", error_msg)

    def clear_evaluation_results(self) -> None:
        """Menghapus hasil evaluasi F11–F12 saat ini tanpa menghapus model discovery."""
        self._evaluation_results.clear()
        if hasattr(self, "eval_error_banner"):
            self.eval_error_banner.setVisible(False)
            self.eval_error_banner.setText("")
        self._refresh_evaluation_display()
        if hasattr(self, "btn_clear_eval"):
            self._update_action_states()

    def get_evaluation_results(self) -> dict[str, ModelEvaluationResult]:
        """Mengembalikan salinan hasil evaluasi model tersimpan."""
        return dict(self._evaluation_results)

    def _refresh_evaluation_display(self) -> None:
        if not hasattr(self, "table_eval_comparison"):
            return

        selected_label = self.eval_model_combo.currentText().strip()
        active_ev = self._evaluation_results.get(selected_label)

        if active_ev is not None:
            self.eval_soundness_val.setText(active_ev["soundness"]["display"])
            self.eval_fitness_val.setText(active_ev["fitness"]["display"])
            self.eval_precision_val.setText(active_ev["precision"]["display"])
            self.eval_gen_val.setText(active_ev["generalization"]["display"])
            self.eval_simp_val.setText(active_ev["simplicity"]["display"])
            scope_txt = (
                f"Subset ({active_ev['subset_note'] or 'aktif'})"
                if active_ev.get("is_subset")
                else "Full Log"
            )
            self.eval_meta_label.setText(
                f"Model: {active_ev['algorithm']} | Parameter: {active_ev['parameters']} | "
                f"Data: {active_ev['num_cases']:,} cases, {active_ev['num_events']:,} events ({scope_txt}) | "
                f"PM4Py: {active_ev['pm4py_version']} | Discovery: {active_ev['discovery_seconds']:.4f}s | "
                f"Evaluasi: {active_ev['evaluation_seconds']:.4f}s"
            )
        else:
            for lbl in (
                self.eval_soundness_val,
                self.eval_fitness_val,
                self.eval_precision_val,
                self.eval_gen_val,
                self.eval_simp_val,
            ):
                lbl.setText("-")
            if selected_label and selected_label in self._petri_net_results:
                self.eval_meta_label.setText(
                    f"Model '{selected_label}' siap dievaluasi. Klik 'Evaluasi Model Dipilih' "
                    "atau 'Evaluasi Semua Model'."
                )
            else:
                self.eval_meta_label.setText(
                    "Jalankan Alpha Miner atau Inductive Miner pada menu '7. Process Discovery & Petri Net' "
                    "terlebih dahulu, lalu evaluasi Soundness & 4 metrik kualitas pada event log aktif yang sama."
                )

        # Tabel perbandingan seluruh model yang sudah dievaluasi
        self.table_eval_comparison.setRowCount(len(self._evaluation_results))
        for idx, (label, ev) in enumerate(self._evaluation_results.items()):
            scope_txt = "Subset" if ev.get("is_subset") else "Full Log"
            cells = [
                label,
                str(ev["parameters"]),
                f"{ev['num_cases']:,} / {ev['num_events']:,} ({scope_txt})",
                f"{ev['discovery_seconds']:.4f}",
                ev["pm4py_version"],
                ev["soundness"]["display"],
                ev["fitness"]["display"],
                ev["precision"]["display"],
                ev["generalization"]["display"],
                ev["simplicity"]["display"],
            ]
            for c_idx, txt in enumerate(cells):
                self.table_eval_comparison.setItem(idx, c_idx, QTableWidgetItem(txt))

        # Panel diagnostik, detail struktur Petri net, alasan N/A, dan interpretasi
        lines: list[str] = []
        if active_ev is not None:
            pn = active_ev.get("petri_net_summary") or {}
            if pn:
                lines.append(
                    f"[Struktur Petri Net — {selected_label}] "
                    f"Places: {pn.get('place_count', '-')}, "
                    f"Transitions: {pn.get('transition_count', '-')} "
                    f"(Visible: {pn.get('visible_transition_count', '-')}, "
                    f"Silent/tau: {pn.get('silent_transition_count', '-')}), "
                    f"Arcs: {pn.get('arc_count', '-')} | "
                    f"IM: {pn.get('initial_marking_str', '-')}, "
                    f"FM: {pn.get('final_marking_str', '-')}"
                )

            fit_details = active_ev["fitness"].get("details") or {}
            if fit_details:
                perc = fit_details.get("perc_fit_traces")
                avg = fit_details.get("average_trace_fitness")
                if perc is not None or avg is not None:
                    lines.append(
                        f"[Detail Fitness TBR — {selected_label}] "
                        f"perc_fit_traces={perc:.2f}% | average_trace_fitness={avg:.4f}"
                        if isinstance(perc, (int, float)) and isinstance(avg, (int, float))
                        else f"[Detail Fitness TBR — {selected_label}] {fit_details}"
                    )

            diag_msgs = active_ev["soundness"].get("details", {}).get("diagnostic_messages") or []
            if diag_msgs:
                lines.append(f"[Diagnostik Soundness — {selected_label}]")
                for msg in diag_msgs:
                    lines.append(f"  - {msg}")

        if self._evaluation_results:
            if lines:
                lines.append("")
            lines.append("[Ringkasan & Interpretasi Hasil]")
            lines.extend(build_interpretation_notes(self._evaluation_results))
        else:
            lines.append("Belum ada hasil evaluasi. Jalankan evaluasi pada model yang tersedia.")

        self.eval_details_box.setPlainText("\n".join(lines))

    def export_evaluation_results_csv(self) -> None:
        """Mengekspor tabel perbandingan evaluasi soundness & kualitas ke berkas CSV."""
        if not self._evaluation_results:
            QMessageBox.warning(
                self,
                "Belum Ada Evaluasi",
                "Jalankan evaluasi model terlebih dahulu sebelum mengekspor.",
            )
            return
        prefix = "sepsis_evaluation"
        if self._prepared_info is not None:
            prefix = sanitize_file_prefix(self._prepared_info["file_name"]) + "_evaluation"
        default_path = str((Path("exports") / f"{prefix}.csv").resolve())
        dest, _ = QFileDialog.getSaveFileName(
            self,
            "Simpan Hasil Evaluasi Model (CSV)",
            default_path,
            "CSV (*.csv)",
        )
        if not dest:
            return
        try:
            saved_path = export_evaluation_csv(self._evaluation_results, dest)
            self._append_log(f"Tabel evaluasi diekspor ke: {saved_path}")
            QMessageBox.information(
                self,
                "Ekspor Evaluasi Berhasil",
                f"Hasil evaluasi berhasil disimpan ke:\n{saved_path}",
            )
        except Exception as error:
            self._append_log(f"ERROR ekspor evaluasi: {error}")
            QMessageBox.critical(self, "Kesalahan Ekspor Evaluasi", str(error))

    # ------------------------------------------------------------------
    # State & Helpers
    # ------------------------------------------------------------------

    def _append_log(self, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.process_log_box.append(f"[{ts}] {message}")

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
        has_log = self._prepared_info is not None
        has_applied_filter = len(self._applied_filter_rules) > 0
        has_pending_rules = len(self._pending_filter_rules) > 0

        self.btn_open_xes_top.setEnabled(not busy)
        self.btn_pick_file.setEnabled(not busy)
        self.btn_apply_prep.setEnabled(self._loaded_info is not None and not busy)
        self.btn_reset_filter_top.setEnabled(
            (has_applied_filter or has_pending_rules) and not busy
        )

        self.btn_add_rule.setEnabled(has_log and not busy)
        self.btn_apply_single_rule.setEnabled(has_log and not busy)
        self.btn_remove_rule.setEnabled(has_pending_rules and not busy)
        self.btn_apply_filters.setEnabled(has_log and not busy)
        self.btn_reset_filters.setEnabled(
            (has_applied_filter or has_pending_rules) and not busy
        )
        self.btn_save_snapshot.setEnabled(has_log and not busy)
        has_active_cases = (
            self._active_event_log is not None and len(self._active_event_log) > 0
        )
        self.btn_export_xes_filter.setEnabled(has_active_cases and not busy)
        self.btn_export_csv.setEnabled(has_log and not busy)
        self.btn_export_xes.setEnabled(has_active_cases and not busy)
        self.btn_clear_snapshots.setEnabled(len(self._saved_snapshots) > 0 and not busy)
        self.btn_run_alpha.setEnabled(has_log and not busy)
        self.btn_run_inductive.setEnabled(has_log and not busy)
        self.btn_run_heuristic.setEnabled(has_log and not busy)
        self.spin_heur_dep.setEnabled(has_log and not busy)
        self.spin_heur_and.setEnabled(has_log and not busy)
        self.spin_heur_loop2.setEnabled(has_log and not busy)
        self.discovery_model_combo.setEnabled(
            self.discovery_model_combo.count() > 0 and not busy
        )
        self.btn_clear_discovery.setEnabled(len(self._petri_net_results) > 0 and not busy)
        self.btn_go_eval.setEnabled(len(self._petri_net_results) > 0 and not busy)

        has_models = len(self._petri_net_results) > 0
        has_evals = len(self._evaluation_results) > 0
        self.eval_model_combo.setEnabled(self.eval_model_combo.count() > 0 and not busy)
        self.btn_eval_selected.setEnabled(has_log and has_models and not busy)
        self.btn_eval_all.setEnabled(has_log and has_models and not busy)
        self.btn_clear_eval.setEnabled(has_evals and not busy)
        self.btn_export_eval_csv.setEnabled(has_evals and not busy)

    def _on_nav_changed(self, row: int) -> None:
        if 0 <= row < self.stack.count():
            self.stack.setCurrentIndex(row)

    def _on_subset_toggled(self, checked: bool) -> None:
        self.subset_limit_spin.setEnabled(checked)

    def _on_filter_type_changed(self, index: int) -> None:
        if 0 <= index < self.filter_form_stack.count():
            self.filter_form_stack.setCurrentIndex(index)

    def get_prepared_log_info(self) -> PreparedLogInfo | None:
        """Akses publik Titik Serah-Terima Anggota 1 bagi modul Tahap 2 (Alpha/Inductive Miner)."""
        return self._prepared_info

    def get_active_event_log(self) -> Any:
        """Mengembalikan event log aktif (hasil filter bila aktif, atau prepared log penuh)."""
        return self._active_event_log

    # ------------------------------------------------------------------
    # Dataset Loading & Preprocessing (F08)
    # ------------------------------------------------------------------

    def choose_and_load_xes(self) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            return
        start_dir = str(Path("data").resolve()) if Path("data").is_dir() else str(Path.cwd())
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Pilih Berkas Event Log XES",
            start_dir,
            "Event Log XES (*.xes *.xes.gz);;Semua Berkas (*.*)",
        )
        if file_path:
            self.load_xes_file(file_path)

    def load_xes_file(self, file_path: str | Path) -> None:
        """Memuat berkas XES/XES.GZ di background thread dan membersihkan state lama."""
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        self._clear_all_state_for_new_file()
        self.dataset_path_edit.setText(str(file_path))
        self._append_log(f"Memulai impor berkas: {file_path}")
        self._set_busy(True, "Mengimpor XES...")

        subset_limit = (
            int(self.subset_limit_spin.value()) if self.subset_check.isChecked() else None
        )
        worker = LoadXesWorker(file_path, subset_case_limit=subset_limit, parent=self)
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_load_succeeded)
        worker.failed.connect(self._on_load_failed)
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def apply_preprocessing_settings(self) -> None:
        """Menerapkan ulang opsi Full Log vs Subset deterministik tanpa membaca ulang XES."""
        if self._loaded_info is None:
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        subset_limit = (
            int(self.subset_limit_spin.value()) if self.subset_check.isChecked() else None
        )
        self._append_log(
            f"Memperbarui preprocessing (subset_limit={subset_limit or 'Full Log'})..."
        )
        self._set_busy(True, "Preprocessing...")

        worker = PrepareLogWorker(
            self._loaded_info, subset_case_limit=subset_limit, parent=self
        )
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_prepare_succeeded)
        worker.failed.connect(self._on_load_failed)
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def _clear_all_state_for_new_file(self) -> None:
        self._loaded_info = None
        self._prepared_info = None
        self._active_event_log = None
        self._overview_data = None
        self._overview_cases = []
        self._variants = []
        self._dfg_stats = None
        self._petri_net_results = {}
        self._pending_filter_rules.clear()
        self._applied_filter_rules.clear()
        self._active_filter_result = None
        self._saved_snapshots.clear()
        self._snapshot_counter = 0

        self.filter_rules_list.clear()
        self.dataset_error_banner.setVisible(False)
        self.dataset_error_banner.setText("")
        self.mode_badge.setVisible(False)
        self.active_dataset_label.setText("Dataset aktif: memuat berkas...")
        self.ds_status_val.setText("Memuat...")
        self.ds_cases_val.setText("-")
        self.ds_events_val.setText("-")
        self.ds_activities_val.setText("-")
        self.ds_opt_val.setText("-")
        self.attr_table.setRowCount(0)

        self.process_map_widget.clear()
        self.clear_discovery_results()
        self.case_explorer.clear()
        self._clear_statistics_ui()
        self._refresh_export_ui()
        self._update_sidebar_summary()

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
        prepared: PreparedLogInfo = payload["prepared"]

        self._loaded_info = loaded
        self._prepared_info = prepared
        self._active_event_log = prepared["event_log"]
        self._overview_data = payload["overview"]
        self._overview_cases = payload["overview_cases"]
        self._variants = payload["variants"]
        self._dfg_stats = payload["dfg_stats"]
        self._pending_filter_rules.clear()
        self._applied_filter_rules.clear()
        self._active_filter_result = None
        self.filter_rules_list.clear()

        self.dataset_error_banner.setVisible(False)
        self.ds_status_val.setText(loaded["status"])
        self.ds_cases_val.setText(f"{prepared['total_cases']:,}")
        self.ds_events_val.setText(f"{prepared['total_events']:,}")
        self.ds_activities_val.setText(f"{prepared['activity_count']:,}")

        mapping = prepared["attribute_mapping"]
        lc_txt = mapping.get("lifecycle") or "Tidak ada"
        res_txt = mapping.get("resource") or "Tidak ada"
        self.ds_opt_val.setText(f"LC: {lc_txt} | Res: {res_txt}")

        comp_note = " (didekompresi otomatis dari GZIP)" if loaded.get("was_compressed") else ""
        self.attr_summary_label.setText(
            f"File: {loaded['file_path']}{comp_note}\n"
            f"Pemetaan inti → Case ID: {mapping.get('case_id')} | "
            f"Activity: {mapping.get('activity')} | Timestamp: {mapping.get('timestamp')} | "
            f"Lifecycle: {lc_txt} | Resource/Group: {res_txt}"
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

        self._populate_filter_dropdowns()
        self._sync_all_views_after_data_change()
        self._append_log(
            f"Berhasil memuat {loaded['file_name']}: "
            f"{prepared['total_cases']:,} case, {prepared['total_events']:,} event, "
            f"{prepared['activity_count']} aktivitas unik."
        )

    def _on_prepare_succeeded(self, payload: dict[str, Any]) -> None:
        prepared: PreparedLogInfo = payload["prepared"]
        self._prepared_info = prepared
        self._active_event_log = prepared["event_log"]
        self._overview_data = payload["overview"]
        self._overview_cases = payload["overview_cases"]
        self._variants = payload["variants"]
        self._dfg_stats = payload["dfg_stats"]
        self._pending_filter_rules.clear()
        self._applied_filter_rules.clear()
        self._active_filter_result = None
        self.filter_rules_list.clear()

        self.ds_cases_val.setText(f"{prepared['total_cases']:,}")
        self.ds_events_val.setText(f"{prepared['total_events']:,}")
        self.ds_activities_val.setText(f"{prepared['activity_count']:,}")
        self.clear_discovery_results()
        self._populate_filter_dropdowns()
        self._sync_all_views_after_data_change()

    def _on_load_failed(self, error_msg: str) -> None:
        self._loaded_info = None
        self._prepared_info = None
        self._active_event_log = None
        self.active_dataset_label.setText("Dataset aktif: gagal memuat berkas")
        self.ds_status_val.setText("Gagal")
        self.dataset_error_banner.setText(f"Gagal memuat XES: {error_msg}")
        self.dataset_error_banner.setVisible(True)
        self._append_log(f"ERROR impor XES: {error_msg}")
        QMessageBox.critical(self, "Kesalahan Impor XES", error_msg)

    def _sync_all_views_after_data_change(self) -> None:
        """Menyelaraskan Top Bar, Sidebar Summary, Process Map, Statistics, Cases, dan Export."""
        if self._prepared_info is None or self._overview_data is None:
            return

        prep = self._prepared_info
        ov = self._overview_data
        base_cases = prep["total_cases"]
        active_cases = ov["total_cases"]
        pct = (active_cases / base_cases * 100.0) if base_cases > 0 else 0.0

        self.active_dataset_label.setText(
            f"Dataset: {prep['file_name']}  •  "
            f"{active_cases:,} / {base_cases:,} cases ({pct:.2f}%)  •  "
            f"{ov['total_events']:,} events  •  {ov['activity_count']} activities"
        )

        # Update badge & banner preprocessing
        self.mode_badge.setVisible(True)
        if prep["is_subset"]:
            self.mode_badge.setObjectName("ModeBadgeActive")
            self.mode_badge.setText(
                f"SUBSET: {prep['total_cases']:,}/{prep['original_total_cases']:,}"
            )
            self.prep_info_banner.setObjectName("WarnBanner")
            self.prep_info_banner.setText(
                f"{prep['subset_note']} | {prep['ordering_rule']}"
            )
        elif self._applied_filter_rules:
            self.mode_badge.setObjectName("ModeBadgeActive")
            self.mode_badge.setText(f"FILTER AKTIF ({len(self._applied_filter_rules)})")
            self.prep_info_banner.setObjectName("InfoBanner")
            self.prep_info_banner.setText(f"Full Log aktif. {prep['ordering_rule']}")
        else:
            self.mode_badge.setObjectName("ModeBadgeFull")
            self.mode_badge.setText("FULL LOG")
            self.prep_info_banner.setObjectName("InfoBanner")
            self.prep_info_banner.setText(f"Full Log aktif. {prep['ordering_rule']}")
        self.mode_badge.style().unpolish(self.mode_badge)
        self.mode_badge.style().polish(self.mode_badge)
        self.prep_info_banner.style().unpolish(self.prep_info_banner)
        self.prep_info_banner.style().polish(self.prep_info_banner)

        # Update semua view utama
        self.process_map_widget.set_dfg_statistics(self._dfg_stats)
        self._refresh_statistics_display()
        self.case_explorer.set_log_state(
            self._active_event_log,
            self._overview_cases,
            self._variants,
            active_filter_result=self._active_filter_result,
            resource_attr=prep.get("primary_resource_attribute"),
        )
        self._refresh_filter_result_banner()
        self._refresh_export_ui()
        self._update_sidebar_summary()
        self._update_action_states()

    def _update_sidebar_summary(self) -> None:
        if self._prepared_info is None or self._overview_data is None:
            self.sidebar_summary_label.setText(
                "Cases : -\nEvents: -\nMean  : -\nFilter: 0 aturan"
            )
            return
        ov = self._overview_data
        base_c = self._prepared_info["total_cases"]
        mean_d = ov.get("mean_cycle_time_days")
        mean_str = f"{mean_d:.2f} hr" if mean_d is not None else "-"
        self.sidebar_summary_label.setText(
            f"Cases : {ov['total_cases']:,} / {base_c:,}\n"
            f"Events: {ov['total_events']:,}\n"
            f"Mean  : {mean_str}\n"
            f"Filter: {len(self._applied_filter_rules)} aturan aktif"
        )

    # ------------------------------------------------------------------
    # Dynamic Filter Controls & Execution (Menu 5)
    # ------------------------------------------------------------------

    def _populate_filter_dropdowns(self) -> None:
        if self._prepared_info is None or self._loaded_info is None:
            return

        activities = self._prepared_info["unique_activities"]
        lifecycles = self._prepared_info["unique_lifecycles"]
        event_attrs = self._loaded_info.get("event_attributes") or ["concept:name"]

        # Attribute Filter dropdown (event attributes)
        self.f_attr_name.blockSignals(True)
        self.f_attr_name.clear()
        ordered_attrs = ["concept:name"] + [a for a in event_attrs if a != "concept:name"]
        for attr in ordered_attrs:
            self.f_attr_name.addItem(attr, attr)
        self.f_attr_name.blockSignals(False)
        self._refresh_attr_value_choices()

        # Case Attribute Filter dropdown (trace attributes)
        trace_attrs = list(self._loaded_info.get("trace_attributes") or [])
        if not trace_attrs:
            seen_ta: set[str] = set()
            for tr in self._prepared_info["event_log"]:
                seen_ta.update(getattr(tr, "attributes", {}).keys())
            trace_attrs = sorted(seen_ta)
        ordered_case_attrs = [a for a in trace_attrs if a != "concept:name"] + (
            ["concept:name"] if "concept:name" in trace_attrs else []
        )
        self.f_case_attr_name.blockSignals(True)
        self.f_case_attr_name.clear()
        for attr in ordered_case_attrs:
            self.f_case_attr_name.addItem(attr, attr)
        self.f_case_attr_name.blockSignals(False)
        self._refresh_case_attr_choices()

        # Endpoints dropdowns
        for combo in (self.f_ep_start, self.f_ep_end):
            combo.clear()
            combo.addItem("(Tidak difilter)", "")
            for act in activities:
                combo.addItem(act, act)

        # Follower dropdowns
        for combo in (self.f_fol_first, self.f_fol_second):
            combo.clear()
            for act in activities:
                combo.addItem(act, act)

        self.f_fol_lifecycle.clear()
        self.f_fol_lifecycle.addItem("(Semua lifecycle)", "")
        for lc in lifecycles:
            self.f_fol_lifecycle.addItem(lc, lc)

        # Timeframe bounds
        ov = self._overview_data or {}
        if ov.get("start_time") and ov.get("end_time"):
            st = ov["start_time"]
            en = ov["end_time"]
            if hasattr(st, "year"):
                self.f_tf_start.setDateTime(
                    QDateTime(st.year, st.month, st.day, st.hour, st.minute, st.second)
                )
            if hasattr(en, "year"):
                self.f_tf_end.setDateTime(
                    QDateTime(en.year, en.month, en.day, en.hour, en.minute, en.second)
                )

    def _refresh_attr_value_choices(self) -> None:
        if self._prepared_info is None:
            return
        attr = str(self.f_attr_name.currentData() or "concept:name")
        self.f_attr_value.clear()

        if attr == "concept:name":
            for act in self._prepared_info["unique_activities"]:
                self.f_attr_value.addItem(act)
            return

        if attr == "lifecycle:transition":
            for lc in self._prepared_info["unique_lifecycles"]:
                self.f_attr_value.addItem(lc)
            return

        # Kumpulkan maksimal 300 nilai unik dari event log aktif
        vals: set[str] = set()
        for trace in self._prepared_info["event_log"]:
            for ev in trace:
                v = ev.get(attr)
                if v is not None and str(v).strip():
                    vals.add(str(v).strip())
                    if len(vals) >= 300:
                        break
            if len(vals) >= 300:
                break
        for val in sorted(vals):
            self.f_attr_value.addItem(val)

    def _refresh_case_attr_choices(self) -> None:
        if self._prepared_info is None:
            return
        attr = str(self.f_case_attr_name.currentData() or "").strip()
        self.f_case_attr_value.clear()
        if not attr:
            self.f_case_attr_hint.setText("Tidak ada atribut level case terdeteksi pada log ini.")
            return

        vals: set[str] = set()
        numeric_vals: list[float] = []
        for idx, trace in enumerate(self._prepared_info["event_log"]):
            raw = getattr(trace, "attributes", {}).get(attr)
            if raw is None:
                continue
            num = _parse_numeric_value(raw)
            if num is not None:
                numeric_vals.append(num)
            if len(vals) < 300:
                s = str(raw).strip()
                if s:
                    vals.add(s)
            if idx >= 5000 and len(vals) >= 300 and numeric_vals:
                break

        for val in sorted(vals):
            self.f_case_attr_value.addItem(val)

        if numeric_vals and attr != "concept:name":
            lo = min(numeric_vals)
            hi = max(numeric_vals)
            self.f_case_attr_hint.setText(
                f"Terdeteksi numerik (contoh rentang: {lo:,.2f} s.d. {hi:,.2f})."
            )
            self.f_case_min_val.setValue(lo)
            self.f_case_max_val.setValue(hi)
            range_idx = self.f_case_attr_mode.findData("range")
            if range_idx >= 0:
                self.f_case_attr_mode.setCurrentIndex(range_idx)
        else:
            self.f_case_attr_hint.setText(
                f"Terdeteksi kategorikal/teks ({len(vals):,} nilai unik terdeteksi)."
            )
            text_idx = self.f_case_attr_mode.findData("mandatory")
            if text_idx >= 0:
                self.f_case_attr_mode.setCurrentIndex(text_idx)
        self._on_case_attr_mode_changed()

    def _build_rule_from_current_form(self) -> FilterRule | None:
        rtype = str(self.filter_type_combo.currentData())

        if rtype == "attribute":
            scope = str(self.f_attr_scope.currentData() or "case")
            attr = str(self.f_attr_name.currentData() or "concept:name")
            mode = str(self.f_attr_mode.currentData() or ("keep" if scope == "event" else "mandatory"))
            match_type = str(self.f_attr_match.currentData() or "exact")
            case_insensitive = self.f_attr_case_insensitive.isChecked()
            val = self.f_attr_value.currentText().strip()
            if not val:
                QMessageBox.warning(self, "Nilai Kosong", "Pilih atau ketik nilai atribut terlebih dahulu.")
                return None
            values = [v.strip() for v in val.split(",") if v.strip()]
            params: dict[str, Any] = {
                "scope": scope,
                "attribute": attr,
                "values": values,
                "mode": mode,
                "match_type": match_type,
                "case_insensitive": case_insensitive,
            }
            lbl = describe_filter_rule(create_filter_rule("attribute", "", params))
            return create_filter_rule("attribute", lbl, params)

        if rtype == "case_attribute":
            attr = str(self.f_case_attr_name.currentData() or "").strip()
            if not attr:
                QMessageBox.warning(
                    self, "Atribut Kosong", "Tidak ada atribut case yang dipilih."
                )
                return None
            mode = str(self.f_case_attr_mode.currentData() or "range")
            if mode in ("range", "range_exclude"):
                min_v = (
                    float(self.f_case_min_val.value())
                    if self.f_case_use_min.isChecked()
                    else None
                )
                max_v = (
                    float(self.f_case_max_val.value())
                    if self.f_case_use_max.isChecked()
                    else None
                )
                if min_v is None and max_v is None:
                    QMessageBox.warning(
                        self,
                        "Batas Kosong",
                        "Aktifkan minimal satu batas (Minimum atau Maksimum).",
                    )
                    return None
                if min_v is not None and max_v is not None and min_v > max_v:
                    QMessageBox.warning(
                        self,
                        "Rentang Tidak Valid",
                        "Batas Minimum tidak boleh lebih besar dari Batas Maksimum.",
                    )
                    return None
                params = {
                    "attribute": attr,
                    "mode": mode,
                    "min_value": min_v,
                    "max_value": max_v,
                }
            else:
                val = self.f_case_attr_value.currentText().strip()
                if not val:
                    QMessageBox.warning(
                        self, "Nilai Kosong", "Pilih atau ketik nilai atribut case terlebih dahulu."
                    )
                    return None
                values = [v.strip() for v in val.split(",") if v.strip()]
                params = {
                    "attribute": attr,
                    "mode": mode,
                    "match_type": str(self.f_case_attr_match.currentData() or "exact"),
                    "values": values,
                }
            lbl = describe_filter_rule(create_filter_rule("case_attribute", "", params))
            return create_filter_rule("case_attribute", lbl, params)

        if rtype == "endpoints":
            mode = str(self.f_ep_mode.currentData() or "keep")
            start_a = str(self.f_ep_start.currentData() or "").strip()
            end_a = str(self.f_ep_end.currentData() or "").strip()
            if not start_a and not end_a:
                QMessageBox.warning(
                    self, "Endpoint Kosong", "Pilih minimal Start Activity atau End Activity."
                )
                return None
            parts = []
            if start_a:
                parts.append(f"Start={start_a}")
            if end_a:
                parts.append(f"End={end_a}")
            return create_filter_rule(
                "endpoints",
                f"Endpoints ({mode}): {', '.join(parts)}",
                {
                    "mode": mode,
                    "start_activities": [start_a] if start_a else [],
                    "end_activities": [end_a] if end_a else [],
                },
            )

        if rtype == "follower":
            first_a = self.f_fol_first.currentText().strip()
            second_a = self.f_fol_second.currentText().strip()
            if not first_a or not second_a:
                QMessageBox.warning(self, "Aktivitas Kosong", "Pilih Aktivitas A dan B.")
                return None
            rel = str(self.f_fol_relation.currentData() or "eventually")
            lc = str(self.f_fol_lifecycle.currentData() or "").strip() or None
            min_occ = int(self.f_fol_min_occ.value())
            res_c = str(self.f_fol_resource.currentData() or "any")
            res_attr = (
                self._prepared_info.get("primary_resource_attribute")
                if self._prepared_info
                else None
            )
            params = {
                "first_activity": first_a,
                "second_activity": second_a,
                "relation": rel,
                "lifecycle": lc,
                "min_occurrences": min_occ,
                "resource_constraint": res_c,
                "resource_attribute": res_attr,
            }
            lbl = describe_filter_rule(create_filter_rule("follower", "", params))
            return create_filter_rule("follower", lbl, params)

        if rtype == "performance":
            params: dict[str, Any] = {
                "min_duration_days": (
                    float(self.f_perf_min_dur.value())
                    if self.f_perf_use_min_dur.isChecked()
                    else None
                ),
                "max_duration_days": (
                    float(self.f_perf_max_dur.value())
                    if self.f_perf_use_max_dur.isChecked()
                    else None
                ),
                "min_events": (
                    int(self.f_perf_min_ev.value())
                    if self.f_perf_use_min_ev.isChecked()
                    else None
                ),
                "max_events": (
                    int(self.f_perf_max_ev.value())
                    if self.f_perf_use_max_ev.isChecked()
                    else None
                ),
            }
            if all(v is None for v in params.values()):
                QMessageBox.warning(
                    self, "Kriteria Kosong", "Aktifkan minimal satu batas durasi atau jumlah event."
                )
                return None
            lbl = describe_filter_rule(create_filter_rule("performance", "", params))
            return create_filter_rule("performance", lbl, params)

        if rtype == "timeframe":
            mode = str(self.f_tf_mode.currentData() or "intersecting")
            use_start = self.f_tf_use_start.isChecked()
            use_end = self.f_tf_use_end.isChecked()
            if not use_start and not use_end:
                QMessageBox.warning(
                    self,
                    "Rentang Waktu Kosong",
                    "Aktifkan minimal satu batas waktu (Mulai Dari atau Sampai Dengan).",
                )
                return None
            st = (
                self.f_tf_start.dateTime().toString("yyyy-MM-ddTHH:mm:ss")
                if use_start
                else None
            )
            en = (
                self.f_tf_end.dateTime().toString("yyyy-MM-ddTHH:mm:ss")
                if use_end
                else None
            )
            use_orig_tz = self.f_tf_orig_tz.isChecked()
            params = {
                "mode": mode,
                "start_time": st,
                "end_time": en,
                "use_original_timezone": use_orig_tz,
            }
            lbl = describe_filter_rule(create_filter_rule("timeframe", "", params))
            return create_filter_rule("timeframe", lbl, params)

        if rtype == "variation":
            top_k = int(self.f_var_topk.value()) if self.f_var_use_topk.isChecked() else None
            cids = [
                c.strip()
                for c in self.f_var_case_ids.text().split(",")
                if c.strip()
            ]
            if top_k is None and not cids:
                QMessageBox.warning(
                    self, "Variation Kosong", "Aktifkan Top-K Variants atau isi Case ID."
                )
                return None
            params = {"top_k_variants": top_k, "case_ids": cids}
            lbl = describe_filter_rule(create_filter_rule("variation", "", params))
            return create_filter_rule("variation", lbl, params)

        return None

    def add_current_filter_rule(self) -> None:
        rule = self._build_rule_from_current_form()
        if rule is None:
            return
        self._pending_filter_rules.append(rule)
        self._refresh_filter_rules_list()
        self._update_action_states()

    def apply_single_current_rule(self) -> None:
        """Mengganti rantai filter dengan 1 aturan yang sedang dipilih lalu langsung menerapkannya."""
        rule = self._build_rule_from_current_form()
        if rule is None:
            return
        self._pending_filter_rules = [rule]
        self._refresh_filter_rules_list()
        self.apply_pending_filters()

    def remove_selected_filter_rule(self) -> None:
        row = self.filter_rules_list.currentRow()
        if 0 <= row < len(self._pending_filter_rules):
            self._pending_filter_rules.pop(row)
            self._refresh_filter_rules_list()
            self._update_action_states()

    def _refresh_filter_rules_list(self) -> None:
        self.filter_rules_list.clear()
        for idx, rule in enumerate(self._pending_filter_rules, start=1):
            self.filter_rules_list.addItem(f"{idx}. {describe_filter_rule(rule)}")

    def apply_filter_rules(self, rules: list[FilterRule], result_code: str = "FILTER") -> None:
        """Menjalankan daftar FilterRule di background thread."""
        if self._prepared_info is None:
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        self._pending_filter_rules = list(rules)
        self._refresh_filter_rules_list()
        self._append_log(f"Menjalankan filter log ({len(rules)} aturan)...")
        self._set_busy(True, "Menerapkan filter...")

        worker = DiscoFilterWorker(
            self._prepared_info["event_log"],
            rules,
            result_code=result_code,
            resource_attr=self._prepared_info.get("primary_resource_attribute"),
            parent=self,
        )
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_filter_succeeded)
        worker.failed.connect(self._on_filter_failed)
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def apply_pending_filters(self) -> None:
        if not self._pending_filter_rules:
            self.reset_filters()
            return
        self.apply_filter_rules(list(self._pending_filter_rules))

    def reset_filters(self) -> None:
        """Menghapus semua filter aktif dan mengembalikan tampilan ke prepared log penuh."""
        if self._prepared_info is None:
            return
        self._pending_filter_rules.clear()
        self._applied_filter_rules.clear()
        self._active_filter_result = None
        self.filter_rules_list.clear()
        self.apply_filter_rules([], result_code="FULL_LOG")

    def _on_filter_succeeded(self, payload: dict[str, Any]) -> None:
        self._active_event_log = payload["filtered_log"]
        self._applied_filter_rules = list(payload["rules"])
        self._active_filter_result = (
            payload["filter_result"] if self._applied_filter_rules else None
        )
        self._overview_data = payload["overview"]
        self._overview_cases = payload["overview_cases"]
        self._variants = payload["variants"]
        self._dfg_stats = payload["dfg_stats"]
        self.clear_discovery_results()

        self._sync_all_views_after_data_change()
        s = payload["filter_result"]["summary"]
        self._append_log(
            f"Filter selesai: {s['case_count']:,} / {s['denominator']:,} case "
            f"({s['percentage']:.2f}%) | Mean: {s['mean_cycle_time_days']:.4f} hari."
        )

    def _on_filter_failed(self, error_msg: str) -> None:
        self._append_log(f"ERROR filter: {error_msg}")
        QMessageBox.critical(self, "Kesalahan Filter", error_msg)

    def _refresh_filter_result_banner(self) -> None:
        if self._prepared_info is None:
            self.filter_result_banner.setText("Belum ada dataset dimuat.")
            return
        if self._active_filter_result is None:
            ov = self._overview_data or {}
            mean_d = ov.get("mean_cycle_time_days") or 0.0
            self.filter_result_banner.setText(
                f"Full Log Aktif (0 filter): {self._prepared_info['total_cases']:,} cases | "
                f"Mean Case Duration: {mean_d:.4f} hari."
            )
            return
        s = self._active_filter_result["summary"]
        ev_cnt = s.get("total_events")
        ev_part = f" | Events: {ev_cnt:,}" if ev_cnt is not None else ""
        self.filter_result_banner.setText(
            f"Hasil Filter Aktif: {s['case_count']:,} dari {s['denominator']:,} cases "
            f"({s['percentage']:.2f}%){ev_part} | Mean Cycle Time: "
            f"{s['mean_cycle_time_days']:.4f} hari\n"
            f"Aturan: {self._active_filter_result['rule_description']}"
        )

    def save_current_filter_snapshot(self) -> None:
        """Menyimpan hasil log/filter aktif saat ini ke daftar snapshot siap ekspor CSV."""
        if self._prepared_info is None:
            return
        self._snapshot_counter += 1
        custom_label = self.snapshot_name_edit.text().strip()
        code = custom_label or f"FILTER_{self._snapshot_counter:02d}"

        if self._active_filter_result is not None:
            snap = dict(self._active_filter_result)
            snap["exercise_code"] = code
        else:
            # Snapshot full log
            ov = self._overview_data or {}
            snap = {
                "exercise_code": custom_label or "FULL_LOG",
                "rule_description": "Full Event Log aktif (tanpa filter)",
                "summary": {
                    "case_count": ov.get("total_cases", 0),
                    "total_cases": self._prepared_info["total_cases"],
                    "denominator": self._prepared_info["total_cases"],
                    "percentage": 100.0,
                    "mean_cycle_time_days": ov.get("mean_cycle_time_days") or 0.0,
                },
                "case_ids": [r["case_id"] for r in self._overview_cases],
                "evidence": [],
                "per_case": [
                    {
                        "case_id": r["case_id"],
                        "event_count": r["event_count"],
                        "cycle_time_days": r["duration_days"],
                        "start_time": r["start_time"],
                        "end_time": r["end_time"],
                    }
                    for r in self._overview_cases
                ],
            }

        self._saved_snapshots[snap["exercise_code"]] = snap  # type: ignore[assignment]
        self.snapshot_name_edit.clear()
        self._refresh_export_ui()
        self._update_action_states()
        self._append_log(f"Snapshot '{snap['exercise_code']}' disimpan ke daftar ekspor.")

    # ------------------------------------------------------------------
    # Statistics Display (Menu 3)
    # ------------------------------------------------------------------

    def _clear_statistics_ui(self) -> None:
        for lbl in (
            self.st_cases_val,
            self.st_events_val,
            self.st_acts_val,
            self.st_mean_val,
            self.st_median_val,
            self.st_range_val,
        ):
            lbl.setText("-")
        for tbl in (
            self.st_case_table,
            self.st_activity_table,
            self.st_resource_table,
            self.st_lifecycle_table,
        ):
            tbl.setRowCount(0)

    def _format_duration(self, days: float | None) -> str:
        if days is None:
            return "-"
        unit = self.unit_combo.currentData()
        dec = int(self.precision_combo.currentData() or 4)
        if unit == "hours":
            return f"{days * 24.0:.{dec}f} jam"
        if unit == "minutes":
            return f"{days * 1440.0:.{dec}f} mnt"
        return f"{days:.{dec}f} hari"

    def _refresh_statistics_display(self) -> None:
        ov = self._overview_data
        prep = self._prepared_info
        if ov is None or prep is None:
            self._clear_statistics_ui()
            return

        base_cases = prep["total_cases"]
        active_cases = ov["total_cases"]
        pct = (active_cases / base_cases * 100.0) if base_cases > 0 else 0.0

        self.st_cases_val.setText(f"{active_cases:,} / {base_cases:,} ({pct:.2f}%)")
        self.st_events_val.setText(f"{ov['total_events']:,}")
        self.st_acts_val.setText(f"{ov['activity_count']:,}")
        self.st_mean_val.setText(self._format_duration(ov.get("mean_cycle_time_days")))
        self.st_median_val.setText(self._format_duration(ov.get("median_cycle_time_days")))

        start_s = format_timestamp(ov["start_time"])[:10] if ov.get("start_time") else "-"
        end_s = format_timestamp(ov["end_time"])[:10] if ov.get("end_time") else "-"
        self.st_range_val.setText(f"{start_s} s.d. {end_s}")

        if self._active_filter_result:
            self.stat_context_banner.setText(
                f"Statistik Hasil Filter: {self._active_filter_result['rule_description']} | "
                f"Denominator (Total Case Log): {base_cases:,} case."
            )
        else:
            self.stat_context_banner.setText(
                f"Statistik Global Full Log ({prep['file_name']}) | "
                f"Total {active_cases:,} case unik, {ov['total_events']:,} event, "
                f"{ov['activity_count']} aktivitas unik."
            )

        # Tabel Activities
        freq = ov.get("activity_frequency") or {}
        case_freq = ov.get("activity_case_frequency") or {}
        tot_ev = ov.get("total_events") or 1
        tot_c = active_cases or 1
        self.st_activity_table.setRowCount(len(freq))
        for idx, (act, cnt) in enumerate(freq.items()):
            c_cnt = case_freq.get(act, 0)
            self.st_activity_table.setItem(idx, 0, QTableWidgetItem(str(act)))
            self.st_activity_table.setItem(idx, 1, QTableWidgetItem(f"{cnt:,}"))
            self.st_activity_table.setItem(idx, 2, QTableWidgetItem(f"{(cnt / tot_ev) * 100.0:.2f}%"))
            self.st_activity_table.setItem(idx, 3, QTableWidgetItem(f"{c_cnt:,}"))
            self.st_activity_table.setItem(idx, 4, QTableWidgetItem(f"{(c_cnt / tot_c) * 100.0:.2f}%"))

        # Tabel Resources / Groups
        res_attr = ov.get("resource_attribute")
        self.st_resource_hint.setText(
            f"Atribut pelaksana aktif: {res_attr}" if res_attr else "Log tidak memiliki atribut org:resource maupun org:group."
        )
        r_freq = ov.get("resource_frequency") or {}
        r_cfreq = ov.get("resource_case_frequency") or {}
        self.st_resource_table.setRowCount(len(r_freq))
        for idx, (res, cnt) in enumerate(r_freq.items()):
            self.st_resource_table.setItem(idx, 0, QTableWidgetItem(str(res)))
            self.st_resource_table.setItem(idx, 1, QTableWidgetItem(f"{cnt:,}"))
            self.st_resource_table.setItem(idx, 2, QTableWidgetItem(f"{(cnt / tot_ev) * 100.0:.2f}%"))
            self.st_resource_table.setItem(idx, 3, QTableWidgetItem(f"{r_cfreq.get(res, 0):,}"))

        # Tabel Lifecycle
        lc_freq = ov.get("lifecycle_frequency") or {}
        self.st_lifecycle_table.setRowCount(len(lc_freq))
        for idx, (lc, cnt) in enumerate(lc_freq.items()):
            self.st_lifecycle_table.setItem(idx, 0, QTableWidgetItem(str(lc)))
            self.st_lifecycle_table.setItem(idx, 1, QTableWidgetItem(f"{cnt:,}"))
            self.st_lifecycle_table.setItem(idx, 2, QTableWidgetItem(f"{(cnt / tot_ev) * 100.0:.2f}%"))

        self._refresh_statistics_case_table()

    def _refresh_statistics_case_table(self) -> None:
        query = self.st_case_search.text().strip().casefold()
        rows = (
            [r for r in self._overview_cases if query in r["case_id"].casefold()]
            if query
            else self._overview_cases
        )
        visible = rows[:2000]
        self.st_case_table.setUpdatesEnabled(False)
        self.st_case_table.setRowCount(len(visible))
        for idx, row in enumerate(visible):
            self.st_case_table.setItem(idx, 0, QTableWidgetItem(row["case_id"]))
            self.st_case_table.setItem(idx, 1, QTableWidgetItem(str(row["event_count"])))
            self.st_case_table.setItem(idx, 2, QTableWidgetItem(row["start_time"]))
            self.st_case_table.setItem(idx, 3, QTableWidgetItem(row["end_time"]))
            self.st_case_table.setItem(
                idx, 4, QTableWidgetItem(self._format_duration(row["duration_days"]))
            )
            self.st_case_table.setItem(idx, 5, QTableWidgetItem(row.get("last_activity", "")))
        self.st_case_table.setUpdatesEnabled(True)

    def _open_selected_statistics_case(self) -> None:
        cid = _selected_first_col_text(self.st_case_table)
        if not cid:
            QMessageBox.information(
                self, "Pilih Case", "Pilih salah satu baris Case ID pada tab Case Durations."
            )
            return
        self.sidebar.setCurrentRow(self.PAGE_CASES)
        self.case_explorer.open_case(cid)

    # ------------------------------------------------------------------
    # CSV Export (Menu 6)
    # ------------------------------------------------------------------

    def _collect_exportable_results(self) -> dict[str, AnalysisResult]:
        export_map: dict[str, AnalysisResult] = dict(self._saved_snapshots)
        if self._active_filter_result is not None:
            export_map.setdefault("ACTIVE_FILTER", self._active_filter_result)
        elif self._prepared_info is not None and not export_map:
            ov = self._overview_data or {}
            export_map["FULL_LOG"] = {
                "exercise_code": "FULL_LOG",
                "rule_description": f"Full Event Log ({self._prepared_info['file_name']})",
                "summary": {
                    "case_count": ov.get("total_cases", 0),
                    "total_cases": self._prepared_info["total_cases"],
                    "denominator": self._prepared_info["total_cases"],
                    "percentage": 100.0,
                    "mean_cycle_time_days": ov.get("mean_cycle_time_days") or 0.0,
                },
                "case_ids": [r["case_id"] for r in self._overview_cases],
                "evidence": [],
                "per_case": [
                    {
                        "case_id": r["case_id"],
                        "event_count": r["event_count"],
                        "cycle_time_days": r["duration_days"],
                        "start_time": r["start_time"],
                        "end_time": r["end_time"],
                    }
                    for r in self._overview_cases
                ],
            }
        return export_map

    def _choose_export_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Pilih Folder Tujuan Ekspor CSV",
            self.export_dir_edit.text() or str(Path.cwd()),
        )
        if chosen:
            self.export_dir_edit.setText(chosen)

    def _clear_saved_snapshots(self) -> None:
        self._saved_snapshots.clear()
        self._refresh_export_ui()
        self._update_action_states()

    def _refresh_export_ui(self) -> None:
        export_map = self._collect_exportable_results()
        if not export_map or self._prepared_info is None:
            self.export_status_banner.setObjectName("WarnBanner")
            self.export_status_banner.setText(
                "Muat file XES terlebih dahulu untuk mengekspor ringkasan & case evidence ke CSV."
            )
            self.export_preview_table.setRowCount(0)
            return

        prefix = sanitize_file_prefix(self._prepared_info["file_name"])
        self.export_status_banner.setObjectName("InfoBanner")
        self.export_status_banner.setText(
            f"Siap mengekspor {len(export_map)} entri ringkasan ke "
            f"'{prefix}_summary.csv' dan '{prefix}_case_evidence.csv'."
        )
        self.export_status_banner.style().unpolish(self.export_status_banner)
        self.export_status_banner.style().polish(self.export_status_banner)

        rows = build_summary_rows(export_map)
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
                self.export_preview_table.setItem(
                    r_idx, c_idx, QTableWidgetItem("" if val is None else str(val))
                )

    def export_to_csv(self) -> None:
        export_map = self._collect_exportable_results()
        if not export_map or self._prepared_info is None:
            QMessageBox.warning(
                self, "Belum Ada Data", "Muat file XES terlebih dahulu sebelum mengekspor CSV."
            )
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        output_dir = self.export_dir_edit.text().strip() or "exports"
        prefix = sanitize_file_prefix(self._prepared_info["file_name"])
        self._append_log(f"Mengekspor CSV ke folder: {output_dir} (prefix={prefix})")
        self._set_busy(True, "Mengekspor CSV...")

        worker = ExportWorker(export_map, output_dir, file_prefix=prefix, parent=self)
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_export_succeeded)
        worker.failed.connect(self._on_export_failed)
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def _on_export_succeeded(self, paths: dict[str, Path]) -> None:
        msg = (
            f"Ekspor CSV berhasil:\n"
            f"- Summary: {paths['summary']}\n"
            f"- Case Evidence: {paths['case_evidence']}"
        )
        self.export_status_banner.setText(msg)
        self._append_log(f"CSV diekspor: {paths['summary']} & {paths['case_evidence']}")
        QMessageBox.information(self, "Ekspor CSV Berhasil", msg)

    def _on_export_failed(self, error_msg: str) -> None:
        self._append_log(f"ERROR ekspor CSV: {error_msg}")
        QMessageBox.critical(self, "Kesalahan Ekspor CSV", error_msg)

    def export_active_log_to_xes(self, output_path: str | Path | None = None) -> None:
        """Mengekspor event log aktif (hasil filter atau full log) ke format XES."""
        if self._active_event_log is None or len(self._active_event_log) == 0:
            QMessageBox.warning(
                self,
                "Event Log Kosong",
                "Tidak ada case aktif untuk diekspor ke berkas XES.",
            )
            return
        if self._active_worker is not None and self._active_worker.isRunning():
            return

        target_path = str(output_path) if output_path is not None else ""
        if not target_path:
            base_dir = Path(self.export_dir_edit.text().strip() or "exports")
            base_dir.mkdir(parents=True, exist_ok=True)
            prefix = (
                sanitize_file_prefix(self._prepared_info["file_name"])
                if self._prepared_info
                else "event_log"
            )
            suffix = "_filtered.xes" if self._applied_filter_rules else "_export.xes"
            default_file = str((base_dir / f"{prefix}{suffix}").resolve())
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                "Simpan Sublog / Event Log Aktif sebagai XES",
                default_file,
                "Event Log XES (*.xes);;Compressed Event Log (*.xes.gz)",
            )
            if not chosen:
                return
            target_path = chosen

        self._append_log(f"Mengekspor event log aktif ke XES: {target_path}")
        self._set_busy(True, "Mengekspor XES...")

        worker = ExportXesWorker(self._active_event_log, target_path, parent=self)
        worker.status_changed.connect(self._on_worker_status)
        worker.succeeded.connect(self._on_xes_export_succeeded)
        worker.failed.connect(self._on_xes_export_failed)
        worker.finished.connect(self._on_worker_finished)
        self._active_worker = worker
        worker.start()

    def _on_xes_export_succeeded(self, written_path: Path) -> None:
        cases_n = len(self._active_event_log) if self._active_event_log is not None else 0
        events_n = (
            sum(len(t) for t in self._active_event_log)
            if self._active_event_log is not None
            else 0
        )
        msg = (
            f"Sublog XES berhasil disimpan:\n"
            f"{written_path}\n"
            f"({cases_n:,} cases, {events_n:,} events)"
        )
        self.export_status_banner.setText(msg)
        self._append_log(f"XES diekspor: {written_path} ({cases_n:,} cases, {events_n:,} events)")
        QMessageBox.information(self, "Ekspor XES Berhasil", msg)

    def _on_xes_export_failed(self, error_msg: str) -> None:
        self._append_log(f"ERROR ekspor XES: {error_msg}")
        QMessageBox.critical(self, "Kesalahan Ekspor XES", error_msg)

    # ------------------------------------------------------------------
    # Dialogs & Cleanup
    # ------------------------------------------------------------------

    def show_about_dialog(self) -> None:
        AboutDialog(self).exec()

    def closeEvent(self, event: Any) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            self._active_worker.wait(3000)
        super().closeEvent(event)
