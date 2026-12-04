"""
Background worker threads (QThread) untuk aplikasi desktop BPIC17.

Menjalankan operasi berat (impor XES, perhitungan overview, analisis latihan,
dan ekspor CSV) di thread terpisah agar antarmuka PySide6 tidak membeku (freeze).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pm4py

from PySide6.QtCore import QThread, Signal

from src.analysis_115_118 import run_all_115_118
from src.analysis_117 import run_all_117
from src.analysis_1122 import analyze_1122
from src.alpha_miner import run_alpha_miner
from src.contracts import AnalysisResult
from src.data_loader import get_trace_case_id, load_xes
from src.exporter import ExportError, export_results
from src.overview import (
    calculate_case_duration,
    format_timestamp,
    generate_overview,
    get_event_timestamp,
)


def build_overview_case_rows(event_log: Any) -> list[dict[str, Any]]:
    """
    Menyusun daftar durasi per case unik untuk tabel Overview dan Case Explorer
    menggunakan helper resmi dari data_loader dan overview tanpa mengubah log.
    """
    rows: list[dict[str, Any]] = []
    seen_case_ids: set[str] = set()

    for trace in event_log:
        if len(trace) == 0:
            continue

        raw_case_id = get_trace_case_id(trace)
        if raw_case_id is None:
            continue

        case_id = str(raw_case_id).strip()
        if case_id in seen_case_ids:
            continue
        seen_case_ids.add(case_id)

        timestamps = [get_event_timestamp(ev) for ev in trace]
        duration_days = calculate_case_duration(trace)
        rows.append(
            {
                "case_id": case_id,
                "event_count": len(trace),
                "start_time": format_timestamp(min(timestamps)),
                "end_time": format_timestamp(max(timestamps)),
                "duration_days": float(duration_days) if duration_days is not None else 0.0,
            }
        )

    return rows


class LoadXesWorker(QThread):
    """Worker thread untuk membaca file XES via PM4Py dan menyiapkan statistik Overview."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, file_path: str | Path, parent: Any = None) -> None:
        super().__init__(parent)
        self.file_path = str(file_path)

    
    def run(self) -> None:
        try:
            self.status_changed.emit(
                "Mengimpor file XES menggunakan PM4Py..."
            )

            # 1. Membaca dataset XES
            loaded = load_xes(self.file_path)
            event_log = loaded["event_log"]

            # 2. Mengonversi event log menjadi DataFrame
            self.status_changed.emit(
                "Mengonversi event log ke DataFrame..."
            )

            dataframe = pm4py.convert_to_dataframe(event_log)

            # Menyediakan DataFrame untuk fitur Event Log Filter
            loaded["dataframe"] = dataframe

            # 3. Menghitung statistik Overview
            self.status_changed.emit(
                "Menghitung statistik dasar dan durasi per case..."
            )

            overview = generate_overview(event_log)

            # 4. Menyiapkan daftar durasi setiap case
            overview_cases = build_overview_case_rows(event_log)

            # 5. Mengirim seluruh hasil ke GUI
            self.status_changed.emit(
                "Impor dan overview selesai."
            )

            self.succeeded.emit(
                {
                    "loaded": loaded,
                    "overview": overview,
                    "overview_cases": overview_cases,
                }
            )

        except Exception as error:
            self.failed.emit(str(error))


class AnalysisWorker(QThread):
    """Worker thread untuk menjalankan satu atau seluruh modul analisis backend."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    VALID_SCOPES = ("all", "11.7", "11.15_11.18", "11.22")

    def __init__(
        self,
        event_log: Any,
        scope: str = "all",
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        if scope not in self.VALID_SCOPES:
            raise ValueError(f"Scope analisis tidak dikenal: {scope}")
        self.event_log = event_log
        self.scope = scope

    def run(self) -> None:
        try:
            results: dict[str, AnalysisResult] = {}

            if self.scope in ("all", "11.7"):
                self.status_changed.emit("Menjalankan analisis Exercise 11.7 (A–E)...")
                results.update(run_all_117(self.event_log))

            if self.scope in ("all", "11.15_11.18"):
                self.status_changed.emit("Menjalankan analisis Exercise 11.15 & 11.18...")
                results.update(run_all_115_118(self.event_log))

            if self.scope in ("all", "11.22"):
                self.status_changed.emit("Menjalankan analisis Exercise 11.22...")
                results["11.22"] = analyze_1122(self.event_log)

            self.status_changed.emit("Analisis selesai.")
            self.succeeded.emit({"scope": self.scope, "results": results})
        except Exception as error:
            self.failed.emit(str(error))


class ExportWorker(QThread):
    """Worker thread untuk mengekspor hasil analisis ke dua berkas CSV."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        results: dict[str, AnalysisResult],
        output_dir: str | Path,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.results = results
        self.output_dir = str(output_dir)

    def run(self) -> None:
        try:
            self.status_changed.emit("Menulis CSV ringkasan dan case evidence...")
            paths = export_results(self.results, output_dir=self.output_dir)
            self.status_changed.emit("Ekspor CSV selesai.")
            self.succeeded.emit(paths)
        except (ExportError, ValueError, Exception) as error:
            self.failed.emit(str(error))

class AlphaMinerWorker(QThread):
    """Worker thread untuk menjalankan Alpha Miner tanpa membekukan GUI."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, event_log: Any, parent: Any = None) -> None:
        super().__init__(parent)
        self.event_log = event_log

    def run(self) -> None:
        try:
            self.status_changed.emit("Menjalankan Alpha Miner (default)...")
            result = run_alpha_miner(self.event_log)
            self.status_changed.emit(
                f"Alpha Miner selesai dalam {result['discovery_seconds']:.3f} detik."
            )
            self.succeeded.emit(result)
        except Exception as error:
            self.failed.emit(str(error))