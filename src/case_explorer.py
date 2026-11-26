"""
Komponen Case Explorer (Fitur F07) untuk aplikasi desktop BPIC17.

Memungkinkan pengguna mencari dan memilih Case ID dari seluruh log maupun hasil
setiap analisis (11.7 A-E, 11.15, 11.18, 11.22), lalu memeriksa urutan lengkap
event (timestamp, aktivitas, lifecycle, resource) beserta penandaan event bukti.
"""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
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
from src.overview import format_timestamp, get_case_trace, get_event_timestamp

ALL_CASES_KEY = "ALL"

EXERCISE_LABELS = {
    ALL_CASES_KEY: "Semua Case (Overview)",
    "11.7A": "11.7 A — Total Case Unik",
    "11.7B": "11.7 B — Cycle Time Seluruh Case",
    "11.7C": "11.7 C — Successful Cases (Contains O_Accepted)",
    "11.7D": "11.7 D — Unsuccessful Cases (Contains O_Refused)",
    "11.7E": "11.7 E — Canceled Cases (Endpoint O_Cancelled)",
    "11.15": "11.15 — Repeated Complete (W_Assess Potential Fraud)",
    "11.18": "11.18 — Same Resource Complete",
    "11.22": "11.22 — Eventually Follows (O_Cancelled -> O_Accepted)",
}

_EVIDENCE_BG = QColor("#FFF3CD")
_EVIDENCE_FG = QColor("#5C3D00")


def _ordered_trace_events_for_exercise(
    trace: Any,
    exercise_code: str | None,
) -> list[tuple[int, Any]]:
    """
    Mengembalikan daftar (posisi_1_based, event) yang konsisten dengan semantik
    urutan modul analisis masing-masing sehingga event_index bukti selalu cocok.
    """
    if exercise_code and (
        exercise_code.startswith("11.7") or exercise_code in ("11.15", "11.18")
    ):
        sorted_pairs = sorted(
            enumerate(trace),
            key=lambda item: (get_event_timestamp(item[1]), item[0]),
        )
        return [(idx, ev) for idx, (_, ev) in enumerate(sorted_pairs, start=1)]

    return [(idx, ev) for idx, ev in enumerate(trace, start=1)]


def _format_case_metric(
    exercise_code: str,
    per_case_item: dict[str, Any] | None,
    overview_item: dict[str, Any] | None,
) -> str:
    """Membentuk ringkasan singkat per case untuk kolom kedua daftar case."""
    if exercise_code == ALL_CASES_KEY:
        if not overview_item:
            return "-"
        return f"{overview_item['event_count']} ev | {overview_item['duration_days']:.2f} hr"

    if not per_case_item:
        return "-"

    if exercise_code.startswith("11.7"):
        days = per_case_item.get("cycle_time_days", 0.0)
        return f"{days:.2f} hr ({per_case_item.get('event_count', 0)} ev)"

    if exercise_code == "11.15":
        return f"{per_case_item.get('complete_count', 0)}x complete"

    if exercise_code == "11.18":
        rep = per_case_item.get("repeated_resources", {})
        rep_str = ", ".join(f"{res} ({cnt}x)" for res, cnt in rep.items())
        return rep_str or f"{per_case_item.get('complete_count', 0)}x"

    if exercise_code == "11.22":
        return f"{per_case_item.get('pair_count', 0)} pasangan"

    return "-"


class CaseExplorerWidget(QWidget):
    """Widget interaktif untuk penelusuran Case ID, urutan event, dan bukti analisis."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._event_log: Any = None
        self._overview_cases: list[dict[str, Any]] = []
        self._overview_by_id: dict[str, dict[str, Any]] = {}
        self._results: dict[str, AnalysisResult] = {}
        self._current_case_id: str | None = None
        self._filtered_case_ids: list[str] = []

        self._setup_ui()
        self._refresh_exercise_combo()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # Bar filter atas: pilih sumber analisis + pencarian Case ID
        filter_bar = QFrame()
        filter_bar.setObjectName("CardFrame")
        filter_layout = QHBoxLayout(filter_bar)
        filter_layout.setContentsMargins(12, 10, 12, 10)
        filter_layout.setSpacing(10)

        filter_layout.addWidget(QLabel("Sumber Analisis:"))
        self.exercise_combo = QComboBox()
        self.exercise_combo.setMinimumWidth(300)
        self.exercise_combo.currentIndexChanged.connect(self._on_filter_changed)
        filter_layout.addWidget(self.exercise_combo)

        filter_layout.addWidget(QLabel("Cari Case ID:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Ketik sebagian atau seluruh Case ID...")
        self.search_input.textChanged.connect(self._on_search_changed)
        filter_layout.addWidget(self.search_input, stretch=1)

        self.clear_search_btn = QPushButton("Bersihkan")
        self.clear_search_btn.clicked.connect(self.search_input.clear)
        filter_layout.addWidget(self.clear_search_btn)

        root.addWidget(filter_bar)

        # Ringkasan aturan & denominator aktif
        self.context_banner = QLabel(
            "Belum ada dataset dimuat. Muat berkas XES pada halaman Dataset & Status."
        )
        self.context_banner.setObjectName("InfoBanner")
        self.context_banner.setWordWrap(True)
        root.addWidget(self.context_banner)

        # Splitter utama: Kiri daftar case, Kanan rincian trace & evidence
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Panel Kiri
        left_panel = QFrame()
        left_panel.setObjectName("CardFrame")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(8)

        self.case_list_header = QLabel("Daftar Case (0)")
        header_font = QFont()
        header_font.setBold(True)
        self.case_list_header.setFont(header_font)
        left_layout.addWidget(self.case_list_header)

        self.case_table = QTableWidget(0, 2)
        self.case_table.setHorizontalHeaderLabels(["Case ID", "Ringkasan"])
        self.case_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.case_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.case_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.case_table.verticalHeader().setVisible(False)
        self.case_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.case_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.case_table.itemSelectionChanged.connect(self._on_case_selected)
        left_layout.addWidget(self.case_table)

        splitter.addWidget(left_panel)

        # Panel Kanan
        right_panel = QFrame()
        right_panel.setObjectName("CardFrame")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(8)

        detail_top = QHBoxLayout()
        self.case_title_label = QLabel("Pilih Case ID di sebelah kiri untuk melihat urutan event.")
        self.case_title_label.setFont(header_font)
        self.case_title_label.setWordWrap(True)
        detail_top.addWidget(self.case_title_label, stretch=1)

        self.evidence_only_check = QCheckBox("Hanya tampilkan event bukti")
        self.evidence_only_check.toggled.connect(self._reload_selected_trace)
        detail_top.addWidget(self.evidence_only_check)
        right_layout.addLayout(detail_top)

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
                "Resource",
                "Keterangan Bukti",
            ]
        )
        self.trace_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.trace_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.trace_table.verticalHeader().setVisible(False)
        header = self.trace_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.trace_table.setColumnWidth(3, 210)
        right_layout.addWidget(self.trace_table)

        splitter.addWidget(right_panel)
        splitter.setSizes([340, 760])

        root.addWidget(splitter, stretch=1)

    def set_event_log(
        self,
        event_log: Any,
        overview_cases: list[dict[str, Any]] | None = None,
    ) -> None:
        """Mengatur event log aktif dan daftar ringkasan case dari Overview."""
        self._event_log = event_log
        self._overview_cases = list(overview_cases or [])
        self._overview_by_id = {
            str(row["case_id"]): row for row in self._overview_cases
        }
        self._results = {}
        self._current_case_id = None
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._refresh_exercise_combo()
        self._populate_case_table()
        self._clear_trace_view()

    def set_analysis_results(self, results: dict[str, AnalysisResult]) -> None:
        """Memperbarui hasil analisis yang dapat ditelusuri di Case Explorer."""
        prev_code = self.current_exercise_code()
        self._results = dict(results)
        self._refresh_exercise_combo(preferred_code=prev_code)
        self._populate_case_table()

    def clear_results(self) -> None:
        """Menghapus hasil analisis tetapi mempertahankan event log yang sedang aktif."""
        self._results = {}
        self._current_case_id = None
        self._refresh_exercise_combo(preferred_code=ALL_CASES_KEY)
        self._populate_case_table()
        self._clear_trace_view()

    def clear(self) -> None:
        """Membersihkan seluruh state Case Explorer (saat memuat berkas XES baru)."""
        self._event_log = None
        self._overview_cases = []
        self._overview_by_id = {}
        self._results = {}
        self._current_case_id = None
        self._filtered_case_ids = []
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._refresh_exercise_combo()
        self.case_table.setRowCount(0)
        self.case_list_header.setText("Daftar Case (0)")
        self.context_banner.setText(
            "Belum ada dataset dimuat. Muat berkas XES pada halaman Dataset & Status."
        )
        self._clear_trace_view()

    def current_exercise_code(self) -> str:
        """Mengembalikan kode exercise yang sedang dipilih di dropdown."""
        data = self.exercise_combo.currentData()
        return str(data) if data else ALL_CASES_KEY

    def open_case(self, case_id: str, exercise_code: str | None = None) -> bool:
        """
        Membuka rincian Case ID tertentu (opsional dalam konteks exercise tertentu).
        Mengembalikan True jika case ditemukan dan ditampilkan.
        """
        target_code = exercise_code if exercise_code in self._results else ALL_CASES_KEY
        idx = self.exercise_combo.findData(target_code)
        if idx >= 0 and idx != self.exercise_combo.currentIndex():
            self.exercise_combo.blockSignals(True)
            self.exercise_combo.setCurrentIndex(idx)
            self.exercise_combo.blockSignals(False)

        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._populate_case_table()

        target_id = str(case_id).strip()
        for row_idx in range(self.case_table.rowCount()):
            item = self.case_table.item(row_idx, 0)
            if item and item.text() == target_id:
                self.case_table.selectRow(row_idx)
                self.case_table.scrollToItem(item)
                self._display_case_trace(target_id)
                return True

        # Jika tidak ada di filter saat ini, tampilkan langsung di trace viewer
        self._display_case_trace(target_id)
        return self._current_case_id == target_id

    def _refresh_exercise_combo(self, preferred_code: str | None = None) -> None:
        self.exercise_combo.blockSignals(True)
        self.exercise_combo.clear()
        self.exercise_combo.addItem(EXERCISE_LABELS[ALL_CASES_KEY], ALL_CASES_KEY)

        ordered_codes = [
            "11.7A",
            "11.7B",
            "11.7C",
            "11.7D",
            "11.7E",
            "11.15",
            "11.18",
            "11.22",
        ]
        for code in ordered_codes:
            if code in self._results:
                res = self._results[code]
                count = res["summary"].get("case_count", len(res["case_ids"]))
                label = f"{EXERCISE_LABELS.get(code, code)} ({count:,} case)"
                self.exercise_combo.addItem(label, code)

        for code, res in self._results.items():
            if code not in ordered_codes:
                count = res["summary"].get("case_count", len(res["case_ids"]))
                self.exercise_combo.addItem(f"{code} ({count:,} case)", code)

        if preferred_code:
            idx = self.exercise_combo.findData(preferred_code)
            if idx >= 0:
                self.exercise_combo.setCurrentIndex(idx)

        self.exercise_combo.blockSignals(False)

    def _on_filter_changed(self) -> None:
        self._populate_case_table()
        self._clear_trace_view()

    def _on_search_changed(self) -> None:
        self._populate_case_table()

    def _populate_case_table(self) -> None:
        code = self.current_exercise_code()
        query = self.search_input.text().strip().casefold()

        if self._event_log is None:
            self.case_table.setRowCount(0)
            self.case_list_header.setText("Daftar Case (0)")
            return

        if code == ALL_CASES_KEY:
            all_ids = [row["case_id"] for row in self._overview_cases]
            per_case_map: dict[str, dict[str, Any]] = {}
            self.context_banner.setText(
                f"Menampilkan seluruh {len(all_ids):,} case unik pada log aktif "
                "(urutan trace asli XES)."
            )
        else:
            result = self._results.get(code)
            if not result:
                self.case_table.setRowCount(0)
                self.case_list_header.setText("Daftar Case (0)")
                return
            all_ids = list(result.get("case_ids", []))
            per_case_map = {
                str(item["case_id"]): item for item in result.get("per_case", [])
            }
            summary = result.get("summary", {})
            denom = summary.get("denominator", summary.get("total_cases", len(self._overview_cases)))
            pct = summary.get("percentage")
            pct_text = f" | Persentase: {pct:.4f}%" if pct is not None else ""
            self.context_banner.setText(
                f"[{code}] {result.get('rule_description', '')} | "
                f"Terpilih: {summary.get('case_count', len(all_ids)):,} dari "
                f"denominator {denom:,} case{pct_text}"
            )

        if query:
            filtered = [cid for cid in all_ids if query in cid.casefold()]
        else:
            filtered = all_ids

        self._filtered_case_ids = filtered
        total_available = len(all_ids)
        self.case_list_header.setText(
            f"Daftar Case ({len(filtered):,} / {total_available:,})"
        )

        # Batasi tampilan tabel agar tetap responsif bila >10.000 baris,
        # namun pencarian selalu mencari ke seluruh daftar case_ids.
        display_limit = 2000
        visible_ids = filtered[:display_limit]
        if len(filtered) > display_limit:
            self.case_list_header.setText(
                f"Daftar Case (menampilkan {display_limit:,} pertama dari {len(filtered):,} hasil — gunakan pencarian ID)"
            )

        self.case_table.setUpdatesEnabled(False)
        self.case_table.setRowCount(len(visible_ids))
        for row_idx, cid in enumerate(visible_ids):
            id_item = QTableWidgetItem(cid)
            metric_text = _format_case_metric(
                code,
                per_case_map.get(cid),
                self._overview_by_id.get(cid),
            )
            metric_item = QTableWidgetItem(metric_text)
            self.case_table.setItem(row_idx, 0, id_item)
            self.case_table.setItem(row_idx, 1, metric_item)
        self.case_table.setUpdatesEnabled(True)

    def _on_case_selected(self) -> None:
        selected = self.case_table.selectedItems()
        if not selected:
            return
        case_id = selected[0].text()
        self._display_case_trace(case_id)

    def _reload_selected_trace(self) -> None:
        if self._current_case_id:
            self._display_case_trace(self._current_case_id)

    def _clear_trace_view(self) -> None:
        self._current_case_id = None
        self.case_title_label.setText(
            "Pilih Case ID di sebelah kiri untuk melihat urutan event."
        )
        self.case_meta_label.setText("")
        self.trace_table.setRowCount(0)

    def _display_case_trace(self, case_id: str) -> None:
        if self._event_log is None:
            return

        trace = get_case_trace(self._event_log, case_id)
        if trace is None:
            self._current_case_id = None
            self.case_title_label.setText(f"Case ID '{case_id}' tidak ditemukan pada log aktif.")
            self.case_meta_label.setText("")
            self.trace_table.setRowCount(0)
            return

        self._current_case_id = case_id
        code = self.current_exercise_code()
        ordered_events = _ordered_trace_events_for_exercise(
            trace, None if code == ALL_CASES_KEY else code
        )

        # Kumpulkan evidence untuk case_id pada exercise aktif
        evidence_by_index: dict[int, list[dict[str, Any]]] = {}
        per_case_detail: dict[str, Any] | None = None

        if code != ALL_CASES_KEY and code in self._results:
            result = self._results[code]
            for ev_row in result.get("evidence", []):
                if str(ev_row.get("case_id", "")).strip() == case_id:
                    ev_idx = int(ev_row.get("event_index", -1))
                    evidence_by_index.setdefault(ev_idx, []).append(ev_row)

            for pc_row in result.get("per_case", []):
                if str(pc_row.get("case_id", "")).strip() == case_id:
                    per_case_detail = pc_row
                    break

        overview_row = self._overview_by_id.get(case_id)
        dur_text = (
            f"{overview_row['duration_days']:.4f} hari"
            if overview_row
            else "-"
        )
        evidence_event_count = len(evidence_by_index)
        self.case_title_label.setText(
            f"Case: {case_id} ({len(ordered_events)} event | {evidence_event_count} event bukti)"
        )

        meta_parts = [f"Durasi trace utuh: {dur_text}"]
        if overview_row:
            meta_parts.append(
                f"Rentang: {overview_row['start_time']} -> {overview_row['end_time']}"
            )
        if per_case_detail:
            meta_parts.append(
                "Detail analisis: " + json.dumps(per_case_detail, ensure_ascii=False)
            )
        self.case_meta_label.setText(" | ".join(meta_parts))

        only_evidence = self.evidence_only_check.isChecked()
        rows_to_render: list[tuple[int, Any, list[dict[str, Any]]]] = []
        for pos, ev in ordered_events:
            ev_matches = evidence_by_index.get(pos, [])
            if only_evidence and not ev_matches:
                continue
            rows_to_render.append((pos, ev, ev_matches))

        bold_font = QFont()
        bold_font.setBold(True)

        self.trace_table.setUpdatesEnabled(False)
        self.trace_table.setRowCount(len(rows_to_render))
        for row_idx, (pos, ev, ev_matches) in enumerate(rows_to_render):
            timestamp_str = format_timestamp(get_event_timestamp(ev))
            activity_str = str(ev.get("concept:name", "-"))
            lifecycle_val = ev.get("lifecycle:transition")
            lifecycle_str = "-" if lifecycle_val is None else str(lifecycle_val)
            resource_val = ev.get("org:resource")
            resource_str = "-" if resource_val is None else str(resource_val)

            if ev_matches:
                tags = []
                notes = []
                for m in ev_matches:
                    if "role" in m and "pair_id" in m:
                        tags.append(f"BUKTI #{m['pair_id']} ({m['role']})")
                    else:
                        tags.append("BUKTI")
                    note = m.get("evidence_note")
                    if note and note not in notes:
                        notes.append(str(note))
                badge_text = "; ".join(tags)
                note_text = " | ".join(notes)
            else:
                badge_text = ""
                note_text = ""

            values = [
                str(pos),
                badge_text,
                timestamp_str,
                activity_str,
                lifecycle_str,
                resource_str,
                note_text,
            ]
            for col_idx, val in enumerate(values):
                item = QTableWidgetItem(val)
                if col_idx == 0:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                if ev_matches:
                    item.setBackground(_EVIDENCE_BG)
                    item.setForeground(_EVIDENCE_FG)
                    if col_idx in (1, 3):
                        item.setFont(bold_font)
                self.trace_table.setItem(row_idx, col_idx, item)
        self.trace_table.setUpdatesEnabled(True)
