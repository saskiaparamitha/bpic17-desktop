"""
Modul preprocessing event log konsisten (Titik Serah-Terima Anggota 1 — Fitur F08).

Menjamin bahwa seluruh fitur (Filter, Process Map, Statistics, Cases, serta Alpha Miner
dan Inductive Miner pada Tahap 2) menerima satu objek EventLog PM4Py yang identik:
- Case ID dinormalisasi pada atribut trace `concept:name` dan unik per case.
- Urutan event di dalam setiap trace distabilkan dengan kunci (time:timestamp, indeks_asli_xes)
  tanpa menghapus event apa pun dari trace asli.
- Mendukung mode Full Log (default) maupun Subset N case pertama secara deterministik
  dengan label yang jelas.
"""

from __future__ import annotations

import os
import platform
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
import pm4py
from pm4py.objects.log.obj import Event, EventLog, Trace

from src.contracts import PreparedLogInfo, create_prepared_log_info
from src.data_loader import RESOURCE_CANDIDATE_ATTRIBUTES, get_trace_case_id
from src.overview import get_event_timestamp

ORDERING_RULE_DESCRIPTION = (
    "Stable chronological sort per trace dengan kunci (time:timestamp, original_xes_index); "
    "event dengan timestamp identik mempertahankan urutan kemunculan asli di berkas XES."
)

_WINDOWS_GRAPHVIZ_CANDIDATES = (
    Path(r"C:\Program Files\Graphviz\bin"),
    Path(r"C:\Program Files (x86)\Graphviz\bin"),
)


def ensure_graphviz_in_path() -> str | None:
    """
    Memastikan executable Graphviz `dot` dapat ditemukan di PATH proses aktif.
    Pada Windows, otomatis memeriksa folder instalasi standar Graphviz jika belum ada di PATH.
    """
    found = shutil.which("dot")
    if found:
        return found

    local_app = os.environ.get("LOCALAPPDATA")
    candidates = list(_WINDOWS_GRAPHVIZ_CANDIDATES)
    if local_app:
        candidates.append(Path(local_app) / "Programs" / "Graphviz" / "bin")

    for bin_dir in candidates:
        dot_exe = bin_dir / "dot.exe"
        if dot_exe.is_file():
            current_path = os.environ.get("PATH", "")
            bin_str = str(bin_dir)
            if bin_str.lower() not in current_path.lower():
                os.environ["PATH"] = f"{bin_str}{os.pathsep}{current_path}"
            return str(dot_exe)

    return None


def get_environment_info() -> dict[str, str]:
    """Mengembalikan versi Python, PM4Py, dependensi utama, OS, dan status Graphviz."""
    try:
        import PySide6  # noqa: PLC0415

        pyside_ver = getattr(PySide6, "__version__", "unknown")
    except Exception:
        pyside_ver = "tidak terpasang"

    dot_path = ensure_graphviz_in_path()
    return {
        "python": platform.python_version(),
        "pm4py": getattr(pm4py, "__version__", "unknown"),
        "pandas": getattr(pd, "__version__", "unknown"),
        "pyside6": pyside_ver,
        "os": f"{platform.system()} {platform.release()}",
        "graphviz_dot": dot_path if dot_path else "Tidak ditemukan di PATH",
    }


def order_trace_events(trace: Any) -> list[Any]:
    """
    Mengurutkan event di dalam satu trace secara stabil berdasarkan
    (time:timestamp, indeks asli pada trace XES).
    """
    indexed = list(enumerate(trace))
    ordered = sorted(
        indexed,
        key=lambda item: (get_event_timestamp(item[1]), item[0]),
    )
    return [ev for _, ev in ordered]


def prepare_event_log(
    loaded_or_log: dict[str, Any] | EventLog,
    subset_case_limit: int | None = None,
) -> PreparedLogInfo:
    """
    Menyiapkan objek EventLog PM4Py yang konsisten tanpa memutasi log asli.

    Parameter:
        loaded_or_log: Dict hasil `load_xes(...)` atau objek `EventLog` PM4Py langsung.
        subset_case_limit: Jika diisi bilangan bulat positif (< total case), hanya mengambil
            N case unik pertama secara deterministik dengan label subset yang jelas.
    """
    if isinstance(loaded_or_log, dict) and "event_log" in loaded_or_log:
        source_log = loaded_or_log["event_log"]
        file_name = str(loaded_or_log.get("file_name") or "<in-memory>")
        file_path = str(loaded_or_log.get("file_path") or "")
        base_mapping = dict(loaded_or_log.get("attribute_mapping") or {})
    else:
        source_log = loaded_or_log
        file_name = "<in-memory>"
        file_path = ""
        base_mapping = {}

    if source_log is None:
        raise ValueError("Objek event_log tidak boleh bernilai None.")

    if subset_case_limit is not None and subset_case_limit <= 0:
        raise ValueError("Batas subset case harus berupa bilangan bulat positif (> 0).")

    # Kumpulkan seluruh trace unik non-kosong untuk mengetahui ukuran penuh terlebih dahulu
    unique_traces: list[tuple[str, Any]] = []
    seen_case_ids: set[str] = set()
    original_total_events = 0

    for trace in source_log:
        if len(trace) == 0:
            continue
        raw_cid = get_trace_case_id(trace)
        if raw_cid is None or not str(raw_cid).strip():
            raise ValueError("Ditemukan trace tanpa Case ID valid saat preprocessing.")
        case_id = str(raw_cid).strip()
        if case_id in seen_case_ids:
            continue
        seen_case_ids.add(case_id)
        unique_traces.append((case_id, trace))
        original_total_events += len(trace)

    original_total_cases = len(unique_traces)
    if original_total_cases == 0:
        raise ValueError("Event log kosong setelah pemeriksaan trace non-kosong.")

    is_subset = False
    subset_note: str | None = None
    selected_traces = unique_traces
    if subset_case_limit is not None and subset_case_limit < original_total_cases:
        selected_traces = unique_traces[:subset_case_limit]
        is_subset = True
        subset_note = (
            f"SUBSET AKTIF: menggunakan {len(selected_traces):,} dari "
            f"{original_total_cases:,} case pertama secara deterministik."
        )

    prepared_log = EventLog(
        attributes=dict(getattr(source_log, "attributes", {}) or {})
    )
    activities_set: set[str] = set()
    lifecycles_set: set[str] = set()
    event_attrs_set: set[str] = set()
    total_events = 0

    for case_id, trace in selected_traces:
        trace_attrs = dict(trace.attributes)
        trace_attrs["concept:name"] = case_id
        new_trace = Trace(attributes=trace_attrs)

        for ev in order_trace_events(trace):
            ev_copy = Event(dict(ev))
            new_trace.append(ev_copy)
            total_events += 1
            event_attrs_set.update(ev_copy.keys())

            act = ev_copy.get("concept:name")
            if act is not None and str(act).strip():
                activities_set.add(str(act).strip())

            lc = ev_copy.get("lifecycle:transition")
            if lc is not None and str(lc).strip():
                lifecycles_set.add(str(lc).strip())

        prepared_log.append(new_trace)

    primary_resource: str | None = None
    for candidate in RESOURCE_CANDIDATE_ATTRIBUTES:
        if candidate in event_attrs_set:
            primary_resource = candidate
            break

    attribute_mapping: dict[str, str | None] = {
        "case_id": base_mapping.get("case_id") or "concept:name",
        "activity": "concept:name",
        "timestamp": "time:timestamp",
        "lifecycle": (
            "lifecycle:transition" if "lifecycle:transition" in event_attrs_set else None
        ),
        "resource": primary_resource,
    }

    return create_prepared_log_info(
        event_log=prepared_log,
        file_name=file_name,
        file_path=file_path,
        total_cases=len(prepared_log),
        total_events=total_events,
        original_total_cases=original_total_cases,
        original_total_events=original_total_events,
        unique_activities=sorted(activities_set),
        unique_lifecycles=sorted(lifecycles_set),
        primary_resource_attribute=primary_resource,
        attribute_mapping=attribute_mapping,
        is_subset=is_subset,
        subset_note=subset_note,
        ordering_rule=ORDERING_RULE_DESCRIPTION,
        environment_info=get_environment_info(),
    )
