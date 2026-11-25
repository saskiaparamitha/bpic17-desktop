"""
Modul analisis Exercise 11.7 (A-E) & perhitungan cycle time (Fitur F03).

Tanggung jawab Anggota 2:
- 11.7 A: Jumlah keseluruhan case unik pada event log aktif.
- 11.7 B: Rata-rata (mean) cycle time seluruh case dalam satuan hari.
- 11.7 C: Successful cases (contains minimal satu event O_Accepted) & mean cycle time.
- 11.7 D: Unsuccessful cases (contains minimal satu event O_Refused) & mean cycle time.
- 11.7 E: Canceled cases (event terakhir dalam trace adalah O_Cancelled) & mean cycle time.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from typing import Any

from src.contracts import AnalysisResult, create_analysis_result
from src.data_loader import get_trace_case_id, load_xes
from src.overview import calculate_case_duration, get_event_timestamp

ACTIVITY_ACCEPTED = "O_Accepted"
ACTIVITY_REFUSED = "O_Refused"
ACTIVITY_CANCELLED = "O_Cancelled"


@dataclass(frozen=True)
class _CaseRecord:
    """Representasi ringkas satu trace utuh untuk evaluasi cepat level case."""

    case_id: str
    event_count: int
    start_time_iso: str
    end_time_iso: str
    cycle_time_days: float
    last_activity: str
    ordered_events: list[tuple[int, Any]]


def _format_timestamp(timestamp: Any) -> str:
    """Mengubah objek timestamp menjadi string ISO-8601 yang konsisten."""
    if hasattr(timestamp, "isoformat"):
        return timestamp.isoformat()
    return str(timestamp)


def _order_trace_events(trace: Any) -> list[tuple[int, Any]]:
    """
    Mengurutkan event dalam trace secara stabil berdasarkan (time:timestamp, original_index).

    - Jika timestamp berbeda, urutan mengikuti kronologi waktu sebenarnya.
    - Jika terdapat timestamp yang identik persis, Python stable sort (Timsort)
      mempertahankan urutan kemunculan asli event di dalam berkas XES.
    Mengembalikan daftar pasangan (posisi_urut_1_based, event).
    """
    indexed = list(enumerate(trace))
    sorted_pairs = sorted(
        indexed,
        key=lambda item: (get_event_timestamp(item[1]), item[0]),
    )
    return [(seq_idx + 1, event) for seq_idx, (_, event) in enumerate(sorted_pairs)]


def _extract_case_records(event_log: Any) -> list[_CaseRecord]:
    """
    Mengekstrak metadata level case dari event_log dalam satu lintasan
    tanpa memodifikasi atau menghapus event apa pun dari trace asli.
    """
    if event_log is None:
        raise ValueError("Objek event_log tidak boleh bernilai None.")

    records: list[_CaseRecord] = []
    seen_case_ids: set[str] = set()

    for trace in event_log:
        if len(trace) == 0:
            continue

        raw_case_id = get_trace_case_id(trace)
        if raw_case_id is None:
            raise ValueError("Ditemukan trace tanpa atribut Case ID.")

        case_id = str(raw_case_id).strip()
        if case_id in seen_case_ids:
            # Perhitungan agregat wajib pada level case unik (1 case dihitung 1 kali)
            continue
        seen_case_ids.add(case_id)

        # Durasi selalu dihitung dari trace asli secara utuh (event akhir - event awal)
        duration_days = calculate_case_duration(trace)
        if duration_days is None:
            continue

        ordered_events = _order_trace_events(trace)
        first_event = ordered_events[0][1]
        last_event = ordered_events[-1][1]

        start_ts = get_event_timestamp(first_event)
        end_ts = get_event_timestamp(last_event)
        last_activity = str(last_event.get("concept:name", ""))

        records.append(
            _CaseRecord(
                case_id=case_id,
                event_count=len(ordered_events),
                start_time_iso=_format_timestamp(start_ts),
                end_time_iso=_format_timestamp(end_ts),
                cycle_time_days=float(duration_days),
                last_activity=last_activity,
                ordered_events=ordered_events,
            )
        )

    return records


def _build_evidence_entry(
    case_id: str,
    event_index: int,
    event: Any,
    evidence_note: str,
) -> dict[str, Any]:
    """Membentuk satu baris bukti event sesuai atribut standar XES/PM4Py."""
    timestamp_iso = _format_timestamp(get_event_timestamp(event))
    activity = str(event.get("concept:name", ""))
    lifecycle = event.get("lifecycle:transition")
    resource = event.get("org:resource")

    return {
        "case_id": case_id,
        "event_index": event_index,
        "concept:name": activity,
        "activity": activity,
        "time:timestamp": timestamp_iso,
        "timestamp": timestamp_iso,
        "lifecycle:transition": lifecycle,
        "org:resource": resource,
        "evidence_note": evidence_note,
    }


def _build_per_case_entry(
    record: _CaseRecord,
    matched_event_count: int,
) -> dict[str, Any]:
    """Membentuk ringkasan metrik dan durasi utuh untuk satu case terpilih."""
    return {
        "case_id": record.case_id,
        "event_count": record.event_count,
        "start_time": record.start_time_iso,
        "end_time": record.end_time_iso,
        "cycle_time_days": record.cycle_time_days,
        "duration_days": record.cycle_time_days,
        "matched_event_count": matched_event_count,
        "last_activity": record.last_activity,
    }


def _build_summary(
    case_count: int,
    total_cases: int,
    durations: list[float],
) -> dict[str, Any]:
    """Menyusun dictionary summary standar untuk AnalysisResult."""
    mean_cycle_time = (
        sum(durations) / len(durations) if durations else 0.0
    )
    percentage = (
        (case_count / total_cases) * 100.0 if total_cases > 0 else 0.0
    )
    return {
        "case_count": case_count,
        "total_cases": total_cases,
        "percentage": percentage,
        "mean_cycle_time_days": mean_cycle_time,
        "unit": "days",
    }


def _analyze_117_a_from_records(records: list[_CaseRecord]) -> AnalysisResult:
    case_ids = [rec.case_id for rec in records]
    durations = [rec.cycle_time_days for rec in records]
    per_case = [_build_per_case_entry(rec, rec.event_count) for rec in records]
    evidence = [
        _build_evidence_entry(
            rec.case_id,
            rec.ordered_events[0][0],
            rec.ordered_events[0][1],
            "Event awal pembentuk case unik",
        )
        for rec in records
    ]

    return create_analysis_result(
        exercise_code="11.7A",
        rule_description=(
            "Menghitung jumlah keseluruhan case unik (unique trace) "
            "yang direpresentasikan pada event log aktif."
        ),
        summary=_build_summary(len(case_ids), len(records), durations),
        case_ids=case_ids,
        evidence=evidence,
        per_case=per_case,
    )


def _analyze_117_b_from_records(records: list[_CaseRecord]) -> AnalysisResult:
    case_ids = [rec.case_id for rec in records]
    durations = [rec.cycle_time_days for rec in records]
    per_case: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []

    for rec in records:
        first_idx, first_ev = rec.ordered_events[0]
        if rec.event_count == 1:
            per_case.append(_build_per_case_entry(rec, 1))
            evidence.append(
                _build_evidence_entry(
                    rec.case_id,
                    first_idx,
                    first_ev,
                    "Event tunggal trace (cycle time 0.0 hari)",
                )
            )
        else:
            last_idx, last_ev = rec.ordered_events[-1]
            per_case.append(_build_per_case_entry(rec, 2))
            evidence.append(
                _build_evidence_entry(
                    rec.case_id,
                    first_idx,
                    first_ev,
                    "Event paling awal trace (batas mulai cycle time)",
                )
            )
            evidence.append(
                _build_evidence_entry(
                    rec.case_id,
                    last_idx,
                    last_ev,
                    "Event paling akhir trace (batas selesai cycle time)",
                )
            )

    return create_analysis_result(
        exercise_code="11.7B",
        rule_description=(
            "Menghitung rata-rata (mean) cycle time seluruh case dalam satuan hari "
            "(selisih timestamp event terakhir dikurangi event pertama pada trace utuh)."
        ),
        summary=_build_summary(len(case_ids), len(records), durations),
        case_ids=case_ids,
        evidence=evidence,
        per_case=per_case,
    )


def _analyze_contains_from_records(
    records: list[_CaseRecord],
    exercise_code: str,
    target_activity: str,
    category_label: str,
) -> AnalysisResult:
    case_ids: list[str] = []
    durations: list[float] = []
    per_case: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []

    for rec in records:
        matched_events = [
            (seq_idx, ev)
            for seq_idx, ev in rec.ordered_events
            if ev.get("concept:name") == target_activity
        ]
        if not matched_events:
            continue

        # Satu case hanya dihitung satu kali meskipun event pemicu muncul berkali-kali
        case_ids.append(rec.case_id)
        durations.append(rec.cycle_time_days)
        per_case.append(_build_per_case_entry(rec, len(matched_events)))

        for seq_idx, ev in matched_events:
            evidence.append(
                _build_evidence_entry(
                    rec.case_id,
                    seq_idx,
                    ev,
                    f"Contains event {target_activity}",
                )
            )

    return create_analysis_result(
        exercise_code=exercise_code,
        rule_description=(
            f"{category_label}: memilih case yang memuat minimal satu event "
            f"'{target_activity}' (contains filter pada level case), lalu menghitung "
            f"jumlah case unik dan rata-rata cycle time dari trace utuh (dalam hari)."
        ),
        summary=_build_summary(len(case_ids), len(records), durations),
        case_ids=case_ids,
        evidence=evidence,
        per_case=per_case,
    )


def _analyze_117_e_from_records(records: list[_CaseRecord]) -> AnalysisResult:
    case_ids: list[str] = []
    durations: list[float] = []
    per_case: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []

    for rec in records:
        last_seq_idx, last_event = rec.ordered_events[-1]
        if last_event.get("concept:name") != ACTIVITY_CANCELLED:
            continue

        case_ids.append(rec.case_id)
        durations.append(rec.cycle_time_days)
        per_case.append(_build_per_case_entry(rec, 1))
        evidence.append(
            _build_evidence_entry(
                rec.case_id,
                last_seq_idx,
                last_event,
                f"Endpoint (event terakhir dalam trace) adalah {ACTIVITY_CANCELLED}",
            )
        )

    return create_analysis_result(
        exercise_code="11.7E",
        rule_description=(
            "Canceled Cases: memilih case yang event paling akhir (terakhir) dalam "
            "urutan trace-nya adalah 'O_Cancelled' (endpoint filter; jika masih ada "
            "event lain setelah O_Cancelled maka tidak dianggap canceled), lalu "
            "menghitung jumlah case unik dan rata-rata cycle time dari trace utuh (dalam hari)."
        ),
        summary=_build_summary(len(case_ids), len(records), durations),
        case_ids=case_ids,
        evidence=evidence,
        per_case=per_case,
    )


def analyze_117_a(event_log: Any) -> AnalysisResult:
    """Exercise 11.7 A: Menghitung jumlah keseluruhan case unik pada log aktif."""
    records = _extract_case_records(event_log)
    return _analyze_117_a_from_records(records)


def analyze_117_b(event_log: Any) -> AnalysisResult:
    """Exercise 11.7 B: Menghitung rata-rata cycle time seluruh case (hari)."""
    records = _extract_case_records(event_log)
    return _analyze_117_b_from_records(records)


def analyze_117_c(event_log: Any) -> AnalysisResult:
    """Exercise 11.7 C: Successful cases (contains minimal satu O_Accepted) & mean cycle time."""
    records = _extract_case_records(event_log)
    return _analyze_contains_from_records(
        records,
        exercise_code="11.7C",
        target_activity=ACTIVITY_ACCEPTED,
        category_label="Successful Cases",
    )


def analyze_117_d(event_log: Any) -> AnalysisResult:
    """Exercise 11.7 D: Unsuccessful cases (contains minimal satu O_Refused) & mean cycle time."""
    records = _extract_case_records(event_log)
    return _analyze_contains_from_records(
        records,
        exercise_code="11.7D",
        target_activity=ACTIVITY_REFUSED,
        category_label="Unsuccessful Cases",
    )


def analyze_117_e(event_log: Any) -> AnalysisResult:
    """Exercise 11.7 E: Canceled cases (event terakhir adalah O_Cancelled) & mean cycle time."""
    records = _extract_case_records(event_log)
    return _analyze_117_e_from_records(records)


def run_all_117(event_log: Any) -> dict[str, AnalysisResult]:
    """
    Menjalankan seluruh sub-soal Exercise 11.7 (A-E) secara efisien dalam satu lintasan
    ekstraksi trace untuk digunakan oleh GUI worker maupun pengujian integrasi.
    """
    records = _extract_case_records(event_log)
    return {
        "11.7A": _analyze_117_a_from_records(records),
        "11.7B": _analyze_117_b_from_records(records),
        "11.7C": _analyze_contains_from_records(
            records,
            exercise_code="11.7C",
            target_activity=ACTIVITY_ACCEPTED,
            category_label="Successful Cases",
        ),
        "11.7D": _analyze_contains_from_records(
            records,
            exercise_code="11.7D",
            target_activity=ACTIVITY_REFUSED,
            category_label="Unsuccessful Cases",
        ),
        "11.7E": _analyze_117_e_from_records(records),
    }


def _main() -> None:
    parser = argparse.ArgumentParser(
        description="Verifikasi mandiri Exercise 11.7 (A-E) pada berkas XES."
    )
    parser.add_argument(
        "xes_path",
        help="Path menuju berkas event log .xes (misal: 'data/BPI Challenge 2017.xes')",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Tampilkan ringkasan verifikasi dalam format JSON.",
    )
    args = parser.parse_args()

    loaded = load_xes(args.xes_path)
    results = run_all_117(loaded["event_log"])

    verification_rows: list[dict[str, Any]] = []
    for code, res in results.items():
        summary = res["summary"]
        case_count = summary["case_count"]
        mean_days = summary["mean_cycle_time_days"]
        count_matches_ids = len(res["case_ids"]) == case_count
        sample_per_case = res["per_case"][:2]

        verification_rows.append(
            {
                "exercise_code": res["exercise_code"],
                "rule_description": res["rule_description"],
                "case_count": case_count,
                "total_cases": summary["total_cases"],
                "percentage": round(summary["percentage"], 2),
                "mean_cycle_time_days": round(mean_days, 4),
                "mean_cycle_time_days_1dec": round(mean_days, 1),
                "len_case_ids_equals_case_count": count_matches_ids,
                "evidence_count": len(res["evidence"]),
                "sample_per_case": sample_per_case,
            }
        )

    if args.json:
        print(json.dumps(verification_rows, indent=2, ensure_ascii=False))
        return

    print("=" * 88)
    print(f"VERIFIKASI EXERCISE 11.7 (A-E) | File: {loaded['file_name']}")
    print(
        f"Total Cases: {loaded['total_cases']:,} | Total Events: {loaded['total_events']:,}"
    )
    print("=" * 88)
    print(
        f"{'Kode':<8} | {'Case Count':>12} | {'Mean Cycle Time (hari)':>24} | {'len(case_ids)==count':>22}"
    )
    print("-" * 88)
    for row in verification_rows:
        print(
            f"{row['exercise_code']:<8} | "
            f"{row['case_count']:>12,} | "
            f"{row['mean_cycle_time_days']:>15.4f} (~{row['mean_cycle_time_days_1dec']:>4.1f}) | "
            f"{str(row['len_case_ids_equals_case_count']):>22}"
        )
    print("=" * 88)

    print("\nDetail Aturan & Sampel Durasi per Case:")
    for row in verification_rows:
        print(f"\n[{row['exercise_code']}] {row['rule_description']}")
        for sample in row["sample_per_case"]:
            print(
                f"  - Case {sample['case_id']}: "
                f"{sample['cycle_time_days']:.4f} hari "
                f"({sample['event_count']} event, last={sample['last_activity']})"
            )


if __name__ == "__main__":
    _main()
