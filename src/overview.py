"""
Modul statistik dasar, durasi case, dan ekstraksi variants (general-purpose ala Disco).
"""

from __future__ import annotations

from collections import Counter
from statistics import median
from typing import Any

from src.data_loader import (
    RESOURCE_CANDIDATE_ATTRIBUTES,
    get_event_resource,
    get_trace_case_id,
)

_EMPTY_RESOURCE_TOKENS = {"", "none", "nan", "null"}


def get_event_timestamp(event: Any) -> Any:
    """Mengambil timestamp event."""
    timestamp = event.get("time:timestamp")
    if timestamp is None:
        raise ValueError("Event tidak memiliki time:timestamp.")
    return timestamp


def format_timestamp(timestamp: Any) -> str:
    """Mengubah objek timestamp menjadi string ISO-8601 yang konsisten."""
    if hasattr(timestamp, "isoformat"):
        return timestamp.isoformat()
    return str(timestamp)


def calculate_case_duration(trace: Any) -> float | None:
    """
    Menghitung durasi case dari trace utuh:
    timestamp terakhir dikurangi timestamp pertama, dalam satuan hari.
    """
    if len(trace) == 0:
        return None

    timestamps = [get_event_timestamp(event) for event in trace]
    first_timestamp = min(timestamps)
    last_timestamp = max(timestamps)
    duration = last_timestamp - first_timestamp
    return duration.total_seconds() / 86400.0


def get_case_trace(event_log: Any, case_id: Any) -> Any:
    """
    Mengambil trace berdasarkan Case ID menggunakan helper konsisten dari data_loader.py.
    """
    if case_id is None or not str(case_id).strip():
        return None

    target_id = str(case_id).strip()
    for trace in event_log:
        current_id = get_trace_case_id(trace)
        if current_id is not None and str(current_id).strip() == target_id:
            return trace
    return None


def _detect_resource_attribute(event_log: Any) -> str | None:
    """Mendeteksi atribut organisasi/resource utama pada event log."""
    found: set[str] = set()
    for trace in event_log:
        for event in trace:
            for candidate in RESOURCE_CANDIDATE_ATTRIBUTES:
                if candidate in event:
                    found.add(candidate)
            if "org:resource" in found:
                return "org:resource"
    for candidate in RESOURCE_CANDIDATE_ATTRIBUTES:
        if candidate in found:
            return candidate
    return None


def _clean_resource_value(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text.casefold() in _EMPTY_RESOURCE_TOKENS:
        return None
    return text


def generate_overview(
    event_log: Any,
    resource_attr: str | None = None,
) -> dict[str, Any]:
    """
    Menghasilkan statistik dasar dan metrik tab Statistics ala Disco
    untuk sembarang event log XES.
    """
    if event_log is None:
        raise ValueError("Event log tidak boleh None.")

    resolved_resource_attr = resource_attr or _detect_resource_attribute(event_log)

    total_cases = 0
    total_events = 0
    activity_counter: Counter[str] = Counter()
    activity_case_counter: Counter[str] = Counter()
    resource_counter: Counter[str] = Counter()
    resource_case_counter: Counter[str] = Counter()
    lifecycle_counter: Counter[str] = Counter()

    all_timestamps: list[Any] = []
    case_durations: list[float] = []
    seen_case_ids: set[str] = set()

    for trace in event_log:
        raw_cid = get_trace_case_id(trace)
        cid = str(raw_cid).strip() if raw_cid is not None else None
        if cid is not None:
            if cid in seen_case_ids:
                continue
            seen_case_ids.add(cid)

        total_cases += 1
        total_events += len(trace)

        case_activities: set[str] = set()
        case_resources: set[str] = set()

        for event in trace:
            activity = event.get("concept:name")
            if activity is not None and str(activity).strip():
                act_str = str(activity).strip()
                activity_counter[act_str] += 1
                case_activities.add(act_str)

            res_raw = (
                event.get(resolved_resource_attr)
                if resolved_resource_attr
                else get_event_resource(event)
            )
            res_str = _clean_resource_value(res_raw)
            if res_str is not None:
                resource_counter[res_str] += 1
                case_resources.add(res_str)

            lc = event.get("lifecycle:transition")
            if lc is not None and str(lc).strip():
                lifecycle_counter[str(lc).strip()] += 1

            all_timestamps.append(get_event_timestamp(event))

        for act_str in case_activities:
            activity_case_counter[act_str] += 1
        for res_str in case_resources:
            resource_case_counter[res_str] += 1

        duration = calculate_case_duration(trace)
        if duration is not None:
            case_durations.append(duration)

    if case_durations:
        mean_cycle_time: float | None = sum(case_durations) / len(case_durations)
        median_cycle_time: float | None = float(median(case_durations))
        min_cycle_time: float | None = min(case_durations)
        max_cycle_time: float | None = max(case_durations)
    else:
        mean_cycle_time = None
        median_cycle_time = None
        min_cycle_time = None
        max_cycle_time = None

    if all_timestamps:
        start_time = min(all_timestamps)
        end_time = max(all_timestamps)
    else:
        start_time = None
        end_time = None

    activity_freq_dict = dict(activity_counter.most_common())

    return {
        "total_cases": total_cases,
        "total_events": total_events,
        "unique_activities": sorted(activity_counter.keys()),
        "activity_count": len(activity_counter),
        "activity_frequency": activity_freq_dict,
        "activity_case_frequency": dict(activity_case_counter.most_common()),
        "resource_attribute": resolved_resource_attr,
        "resource_frequency": dict(resource_counter.most_common()),
        "resource_case_frequency": dict(resource_case_counter.most_common()),
        "lifecycle_frequency": dict(lifecycle_counter.most_common()),
        "start_time": start_time,
        "end_time": end_time,
        "case_durations": case_durations,
        "mean_cycle_time_days": mean_cycle_time,
        "median_cycle_time_days": median_cycle_time,
        "min_cycle_time_days": min_cycle_time,
        "max_cycle_time_days": max_cycle_time,
    }


def extract_trace_variants(event_log: Any) -> list[dict[str, Any]]:
    """
    Mengelompokkan case berdasarkan urutan aktivitas (trace variant) seperti pada tab Cases di Disco.
    Mengurutkan variant dari jumlah case terbesar hingga terkecil.
    """
    if event_log is None:
        return []

    grouped: dict[tuple[str, ...], dict[str, Any]] = {}
    seen_case_ids: set[str] = set()
    total_cases = 0

    for trace in event_log:
        if len(trace) == 0:
            continue
        raw_cid = get_trace_case_id(trace)
        if raw_cid is None:
            continue
        case_id = str(raw_cid).strip()
        if not case_id or case_id in seen_case_ids:
            continue
        seen_case_ids.add(case_id)
        total_cases += 1

        ordered = sorted(
            enumerate(trace),
            key=lambda item: (get_event_timestamp(item[1]), item[0]),
        )
        seq = tuple(str(ev.get("concept:name", "")).strip() for _, ev in ordered)
        dur = calculate_case_duration(trace) or 0.0

        bucket = grouped.setdefault(seq, {"case_ids": [], "durations": []})
        bucket["case_ids"].append(case_id)
        bucket["durations"].append(dur)

    sorted_items = sorted(
        grouped.items(),
        key=lambda kv: (-len(kv[1]["case_ids"]), kv[0]),
    )

    variants: list[dict[str, Any]] = []
    for rank, (seq, info) in enumerate(sorted_items, start=1):
        cids = info["case_ids"]
        durs = info["durations"]
        count = len(cids)
        pct = (count / total_cases) * 100.0 if total_cases > 0 else 0.0
        mean_dur = sum(durs) / len(durs) if durs else 0.0
        preview = " → ".join(seq[:6]) + (f" → … ({len(seq)} events)" if len(seq) > 6 else "")
        variants.append(
            {
                "variant_id": f"Variant {rank}",
                "rank": rank,
                "activities": seq,
                "event_length": len(seq),
                "path_preview": preview,
                "case_count": count,
                "percentage": pct,
                "case_ids": cids,
                "mean_cycle_time_days": mean_dur,
            }
        )

    return variants
