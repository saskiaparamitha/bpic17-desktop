"""
Process discovery menggunakan Inductive Miner (PM4Py, noise_threshold = 0.0).

Tanggung jawab Anggota 3 (Fitur F09b):
- Menerima objek event_log aktif yang sama dengan Alpha Miner tanpa memutasi log.
- Memanggil `pm4py.discover_petri_net_inductive(event_log, noise_threshold=0.0)`.
- Mengukur waktu murni discovery saja (di luar waktu impor file dan render diagram).
- Mengembalikan kontrak seragam `DiscoveryResult` (net, im, fm, algorithm, parameters,
  num_cases, num_events, pm4py_version, discovery_seconds) agar langsung siap dipakai
  oleh modul visualisasi (Anggota 4) dan evaluasi soundness/kualitas (Anggota 5).
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

import pm4py
from PySide6.QtCore import QThread, Signal

from src.alpha_miner import DiscoveryError
from src.contracts import DiscoveryResult, create_discovery_result
from src.data_loader import load_xes

ALGORITHM_NAME = "Inductive Miner"
DEFAULT_NOISE_THRESHOLD = 0.0

_GZIP_MAGIC = b"\x1f\x8b"


def _validate_noise_threshold(noise_threshold: Any) -> float:
    """Memvalidasi parameter noise_threshold berada pada rentang [0.0, 1.0]."""
    if isinstance(noise_threshold, bool) or not isinstance(noise_threshold, (int, float)):
        raise DiscoveryError(
            "Parameter noise_threshold harus berupa angka (float) pada rentang 0.0 hingga 1.0."
        )
    value = float(noise_threshold)
    if math.isnan(value) or math.isinf(value) or not (0.0 <= value <= 1.0):
        raise DiscoveryError(
            f"Parameter noise_threshold tidak valid ({noise_threshold}): "
            "harus berada di antara 0.0 dan 1.0."
        )
    return value


def format_marking(marking: Any) -> dict[str, int]:
    """Mengubah objek Marking PM4Py menjadi dictionary {nama_place: jumlah_token}."""
    if not marking:
        return {}
    items: list[tuple[str, int]] = []
    for place, tokens in marking.items():
        name = getattr(place, "name", str(place))
        items.append((str(name), int(tokens)))
    items.sort(key=lambda kv: kv[0])
    return dict(items)


def format_marking_text(marking: Any) -> str:
    """Memformat Marking PM4Py menjadi teks ringkas yang mudah dibaca pada UI/laporan."""
    mapping = format_marking(marking)
    if not mapping:
        return "(kosong)"
    return "[" + ", ".join(f"{name}:{tokens}" for name, tokens in mapping.items()) + "]"


def summarize_petri_net(net: Any, im: Any, fm: Any) -> dict[str, Any]:
    """
    Menghasilkan ringkasan struktur Petri net (places, visible & silent transitions,
    arcs, serta initial & final marking) untuk inspeksi dan penjelasan presentasi.
    """
    if net is None:
        raise DiscoveryError("Objek Petri net tidak boleh bernilai None.")

    places = list(getattr(net, "places", []))
    transitions = list(getattr(net, "transitions", []))
    arcs = list(getattr(net, "arcs", []))

    visible_labels = sorted(
        str(t.label) for t in transitions if getattr(t, "label", None) is not None
    )
    silent_count = sum(
        1 for t in transitions if getattr(t, "label", None) is None
    )

    return {
        "place_count": len(places),
        "transition_count": len(transitions),
        "visible_transition_count": len(visible_labels),
        "visible_transition_labels": visible_labels,
        "silent_transition_count": silent_count,
        "arc_count": len(arcs),
        "initial_marking": format_marking(im),
        "final_marking": format_marking(fm),
        "initial_marking_str": format_marking_text(im),
        "final_marking_str": format_marking_text(fm),
    }


def run_inductive_miner(
    event_log: Any,
    noise_threshold: float = DEFAULT_NOISE_THRESHOLD,
    *,
    is_subset: bool = False,
    subset_note: str | None = None,
) -> DiscoveryResult:
    """
    Menjalankan Inductive Miner PM4Py pada event log aktif dengan parameter default
    `noise_threshold = 0.0`.

    Catatan eksperimen:
    - Tidak memodifikasi/mengubah urutan event pada `event_log` masukan agar konsisten
      dengan eksperimen Alpha Miner (Anggota 2).
    - Waktu yang dicatat (`discovery_seconds`) hanya durasi eksekusi fungsi discovery
      PM4Py, tidak termasuk waktu impor berkas XES maupun render visualisasi.
    """
    if event_log is None:
        raise DiscoveryError("Event log belum dimuat.")

    threshold = _validate_noise_threshold(noise_threshold)

    try:
        num_cases = len(event_log)
    except TypeError as error:
        raise DiscoveryError(
            f"Format event log tidak valid untuk Inductive Miner: {error}"
        ) from error

    if num_cases == 0:
        raise DiscoveryError(
            "Event log kosong: tidak ada case untuk di-discovery."
        )

    num_events = 0
    missing_activity = 0
    for trace in event_log:
        for ev in trace:
            num_events += 1
            act = ev.get("concept:name") if hasattr(ev, "get") else None
            if act is None or (isinstance(act, str) and not act.strip()):
                missing_activity += 1

    if num_events == 0:
        raise DiscoveryError("Event log tidak memiliki event.")

    if missing_activity > 0:
        raise DiscoveryError(
            f"Terdapat {missing_activity} event tanpa atribut aktivitas 'concept:name'."
        )

    start = time.perf_counter()
    try:
        net, im, fm = pm4py.discover_petri_net_inductive(
            event_log,
            noise_threshold=threshold,
        )
    except Exception as error:
        raise DiscoveryError(f"Inductive Miner gagal dijalankan: {error}") from error
    elapsed = time.perf_counter() - start

    if net is None:
        raise DiscoveryError("Inductive Miner menghasilkan model Petri net kosong (None).")

    return create_discovery_result(
        algorithm=ALGORITHM_NAME,
        parameters={"noise_threshold": threshold},
        net=net,
        im=im,
        fm=fm,
        num_cases=num_cases,
        num_events=num_events,
        pm4py_version=getattr(pm4py, "__version__", "unknown"),
        discovery_seconds=elapsed,
        is_subset=is_subset,
        subset_note=subset_note,
    )


class InductiveMinerWorker(QThread):
    """
    Worker thread (QThread) untuk menjalankan Inductive Miner di latar belakang
    agar antarmuka GUI desktop tidak membeku (freeze).

    Antarmuka sinyal konsisten dengan `AlphaMinerWorker`:
    - status_changed(str)
    - succeeded(DiscoveryResult)
    - failed(str)
    """

    status_changed = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        event_log: Any,
        noise_threshold: float = DEFAULT_NOISE_THRESHOLD,
        *,
        is_subset: bool = False,
        subset_note: str | None = None,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self.event_log = event_log
        self.noise_threshold = noise_threshold
        self.is_subset = is_subset
        self.subset_note = subset_note

    def run(self) -> None:
        try:
            self.status_changed.emit(
                f"Menjalankan Inductive Miner (noise_threshold={self.noise_threshold})..."
            )
            result = run_inductive_miner(
                self.event_log,
                noise_threshold=self.noise_threshold,
                is_subset=self.is_subset,
                subset_note=self.subset_note,
            )
            self.status_changed.emit(
                f"Inductive Miner selesai dalam {result['discovery_seconds']:.3f} detik."
            )
            self.succeeded.emit(result)
        except Exception as error:
            self.failed.emit(str(error))


def _load_xes_for_cli(xes_path: str | Path) -> dict[str, Any]:
    """Memuat file .xes atau berkas terkompresi GZIP untuk kebutuhan eksekusi CLI."""
    path = Path(xes_path)
    if not path.is_file():
        raise FileNotFoundError(f"File XES tidak ditemukan: {path}")

    with path.open("rb") as fh:
        is_gzip = fh.read(2) == _GZIP_MAGIC

    if is_gzip:
        with tempfile.TemporaryDirectory(prefix="inductive_cli_") as tmp_dir:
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
        description="Uji mandiri Process Discovery menggunakan Inductive Miner (PM4Py)."
    )
    parser.add_argument(
        "xes_path",
        help="Path menuju berkas event log .xes (mis. 'data/Sepsis Cases - Event Log.xes')",
    )
    parser.add_argument(
        "--noise-threshold",
        type=float,
        default=DEFAULT_NOISE_THRESHOLD,
        help="Nilai noise_threshold Inductive Miner (default: 0.0).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Cetak ringkasan metadata eksperimen dalam format JSON.",
    )
    args = parser.parse_args()

    loaded = _load_xes_for_cli(args.xes_path)
    result = run_inductive_miner(
        loaded["event_log"],
        noise_threshold=args.noise_threshold,
    )
    summary = summarize_petri_net(result["net"], result["im"], result["fm"])

    output = {
        "file_name": loaded["file_name"],
        "algorithm": result["algorithm"],
        "parameters": result["parameters"],
        "num_cases": result["num_cases"],
        "num_events": result["num_events"],
        "pm4py_version": result["pm4py_version"],
        "discovery_seconds": round(result["discovery_seconds"], 6),
        "petri_net_summary": summary,
    }

    if args.json:
        print(json.dumps(output, indent=2, ensure_ascii=False))
        return

    print("=" * 78)
    print(f"INDUCTIVE MINER DISCOVERY | File: {output['file_name']}")
    print("=" * 78)
    print(f"Algoritma          : {output['algorithm']}")
    print(f"Parameter          : {output['parameters']}")
    print(f"Versi PM4Py        : {output['pm4py_version']}")
    print(f"Jumlah Case        : {output['num_cases']:,}")
    print(f"Jumlah Event       : {output['num_events']:,}")
    print(f"Waktu Discovery    : {output['discovery_seconds']:.4f} detik (tanpa impor & render)")
    print("-" * 78)
    print(f"Places             : {summary['place_count']}")
    print(
        f"Transitions        : {summary['transition_count']} "
        f"(Visible: {summary['visible_transition_count']}, "
        f"Silent/tau: {summary['silent_transition_count']})"
    )
    print(f"Arcs               : {summary['arc_count']}")
    print(f"Initial Marking    : {summary['initial_marking_str']}")
    print(f"Final Marking      : {summary['final_marking_str']}")
    print("=" * 78)


if __name__ == "__main__":
    _main()
