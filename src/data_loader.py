"""
Modul pemuatan dan validasi event log XES general-purpose (Fitur F01 & F08).

Mendukung berkas .xes maupun .xes.gz (termasuk berkas .xes yang masih terkompresi GZIP),
validasi atribut inti (Case ID, concept:name, time:timestamp), deteksi aktivitas unik,
serta deteksi dinamis atribut organisasi (org:resource maupun org:group seperti pada Sepsis Log).
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import gzip
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any, Iterator

import pm4py
from pm4py.util.dt_parsing import parser as pm4py_dt_parser

# Atribut wajib pada setiap event
REQUIRED_EVENT_ATTRIBUTES = [
    "concept:name",
    "time:timestamp",
]

# Atribut tambahan yang dideteksi jika tersedia (mencakup BPIC17 dan Sepsis Log)
OPTIONAL_ATTRIBUTES = [
    "lifecycle:transition",
    "org:resource",
    "org:group",
]

RESOURCE_CANDIDATE_ATTRIBUTES = (
    "org:resource",
    "org:group",
)

_GZIP_MAGIC = b"\x1f\x8b"
_XES_DT_LOCK = threading.Lock()


def _parse_iso_preserving_timezone(raw_dt: str, fallback: Any) -> datetime:
    """
    Mem-parse timestamp ISO-8601 XES sambil mempertahankan offset zona waktu asli
    (mis. +01:00 / +02:00 pada BPIC 2012) tanpa mengonversinya paksa ke UTC.
    Jika timestamp tidak memiliki zona waktu (naive), diberi tzinfo UTC agar aman dibandingkan.
    """
    try:
        text = raw_dt.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed
    except Exception:
        return fallback(raw_dt)


@contextmanager
def _preserve_original_xes_timezones() -> Iterator[None]:
    """Menjaga agar parser tanggal PM4Py mempertahankan zona waktu asli berkas XES."""
    with _XES_DT_LOCK:
        dt_mod = pm4py_dt_parser.get()
        orig_apply = dt_mod.apply
        dt_mod.apply = lambda raw_dt: _parse_iso_preserving_timezone(raw_dt, orig_apply)
        try:
            yield
        finally:
            dt_mod.apply = orig_apply


def get_trace_case_id(trace: Any) -> Any:
    """
    Mengambil Case ID dari atribut trace.
    Mendukung dua kemungkinan nama atribut standar XES.
    """
    case_id = trace.attributes.get("concept:name")
    if case_id is None:
        case_id = trace.attributes.get("case:concept:name")
    return case_id


def get_event_resource(
    event: Any,
    preferred_attr: str | None = None,
) -> Any:
    """
    Mengambil nilai resource/pelaksana dari sebuah event secara general-purpose.
    Memprioritaskan atribut pilihan (jika diberikan), lalu fallback ke org:resource / org:group.
    """
    if preferred_attr:
        val = event.get(preferred_attr)
        if val is not None and str(val).strip():
            return val

    for attr in RESOURCE_CANDIDATE_ATTRIBUTES:
        val = event.get(attr)
        if val is not None and str(val).strip():
            return val
    return None


def _is_supported_xes_path(path: Path) -> bool:
    """Memeriksa apakah nama file berekstensi .xes atau .xes.gz."""
    lower_name = path.name.lower()
    return lower_name.endswith(".xes") or lower_name.endswith(".xes.gz")


def _is_gzip_file(path: Path) -> bool:
    """Mendeteksi apakah isi file terkompresi GZIP melalui 2 byte magic header."""
    try:
        with path.open("rb") as fh:
            return fh.read(2) == _GZIP_MAGIC
    except OSError:
        return False


def _read_xes_via_pm4py(path: Path) -> Any:
    """
    Membaca berkas XES menggunakan PM4Py sebagai objek EventLog legacy
    dengan mempertahankan offset zona waktu asli setiap timestamp.
    Jika berkas berformat GZIP (.xes.gz atau .xes terkompresi), otomatis didekompresi
    sementara ke berkas .xes agar pembacaan PM4Py selalu andal lintas platform.
    """
    with _preserve_original_xes_timezones():
        if _is_gzip_file(path):
            with tempfile.TemporaryDirectory(prefix="xes_extract_") as tmp_dir:
                extracted_path = Path(tmp_dir) / "extracted.xes"
                with gzip.open(path, "rb") as gz_in, extracted_path.open("wb") as raw_out:
                    shutil.copyfileobj(gz_in, raw_out)
                return pm4py.read_xes(
                    str(extracted_path),
                    return_legacy_log_object=True,
                    variant="iterparse",
                )

        return pm4py.read_xes(
            str(path),
            return_legacy_log_object=True,
            variant="iterparse",
        )


def load_xes(file_path: str | Path) -> dict[str, Any]:
    """
    Membaca file XES/XES.GZ menggunakan PM4Py, memvalidasi atribut inti,
    dan mengembalikan informasi dataset secara general-purpose.
    """
    path = Path(file_path)

    # 1. Memeriksa ekstensi file
    if not _is_supported_xes_path(path):
        raise ValueError("File harus berformat .xes atau .xes.gz")

    # 2. Memeriksa keberadaan file
    if not path.is_file():
        raise FileNotFoundError(f"File XES tidak ditemukan: {path}")

    # 3. Membaca dataset menggunakan PM4Py
    was_compressed = _is_gzip_file(path)
    try:
        event_log = _read_xes_via_pm4py(path)
    except Exception as error:
        raise ValueError(f"Gagal membaca file XES: {error}") from error

    # 4. Memeriksa apakah log kosong
    if len(event_log) == 0:
        raise ValueError("Event log kosong: tidak memiliki case/trace.")

    # 5. Memeriksa Case ID pada setiap trace
    missing_case_ids: list[int] = []
    case_id_attr_used: str | None = None

    for index, trace in enumerate(event_log):
        if case_id_attr_used is None:
            if trace.attributes.get("concept:name") is not None:
                case_id_attr_used = "concept:name"
            elif trace.attributes.get("case:concept:name") is not None:
                case_id_attr_used = "case:concept:name"

        case_id = get_trace_case_id(trace)
        if case_id is None or not str(case_id).strip():
            missing_case_ids.append(index + 1)

    if missing_case_ids:
        raise ValueError(
            "Case ID tidak ditemukan pada trace: " + str(missing_case_ids[:10])
        )

    # 6. Memvalidasi atribut event dan mengumpulkan metadata aktivitas/lifecycle/resource
    event_attributes: set[str] = set()
    trace_attributes: set[str] = set()
    unique_activities_set: set[str] = set()
    unique_lifecycles_set: set[str] = set()

    missing_event_attributes = {attr: 0 for attr in REQUIRED_EVENT_ATTRIBUTES}
    total_events = 0

    for trace in event_log:
        trace_attributes.update(trace.attributes.keys())

        for event in trace:
            total_events += 1
            event_attributes.update(event.keys())

            for attr in REQUIRED_EVENT_ATTRIBUTES:
                value = event.get(attr)
                if value is None or (isinstance(value, str) and not value.strip()):
                    missing_event_attributes[attr] += 1

            act_val = event.get("concept:name")
            if act_val is not None and str(act_val).strip():
                unique_activities_set.add(str(act_val).strip())

            lc_val = event.get("lifecycle:transition")
            if lc_val is not None and str(lc_val).strip():
                unique_lifecycles_set.add(str(lc_val).strip())

    if total_events == 0:
        raise ValueError("Event log tidak memiliki event.")

    # 7. Memastikan atribut wajib tersedia
    invalid_attributes = {
        attr: count
        for attr, count in missing_event_attributes.items()
        if count > 0
    }

    if invalid_attributes:
        details = ", ".join(
            f"{attr} ({count} event)" for attr, count in invalid_attributes.items()
        )
        raise ValueError("Atribut wajib tidak tersedia atau kosong: " + details)

    # 8. Mendeteksi atribut opsional & atribut pelaksana utama
    detected_optional = [
        attr for attr in OPTIONAL_ATTRIBUTES if attr in event_attributes
    ]
    primary_resource_attr: str | None = None
    for candidate in RESOURCE_CANDIDATE_ATTRIBUTES:
        if candidate in event_attributes:
            primary_resource_attr = candidate
            break

    # 9. Menggabungkan informasi atribut & daftar unik
    available_attributes = sorted(event_attributes | trace_attributes)
    unique_activities = sorted(unique_activities_set)
    unique_lifecycles = sorted(unique_lifecycles_set)
    total_cases = len(event_log)

    attribute_mapping: dict[str, str | None] = {
        "case_id": case_id_attr_used or "concept:name",
        "activity": "concept:name",
        "timestamp": "time:timestamp",
        "lifecycle": (
            "lifecycle:transition" if "lifecycle:transition" in event_attributes else None
        ),
        "resource": primary_resource_attr,
    }

    # 10. Mengembalikan informasi dataset lengkap (kompatibel penuh Tahap 1 + F08)
    return {
        "event_log": event_log,
        "file_name": path.name,
        "file_path": str(path.resolve()),
        "status": "Berhasil diimpor",
        "was_compressed": was_compressed,
        "total_cases": total_cases,
        "total_events": total_events,
        "unique_activities": unique_activities,
        "activity_count": len(unique_activities),
        "unique_lifecycles": unique_lifecycles,
        "primary_resource_attribute": primary_resource_attr,
        "attribute_mapping": attribute_mapping,
        "attributes": available_attributes,
        "event_attributes": sorted(event_attributes),
        "trace_attributes": sorted(trace_attributes),
        "optional_attributes_detected": detected_optional,
    }
