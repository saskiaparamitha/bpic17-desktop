"""
Background worker threads (QThread) untuk aplikasi desktop Process Mining Workbench.

Menjalankan operasi berat (impor XES, preprocessing konsisten, penyaringan filter Disco,
pembangkitan Process Map DFG, analisis backend, discovery Alpha Miner, dan ekspor CSV)
di thread terpisah agar antarmuka PySide6 tetap responsif.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pm4py
from PySide6.QtCore import QThread, Signal

from src.alpha_miner import run_alpha_miner
from src.analysis_115_118 import run_all_115_118
from src.analysis_117 import run_all_117
from src.analysis_1122 import analyze_1122
from src.contracts import AnalysisResult, DiscoveryResult, FilterRule
from src.data_loader import get_trace_case_id, load_xes
from src.disco_filters import apply_filter_chain
from src.exporter import ExportError, export_event_log_xes, export_results
from src.heuristic_miner import run_heuristic_miner
from src.model_evaluation import evaluate_all_models
from src.overview import (
    calculate_case_duration,
    extract_trace_variants,
    format_timestamp,
    generate_overview,
    get_event_timestamp,
)
from src.preprocessing import prepare_event_log
from src.process_map import compute_dfg_statistics


def build_overview_case_rows(event_log: Any) -> list[dict[str, Any]]:
    """
    Menyusun daftar durasi per case unik untuk menu Statistics dan Cases & Variants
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
        last_act = str(trace[-1].get("concept:name", "")) if len(trace) > 0 else ""
        rows.append(
            {
                "case_id": case_id,
                "event_count": len(trace),
                "start_time": format_timestamp(min(timestamps)),
                "end_time": format_timestamp(max(timestamps)),
                "duration_days": float(duration_days) if duration_days is not None else 0.0,
                "last_activity": last_act,
            }
        )

    return rows


def _build_view_bundle(event_log: Any, resource_attr: str | None) -> dict[str, Any]:
    """Menyusun paket data lengkap untuk Process Map, Statistics, dan Cases & Variants."""
    overview = generate_overview(event_log, resource_attr=resource_attr)
    overview_cases = build_overview_case_rows(event_log)
    variants = extract_trace_variants(event_log)
    dfg_stats = compute_dfg_statistics(event_log)
    return {
        "overview": overview,
        "overview_cases": overview_cases,
        "variants": variants,
        "dfg_stats": dfg_stats,
    }


class LoadXesWorker(QThread):
    """Worker thread untuk membaca XES/XES.GZ via PM4Py, preprocessing konsisten, dan overview."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        file_path: str | Path,
        subset_case_limit: int | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.file_path = str(file_path)
        self.subset_case_limit = subset_case_limit

    def run(self) -> None:
        try:
            self.status_changed.emit("Mengimpor file XES menggunakan PM4Py...")
            loaded = load_xes(self.file_path)

            self.status_changed.emit("Menyiapkan event log & urutan event yang konsisten...")
            prepared = prepare_event_log(loaded, subset_case_limit=self.subset_case_limit)
            prepared_log = prepared["event_log"]

            # Menyediakan DataFrame untuk kompatibilitas modul lain jika diperlukan
            loaded["dataframe"] = pm4py.convert_to_dataframe(prepared_log)
            loaded["prepared"] = prepared

            self.status_changed.emit("Menghitung statistik, variants, dan Process Map (DFG)...")
            bundle = _build_view_bundle(
                prepared_log,
                resource_attr=prepared.get("primary_resource_attribute"),
            )

            self.status_changed.emit("Impor, preprocessing, dan statistik selesai.")
            self.succeeded.emit(
                {
                    "loaded": loaded,
                    "prepared": prepared,
                    **bundle,
                }
            )
        except Exception as error:
            self.failed.emit(str(error))


class PrepareLogWorker(QThread):
    """Worker untuk memperbarui konfigurasi Full Log / Subset tanpa membaca ulang berkas XES."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        loaded_info: dict[str, Any],
        subset_case_limit: int | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.loaded_info = loaded_info
        self.subset_case_limit = subset_case_limit

    def run(self) -> None:
        try:
            self.status_changed.emit("Menyiapkan ulang preprocessing event log...")
            prepared = prepare_event_log(
                self.loaded_info, subset_case_limit=self.subset_case_limit
            )
            prepared_log = prepared["event_log"]

            self.status_changed.emit("Menghitung ulang statistik, variants, dan Process Map...")
            bundle = _build_view_bundle(
                prepared_log,
                resource_attr=prepared.get("primary_resource_attribute"),
            )
            self.status_changed.emit("Konfigurasi preprocessing diperbarui.")
            self.succeeded.emit({"prepared": prepared, **bundle})
        except Exception as error:
            self.failed.emit(str(error))


class DiscoFilterWorker(QThread):
    """Worker untuk menjalankan tumpukan Filter Disco level case tanpa membekukan GUI."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        base_event_log: Any,
        rules: list[FilterRule],
        *,
        result_code: str = "FILTER",
        resource_attr: str | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.base_event_log = base_event_log
        self.rules = list(rules)
        self.result_code = result_code
        self.resource_attr = resource_attr

    def run(self) -> None:
        try:
            self.status_changed.emit(
                f"Menerapkan {len(self.rules)} aturan filter..."
            )
            filtered_log, filter_result = apply_filter_chain(
                self.base_event_log,
                self.rules,
                result_code=self.result_code,
                default_resource_attr=self.resource_attr,
            )

            self.status_changed.emit("Memperbarui Process Map, Statistics, dan Variants...")
            bundle = _build_view_bundle(filtered_log, resource_attr=self.resource_attr)

            self.status_changed.emit("Filter selesai diterapkan.")
            self.succeeded.emit(
                {
                    "filtered_log": filtered_log,
                    "filter_result": filter_result,
                    "rules": self.rules,
                    **bundle,
                }
            )
        except Exception as error:
            self.failed.emit(str(error))


class AnalysisWorker(QThread):
    """Worker thread untuk menjalankan modul analisis backend Tahap 1 secara langsung."""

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
                self.status_changed.emit("Menjalankan analisis 11.7 (A–E)...")
                results.update(run_all_117(self.event_log))

            if self.scope in ("all", "11.15_11.18"):
                self.status_changed.emit("Menjalankan analisis 11.15 & 11.18...")
                results.update(run_all_115_118(self.event_log))

            if self.scope in ("all", "11.22"):
                self.status_changed.emit("Menjalankan analisis 11.22...")
                results["11.22"] = analyze_1122(self.event_log)

            self.status_changed.emit("Analisis selesai.")
            self.succeeded.emit({"scope": self.scope, "results": results})
        except Exception as error:
            self.failed.emit(str(error))


class ExportWorker(QThread):
    """Worker thread untuk mengekspor hasil analisis/filter ke dua berkas CSV."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        results: dict[str, AnalysisResult],
        output_dir: str | Path,
        file_prefix: str | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.results = results
        self.output_dir = str(output_dir)
        self.file_prefix = file_prefix

    def run(self) -> None:
        try:
            self.status_changed.emit("Menulis CSV ringkasan dan case evidence...")
            paths = export_results(
                self.results,
                output_dir=self.output_dir,
                file_prefix=self.file_prefix,
            )
            self.status_changed.emit("Ekspor CSV selesai.")
            self.succeeded.emit(paths)
        except (ExportError, ValueError, Exception) as error:
            self.failed.emit(str(error))


class ExportXesWorker(QThread):
    """Worker thread untuk mengekspor event log aktif (sublog) ke format XES."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        event_log: Any,
        output_path: str | Path,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.event_log = event_log
        self.output_path = str(output_path)

    def run(self) -> None:
        try:
            self.status_changed.emit(f"Menulis berkas XES ke {Path(self.output_path).name}...")
            written = export_event_log_xes(self.event_log, self.output_path)
            self.status_changed.emit(f"Ekspor XES selesai: {written.name}")
            self.succeeded.emit(written)
        except (ExportError, ValueError, Exception) as error:
            self.failed.emit(str(error))


class AlphaMinerWorker(QThread):
    """Worker thread untuk menjalankan Alpha Miner tanpa membekukan GUI."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        event_log: Any,
        *,
        is_subset: bool = False,
        subset_note: str | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.event_log = event_log
        self.is_subset = is_subset
        self.subset_note = subset_note

    def run(self) -> None:
        try:
            self.status_changed.emit("Menjalankan Alpha Miner (default)...")
            result = run_alpha_miner(
                self.event_log,
                is_subset=self.is_subset,
                subset_note=self.subset_note,
            )
            self.status_changed.emit(
                f"Alpha Miner selesai dalam {result['discovery_seconds']:.3f} detik."
            )
            self.succeeded.emit(result)
        except Exception as error:
            self.failed.emit(str(error))


class HeuristicMinerWorker(QThread):
    """Worker thread untuk menjalankan Heuristic Miner tanpa membekukan GUI."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        event_log: Any,
        *,
        dependency_threshold: float = 0.5,
        and_threshold: float = 0.65,
        loop_two_threshold: float = 0.5,
        is_subset: bool = False,
        subset_note: str | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.event_log = event_log
        self.dependency_threshold = dependency_threshold
        self.and_threshold = and_threshold
        self.loop_two_threshold = loop_two_threshold
        self.is_subset = is_subset
        self.subset_note = subset_note

    def run(self) -> None:
        try:
            self.status_changed.emit(
                f"Menjalankan Heuristic Miner (dep={self.dependency_threshold:.2f}, "
                f"and={self.and_threshold:.2f}, loop2={self.loop_two_threshold:.2f})..."
            )
            result = run_heuristic_miner(
                self.event_log,
                dependency_threshold=self.dependency_threshold,
                and_threshold=self.and_threshold,
                loop_two_threshold=self.loop_two_threshold,
                is_subset=self.is_subset,
                subset_note=self.subset_note,
            )
            self.status_changed.emit(
                f"Heuristic Miner selesai dalam {result['discovery_seconds']:.3f} detik."
            )
            self.succeeded.emit(result)
        except Exception as error:
            self.failed.emit(str(error))


class ModelEvaluationWorker(QThread):
    """Worker thread untuk mengevaluasi soundness (F11) & kualitas model (F12) di latar belakang."""

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        discovery_results: dict[str, DiscoveryResult],
        event_log: Any,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.discovery_results = dict(discovery_results)
        self.event_log = event_log

    def run(self) -> None:
        try:
            labels = ", ".join(self.discovery_results.keys())
            self.status_changed.emit(
                f"Mengevaluasi soundness & metrik kualitas ({labels})..."
            )
            evaluations = evaluate_all_models(self.discovery_results, self.event_log)
            self.status_changed.emit("Evaluasi soundness & kualitas model selesai.")
            self.succeeded.emit(evaluations)
        except Exception as error:
            self.failed.emit(str(error))
