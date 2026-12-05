"""
Komponen Cases & Variants Explorer bergaya Fluxicon Disco (general-purpose).

Menyediakan:
- Panel Variants (All Cases, Variant 1, Variant 2, ... beserta jumlah & persentase case).
- Daftar Cases dengan pencarian Case ID instan.
- Inspektor urutan event (trace timeline) dengan dukungan atribut dinamis (termasuk
  org:resource maupun org:group seperti pada Sepsis Log) serta penandaan highlight
  kuning pada baris event bukti dari filter aktif.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.contracts import AnalysisResult
from src.data_loader import get_event_resource
from src.overview import (
    calculate_case_duration,
    format_timestamp,
    get_case_trace,
    get_event_timestamp,
)

_EVIDENCE_BG = QColor("#FFF3CD")
_EVIDENCE_FG = QColor("#5C3D00")
_MAX_VISIBLE_CASES = 2000
_MAX_VISIBLE_VARIANTS = 500


def _ordered_trace_events(trace: Any) -> list[tuple[int, Any]]:
    """Mengembalikan urutan event stabil (timestamp, indeks asli) 1-based."""
    sorted_pairs = sorted(
        enumerate(trace),
        key=lambda item: (get_event_timestamp(item[1]), item[0]),
    )
    return [(idx, ev) for idx, (_, ev) in enumerate(sorted_pairs, start=1)]


class CaseExplorerWidget(QWidget):
    """Widget interaktif menu 4. Cases & Variants ala Fluxicon Disco."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._event_log: Any = None
        self._overview_cases: list[dict[str, Any]] = []
        self._overview_by_id: dict[str, dict[str, Any]] = {}
        self._variants: list[dict[str, Any]] = []
        self._selected_variant_case_ids: list[str] | None = None
        self._active_result: AnalysisResult | None = None
        self._evidence_by_case: dict[str, dict[int, list[dict[str, Any]]]] = {}
        self._resource_attr: str | None = None
        self._current_case_id: str | None = None
        self._visible_case_ids: list[str] = []

        self._setup_ui()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # Bar pencarian atas
        search_bar = QFrame()
        search_bar.setObjectName("CardFrame")
        sb_layout = QHBoxLayout(search_bar)
        sb_layout.setContentsMargins(12, 8, 12, 8)
        sb_layout.setSpacing(10)

        sb_layout.addWidget(QLabel("Cari Case ID:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Ketik sebagian atau seluruh Case ID...")
        self.search_input.textChanged.connect(self._refresh_case_list)
        sb_layout.addWidget(self.search_input, stretch=1)

        self.clear_search_btn = QPushButton("Bersihkan")
        self.clear_search_btn.clicked.connect(self.search_input.clear)
        sb_layout.addWidget(self.clear_search_btn)

        self.evidence_only_check = QCheckBox("Hanya tampilkan event bukti filter")
        self.evidence_only_check.toggled.connect(self._reload_selected_trace)
        sb_layout.addWidget(self.evidence_only_check)

        root.addWidget(search_bar)

        self.context_banner = QLabel(
            "Belum ada dataset dimuat. Muat berkas XES pada menu 1. Dataset & Konfigurasi."
        )
        self.context_banner.setObjectName("InfoBanner")
        self.context_banner.setWordWrap(True)
        root.addWidget(self.context_banner)

        # Splitter utama: Kiri (Variants + Cases), Kanan (Trace & Evidence)
        main_split = QSplitter(Qt.Orientation.Horizontal)

        left_split = QSplitter(Qt.Orientation.Vertical)

        # Panel Kiri Atas: Daftar Variants ala Disco
        var_panel = QFrame()
        var_panel.setObjectName("CardFrame")
        var_layout = QVBoxLayout(var_panel)
        var_layout.setContentsMargins(10, 8, 10, 8)
        var_layout.setSpacing(6)

        header_font = QFont()
        header_font.setBold(True)
        self.variants_header = QLabel("Variants (0)")
        self.variants_header.setFont(header_font)
        var_layout.addWidget(self.variants_header)

        self.variant_table = QTableWidget(0, 4)
        self.variant_table.setHorizontalHeaderLabels(["Variant", "Cases", "%", "Pola Aktivitas"])
        self._configure_table(self.variant_table)
        vh = self.variant_table.horizontalHeader()
        for col in (0, 1, 2):
            vh.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        vh.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.variant_table.itemSelectionChanged.connect(self._on_variant_selected)
        var_layout.addWidget(self.variant_table)
        left_split.addWidget(var_panel)

        # Panel Kiri Bawah: Daftar Cases
        case_panel = QFrame()
        case_panel.setObjectName("CardFrame")
        case_layout = QVBoxLayout(case_panel)
        case_layout.setContentsMargins(10, 8, 10, 8)
        case_layout.setSpacing(6)

        self.case_list_header = QLabel("Daftar Cases (0)")
        self.case_list_header.setFont(header_font)
        case_layout.addWidget(self.case_list_header)

        self.case_table = QTableWidget(0, 2)
        self.case_table.setHorizontalHeaderLabels(["Case ID", "Ringkasan"])
        self._configure_table(self.case_table)
        ch = self.case_table.horizontalHeader()
        ch.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        ch.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.case_table.itemSelectionChanged.connect(self._on_case_selected)
        case_layout.addWidget(self.case_table)
        left_split.addWidget(case_panel)

        left_split.setSizes([240, 340])
        main_split.addWidget(left_split)

        # Panel Kanan: Rincian Trace & Bukti Event
        right_panel = QFrame()
        right_panel.setObjectName("CardFrame")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(8)

        self.case_title_label = QLabel(
            "Pilih salah satu Case ID di sebelah kiri untuk memeriksa urutan event."
        )
        self.case_title_label.setFont(header_font)
        self.case_title_label.setWordWrap(True)
        right_layout.addWidget(self.case_title_label)

        self.case_meta_label = QLabel("")
        self.case_meta_label.setWordWrap(True)
        self.case_meta_label.setObjectName("SubtleMeta")
        right_layout.addWidget(self.case_meta_label)

        self.trace_table = QTableWidget(0, 7)
        self.trace_table.setHorizontalHeaderLabels(
            [
                "No.",
                "Bukti",
                "Timestamp",
                "Aktivitas (concept:name)",
                "Lifecycle",
                "Resource / Group",
                "Keterangan / Atribut",
            ]
        )
        self._configure_table(self.trace_table)
        th = self.trace_table.horizontalHeader()
        for col in (0, 1, 2, 4, 5):
            th.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        th.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        th.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.trace_table.setColumnWidth(3, 210)
        right_layout.addWidget(self.trace_table)

        main_split.addWidget(right_panel)
        main_split.setSizes([410, 720])
        root.addWidget(main_split, stretch=1)

    @staticmethod
    def _configure_table(table: QTableWidget) -> None:
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.setAlternatingRowColors(True)

    def set_log_state(
        self,
        event_log: Any,
        overview_cases: list[dict[str, Any]],
        variants: list[dict[str, Any]],
        *,
        active_filter_result: AnalysisResult | None = None,
        resource_attr: str | None = None,
    ) -> None:
        """Memperbarui seluruh tampilan tab Cases & Variants mengikuti log/filter aktif."""
        self._event_log = event_log
        self._overview_cases = list(overview_cases)
        self._overview_by_id = {row["case_id"]: row for row in self._overview_cases}
        self._variants = list(variants)
        self._selected_variant_case_ids = None
        self._active_result = active_filter_result
        self._resource_attr = resource_attr
        self._current_case_id = None

        # Indeks bukti event per (case_id -> event_index -> list[evidence_row])
        self._evidence_by_case = {}
        if active_filter_result:
            for ev_row in active_filter_result.get("evidence") or []:
                cid = str(ev_row.get("case_id", "")).strip()
                ev_idx = ev_row.get("event_index")
                if cid and ev_idx is not None:
                    self._evidence_by_case.setdefault(cid, {}).setdefault(int(ev_idx), []).append(
                        ev_row
                    )

        res_hdr = f"Resource ({resource_attr})" if resource_attr else "Resource / Group"
        self.trace_table.setHorizontalHeaderItem(5, QTableWidgetItem(res_hdr))

        self._update_context_banner()
        self._populate_variants_table()
        self._refresh_case_list()
        self._clear_trace_panel()

    def clear(self) -> None:
        self._event_log = None
        self._overview_cases = []
        self._overview_by_id = {}
        self._variants = []
        self._selected_variant_case_ids = None
        self._active_result = None
        self._evidence_by_case = {}
        self._current_case_id = None
        self._visible_case_ids = []
        self.variant_table.setRowCount(0)
        self.case_table.setRowCount(0)
        self.variants_header.setText("Variants (0)")
        self.case_list_header.setText("Daftar Cases (0)")
        self.context_banner.setText(
            "Belum ada dataset dimuat. Muat berkas XES pada menu 1. Dataset & Konfigurasi."
        )
        self._clear_trace_panel()

    def open_case(self, case_id: str) -> bool:
        """Membuka dan menyorot satu Case ID spesifik secara langsung."""
        if self._event_log is None:
            return False
        target = str(case_id).strip()
        if target not in self._overview_by_id:
            return False

        # Pastikan sedang melihat All Cases agar target pasti berada di daftar
        self._selected_variant_case_ids = None
        self.variant_table.blockSignals(True)
        if self.variant_table.rowCount() > 0:
            self.variant_table.selectRow(0)
        self.variant_table.blockSignals(False)

        self.search_input.blockSignals(True)
        self.search_input.setText(target)
        self.search_input.blockSignals(False)
        self._refresh_case_list()

        for row_idx, cid in enumerate(self._visible_case_ids):
            if cid == target:
                self.case_table.selectRow(row_idx)
                break

        self._load_case_trace(target)
        return True

    def _update_context_banner(self) -> None:
        if self._event_log is None:
            self.context_banner.setText("Belum ada dataset dimuat.")
            return

        total_shown = len(self._overview_cases)
        total_variants = len(self._variants)
        if self._active_result and self._active_result["summary"].get("active_rule_count", 0) > 0:
            s = self._active_result["summary"]
            self.context_banner.setText(
                f"Filter Aktif: {self._active_result['rule_description']} | "
                f"Menampilkan {s['case_count']:,} dari {s['denominator']:,} case "
                f"({s['percentage']:.2f}%) dalam {total_variants:,} variant. "
                "Baris berwarna kuning menandai event pembukti aturan filter."
            )
        else:
            self.context_banner.setText(
                f"Menampilkan seluruh log aktif: {total_shown:,} case unik dalam "
                f"{total_variants:,} variant. Klik salah satu variant untuk menyaring daftar case."
            )

    def _populate_variants_table(self) -> None:
        visible_vars = self._variants[:_MAX_VISIBLE_VARIANTS]
        total_cases = len(self._overview_cases)

        self.variant_table.blockSignals(True)
        self.variant_table.setUpdatesEnabled(False)
        self.variant_table.setRowCount(len(visible_vars) + 1)

        # Baris 0: All Cases
        self.variant_table.setItem(0, 0, QTableWidgetItem("All Cases"))
        self.variant_table.setItem(0, 1, QTableWidgetItem(f"{total_cases:,}"))
        self.variant_table.setItem(0, 2, QTableWidgetItem("100.0%"))
        self.variant_table.setItem(
            0, 3, QTableWidgetItem(f"Seluruh {len(self._variants):,} variant aktif")
        )

        for idx, var in enumerate(visible_vars, start=1):
            self.variant_table.setItem(idx, 0, QTableWidgetItem(var["variant_id"]))
            self.variant_table.setItem(idx, 1, QTableWidgetItem(f"{var['case_count']:,}"))
            self.variant_table.setItem(idx, 2, QTableWidgetItem(f"{var['percentage']:.2f}%"))
            self.variant_table.setItem(idx, 3, QTableWidgetItem(var["path_preview"]))

        self.variant_table.setUpdatesEnabled(True)
        self.variant_table.selectRow(0)
        self.variant_table.blockSignals(False)

        suffix = (
            f" (tampil {_MAX_VISIBLE_VARIANTS} teratas)"
            if len(self._variants) > _MAX_VISIBLE_VARIANTS
            else ""
        )
        self.variants_header.setText(f"Variants ({len(self._variants):,}){suffix}")

    def _on_variant_selected(self) -> None:
        row = self.variant_table.currentRow()
        if row <= 0 or row - 1 >= len(self._variants):
            self._selected_variant_case_ids = None
        else:
            self._selected_variant_case_ids = list(self._variants[row - 1]["case_ids"])
        self._refresh_case_list()

    def _refresh_case_list(self) -> None:
        if self._event_log is None:
            self.case_table.setRowCount(0)
            self._visible_case_ids = []
            self.case_list_header.setText("Daftar Cases (0)")
            return

        if self._selected_variant_case_ids is not None:
            base_ids = self._selected_variant_case_ids
        else:
            base_ids = [row["case_id"] for row in self._overview_cases]

        query = self.search_input.text().strip().casefold()
        matched_ids = [cid for cid in base_ids if query in cid.casefold()] if query else base_ids

        shown = matched_ids[:_MAX_VISIBLE_CASES]
        self._visible_case_ids = shown

        self.case_table.setUpdatesEnabled(False)
        self.case_table.setRowCount(len(shown))
        for idx, cid in enumerate(shown):
            ov = self._overview_by_id.get(cid)
            summary_txt = (
                f"{ov['event_count']} ev | {ov['duration_days']:.2f} hr" if ov else "-"
            )
            self.case_table.setItem(idx, 0, QTableWidgetItem(cid))
            self.case_table.setItem(idx, 1, QTableWidgetItem(summary_txt))
        self.case_table.setUpdatesEnabled(True)

        trunc = f" (tampil {_MAX_VISIBLE_CASES:,} pertama)" if len(matched_ids) > _MAX_VISIBLE_CASES else ""
        self.case_list_header.setText(f"Daftar Cases ({len(matched_ids):,}){trunc}")

    def _on_case_selected(self) -> None:
        row = self.case_table.currentRow()
        if row < 0 or row >= len(self._visible_case_ids):
            return
        self._load_case_trace(self._visible_case_ids[row])

    def _reload_selected_trace(self) -> None:
        if self._current_case_id:
            self._load_case_trace(self._current_case_id)

    def _clear_trace_panel(self) -> None:
        self._current_case_id = None
        self.case_title_label.setText(
            "Pilih salah satu Case ID di sebelah kiri untuk memeriksa urutan event."
        )
        self.case_meta_label.setText("")
        self.trace_table.setRowCount(0)

    def _load_case_trace(self, case_id: str) -> None:
        if self._event_log is None:
            return
        trace = get_case_trace(self._event_log, case_id)
        if trace is None:
            self._clear_trace_panel()
            return

        self._current_case_id = case_id
        ordered = _ordered_trace_events(trace)
        duration_days = calculate_case_duration(trace) or 0.0
        ev_map = self._evidence_by_case.get(case_id, {})
        only_evidence = self.evidence_only_check.isChecked() and bool(ev_map)

        self.case_title_label.setText(
            f"Case ID: {case_id}  ({len(ordered)} events | Durasi utuh: {duration_days:.4f} hari)"
        )

        # Tampilkan ringkasan atribut level trace selain concept:name
        extra_trace_attrs = [
            f"{k}={v}"
            for k, v in trace.attributes.items()
            if k not in ("concept:name", "case:concept:name")
        ]
        trace_meta = (
            "Atribut trace: " + ", ".join(extra_trace_attrs[:6])
            if extra_trace_attrs
            else "Tidak ada atribut tambahan pada level trace."
        )
        ev_info = (
            f" | Event bukti filter: {len(ev_map)} posisi ditandai kuning."
            if ev_map
            else ""
        )
        self.case_meta_label.setText(f"{trace_meta}{ev_info}")

        rows_to_render: list[tuple[int, Any, list[dict[str, Any]]]] = []
        for pos, ev in ordered:
            matched_rows = ev_map.get(pos, [])
            if only_evidence and not matched_rows:
                continue
            rows_to_render.append((pos, ev, matched_rows))

        self.trace_table.setUpdatesEnabled(False)
        self.trace_table.setRowCount(len(rows_to_render))

        for r_idx, (pos, ev, matched_rows) in enumerate(rows_to_render):
            is_ev = len(matched_rows) > 0
            if is_ev:
                roles = [str(m.get("role", "")).strip() for m in matched_rows if m.get("role")]
                pair_ids = [m.get("pair_id") for m in matched_rows if m.get("pair_id") is not None]
                if pair_ids and roles:
                    badge = f"BUKTI #{pair_ids[0]} ({roles[0]})"
                else:
                    badge = "BUKTI"
                note = " ; ".join(
                    dict.fromkeys(str(m.get("evidence_note", "")) for m in matched_rows if m.get("evidence_note"))
                )
            else:
                badge = ""
                # Tampilkan atribut event tambahan jika tersedia (berguna untuk data klinis Sepsis)
                extras = [
                    f"{k}={v}"
                    for k, v in ev.items()
                    if k not in ("concept:name", "time:timestamp", "lifecycle:transition", "org:resource", "org:group")
                ]
                note = ", ".join(extras[:4])

            ts_str = format_timestamp(get_event_timestamp(ev))
            act_str = str(ev.get("concept:name", ""))
            lc_str = str(ev.get("lifecycle:transition") or "-")
            res_val = (
                ev.get(self._resource_attr)
                if self._resource_attr and ev.get(self._resource_attr) is not None
                else get_event_resource(ev)
            )
            res_str = str(res_val) if res_val is not None and str(res_val).strip() else "-"

            values = [str(pos), badge, ts_str, act_str, lc_str, res_str, note]
            for c_idx, text in enumerate(values):
                item = QTableWidgetItem(text)
                if is_ev:
                    item.setBackground(_EVIDENCE_BG)
                    item.setForeground(_EVIDENCE_FG)
                    if c_idx == 1:
                        bold = QFont()
                        bold.setBold(True)
                        item.setFont(bold)
                self.trace_table.setItem(r_idx, c_idx, item)

        self.trace_table.setUpdatesEnabled(True)
