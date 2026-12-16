"""
Modul ekspor hasil analisis dan filter event log ke CSV (UTF-8-SIG rapi untuk Excel).

Menyediakan dua keluaran standar:
1. Summary results (`<prefix>_summary.csv`): satu baris per AnalysisResult.
2. Case & evidence (`<prefix>_case_evidence.csv`): satu baris per case, dengan
   kolom evidence dan detail per case terserialisasi sebagai JSON.

Default nama berkas tetap `bpic17_summary.csv` dan `bpic17_case_evidence.csv`
agar kompatibel penuh dengan pengujian Tahap 1, namun mendukung `file_prefix`
dinamis sesuai nama dataset aktif pada aplikasi general-purpose.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import pm4py

from src.overview import format_timestamp

DEFAULT_SUMMARY_FILENAME = "bpic17_summary.csv"
DEFAULT_EVIDENCE_FILENAME = "bpic17_case_evidence.csv"

SUMMARY_COLUMNS = [
    "exercise_code",
    "rule_description",
    "case_count",
    "total_cases",
    "mean_cycle_time_days",
    "percentage",
    "denominator",
]

CASE_EVIDENCE_COLUMNS = [
    "exercise_code",
    "case_id",
    "evidence",
    "per_case_details",
]

_REQUIRED_RESULT_KEYS = ("exercise_code", "summary", "case_ids", "evidence", "per_case")


class ExportError(RuntimeError):
    """Kegagalan saat menulis berkas CSV hasil ekspor."""


def sanitize_file_prefix(name: str) -> str:
    """Membersihkan nama berkas dataset menjadi prefiks nama file CSV yang aman."""
    stem = Path(name).name
    for suffix in (".xes.gz", ".xes", ".gz"):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_").lower()
    return cleaned or "event_log"


def _is_missing(value: Any) -> bool:
    """Mendeteksi nilai kosong termasuk None, NaN, dan NaT tanpa error."""
    if value is None:
        return True
    try:
        result = pd.isna(value)
    except (TypeError, ValueError):
        return False
    return bool(result) if isinstance(result, bool) else False


def _to_json_safe(value: Any) -> Any:
    """Mengubah nilai arbitrer menjadi struktur yang aman untuk json.dumps."""
    if _is_missing(value):
        return None
    if isinstance(value, (datetime, date)):
        return format_timestamp(value)
    if isinstance(value, dict):
        return {str(key): _to_json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_json_safe(item) for item in value]
    if hasattr(value, "item") and callable(value.item):
        return _to_json_safe(value.item())
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _normalize_results(results: Any) -> list[dict[str, Any]]:
    """Menormalkan masukan menjadi daftar AnalysisResult."""
    if isinstance(results, dict):
        if "exercise_code" in results:
            candidates: list[Any] = [results]
        else:
            candidates = list(results.values())
    elif isinstance(results, (list, tuple)):
        candidates = list(results)
    else:
        raise ValueError(
            "Hasil analisis harus berupa AnalysisResult, list AnalysisResult, "
            f"atau dict AnalysisResult; diterima: {type(results).__name__}."
        )

    normalized: list[dict[str, Any]] = []
    for item in candidates:
        if not isinstance(item, dict):
            raise ValueError(
                "Setiap item hasil analisis harus berupa dict AnalysisResult; "
                f"diterima: {type(item).__name__}."
            )
        missing = [key for key in _REQUIRED_RESULT_KEYS if key not in item]
        if missing:
            label = item.get("exercise_code", "<tanpa exercise_code>")
            raise ValueError(
                f"AnalysisResult untuk '{label}' tidak lengkap; "
                f"key yang hilang: {', '.join(missing)}."
            )
        normalized.append(item)

    return normalized


def build_summary_rows(results: Any) -> list[dict[str, Any]]:
    """Menyusun baris CSV summary dari satu atau beberapa AnalysisResult."""
    rows: list[dict[str, Any]] = []

    for result in _normalize_results(results):
        summary = result.get("summary") or {}
        denominator = summary.get("denominator")
        if _is_missing(denominator):
            denominator = summary.get("total_cases")

        rows.append(
            {
                "exercise_code": result["exercise_code"],
                "rule_description": result.get("rule_description"),
                "case_count": summary.get("case_count"),
                "total_cases": summary.get("total_cases"),
                "mean_cycle_time_days": summary.get("mean_cycle_time_days"),
                "percentage": summary.get("percentage"),
                "denominator": denominator,
            }
        )

    return rows


def _group_evidence_by_case(
    evidence: Iterable[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Mengelompokkan baris evidence berdasarkan Case ID, tanpa deduplikasi."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in evidence:
        case_id = str(row.get("case_id", "")).strip()
        grouped.setdefault(case_id, []).append(row)
    return grouped


def build_case_evidence_rows(results: Any) -> list[dict[str, Any]]:
    """Menyusun baris CSV case & evidence dari satu atau beberapa AnalysisResult."""
    rows: list[dict[str, Any]] = []

    for result in _normalize_results(results):
        exercise_code = result["exercise_code"]
        evidence_by_case = _group_evidence_by_case(result.get("evidence") or [])

        per_case_by_id: dict[str, dict[str, Any]] = {}
        ordered_case_ids: list[str] = []
        for item in result.get("per_case") or []:
            case_id = str(item.get("case_id", "")).strip()
            if case_id not in per_case_by_id:
                ordered_case_ids.append(case_id)
            per_case_by_id[case_id] = item

        for case_id in evidence_by_case:
            if case_id not in per_case_by_id:
                ordered_case_ids.append(case_id)

        for case_id in ordered_case_ids:
            rows.append(
                {
                    "exercise_code": exercise_code,
                    "case_id": case_id,
                    "evidence": json.dumps(
                        _to_json_safe(evidence_by_case.get(case_id, [])),
                        ensure_ascii=False,
                    ),
                    "per_case_details": json.dumps(
                        _to_json_safe(per_case_by_id.get(case_id)),
                        ensure_ascii=False,
                    ),
                }
            )

    return rows


def _write_csv(rows: list[dict[str, Any]], columns: list[str], path: Path, label: str) -> Path:
    """Menulis baris data ke CSV UTF-8-SIG, membuat folder tujuan bila perlu."""
    destination = Path(path)
    frame = pd.DataFrame(rows, columns=columns)
    frame = frame.astype(object).where(pd.notna(frame), None)

    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(
            destination,
            index=False,
            encoding="utf-8-sig",
            na_rep="",
            lineterminator="\n",
        )
    except (OSError, ValueError) as error:
        raise ExportError(
            f"Gagal menulis {label} ke {destination}: {error}"
        ) from error

    return destination


def export_summary_csv(
    results: Any,
    output_path: str | Path = DEFAULT_SUMMARY_FILENAME,
) -> Path:
    """Mengekspor ringkasan hasil analisis ke CSV dan mengembalikan path-nya."""
    rows = build_summary_rows(results)
    return _write_csv(rows, SUMMARY_COLUMNS, Path(output_path), "summary results")


def export_case_evidence_csv(
    results: Any,
    output_path: str | Path = DEFAULT_EVIDENCE_FILENAME,
) -> Path:
    """Mengekspor case & evidence ke CSV dan mengembalikan path-nya."""
    rows = build_case_evidence_rows(results)
    return _write_csv(rows, CASE_EVIDENCE_COLUMNS, Path(output_path), "case & evidence")


def export_results(
    results: Any,
    output_dir: str | Path = ".",
    *,
    file_prefix: str | None = None,
) -> dict[str, Path]:
    """
    Mengekspor kedua CSV sekaligus ke dalam satu direktori tujuan.

    Jika `file_prefix` diberikan (misal nama dataset aktif), nama file menjadi
    `<prefix>_summary.csv` dan `<prefix>_case_evidence.csv`.
    """
    directory = Path(output_dir)
    if file_prefix:
        safe = sanitize_file_prefix(file_prefix)
        summary_name = f"{safe}_summary.csv"
        evidence_name = f"{safe}_case_evidence.csv"
    else:
        summary_name = DEFAULT_SUMMARY_FILENAME
        evidence_name = DEFAULT_EVIDENCE_FILENAME

    return {
        "summary": export_summary_csv(results, directory / summary_name),
        "case_evidence": export_case_evidence_csv(results, directory / evidence_name),
    }


def export_event_log_xes(
    event_log: Any,
    output_path: str | Path,
) -> Path:
    """
    Mengekspor EventLog PM4Py (mis. sublog hasil filter aktif) ke format XES (.xes / .xes.gz).

    Mempertahankan seluruh atribut trace (termasuk Case ID dan case attributes)
    serta atribut event dan offset zona waktu asli.
    """
    if event_log is None:
        raise ValueError("Objek event_log tidak boleh bernilai None.")

    try:
        case_count = len(event_log)
    except TypeError as error:
        raise ValueError(f"Format event_log tidak valid untuk ekspor XES: {error}") from error

    if case_count == 0:
        raise ValueError("Event log kosong: tidak ada case untuk diekspor ke XES.")

    destination = Path(output_path)
    lower_name = destination.name.lower()
    if not (lower_name.endswith(".xes") or lower_name.endswith(".xes.gz")):
        destination = destination.with_suffix(".xes")

    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        pm4py.write_xes(event_log, str(destination))
    except (OSError, ValueError, Exception) as error:
        raise ExportError(
            f"Gagal mengekspor event log XES ke {destination}: {error}"
        ) from error

    return destination
