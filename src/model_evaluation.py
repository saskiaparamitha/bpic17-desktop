"""
Modul evaluasi Soundness (F11) & Kualitas Model (F12) menggunakan PM4Py.

Tanggung jawab Anggota 5 (Tahap 2):
- Menerima objek `net`, `im`, `fm` beserta metadata dari `DiscoveryResult`
  (Alpha Miner maupun Inductive Miner) tanpa menjalankan ulang discovery.
- Mengevaluasi menggunakan event log aktif yang sama dengan saat discovery:
  1. Soundness   : `pm4py.check_soundness(net, im, fm)` (menangani tuple bool + diagnostik)
  2. Fitness     : `pm4py.fitness_token_based_replay(log, net, im, fm)` -> `log_fitness`
  3. Precision   : `pm4py.precision_token_based_replay(log, net, im, fm)`
  4. Generalization : `pm4py.generalization_tbr(log, net, im, fm)`
  5. Simplicity  : `pm4py.simplicity_petri_net(net, im, fm)`
- Jika salah satu pemeriksaan/metrik gagal, menampilkan `"N/A"` beserta alasan
  kegagalan (tidak pernah mengganti nilai gagal dengan `0`).
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import shutil
import tempfile
import time
import warnings
from pathlib import Path
from typing import Any, Mapping

import pandas as pd
import pm4py

from src.alpha_miner import run_alpha_miner
from src.contracts import (
    DiscoveryResult,
    MetricOutcome,
    ModelEvaluationResult,
    create_model_evaluation_result,
)
from src.data_loader import load_xes
from src.inductive_miner import run_inductive_miner, summarize_petri_net
from src.preprocessing import prepare_event_log

_GZIP_MAGIC = b"\x1f\x8b"


class EvaluationError(Exception):
    """Kegagalan fatal sebelum evaluasi dapat dijalankan (mis. log/model tidak tersedia)."""


def _na_outcome(reason: str, details: dict[str, Any] | None = None) -> MetricOutcome:
    """Membentuk keluaran standar N/A dengan alasan kegagalan eksplisit."""
    return {
        "status": "N/A",
        "value": None,
        "display": "N/A",
        "error_reason": str(reason).strip() or "Evaluasi gagal tanpa pesan detail.",
        "details": dict(details or {}),
    }


def _extract_finite_float(raw: Any, metric_name: str) -> float:
    """Memastikan hasil metrik numerik adalah float terhingga (bukan NaN/Inf/None)."""
    if raw is None or isinstance(raw, bool):
        raise ValueError(f"Nilai {metric_name} tidak tersedia ({raw}).")
    val = float(raw)
    if math.isnan(val) or math.isinf(val):
        raise ValueError(f"Nilai {metric_name} tidak terdefinisi ({raw}).")
    return val


def _extract_diagnostic_messages(diag: Any) -> list[str]:
    """Menarik daftar pesan diagnostik yang bersih dari dict keluaran check_soundness."""
    if not isinstance(diag, Mapping):
        return []
    messages: list[str] = []
    for key, val in diag.items():
        key_name = str(getattr(key, "value", key)).strip().lower()
        if key_name == "diagnostic_messages" and isinstance(val, (list, tuple)):
            messages.extend(str(item) for item in val if str(item).strip())
        elif key_name == "dead_tasks" and isinstance(val, (list, tuple, set)) and len(val) > 0:
            messages.append(f"Dead tasks terdeteksi ({len(val)}): {', '.join(str(x) for x in list(val)[:5])}")
        elif (
            key_name == "uncovered_places_s_component"
            and isinstance(val, (list, tuple, set))
            and len(val) > 0
        ):
            messages.append(f"Uncovered places (S-component): {len(val)}")
    return messages


def evaluate_soundness(net: Any, im: Any, fm: Any) -> MetricOutcome:
    """
    Menjalankan `pm4py.check_soundness(net, im, fm)` dengan penanganan tepat
    terhadap pasangan `(bool, diagnostics)` maupun kegagalan.
    """
    if net is None:
        return _na_outcome("Objek Petri net tidak tersedia (None).")
    if im is None or fm is None:
        return _na_outcome("Initial marking (im) atau final marking (fm) tidak tersedia.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=Warning)
            raw = pm4py.check_soundness(net, im, fm)

        if isinstance(raw, tuple):
            if len(raw) == 0:
                raise ValueError("check_soundness mengembalikan tuple kosong.")
            raw_bool = raw[0]
            if not isinstance(raw_bool, bool):
                raise ValueError(
                    f"Elemen status check_soundness bukan boolean: {type(raw_bool).__name__}"
                )
            is_sound = raw_bool
            diag_dict = raw[1] if len(raw) > 1 else {}
        elif isinstance(raw, bool):
            is_sound = raw
            diag_dict = {}
        else:
            raise ValueError(
                f"Tipe keluaran check_soundness tidak dikenali: {type(raw).__name__}"
            )

        messages = _extract_diagnostic_messages(diag_dict)
        status = "Sound" if is_sound else "Not Sound"
        return {
            "status": status,
            "value": is_sound,
            "display": status,
            "error_reason": None,
            "details": {"diagnostic_messages": messages},
        }
    except Exception as error:
        return _na_outcome(f"Pemeriksaan soundness gagal: {error}")


def evaluate_fitness(event_log: Any, net: Any, im: Any, fm: Any) -> MetricOutcome:
    """Menjalankan `pm4py.fitness_token_based_replay` dan mengambil `log_fitness`."""
    if event_log is None or len(event_log) == 0:
        return _na_outcome("Event log kosong atau belum dimuat.")
    if net is None or im is None or fm is None:
        return _na_outcome("Model Petri net / marking tidak lengkap untuk replay fitness.")

    try:
        res = pm4py.fitness_token_based_replay(event_log, net, im, fm)
        if isinstance(res, Mapping):
            raw_val = res.get("log_fitness")
            extra = {
                k: float(v)
                for k, v in res.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            }
        else:
            raw_val = res
            extra = {}

        score = _extract_finite_float(raw_val, "log_fitness")
        return {
            "status": "OK",
            "value": score,
            "display": f"{score:.4f}",
            "error_reason": None,
            "details": extra,
        }
    except Exception as error:
        return _na_outcome(f"Fitness (token-based replay) gagal: {error}")


def evaluate_precision(event_log: Any, net: Any, im: Any, fm: Any) -> MetricOutcome:
    """Menjalankan `pm4py.precision_token_based_replay`."""
    if event_log is None or len(event_log) == 0:
        return _na_outcome("Event log kosong atau belum dimuat.")
    if net is None or im is None or fm is None:
        return _na_outcome("Model Petri net / marking tidak lengkap untuk evaluasi precision.")

    try:
        raw = pm4py.precision_token_based_replay(event_log, net, im, fm)
        score = _extract_finite_float(raw, "precision")
        return {
            "status": "OK",
            "value": score,
            "display": f"{score:.4f}",
            "error_reason": None,
            "details": {},
        }
    except Exception as error:
        return _na_outcome(f"Precision (token-based replay) gagal: {error}")


def evaluate_generalization(event_log: Any, net: Any, im: Any, fm: Any) -> MetricOutcome:
    """Menjalankan `pm4py.generalization_tbr`."""
    if event_log is None or len(event_log) == 0:
        return _na_outcome("Event log kosong atau belum dimuat.")
    if net is None or im is None or fm is None:
        return _na_outcome("Model Petri net / marking tidak lengkap untuk evaluasi generalization.")

    try:
        raw = pm4py.generalization_tbr(event_log, net, im, fm)
        score = _extract_finite_float(raw, "generalization")
        return {
            "status": "OK",
            "value": score,
            "display": f"{score:.4f}",
            "error_reason": None,
            "details": {},
        }
    except Exception as error:
        return _na_outcome(f"Generalization (TBR) gagal: {error}")


def evaluate_simplicity(net: Any, im: Any, fm: Any) -> MetricOutcome:
    """Menjalankan `pm4py.simplicity_petri_net`."""
    if net is None:
        return _na_outcome("Objek Petri net tidak tersedia (None).")

    try:
        raw = pm4py.simplicity_petri_net(net, im, fm)
        score = _extract_finite_float(raw, "simplicity")
        return {
            "status": "OK",
            "value": score,
            "display": f"{score:.4f}",
            "error_reason": None,
            "details": {},
        }
    except Exception as error:
        return _na_outcome(f"Simplicity gagal dihitung: {error}")


def evaluate_discovery_result(
    discovery_result: DiscoveryResult,
    event_log: Any,
) -> ModelEvaluationResult:
    """
    Mengevaluasi satu hasil discovery (`net`, `im`, `fm`, metadata) terhadap `event_log`
    aktif yang sama. Setiap dimensi diukur independen agar kegagalan satu metrik
    menghasilkan `N/A` + alasan tanpa menggagalkan metrik lainnya.
    """
    if not isinstance(discovery_result, Mapping):
        raise EvaluationError("Objek hasil discovery tidak valid.")
    if event_log is None:
        raise EvaluationError("Event log aktif belum dimuat.")

    try:
        log_cases = len(event_log)
    except TypeError as error:
        raise EvaluationError(f"Format event log tidak valid: {error}") from error
    if log_cases == 0:
        raise EvaluationError("Event log aktif kosong: tidak ada case untuk dievaluasi.")

    net = discovery_result.get("net")
    im = discovery_result.get("im")
    fm = discovery_result.get("fm")
    if net is None:
        raise EvaluationError(
            f"Model Petri net untuk '{discovery_result.get('algorithm', 'Unknown')}' bernilai None."
        )

    start = time.perf_counter()
    soundness = evaluate_soundness(net, im, fm)
    fitness = evaluate_fitness(event_log, net, im, fm)
    precision = evaluate_precision(event_log, net, im, fm)
    generalization = evaluate_generalization(event_log, net, im, fm)
    simplicity = evaluate_simplicity(net, im, fm)
    eval_seconds = time.perf_counter() - start

    try:
        pn_summary = summarize_petri_net(net, im, fm)
    except Exception:
        pn_summary = {}

    num_cases = int(discovery_result.get("num_cases") or log_cases)
    num_events = int(
        discovery_result.get("num_events") or sum(len(trace) for trace in event_log)
    )

    return create_model_evaluation_result(
        algorithm=str(discovery_result.get("algorithm") or "Petri Net"),
        parameters=dict(discovery_result.get("parameters") or {}),
        num_cases=num_cases,
        num_events=num_events,
        pm4py_version=str(
            discovery_result.get("pm4py_version") or getattr(pm4py, "__version__", "unknown")
        ),
        discovery_seconds=float(discovery_result.get("discovery_seconds") or 0.0),
        evaluation_seconds=eval_seconds,
        is_subset=bool(discovery_result.get("is_subset", False)),
        subset_note=discovery_result.get("subset_note"),
        soundness=soundness,
        fitness=fitness,
        precision=precision,
        generalization=generalization,
        simplicity=simplicity,
        petri_net_summary=pn_summary,
    )


def evaluate_all_models(
    discovery_results: Mapping[str, DiscoveryResult],
    event_log: Any,
) -> dict[str, ModelEvaluationResult]:
    """Mengevaluasi seluruh model discovery yang tersedia pada event log aktif."""
    if not discovery_results:
        raise EvaluationError("Belum ada hasil discovery untuk dievaluasi.")
    return {
        label: evaluate_discovery_result(res, event_log)
        for label, res in discovery_results.items()
    }


def build_interpretation_notes(
    evaluations: Mapping[str, ModelEvaluationResult],
) -> list[str]:
    """
    Menyusun ringkasan interpretasi objektif dari hasil evaluasi aktual yang diamati
    (soundness, trade-off fitness vs precision, generalization, simplicity, serta N/A).
    """
    if not evaluations:
        return ["Belum ada model yang dievaluasi."]

    notes: list[str] = []
    for label, ev in evaluations.items():
        s_disp = ev["soundness"]["display"]
        f_disp = ev["fitness"]["display"]
        p_disp = ev["precision"]["display"]
        g_disp = ev["generalization"]["display"]
        sim_disp = ev["simplicity"]["display"]
        notes.append(
            f"• {label}: Soundness={s_disp}, Fitness={f_disp}, Precision={p_disp}, "
            f"Generalization={g_disp}, Simplicity={sim_disp} "
            f"(waktu discovery {ev['discovery_seconds']:.4f}s, evaluasi {ev['evaluation_seconds']:.4f}s)."
        )

        failed = [
            (name, ev[key]["error_reason"])
            for key, name in (
                ("soundness", "Soundness"),
                ("fitness", "Fitness"),
                ("precision", "Precision"),
                ("generalization", "Generalization"),
                ("simplicity", "Simplicity"),
            )
            if ev[key]["status"] == "N/A"
        ]
        for metric_name, reason in failed:
            notes.append(f"  ↳ {label} [{metric_name} = N/A]: {reason}")

    # Catatan perbandingan jika ada >= 2 model dengan metrik numerik yang berhasil
    if len(evaluations) >= 2:
        sound_models = [lbl for lbl, ev in evaluations.items() if ev["soundness"]["value"] is True]
        unsound_models = [lbl for lbl, ev in evaluations.items() if ev["soundness"]["value"] is False]
        if sound_models and unsound_models:
            notes.append(
                f"• Soundness: {', '.join(sound_models)} memenuhi sifat Sound (workflow net bebas deadlock/dead tasks), "
                f"sedangkan {', '.join(unsound_models)} berstatus Not Sound."
            )

        for key, title in (
            ("fitness", "Fitness"),
            ("precision", "Precision"),
            ("generalization", "Generalization"),
            ("simplicity", "Simplicity"),
        ):
            scored = [
                (lbl, float(ev[key]["value"]))
                for lbl, ev in evaluations.items()
                if isinstance(ev[key].get("value"), (int, float))
                and not isinstance(ev[key].get("value"), bool)
            ]
            if len(scored) >= 2:
                best_lbl, best_val = max(scored, key=lambda x: x[1])
                notes.append(f"• {title} tertinggi pada dataset aktif: {best_lbl} ({best_val:.4f}).")

    return notes


def build_evaluation_rows(
    evaluations: Mapping[str, ModelEvaluationResult],
) -> list[dict[str, Any]]:
    """Menyusun baris tabel ringkasan evaluasi siap ekspor CSV."""
    rows: list[dict[str, Any]] = []
    for label, ev in evaluations.items():
        failed_reasons = [
            f"{name}: {ev[key]['error_reason']}"
            for key, name in (
                ("soundness", "Soundness"),
                ("fitness", "Fitness"),
                ("precision", "Precision"),
                ("generalization", "Generalization"),
                ("simplicity", "Simplicity"),
            )
            if ev[key]["status"] == "N/A" and ev[key].get("error_reason")
        ]
        rows.append(
            {
                "model_label": label,
                "algorithm": ev["algorithm"],
                "parameters": json.dumps(ev["parameters"], ensure_ascii=False),
                "num_cases": ev["num_cases"],
                "num_events": ev["num_events"],
                "scope": ev["subset_note"] if ev["is_subset"] else "Full Log",
                "pm4py_version": ev["pm4py_version"],
                "discovery_seconds": round(ev["discovery_seconds"], 6),
                "evaluation_seconds": round(ev["evaluation_seconds"], 6),
                "soundness": ev["soundness"]["display"],
                "fitness": ev["fitness"]["display"],
                "precision": ev["precision"]["display"],
                "generalization": ev["generalization"]["display"],
                "simplicity": ev["simplicity"]["display"],
                "soundness_diagnostics": " | ".join(
                    ev["soundness"].get("details", {}).get("diagnostic_messages", [])
                ),
                "na_reasons": " | ".join(failed_reasons),
            }
        )
    return rows


def export_evaluation_csv(
    evaluations: Mapping[str, ModelEvaluationResult],
    output_path: str | Path,
) -> Path:
    """Mengekspor ringkasan evaluasi soundness & metrik kualitas ke berkas CSV UTF-8-SIG."""
    if not evaluations:
        raise EvaluationError("Belum ada hasil evaluasi untuk diekspor.")
    dest = Path(output_path)
    rows = build_evaluation_rows(evaluations)
    frame = pd.DataFrame(rows)
    dest.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(dest, index=False, encoding="utf-8-sig", lineterminator="\n")
    return dest


def _load_xes_for_cli(xes_path: str | Path) -> dict[str, Any]:
    path = Path(xes_path)
    if not path.is_file():
        raise FileNotFoundError(f"File XES tidak ditemukan: {path}")
    with path.open("rb") as fh:
        is_gzip = fh.read(2) == _GZIP_MAGIC
    if is_gzip:
        with tempfile.TemporaryDirectory(prefix="eval_cli_") as tmp_dir:
            extracted = Path(tmp_dir) / "extracted.xes"
            with gzip.open(path, "rb") as gz_in, extracted.open("wb") as raw_out:
                shutil.copyfileobj(gz_in, raw_out)
            loaded = load_xes(extracted)
            loaded["file_name"] = path.name
            loaded["file_path"] = str(path.resolve())
            return loaded
    return load_xes(path)


def _main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluasi Soundness (F11) & Kualitas Model (F12) untuk Alpha & Inductive Miner."
    )
    parser.add_argument("xes_path", help="Path menuju berkas .xes / .xes.gz")
    parser.add_argument("--subset", type=int, default=None, help="Batas subset case (opsional)")
    parser.add_argument("--json", action="store_true", help="Cetak hasil dalam format JSON")
    args = parser.parse_args()

    loaded = _load_xes_for_cli(args.xes_path)
    prep = prepare_event_log(loaded, subset_case_limit=args.subset)
    log = prep["event_log"]
    alpha_res = run_alpha_miner(
        log, is_subset=prep["is_subset"], subset_note=prep["subset_note"]
    )
    inductive_res = run_inductive_miner(
        log, noise_threshold=0.0, is_subset=prep["is_subset"], subset_note=prep["subset_note"]
    )
    evals = evaluate_all_models(
        {"Alpha Miner": alpha_res, "Inductive Miner": inductive_res},
        log,
    )

    if args.json:
        print(json.dumps(build_evaluation_rows(evals), indent=2, ensure_ascii=False))
        return

    print("=" * 88)
    print(f"EVALUASI SOUNDNESS & KUALITAS MODEL | File: {prep['file_name']}")
    print(f"Data: {prep['total_cases']:,} cases, {prep['total_events']:,} events | PM4Py: {alpha_res['pm4py_version']}")
    print("=" * 88)
    for note in build_interpretation_notes(evals):
        print(note)


if __name__ == "__main__":
    _main()
