"""Modul filter event log general-purpose berbasis PySide6 dan pandas."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import pandas as pd
from PySide6.QtCore import QDateTime, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


@dataclass(frozen=True)
class FilterSummary:
    """Ringkasan jumlah case dan event sebelum dan sesudah filter."""

    cases_before: int
    events_before: int
    cases_after: int
    events_after: int


def filter_event_log(
    df: pd.DataFrame,
    *,
    activities: Iterable[str] | None = None,
    case_ids: Iterable[str] | None = None,
    attribute_name: str | None = None,
    attribute_value: str | None = None,
    start_time: pd.Timestamp | str | None = None,
    end_time: pd.Timestamp | str | None = None,
    case_col: str = "case:concept:name",
    activity_col: str = "concept:name",
    time_col: str = "time:timestamp",
) -> tuple[pd.DataFrame, FilterSummary]:
    """
    Memfilter event log tanpa memodifikasi DataFrame asli.

    Mengembalikan salinan DataFrame terfilter dan ringkasan jumlah case/event.
    """
    if df is None or df.empty:
        empty = pd.DataFrame() if df is None else df.copy()
        return empty, FilterSummary(0, 0, 0, 0)

    cases_before = int(df[case_col].nunique()) if case_col in df.columns else 0
    events_before = int(len(df))

    mask = pd.Series(True, index=df.index)

    act_list = [a.strip() for a in (activities or []) if a and a.strip()]
    if act_list and activity_col in df.columns:
        mask &= df[activity_col].astype(str).isin(act_list)

    case_list = [c.strip() for c in (case_ids or []) if c and c.strip()]
    if case_list and case_col in df.columns:
        mask &= df[case_col].astype(str).isin(case_list)

    if attribute_name and attribute_value is not None and attribute_value.strip() != "":
        if attribute_name in df.columns:
            needle = attribute_value.strip().lower()
            mask &= df[attribute_name].astype(str).str.lower().str.contains(needle, na=False, regex=False)

    if (start_time is not None or end_time is not None) and time_col in df.columns:
        ts = pd.to_datetime(df[time_col], errors="coerce", utc=True)
        if start_time is not None:
            start_ts = pd.to_datetime(start_time, utc=True)
            mask &= ts >= start_ts
        if end_time is not None:
            end_ts = pd.to_datetime(end_time, utc=True)
            mask &= ts <= end_ts

    filtered = df.loc[mask].copy()
    cases_after = int(filtered[case_col].nunique()) if case_col in filtered.columns else 0
    events_after = int(len(filtered))

    return filtered, FilterSummary(
        cases_before=cases_before,
        events_before=events_before,
        cases_after=cases_after,
        events_after=events_after,
    )


class EventLogFilterWidget(QWidget):
    """Panel filter event log general-purpose (aktivitas, case, atribut, waktu)."""

    filter_applied = Signal(object, object)  # (filtered_df, FilterSummary)
    filter_reset = Signal(object, object)  # (original_df, FilterSummary)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._original_df: pd.DataFrame | None = None
        self._filtered_df: pd.DataFrame | None = None

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        controls_box = QGroupBox("Kriteria Filter Event Log")
        form = QFormLayout(controls_box)

        self.activity_input = QLineEdit()
        self.activity_input.setPlaceholderText("Contoh: A_Create Application, O_Accepted (pisahkan koma)")
        form.addRow("Aktivitas:", self.activity_input)

        self.case_input = QLineEdit()
        self.case_input.setPlaceholderText("Contoh: Case_1, Case_2 (pisahkan koma)")
        form.addRow("Case ID:", self.case_input)

        attr_row = QHBoxLayout()
        self.attr_combo = QComboBox()
        self.attr_combo.addItem("(Pilih atribut)", "")
        self.attr_value_input = QLineEdit()
        self.attr_value_input.setPlaceholderText("Nilai atribut (pencarian sebagian, case-insensitive)")
        attr_row.addWidget(self.attr_combo, stretch=1)
        attr_row.addWidget(self.attr_value_input, stretch=2)
        form.addRow("Atribut Event:", attr_row)

        time_row = QHBoxLayout()
        self.start_dt = QDateTimeEdit()
        self.start_dt.setCalendarPopup(True)
        self.start_dt.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.end_dt = QDateTimeEdit()
        self.end_dt.setCalendarPopup(True)
        self.end_dt.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        time_row.addWidget(QLabel("Dari:"))
        time_row.addWidget(self.start_dt)
        time_row.addWidget(QLabel("Sampai:"))
        time_row.addWidget(self.end_dt)
        form.addRow("Rentang Waktu:", time_row)

        btn_row = QHBoxLayout()
        self.btn_apply = QPushButton("Terapkan Filter")
        self.btn_reset = QPushButton("Reset Filter")
        btn_row.addWidget(self.btn_apply)
        btn_row.addWidget(self.btn_reset)
        btn_row.addStretch(1)
        form.addRow("", btn_row)

        layout.addWidget(controls_box)

        self.summary_label = QLabel("Belum ada event log dimuat.")
        self.summary_label.setObjectName("InfoBanner")
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        self.preview_table = QTableWidget(0, 0)
        self.preview_table.setAlternatingRowColors(True)
        layout.addWidget(self.preview_table, stretch=1)

        self.btn_apply.clicked.connect(self.apply_filter)
        self.btn_reset.clicked.connect(self.reset_filter)
        self._set_enabled(False)

    def set_dataframe(self, df: pd.DataFrame | None) -> None:
        """Simpan referensi event log asli tanpa memodifikasinya."""
        if df is None or df.empty:
            self.clear()
            return
        self._original_df = df.copy()
        self._filtered_df = self._original_df.copy()

        self.attr_combo.blockSignals(True)
        self.attr_combo.clear()
        self.attr_combo.addItem("(Pilih atribut)", "")
        for col in self._original_df.columns:
            self.attr_combo.addItem(str(col), str(col))
        self.attr_combo.blockSignals(False)

        if "time:timestamp" in self._original_df.columns:
            ts = pd.to_datetime(self._original_df["time:timestamp"], errors="coerce").dropna()
            if not ts.empty:
                min_dt = ts.min().to_pydatetime()
                max_dt = ts.max().to_pydatetime()
                self.start_dt.setDateTime(QDateTime(min_dt))
                self.end_dt.setDateTime(QDateTime(max_dt))

        summary = FilterSummary(
            cases_before=int(self._original_df["case:concept:name"].nunique())
            if "case:concept:name" in self._original_df.columns
            else 0,
            events_before=int(len(self._original_df)),
            cases_after=int(self._original_df["case:concept:name"].nunique())
            if "case:concept:name" in self._original_df.columns
            else 0,
            events_after=int(len(self._original_df)),
        )
        self._update_summary(summary)
        self._update_preview(self._filtered_df)
        self._set_enabled(True)

    def apply_filter(self) -> FilterSummary | None:
        """Terapkan filter ke salinan event log asli."""
        if self._original_df is None:
            return None
        activities = [x.strip() for x in self.activity_input.text().split(",") if x.strip()]
        case_ids = [x.strip() for x in self.case_input.text().split(",") if x.strip()]
        attr_name = self.attr_combo.currentData() or None
        attr_val = self.attr_value_input.text()
        start_ts = self.start_dt.dateTime().toString("yyyy-MM-dd HH:mm:ss") if "time:timestamp" in self._original_df.columns else None
        end_ts = self.end_dt.dateTime().toString("yyyy-MM-dd HH:mm:ss") if "time:timestamp" in self._original_df.columns else None

        filtered, summary = filter_event_log(
            self._original_df,
            activities=activities,
            case_ids=case_ids,
            attribute_name=attr_name,
            attribute_value=attr_val,
            start_time=start_ts,
            end_time=end_ts,
        )
        self._filtered_df = filtered
        self._update_summary(summary)
        self._update_preview(filtered)
        self.filter_applied.emit(filtered, summary)
        return summary

    def reset_filter(self) -> None:
        """Reset semua kriteria filter dan kembalikan ke event log asli."""
        if self._original_df is None:
            return
        self.activity_input.clear()
        self.case_input.clear()
        self.attr_combo.setCurrentIndex(0)
        self.attr_value_input.clear()
        self.set_dataframe(self._original_df)
        summary = FilterSummary(
            cases_before=int(self._original_df["case:concept:name"].nunique())
            if "case:concept:name" in self._original_df.columns
            else 0,
            events_before=int(len(self._original_df)),
            cases_after=int(self._original_df["case:concept:name"].nunique())
            if "case:concept:name" in self._original_df.columns
            else 0,
            events_after=int(len(self._original_df)),
        )
        self.filter_reset.emit(self._original_df.copy(), summary)

    def clear(self) -> None:
        self._original_df = None
        self._filtered_df = None
        self.summary_label.setText("Belum ada event log dimuat.")
        self.preview_table.setRowCount(0)
        self.preview_table.setColumnCount(0)
        self._set_enabled(False)

    def _set_enabled(self, enabled: bool) -> None:
        for w in (
            self.activity_input,
            self.case_input,
            self.attr_combo,
            self.attr_value_input,
            self.start_dt,
            self.end_dt,
            self.btn_apply,
            self.btn_reset,
        ):
            w.setEnabled(enabled)

    def _update_summary(self, summary: FilterSummary) -> None:
        self.summary_label.setText(
            f"Sebelum filter: {summary.cases_before:,} case, {summary.events_before:,} event | "
            f"Sesudah filter: {summary.cases_after:,} case, {summary.events_after:,} event"
        )

    def _update_preview(self, df: pd.DataFrame, max_rows: int = 100) -> None:
        cols = list(df.columns[:8])
        preview = df[cols].head(max_rows)
        self.preview_table.setColumnCount(len(cols))
        self.preview_table.setHorizontalHeaderLabels([str(c) for c in cols])
        self.preview_table.setRowCount(len(preview))
        for r_idx, (_, row) in enumerate(preview.iterrows()):
            for c_idx, col in enumerate(cols):
                item = QTableWidgetItem(str(row[col]))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.preview_table.setItem(r_idx, c_idx, item)
