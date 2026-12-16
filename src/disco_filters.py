"""
Mesin filter event log general-purpose bergaya Fluxicon Disco (Case-Level & Event-Level).

Menyediakan 7 jenis filter standar process mining yang bekerja secara dinamis
pada sembarang berkas XES (BPIC12, BPIC17, Sepsis Log, maupun event log lainnya):
1. attribute      : Attribute Filter (Case-Level: Mandatory/Forbidden pada trace utuh, atau
                    Event-Level: Keep/Remove event dengan Exact/Starts-with/Contains)
2. case_attribute : Case Attribute Filter (atribut level case/trace, mendukung rentang
                    numerik inklusif Min..Max maupun pencocokan teks)
3. endpoints      : Endpoints Filter (Start Activity dan/atau End Activity)
4. follower       : Follower & Rework Filter (Eventually/Directly Follows, Min Occurrences,
                    filter Lifecycle, dan syarat Same/Different Resource)
5. performance    : Performance Filter (rentang Case Duration & panjang trace)
6. timeframe      : Timeframe Filter (Intersecting, Contained, Started in, Finished in,
                    dengan opsi zona waktu asli log maupun UTC)
7. variation      : Variation & Case ID Filter (Top-K Variants, urutan variant, atau Case ID)

Prinsip integritas wajib:
- Evaluasi selalu memperhitungkan case unik (1 case dihitung maksimal 1 kali) tanpa
  memutasi objek base_event_log asli.
- Seluruh filter Case-Level mempertahankan trace secara UTUH (tidak menghapus event)
  sehingga perhitungan cycle time akurat dari event pertama hingga event terakhir trace asli.
- Filter Event-Level membuat salinan trace baru berisi event yang lolos dan otomatis
  membuang trace yang menjadi kosong, sambil mempertahankan seluruh atribut trace.
- Denominator persentase selalu merujuk pada total seluruh case unik log dasar sebelum filter.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any

from pm4py.objects.log.obj import Event, EventLog, Trace

from src.contracts import AnalysisResult, FilterRule, create_analysis_result
from src.data_loader import get_event_resource, get_trace_case_id
from src.overview import (
    calculate_case_duration,
    extract_trace_variants,
    format_timestamp,
    get_event_timestamp,
)

FILTER_TYPE_LABELS = {
    "attribute": "Attribute Filter (Case / Event — Contains / Keep / Exclude)",
    "case_attribute": "Case Attribute Filter (Atribut Case / Rentang Numerik)",
    "endpoints": "Endpoints Filter (Start / End Activity)",
    "follower": "Follower & Rework Filter (Urutan / Pengulangan / Resource)",
    "performance": "Performance Filter (Durasi Case / Jumlah Event)",
    "timeframe": "Timeframe Filter (Rentang Waktu)",
    "variation": "Variation / Case ID Filter",
}

_EMPTY_RESOURCE_TOKENS = {"", "none", "nan", "null"}


def _is_valid_resource(value: Any) -> bool:
    if value is None:
        return False
    return str(value).strip().casefold() not in _EMPTY_RESOURCE_TOKENS


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _parse_numeric_value(raw: Any) -> float | None:
    """Mengonversi nilai numerik (int, float, atau string angka) ke float finite."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if math.isfinite(val) else None
    text = str(raw).strip()
    if not text:
        return None
    try:
        val = float(text)
    except ValueError:
        return None
    return val if math.isfinite(val) else None


def _match_text_values(
    val_str: str,
    targets: list[str],
    match_type: str = "exact",
    case_insensitive: bool = False,
) -> bool:
    """Mencocokkan teks terhadap daftar target (exact, startswith, atau contains)."""
    if not targets:
        return False
    cmp_val = val_str.casefold() if case_insensitive else val_str
    cmp_targets = [t.casefold() for t in targets] if case_insensitive else targets
    mtype = str(match_type or "exact").strip().lower()
    if mtype == "startswith":
        return any(cmp_val.startswith(t) for t in cmp_targets)
    if mtype == "contains":
        return any(t in cmp_val for t in cmp_targets)
    return cmp_val in set(cmp_targets)


def _parse_raw_datetime(value: Any) -> datetime:
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        return datetime.fromisoformat(text)
    if isinstance(value, datetime):
        return value
    raise ValueError(f"Format waktu tidak valid: {value}")


def _to_utc_datetime(value: Any) -> datetime:
    parsed = _parse_raw_datetime(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _to_comparable_datetime(
    value: Any,
    *,
    use_original_timezone: bool,
    is_end_bound: bool = False,
) -> datetime:
    """
    Menyiapkan objek datetime pembanding untuk Timeframe Filter.
    - Jika `use_original_timezone=True`, mempertahankan wall-clock tanggal/jam pada zona
      waktu asli event (tanpa menggeser jam ke UTC).
    - Jika `is_end_bound=True` dan masukan string tidak memiliki sub-detik (mis. 23:59:59),
      batas akhir diperluas sampai 999999 mikrodetik agar milidetik pada detik terakhir tercakup.
    """
    parsed = _parse_raw_datetime(value)
    if (
        is_end_bound
        and isinstance(value, str)
        and "." not in value
        and parsed.microsecond == 0
    ):
        parsed = parsed.replace(microsecond=999999)

    if use_original_timezone:
        return parsed.replace(tzinfo=None)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _ordered_events_with_pos(trace: Any) -> list[tuple[int, Any]]:
    indexed = list(enumerate(trace))
    ordered = sorted(
        indexed,
        key=lambda item: (get_event_timestamp(item[1]), item[0]),
    )
    return [(pos, ev) for pos, (_, ev) in enumerate(ordered, start=1)]


def _build_evidence_row(
    case_id: str,
    event_index: int,
    event: Any,
    note: str,
    resource_attr: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ts = format_timestamp(get_event_timestamp(event))
    act = _clean_text(event.get("concept:name"))
    res_val = (
        event.get(resource_attr)
        if resource_attr and event.get(resource_attr) is not None
        else get_event_resource(event)
    )
    row: dict[str, Any] = {
        "case_id": case_id,
        "event_index": event_index,
        "concept:name": act,
        "activity": act,
        "time:timestamp": ts,
        "timestamp": ts,
        "lifecycle:transition": event.get("lifecycle:transition"),
        "org:resource": res_val,
        "evidence_note": note,
    }
    if extra:
        row.update(extra)
    return row


def _normalize_values_list(raw_values: Any) -> list[str]:
    if raw_values is None:
        return []
    if isinstance(raw_values, str):
        return [v.strip() for v in raw_values.split(",") if v.strip()]
    return [str(v).strip() for v in raw_values if str(v).strip()]


def _eval_attribute_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    attribute = _clean_text(params.get("attribute") or "concept:name")
    targets = _normalize_values_list(params.get("values"))
    mode = str(params.get("mode") or "mandatory").strip().lower()
    match_type = str(params.get("match_type") or "exact").strip().lower()
    case_insensitive = bool(params.get("case_insensitive", False))

    if not targets:
        return True, [], {}

    matched: list[tuple[int, Any, str]] = []
    for pos, ev in ordered:
        raw_val = ev.get(attribute)
        if raw_val is None and attribute == "org:resource" and default_resource_attr:
            raw_val = ev.get(default_resource_attr)
        if raw_val is None:
            continue
        val_str = str(raw_val).strip()
        if _match_text_values(val_str, targets, match_type, case_insensitive):
            matched.append((pos, ev, val_str))

    if mode in ("forbidden", "remove", "exclude"):
        if matched:
            return False, [], {}
        first_pos, first_ev = ordered[0]
        return (
            True,
            [
                _build_evidence_row(
                    case_id,
                    first_pos,
                    first_ev,
                    f"Lolos pengecualian: tidak memuat {attribute} ({match_type}) dalam {targets}",
                    resource_attr=default_resource_attr,
                )
            ],
            {"matched_event_count": 0},
        )

    # Default: mandatory (case contains minimal 1 event yang cocok)
    if not matched:
        return False, [], {}

    op_lbl = {"startswith": "starts with", "contains": "contains"}.get(match_type, "==")
    ev_rows = [
        _build_evidence_row(
            case_id,
            pos,
            ev,
            f"Attribute '{attribute}' {op_lbl} '{val_str}' (Contains)",
            resource_attr=default_resource_attr,
        )
        for pos, ev, val_str in matched
    ]
    return True, ev_rows, {"matched_event_count": len(matched)}


def _eval_event_attribute_filter(
    case_id: str,
    trace: Any,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, Trace | None, list[tuple[int, Any]], list[dict[str, Any]], dict[str, Any], bool]:
    """
    Filter Attribute pada level EVENT (seperti Keep/Remove Events di Fluxicon Disco).
    Menyaring event di dalam trace dan otomatis membuang case jika tidak ada event tersisa.
    Atribut level trace (mis. Case ID, AMOUNT_REQ) tetap dipertahankan utuh.
    """
    attribute = _clean_text(params.get("attribute") or "concept:name")
    targets = _normalize_values_list(params.get("values"))
    mode = str(params.get("mode") or "keep").strip().lower()
    match_type = str(params.get("match_type") or "exact").strip().lower()
    case_insensitive = bool(params.get("case_insensitive", False))

    if not targets:
        return True, trace, ordered, [], {}, False

    remove_mode = mode in ("remove", "forbidden", "exclude")
    kept_events: list[Any] = []

    for _, ev in ordered:
        raw_val = ev.get(attribute)
        if raw_val is None and attribute == "org:resource" and default_resource_attr:
            raw_val = ev.get(default_resource_attr)
        is_match = (
            raw_val is not None
            and _match_text_values(str(raw_val).strip(), targets, match_type, case_insensitive)
        )
        if (not is_match) if remove_mode else is_match:
            kept_events.append(Event(dict(ev)))

    if not kept_events:
        return False, None, [], [], {}, True

    new_trace = Trace(attributes=dict(getattr(trace, "attributes", {}) or {}))
    for ev_copy in kept_events:
        new_trace.append(ev_copy)

    new_ordered = [(pos, ev) for pos, ev in enumerate(new_trace, start=1)]
    action_lbl = "Remove events" if remove_mode else "Keep events"
    op_lbl = {"startswith": "starts with", "contains": "contains"}.get(match_type, "==")
    note = f"Event-level ({action_lbl}): {attribute} {op_lbl} {targets}"
    ev_rows = [
        _build_evidence_row(
            case_id,
            pos,
            ev,
            note,
            resource_attr=default_resource_attr,
        )
        for pos, ev in new_ordered
    ]
    return (
        True,
        new_trace,
        new_ordered,
        ev_rows,
        {"matched_event_count": len(new_ordered), "event_filtered": True},
        True,
    )


def _eval_case_attribute_rule(
    case_id: str,
    trace: Any,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    """
    Filter pada atribut level CASE/TRACE (mis. AMOUNT_REQ, RequestedAmount, LoanGoal).
    Mendukung rentang numerik inklusif (min_value <= x <= max_value) serta pencocokan teks,
    dengan tetap mempertahankan seluruh event pada trace secara utuh.
    """
    attribute = _clean_text(params.get("attribute"))
    if not attribute:
        return True, [], {}

    mode = str(params.get("mode") or "range").strip().lower()
    trace_attrs = getattr(trace, "attributes", {}) or {}
    raw_val = trace_attrs.get(attribute)
    if raw_val is None and attribute == "concept:name":
        raw_val = get_trace_case_id(trace)

    first_pos, first_ev = ordered[0]

    if mode in ("range", "range_exclude"):
        min_v = _parse_numeric_value(params.get("min_value"))
        max_v = _parse_numeric_value(params.get("max_value"))
        if min_v is None and max_v is None:
            return True, [], {}

        num = _parse_numeric_value(raw_val)
        if num is None:
            in_range = False
        else:
            min_ok = (num >= min_v) if min_v is not None else True
            max_ok = (num <= max_v) if max_v is not None else True
            in_range = min_ok and max_ok

        passed = (not in_range) if mode == "range_exclude" else in_range
        if not passed:
            return False, [], {}

        bounds_txt = f"[{min_v if min_v is not None else '-∞'}, {max_v if max_v is not None else '+∞'}]"
        relation_txt = "di luar rentang" if mode == "range_exclude" else "dalam rentang inklusif"
        note = f"Case attribute '{attribute}' = {raw_val} ({relation_txt} {bounds_txt})"
        return (
            True,
            [_build_evidence_row(case_id, first_pos, first_ev, note, resource_attr=default_resource_attr)],
            {"matched_event_count": 1, f"case:{attribute}": raw_val},
        )

    # Mode kategorikal / teks pada atribut case
    targets = _normalize_values_list(params.get("values"))
    if not targets:
        return True, [], {}

    match_type = str(params.get("match_type") or "exact").strip().lower()
    case_insensitive = bool(params.get("case_insensitive", False))
    is_match = (
        raw_val is not None
        and _match_text_values(str(raw_val).strip(), targets, match_type, case_insensitive)
    )
    exclude_mode = mode in ("forbidden", "exclude", "remove")
    passed = (not is_match) if exclude_mode else is_match
    if not passed:
        return False, [], {}

    op_lbl = {"startswith": "starts with", "contains": "contains"}.get(match_type, "==")
    note = (
        f"Case attribute '{attribute}' = '{raw_val}' "
        f"({'tidak cocok' if exclude_mode else op_lbl} {targets})"
    )
    return (
        True,
        [_build_evidence_row(case_id, first_pos, first_ev, note, resource_attr=default_resource_attr)],
        {"matched_event_count": 1, f"case:{attribute}": raw_val},
    )


def _eval_endpoints_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    start_acts = [str(v).strip() for v in (params.get("start_activities") or []) if str(v).strip()]
    end_acts = [str(v).strip() for v in (params.get("end_activities") or []) if str(v).strip()]
    mode = str(params.get("mode") or "keep").strip().lower()

    if not start_acts and not end_acts:
        return True, [], {}

    first_pos, first_ev = ordered[0]
    last_pos, last_ev = ordered[-1]
    first_name = _clean_text(first_ev.get("concept:name"))
    last_name = _clean_text(last_ev.get("concept:name"))

    start_ok = (first_name in start_acts) if start_acts else True
    end_ok = (last_name in end_acts) if end_acts else True
    matches_pattern = start_ok and end_ok

    passed = (not matches_pattern) if mode == "remove" else matches_pattern
    if not passed:
        return False, [], {}

    ev_rows: list[dict[str, Any]] = []
    if mode == "keep":
        if start_acts:
            ev_rows.append(
                _build_evidence_row(
                    case_id,
                    first_pos,
                    first_ev,
                    f"Endpoint awal trace adalah '{first_name}'",
                    resource_attr=default_resource_attr,
                )
            )
        if end_acts:
            ev_rows.append(
                _build_evidence_row(
                    case_id,
                    last_pos,
                    last_ev,
                    f"Endpoint akhir trace adalah '{last_name}'",
                    resource_attr=default_resource_attr,
                )
            )
    else:
        ev_rows.append(
            _build_evidence_row(
                case_id,
                last_pos,
                last_ev,
                f"Lolos pengecualian endpoint (awal='{first_name}', akhir='{last_name}')",
                resource_attr=default_resource_attr,
            )
        )

    return True, ev_rows, {"matched_event_count": len(ev_rows)}


def _matches_activity_and_lifecycle(
    event: Any,
    target_activity: str,
    lifecycle: str | None,
    case_insensitive: bool,
) -> bool:
    act = _clean_text(event.get("concept:name"))
    if case_insensitive:
        if act.casefold() != target_activity.casefold():
            return False
    else:
        if act != target_activity:
            return False

    if lifecycle:
        ev_lc = _clean_text(event.get("lifecycle:transition")).lower()
        if ev_lc != lifecycle.strip().lower():
            return False
    return True


def _eval_follower_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    first_act = _clean_text(params.get("first_activity"))
    second_act = _clean_text(params.get("second_activity")) or first_act
    if not first_act:
        return True, [], {}

    relation = str(params.get("relation") or "eventually").strip().lower()
    lifecycle_raw = _clean_text(params.get("lifecycle"))
    lifecycle = None if lifecycle_raw in ("", "(Semua)", "all", "*") else lifecycle_raw
    min_occurrences = max(2, int(params.get("min_occurrences") or 2))
    resource_constraint = str(params.get("resource_constraint") or "any").strip().lower()
    resource_attr = _clean_text(params.get("resource_attribute")) or default_resource_attr
    case_insensitive = bool(params.get("case_insensitive", True))

    same_activity = (
        first_act.casefold() == second_act.casefold()
        if case_insensitive
        else first_act == second_act
    )

    # Mode Rework / Pengulangan aktivitas sama dengan hubungan eventually
    if same_activity and relation == "eventually":
        matched = [
            (pos, ev)
            for pos, ev in ordered
            if _matches_activity_and_lifecycle(ev, first_act, lifecycle, case_insensitive)
        ]
        if len(matched) < min_occurrences:
            return False, [], {}

        lc_tag = f" (lifecycle={lifecycle})" if lifecycle else ""

        if resource_constraint == "any":
            ev_rows = [
                _build_evidence_row(
                    case_id,
                    pos,
                    ev,
                    f"Rework '{first_act}'{lc_tag} ke-{idx}/{len(matched)}",
                    resource_attr=resource_attr,
                )
                for idx, (pos, ev) in enumerate(matched, start=1)
            ]
            return True, ev_rows, {
                "complete_count": len(matched),
                "matched_event_count": len(matched),
            }

        if resource_constraint == "same":
            groups: dict[str, list[tuple[int, Any]]] = {}
            for pos, ev in matched:
                res_val = (
                    ev.get(resource_attr)
                    if resource_attr and ev.get(resource_attr) is not None
                    else get_event_resource(ev)
                )
                if _is_valid_resource(res_val):
                    groups.setdefault(str(res_val).strip(), []).append((pos, ev))

            repeated = {r: g for r, g in groups.items() if len(g) >= min_occurrences}
            if not repeated:
                return False, [], {}

            rows_sorted = sorted(
                (pair for grp in repeated.values() for pair in grp),
                key=lambda x: x[0],
            )
            ev_rows = [
                _build_evidence_row(
                    case_id,
                    pos,
                    ev,
                    f"Rework '{first_act}'{lc_tag} oleh resource sama: "
                    f"{str(ev.get(resource_attr) if resource_attr and ev.get(resource_attr) is not None else get_event_resource(ev)).strip()}",
                    resource_attr=resource_attr,
                )
                for pos, ev in rows_sorted
            ]
            return True, ev_rows, {
                "complete_count": len(matched),
                "repeated_resources": {r: len(g) for r, g in repeated.items()},
                "matched_event_count": len(ev_rows),
            }

        if resource_constraint == "different":
            valid_items: list[tuple[int, Any, str]] = []
            distinct_res: set[str] = set()
            for pos, ev in matched:
                res_val = (
                    ev.get(resource_attr)
                    if resource_attr and ev.get(resource_attr) is not None
                    else get_event_resource(ev)
                )
                if _is_valid_resource(res_val):
                    r_str = str(res_val).strip()
                    valid_items.append((pos, ev, r_str))
                    distinct_res.add(r_str)
            if len(distinct_res) < 2:
                return False, [], {}
            ev_rows = [
                _build_evidence_row(
                    case_id,
                    pos,
                    ev,
                    f"Rework '{first_act}'{lc_tag} oleh resource berbeda: {r_str}",
                    resource_attr=resource_attr,
                )
                for pos, ev, r_str in valid_items
            ]
            return True, ev_rows, {"matched_event_count": len(ev_rows)}

    # Mode Event Pair Ordering (Eventually Follows atau Directly Follows)
    pairs: list[tuple[tuple[int, Any], tuple[int, Any]]] = []
    n = len(ordered)

    def _pair_resource_ok(ev1: Any, ev2: Any) -> bool:
        if resource_constraint == "any":
            return True
        r1 = (
            ev1.get(resource_attr)
            if resource_attr and ev1.get(resource_attr) is not None
            else get_event_resource(ev1)
        )
        r2 = (
            ev2.get(resource_attr)
            if resource_attr and ev2.get(resource_attr) is not None
            else get_event_resource(ev2)
        )
        if not (_is_valid_resource(r1) and _is_valid_resource(r2)):
            return False
        s1, s2 = str(r1).strip(), str(r2).strip()
        return (s1 == s2) if resource_constraint == "same" else (s1 != s2)

    for i in range(n):
        pos_i, ev_i = ordered[i]
        if not _matches_activity_and_lifecycle(ev_i, first_act, lifecycle, case_insensitive):
            continue
        if relation == "directly":
            if i + 1 < n:
                pos_j, ev_j = ordered[i + 1]
                if _matches_activity_and_lifecycle(
                    ev_j, second_act, lifecycle, case_insensitive
                ) and _pair_resource_ok(ev_i, ev_j):
                    pairs.append(((pos_i, ev_i), (pos_j, ev_j)))
        else:
            for j in range(i + 1, n):
                pos_j, ev_j = ordered[j]
                if _matches_activity_and_lifecycle(
                    ev_j, second_act, lifecycle, case_insensitive
                ) and _pair_resource_ok(ev_i, ev_j):
                    pairs.append(((pos_i, ev_i), (pos_j, ev_j)))
                    break

    if not pairs:
        return False, [], {}

    rel_word = "directly followed by" if relation == "directly" else "eventually followed by"
    ev_rows = []
    for pair_id, ((pos_i, ev_i), (pos_j, ev_j)) in enumerate(pairs, start=1):
        note = f"{first_act} (pos {pos_i}) {rel_word} {second_act} (pos {pos_j})"
        ev_rows.append(
            _build_evidence_row(
                case_id,
                pos_i,
                ev_i,
                note,
                resource_attr=resource_attr,
                extra={"pair_id": pair_id, "role": "first"},
            )
        )
        ev_rows.append(
            _build_evidence_row(
                case_id,
                pos_j,
                ev_j,
                note,
                resource_attr=resource_attr,
                extra={"pair_id": pair_id, "role": "second"},
            )
        )

    return True, ev_rows, {
        "pair_count": len(pairs),
        "matched_event_count": len(ev_rows),
    }


def _eval_performance_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    duration_days: float,
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    min_days = params.get("min_duration_days")
    max_days = params.get("max_duration_days")
    min_events = params.get("min_events")
    max_events = params.get("max_events")
    ev_count = len(ordered)

    if min_days is not None and duration_days < float(min_days):
        return False, [], {}
    if max_days is not None and duration_days > float(max_days):
        return False, [], {}
    if min_events is not None and ev_count < int(min_events):
        return False, [], {}
    if max_events is not None and ev_count > int(max_events):
        return False, [], {}

    first_pos, first_ev = ordered[0]
    last_pos, last_ev = ordered[-1]
    note = f"Performance match: durasi {duration_days:.4f} hari ({ev_count} events)"
    ev_rows = [
        _build_evidence_row(case_id, first_pos, first_ev, note, resource_attr=default_resource_attr)
    ]
    if last_pos != first_pos:
        ev_rows.append(
            _build_evidence_row(
                case_id, last_pos, last_ev, note, resource_attr=default_resource_attr
            )
        )
    return True, ev_rows, {"matched_event_count": len(ev_rows)}


def _resolve_timeframe_original_tz(params: dict[str, Any]) -> bool:
    """
    Menentukan apakah perbandingan Timeframe memakai zona waktu asli event log.
    Jika parameter `use_original_timezone` tidak diisi secara eksplisit, batas waktu
    yang membawa offset eksplisit (mis. +00:00) memakai UTC demi kompatibilitas mundur,
    sedangkan batas lokal/naive memakai zona waktu asli.
    """
    if "use_original_timezone" in params and params["use_original_timezone"] is not None:
        return bool(params["use_original_timezone"])
    for key in ("start_time", "end_time"):
        bound = params.get(key)
        if bound is not None:
            parsed = _parse_raw_datetime(bound)
            if parsed.tzinfo is not None:
                return False
    return True


def _eval_timeframe_rule(
    case_id: str,
    ordered: list[tuple[int, Any]],
    params: dict[str, Any],
    default_resource_attr: str | None,
) -> tuple[bool, list[dict[str, Any]], dict[str, Any]]:
    start_bound = params.get("start_time")
    end_bound = params.get("end_time")
    mode = str(params.get("mode") or "intersecting").strip().lower()

    if start_bound is None and end_bound is None:
        return True, [], {}

    use_orig_tz = _resolve_timeframe_original_tz(params)
    start_dt = (
        _to_comparable_datetime(
            start_bound, use_original_timezone=use_orig_tz, is_end_bound=False
        )
        if start_bound is not None
        else None
    )
    end_dt = (
        _to_comparable_datetime(
            end_bound, use_original_timezone=use_orig_tz, is_end_bound=True
        )
        if end_bound is not None
        else None
    )

    first_pos, first_ev = ordered[0]
    last_pos, last_ev = ordered[-1]
    case_start = _to_comparable_datetime(
        get_event_timestamp(first_ev), use_original_timezone=use_orig_tz
    )
    case_end = _to_comparable_datetime(
        get_event_timestamp(last_ev), use_original_timezone=use_orig_tz
    )

    if mode == "contained":
        if start_dt is not None and case_start < start_dt:
            return False, [], {}
        if end_dt is not None and case_end > end_dt:
            return False, [], {}
    elif mode == "started_in":
        # Event pertama berada di dalam rentang [start_dt, end_dt]; semua event case dipertahankan
        if start_dt is not None and case_start < start_dt:
            return False, [], {}
        if end_dt is not None and case_start > end_dt:
            return False, [], {}
    elif mode == "finished_in":
        # Event terakhir berada di dalam rentang [start_dt, end_dt]; semua event case dipertahankan
        if start_dt is not None and case_end < start_dt:
            return False, [], {}
        if end_dt is not None and case_end > end_dt:
            return False, [], {}
    else:
        # Intersecting: rentang [case_start, case_end] beririsan dengan [start_dt, end_dt]
        if start_dt is not None and case_end < start_dt:
            return False, [], {}
        if end_dt is not None and case_start > end_dt:
            return False, [], {}

    tz_tag = "zona waktu asli" if use_orig_tz else "UTC"
    note = (
        f"Timeframe ({mode}, {tz_tag}): "
        f"{format_timestamp(get_event_timestamp(first_ev))} -> "
        f"{format_timestamp(get_event_timestamp(last_ev))}"
    )
    ev_pos, ev_obj = (last_pos, last_ev) if mode == "finished_in" else (first_pos, first_ev)
    return (
        True,
        [_build_evidence_row(case_id, ev_pos, ev_obj, note, resource_attr=default_resource_attr)],
        {"matched_event_count": 1},
    )


def describe_filter_rule(rule: FilterRule) -> str:
    """Membentuk teks deskripsi yang mudah dibaca untuk satu FilterRule."""
    if rule.get("label"):
        return str(rule["label"])

    rtype = rule["rule_type"]
    p = rule.get("params") or {}
    if rtype == "attribute":
        scope = str(p.get("scope") or "case").strip().lower()
        mode_raw = str(p.get("mode") or ("keep" if scope == "event" else "mandatory")).strip().lower()
        mtype = str(p.get("match_type") or "exact").strip().lower()
        op_lbl = {"startswith": "starts with", "contains": "contains"}.get(mtype, "in")
        if scope == "event":
            action = "Remove Events" if mode_raw in ("remove", "forbidden", "exclude") else "Keep Events"
            return f"Event Attribute ({action}): {p.get('attribute', 'concept:name')} {op_lbl} {p.get('values', [])}"
        mode_lbl = "Exclude" if mode_raw in ("forbidden", "remove", "exclude") else "Contains"
        return f"Attribute ({mode_lbl}): {p.get('attribute', 'concept:name')} {op_lbl} {p.get('values', [])}"
    if rtype == "case_attribute":
        attr = p.get("attribute", "")
        mode_raw = str(p.get("mode") or "range").strip().lower()
        if mode_raw in ("range", "range_exclude"):
            lo = p.get("min_value")
            hi = p.get("max_value")
            tag = "Exclude Range" if mode_raw == "range_exclude" else "Range"
            return f"Case Attribute ({tag}): {attr} ∈ [{lo if lo is not None else '-∞'}, {hi if hi is not None else '+∞'}]"
        mtype = str(p.get("match_type") or "exact").strip().lower()
        op_lbl = {"startswith": "starts with", "contains": "contains"}.get(mtype, "in")
        tag = "Exclude" if mode_raw in ("forbidden", "exclude", "remove") else "Keep"
        return f"Case Attribute ({tag}): {attr} {op_lbl} {p.get('values', [])}"
    if rtype == "endpoints":
        parts = []
        if p.get("start_activities"):
            parts.append(f"Start={p['start_activities']}")
        if p.get("end_activities"):
            parts.append(f"End={p['end_activities']}")
        return f"Endpoints ({p.get('mode', 'keep')}): {', '.join(parts)}"
    if rtype == "follower":
        rel = p.get("relation", "eventually")
        lc = f", lifecycle={p['lifecycle']}" if p.get("lifecycle") else ""
        res = f", resource={p['resource_constraint']}" if p.get("resource_constraint", "any") != "any" else ""
        min_occ = f", min={p.get('min_occurrences', 2)}x" if p.get("first_activity") == p.get("second_activity") else ""
        return f"Follower ({rel}): {p.get('first_activity')} → {p.get('second_activity')}{lc}{min_occ}{res}"
    if rtype == "performance":
        return (
            f"Performance: duration=[{p.get('min_duration_days')}, {p.get('max_duration_days')}] hari, "
            f"events=[{p.get('min_events')}, {p.get('max_events')}]"
        )
    if rtype == "timeframe":
        tz_lbl = "orig TZ" if _resolve_timeframe_original_tz(p) else "UTC"
        st = p.get("start_time") or "-∞"
        en = p.get("end_time") or "+∞"
        return f"Timeframe ({p.get('mode', 'intersecting')}, {tz_lbl}): {st} .. {en}"
    if rtype == "variation":
        return f"Variation: top_k={p.get('top_k_variants')}, case_ids={len(p.get('case_ids') or [])}"
    return f"Filter ({rtype})"


def _compute_variation_allowed_cases(
    working_traces: list[Any],
    params: dict[str, Any],
) -> set[str]:
    allowed: set[str] = set()
    explicit_cids = [str(c).strip() for c in (params.get("case_ids") or []) if str(c).strip()]
    if explicit_cids:
        allowed.update(explicit_cids)
    top_k = params.get("top_k_variants")
    selected_seqs = params.get("variant_sequences")
    if top_k is not None or selected_seqs:
        variants = extract_trace_variants(working_traces)
        if top_k is not None:
            for v in variants[: int(top_k)]:
                allowed.update(v["case_ids"])
        if selected_seqs:
            seq_set = {tuple(s) for s in selected_seqs}
            for v in variants:
                if v["activities"] in seq_set:
                    allowed.update(v["case_ids"])
    return allowed


def apply_filter_chain(
    base_event_log: Any,
    rules: list[FilterRule],
    *,
    result_code: str = "FILTER",
    default_resource_attr: str | None = None,
) -> tuple[EventLog, AnalysisResult]:
    """
    Menerapkan daftar FilterRule secara berantai (sequential pipeline / logical AND).

    - Filter Case-Level menjaga trace asli tetap UTUH tanpa menghapus event.
    - Filter Event-Level menyaring event di dalam trace ke objek Trace baru dan
      membuang trace yang menjadi kosong tanpa memutasi base_event_log.
    - Denominator persentase selalu merujuk pada total case unik pada base_event_log.
    """
    if base_event_log is None:
        raise ValueError("Objek base_event_log tidak boleh None.")

    # Kumpulkan trace unik non-kosong dari base_event_log
    seen_case_ids: set[str] = set()
    active_items: list[dict[str, Any]] = []
    for trace in base_event_log:
        if len(trace) == 0:
            continue
        raw_cid = get_trace_case_id(trace)
        if raw_cid is None or not str(raw_cid).strip():
            continue
        case_id = str(raw_cid).strip()
        if case_id in seen_case_ids:
            continue
        seen_case_ids.add(case_id)
        ordered = _ordered_events_with_pos(trace)
        dur = calculate_case_duration(trace)
        active_items.append(
            {
                "case_id": case_id,
                "original_trace": trace,
                "working_trace": trace,
                "ordered": ordered,
                "duration_days": float(dur) if dur is not None else 0.0,
                "evidence": [],
                "extra": {},
                "event_mutated": False,
            }
        )

    total_cases = len(active_items)

    # Jalankan setiap aturan filter secara berurutan pada trace yang masih lolos
    for rule in rules:
        rtype = rule["rule_type"]
        params = rule.get("params") or {}

        allowed_variation: set[str] | None = None
        if rtype == "variation":
            allowed_variation = _compute_variation_allowed_cases(
                [item["working_trace"] for item in active_items],
                params,
            )

        next_items: list[dict[str, Any]] = []
        for item in active_items:
            case_id = item["case_id"]
            working_trace = item["working_trace"]
            ordered = item["ordered"]
            dur_val = item["duration_days"]

            if rtype == "attribute" and str(params.get("scope") or "case").strip().lower() == "event":
                ok, new_trace, new_ordered, evs, meta, mutated = _eval_event_attribute_filter(
                    case_id, working_trace, ordered, params, default_resource_attr
                )
                if not ok or new_trace is None:
                    continue
                if mutated:
                    item["working_trace"] = new_trace
                    item["ordered"] = new_ordered
                    new_dur = calculate_case_duration(new_trace)
                    item["duration_days"] = float(new_dur) if new_dur is not None else 0.0
                    item["event_mutated"] = True
                    # Ganti indeks evidence lama karena posisi event dalam trace telah berubah
                    item["evidence"] = list(evs)
                else:
                    item["evidence"].extend(evs)
                item["extra"].update(meta)
                next_items.append(item)
                continue

            if rtype == "attribute":
                ok, evs, meta = _eval_attribute_rule(
                    case_id, ordered, params, default_resource_attr
                )
            elif rtype == "case_attribute":
                ok, evs, meta = _eval_case_attribute_rule(
                    case_id, working_trace, ordered, params, default_resource_attr
                )
            elif rtype == "endpoints":
                ok, evs, meta = _eval_endpoints_rule(
                    case_id, ordered, params, default_resource_attr
                )
            elif rtype == "follower":
                ok, evs, meta = _eval_follower_rule(
                    case_id, ordered, params, default_resource_attr
                )
            elif rtype == "performance":
                ok, evs, meta = _eval_performance_rule(
                    case_id, ordered, dur_val, params, default_resource_attr
                )
            elif rtype == "timeframe":
                ok, evs, meta = _eval_timeframe_rule(
                    case_id, ordered, params, default_resource_attr
                )
            elif rtype == "variation":
                ok = case_id in (allowed_variation or set())
                evs = (
                    [
                        _build_evidence_row(
                            case_id,
                            ordered[0][0],
                            ordered[0][1],
                            "Lolos Variation / Case ID filter",
                            resource_attr=default_resource_attr,
                        )
                    ]
                    if ok
                    else []
                )
                meta = {"matched_event_count": len(evs)}
            else:
                raise ValueError(f"Tipe filter tidak dikenal: {rtype}")

            if not ok:
                continue
            item["evidence"].extend(evs)
            item["extra"].update(meta)
            next_items.append(item)

        active_items = next_items

    filtered_log = EventLog(
        attributes=dict(getattr(base_event_log, "attributes", {}) or {})
    )
    case_ids: list[str] = []
    durations: list[float] = []
    per_case: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    total_events_after = 0

    for item in active_items:
        final_trace = (
            item["working_trace"] if item["event_mutated"] else item["original_trace"]
        )
        ordered = item["ordered"]
        dur_val = item["duration_days"]
        case_id = item["case_id"]
        case_evidence = item["evidence"]

        filtered_log.append(final_trace)
        case_ids.append(case_id)
        durations.append(dur_val)
        evidence.extend(case_evidence)
        total_events_after += len(ordered)

        first_ev = ordered[0][1]
        last_ev = ordered[-1][1]
        pc_entry: dict[str, Any] = {
            "case_id": case_id,
            "event_count": len(ordered),
            "start_time": format_timestamp(get_event_timestamp(first_ev)),
            "end_time": format_timestamp(get_event_timestamp(last_ev)),
            "cycle_time_days": dur_val,
            "duration_days": dur_val,
            "last_activity": _clean_text(last_ev.get("concept:name")),
            "matched_event_count": len(case_evidence),
        }
        pc_entry.update(item["extra"])
        per_case.append(pc_entry)

    matched_cases = len(case_ids)
    mean_days = sum(durations) / len(durations) if durations else 0.0
    percentage = (matched_cases / total_cases) * 100.0 if total_cases > 0 else 0.0
    rule_desc = (
        " AND ".join(describe_filter_rule(r) for r in rules)
        if rules
        else "Full Event Log (tanpa filter aktif)"
    )

    analysis_result = create_analysis_result(
        exercise_code=result_code,
        rule_description=rule_desc,
        summary={
            "case_count": matched_cases,
            "total_cases": total_cases,
            "total_events": total_events_after,
            "denominator": total_cases,
            "percentage": percentage,
            "mean_cycle_time_days": mean_days,
            "unit": "days",
            "active_rule_count": len(rules),
        },
        case_ids=case_ids,
        evidence=evidence,
        per_case=per_case,
    )

    return filtered_log, analysis_result
