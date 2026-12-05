"""
Modul Process Map bergaya Fluxicon Disco (Directly-Follows Graph / DFG).

Menyediakan:
- Ekstraksi DFG (Frequency: Absolute & Case, serta Performance: Mean Duration antar-event).
- Abstraksi slider Activities (%) dan Paths (%) seperti pada Fluxicon Disco.
- Render SVG interaktif via Graphviz (dengan auto-detect lokasi standar Windows)
  di dalam QGraphicsView (Zoom +, Zoom -, 100%, Fit to View, Mouse Drag Panning,
  dan Ekspor PNG / SVG).
- Tampilan tabel Directly-Follows sebagai pendamping dan fallback bila Graphviz gagal
  sehingga GUI tidak pernah crash.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import graphviz
from PySide6.QtCore import QByteArray, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.overview import get_event_timestamp
from src.preprocessing import ensure_graphviz_in_path


def format_duration_compact(seconds: float) -> str:
    """Memformat durasi detik ke bentuk ringkas ala Disco Performance View."""
    if seconds <= 0:
        return "0 s"
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes = seconds / 60.0
    if minutes < 60:
        return f"{minutes:.1f} m"
    hours = minutes / 60.0
    if hours < 24:
        return f"{hours:.1f} h"
    days = hours / 24.0
    return f"{days:.2f} d"


def compute_dfg_statistics(event_log: Any) -> dict[str, Any]:
    """
    Menghitung Directly-Follows Graph (DFG) dalam satu lintasan cepat:
    frekuensi absolut, frekuensi case, start/end activities, dan durasi antar-event.
    """
    act_freq: Counter[str] = Counter()
    act_case_freq: Counter[str] = Counter()
    start_acts: Counter[str] = Counter()
    end_acts: Counter[str] = Counter()
    edge_freq: Counter[tuple[str, str]] = Counter()
    edge_case_freq: Counter[tuple[str, str]] = Counter()
    edge_dur_sum: dict[tuple[str, str], float] = defaultdict(float)
    edge_dur_count: Counter[tuple[str, str]] = Counter()

    total_cases = 0
    for trace in event_log:
        if len(trace) == 0:
            continue
        total_cases += 1

        ordered = sorted(
            enumerate(trace),
            key=lambda item: (get_event_timestamp(item[1]), item[0]),
        )
        events = [ev for _, ev in ordered]
        names = [str(ev.get("concept:name", "")).strip() for ev in events]
        timestamps = [get_event_timestamp(ev) for ev in events]

        if not names:
            continue

        start_acts[names[0]] += 1
        end_acts[names[-1]] += 1

        seen_acts: set[str] = set()
        seen_edges: set[tuple[str, str]] = set()
        for idx, name in enumerate(names):
            act_freq[name] += 1
            seen_acts.add(name)
            if idx + 1 < len(names):
                pair = (name, names[idx + 1])
                edge_freq[pair] += 1
                seen_edges.add(pair)
                delta = max(0.0, (timestamps[idx + 1] - timestamps[idx]).total_seconds())
                edge_dur_sum[pair] += delta
                edge_dur_count[pair] += 1

        for a in seen_acts:
            act_case_freq[a] += 1
        for e in seen_edges:
            edge_case_freq[e] += 1

    edge_mean_sec = {
        pair: (edge_dur_sum[pair] / edge_dur_count[pair]) if edge_dur_count[pair] else 0.0
        for pair in edge_freq
    }

    return {
        "total_cases": total_cases,
        "activity_freq": dict(act_freq.most_common()),
        "activity_case_freq": dict(act_case_freq.most_common()),
        "start_activities": dict(start_acts.most_common()),
        "end_activities": dict(end_acts.most_common()),
        "edge_freq": dict(edge_freq.most_common()),
        "edge_case_freq": dict(edge_case_freq.most_common()),
        "edge_mean_seconds": edge_mean_sec,
    }


def _interpolate_hex_color(ratio: float, low_rgb: tuple[int, int, int], high_rgb: tuple[int, int, int]) -> str:
    r = max(0.0, min(1.0, ratio))
    red = int(low_rgb[0] + (high_rgb[0] - low_rgb[0]) * r)
    green = int(low_rgb[1] + (high_rgb[1] - low_rgb[1]) * r)
    blue = int(low_rgb[2] + (high_rgb[2] - low_rgb[2]) * r)
    return f"#{red:02X}{green:02X}{blue:02X}"


def build_disco_dfg_graph(
    dfg_stats: dict[str, Any],
    *,
    metric_mode: str = "frequency_abs",
    activity_pct: int = 100,
    path_pct: int = 80,
) -> tuple[graphviz.Digraph, list[dict[str, Any]]]:
    """
    Menyusun Graphviz Digraph bergaya Fluxicon Disco sesuai mode metrik dan slider abstraksi.
    Mengembalikan (digraph, daftar_edge_terfilter_untuk_tabel).
    """
    act_freq: dict[str, int] = dfg_stats.get("activity_freq") or {}
    act_case_freq: dict[str, int] = dfg_stats.get("activity_case_freq") or {}
    start_acts: dict[str, int] = dfg_stats.get("start_activities") or {}
    end_acts: dict[str, int] = dfg_stats.get("end_activities") or {}
    edge_freq: dict[tuple[str, str], int] = dfg_stats.get("edge_freq") or {}
    edge_case_freq: dict[tuple[str, str], int] = dfg_stats.get("edge_case_freq") or {}
    edge_mean_sec: dict[tuple[str, str], float] = dfg_stats.get("edge_mean_seconds") or {}

    if not act_freq:
        raise ValueError("Tidak ada aktivitas untuk digambarkan pada Process Map.")

    # 1. Slider Activities (%) — ambil top-K aktivitas paling sering muncul
    ranked_acts = list(act_freq.keys())
    keep_act_count = max(1, math.ceil(len(ranked_acts) * (max(1, min(100, activity_pct)) / 100.0)))
    kept_acts = set(ranked_acts[:keep_act_count])

    # 2. Slider Paths (%) — saring panah di antara aktivitas yang dipertahankan
    candidate_edges = [
        (src, dst)
        for (src, dst) in edge_freq
        if src in kept_acts and dst in kept_acts
    ]
    if metric_mode == "performance_mean":
        candidate_edges.sort(key=lambda pair: edge_mean_sec.get(pair, 0.0), reverse=True)
    elif metric_mode == "frequency_case":
        candidate_edges.sort(key=lambda pair: edge_case_freq.get(pair, 0), reverse=True)
    else:
        candidate_edges.sort(key=lambda pair: edge_freq.get(pair, 0), reverse=True)

    keep_edge_count = (
        max(1, math.ceil(len(candidate_edges) * (max(1, min(100, path_pct)) / 100.0)))
        if candidate_edges
        else 0
    )
    selected_edges = list(candidate_edges[:keep_edge_count])
    selected_edge_set = set(selected_edges)

    # Pastikan tiap aktivitas yang muncul memiliki minimal 1 panah masuk/keluar terkuat bila tersedia
    for act in kept_acts:
        has_incident = any(src == act or dst == act for src, dst in selected_edge_set)
        if not has_incident:
            best_incident = next(
                (pair for pair in candidate_edges if pair[0] == act or pair[1] == act),
                None,
            )
            if best_incident is not None:
                selected_edges.append(best_incident)
                selected_edge_set.add(best_incident)

    # 3. Bangun objek Graphviz bergaya Disco (top-down layout seperti Disco)
    dot = graphviz.Digraph(
        name="DiscoProcessMap",
        graph_attr={
            "rankdir": "TB",
            "bgcolor": "white",
            "fontname": "Segoe UI",
            "nodesep": "0.45",
            "ranksep": "0.55",
            "splines": "true",
        },
        node_attr={
            "fontname": "Segoe UI",
            "fontsize": "10",
        },
        edge_attr={
            "fontname": "Segoe UI",
            "fontsize": "9",
        },
    )

    is_perf = metric_mode == "performance_mean"
    dot.node(
        "__START__",
        label="▶ Start",
        shape="circle",
        style="filled",
        fillcolor="#DCFCE7",
        color="#16A34A",
        fontcolor="#14532D",
        width="0.65",
        fixedsize="true",
    )
    dot.node(
        "__END__",
        label="■ End",
        shape="doublecircle",
        style="filled",
        fillcolor="#FEE2E2",
        color="#DC2626",
        fontcolor="#7F1D1D",
        width="0.65",
        fixedsize="true",
    )

    max_act_val = max(
        (act_case_freq.get(a, 0) if metric_mode == "frequency_case" else act_freq.get(a, 0))
        for a in kept_acts
    ) or 1

    # Node aktivitas
    for act in ranked_acts:
        if act not in kept_acts:
            continue
        val = act_case_freq.get(act, 0) if metric_mode == "frequency_case" else act_freq.get(act, 0)
        ratio = val / max_act_val
        if is_perf:
            fill = _interpolate_hex_color(ratio, (254, 249, 195), (251, 146, 60))
            border = "#C2410C"
            txt_color = "#1C1917"
            sub_lbl = f"{act_freq.get(act, 0):,} ev | {act_case_freq.get(act, 0):,} cases"
        else:
            fill = _interpolate_hex_color(ratio, (239, 246, 255), (37, 99, 235))
            border = "#1D4ED8"
            txt_color = "#FFFFFF" if ratio > 0.6 else "#0F172A"
            unit = "cases" if metric_mode == "frequency_case" else "events"
            sub_lbl = f"{val:,} {unit}"

        dot.node(
            act,
            label=f"{act}\n({sub_lbl})",
            shape="box",
            style="rounded,filled",
            fillcolor=fill,
            color=border,
            fontcolor=txt_color,
            margin="0.16,0.09",
        )

    # Panah Start & End
    for act, cnt in start_acts.items():
        if act in kept_acts:
            dot.edge("__START__", act, label=f" {cnt:,}", color="#16A34A", style="dashed")
    for act, cnt in end_acts.items():
        if act in kept_acts:
            dot.edge(act, "__END__", label=f" {cnt:,}", color="#DC2626", style="dashed")

    # Panah Directly-Follows
    if selected_edges:
        if is_perf:
            max_edge_val = max(edge_mean_sec.get(p, 0.0) for p in selected_edges) or 1.0
        elif metric_mode == "frequency_case":
            max_edge_val = max(edge_case_freq.get(p, 0) for p in selected_edges) or 1.0
        else:
            max_edge_val = max(edge_freq.get(p, 0) for p in selected_edges) or 1.0
    else:
        max_edge_val = 1.0

    table_rows: list[dict[str, Any]] = []
    for src, dst in selected_edges:
        freq_abs = edge_freq.get((src, dst), 0)
        freq_case = edge_case_freq.get((src, dst), 0)
        mean_sec = edge_mean_sec.get((src, dst), 0.0)

        if is_perf:
            ratio = mean_sec / max_edge_val
            edge_lbl = f" {format_duration_compact(mean_sec)}"
            edge_color = _interpolate_hex_color(ratio, (148, 163, 184), (185, 28, 28))
        else:
            val = freq_case if metric_mode == "frequency_case" else freq_abs
            ratio = val / max_edge_val
            edge_lbl = f" {val:,}"
            edge_color = _interpolate_hex_color(ratio, (148, 163, 184), (30, 64, 175))

        penwidth = f"{1.1 + ratio * 2.8:.2f}"
        dot.edge(
            src,
            dst,
            label=edge_lbl,
            color=edge_color,
            penwidth=penwidth,
            fontcolor="#1E293B",
        )
        table_rows.append(
            {
                "source": src,
                "target": dst,
                "frequency_abs": freq_abs,
                "frequency_case": freq_case,
                "mean_duration_sec": mean_sec,
                "mean_duration_str": format_duration_compact(mean_sec),
            }
        )

    return dot, table_rows


class _ZoomableGraphicsView(QGraphicsView):
    """QGraphicsView dengan dukungan pan (drag mouse) dan scroll wheel zoom."""

    zoom_changed = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setBackgroundBrush(Qt.GlobalColor.white)

    def wheelEvent(self, event: Any) -> None:
        delta = event.angleDelta().y()
        if delta > 0:
            self.scale(1.15, 1.15)
        elif delta < 0:
            self.scale(1 / 1.15, 1 / 1.15)
        self.zoom_changed.emit(self.transform().m11() * 100.0)
        event.accept()


class ProcessMapWidget(QWidget):
    """Widget Menu Process Map bergaya Fluxicon Disco."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dfg_stats: dict[str, Any] | None = None
        self._digraph: graphviz.Digraph | None = None
        self._svg_renderer: QSvgRenderer | None = None
        self._svg_item: QGraphicsSvgItem | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # Control bar ala Disco (Metric Mode + Sliders + Zoom/Export)
        ctrl_card = QFrame()
        ctrl_card.setObjectName("CardFrame")
        ctrl_v = QVBoxLayout(ctrl_card)
        ctrl_v.setContentsMargins(12, 10, 12, 10)
        ctrl_v.setSpacing(8)

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        row1.addWidget(QLabel("Mode Tampilan:"))
        self.metric_combo = QComboBox()
        self.metric_combo.addItem("Frequency (Absolute)", "frequency_abs")
        self.metric_combo.addItem("Frequency (Case)", "frequency_case")
        self.metric_combo.addItem("Performance (Mean Duration)", "performance_mean")
        self.metric_combo.currentIndexChanged.connect(self._rerender_from_stats)
        row1.addWidget(self.metric_combo)

        row1.addStretch(1)

        self.zoom_label = QLabel("100%")
        self.zoom_label.setObjectName("SubtleMeta")
        row1.addWidget(self.zoom_label)

        self.btn_zoom_in = QPushButton("Zoom +")
        self.btn_zoom_out = QPushButton("Zoom −")
        self.btn_zoom_reset = QPushButton("100%")
        self.btn_fit = QPushButton("Fit to View")
        self.btn_export_png = QPushButton("Ekspor PNG")
        self.btn_export_svg = QPushButton("Ekspor SVG")

        for btn in (
            self.btn_zoom_in,
            self.btn_zoom_out,
            self.btn_zoom_reset,
            self.btn_fit,
            self.btn_export_png,
            self.btn_export_svg,
        ):
            row1.addWidget(btn)

        self.btn_zoom_in.clicked.connect(lambda: self._scale_view(1.2))
        self.btn_zoom_out.clicked.connect(lambda: self._scale_view(1 / 1.2))
        self.btn_zoom_reset.clicked.connect(self._reset_zoom)
        self.btn_fit.clicked.connect(self.fit_to_view)
        self.btn_export_png.clicked.connect(lambda: self._export_dialog("png"))
        self.btn_export_svg.clicked.connect(lambda: self._export_dialog("svg"))
        ctrl_v.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(12)
        row2.addWidget(QLabel("Activities:"))
        self.slider_activities = QSlider(Qt.Orientation.Horizontal)
        self.slider_activities.setRange(10, 100)
        self.slider_activities.setValue(100)
        self.slider_activities.sliderReleased.connect(self._rerender_from_stats)
        self.slider_activities.valueChanged.connect(
            lambda val: self.lbl_activities_pct.setText(f"{val}%")
        )
        row2.addWidget(self.slider_activities, stretch=1)
        self.lbl_activities_pct = QLabel("100%")
        self.lbl_activities_pct.setMinimumWidth(38)
        row2.addWidget(self.lbl_activities_pct)

        row2.addSpacing(16)
        row2.addWidget(QLabel("Paths:"))
        self.slider_paths = QSlider(Qt.Orientation.Horizontal)
        self.slider_paths.setRange(10, 100)
        self.slider_paths.setValue(75)
        self.slider_paths.sliderReleased.connect(self._rerender_from_stats)
        self.slider_paths.valueChanged.connect(
            lambda val: self.lbl_paths_pct.setText(f"{val}%")
        )
        row2.addWidget(self.slider_paths, stretch=1)
        self.lbl_paths_pct = QLabel("75%")
        self.lbl_paths_pct.setMinimumWidth(38)
        row2.addWidget(self.lbl_paths_pct)

        self.btn_apply_sliders = QPushButton("Perbarui Map")
        self.btn_apply_sliders.setObjectName("PrimaryBtn")
        self.btn_apply_sliders.clicked.connect(self._rerender_from_stats)
        row2.addWidget(self.btn_apply_sliders)
        ctrl_v.addLayout(row2)

        root.addWidget(ctrl_card)

        self.status_banner = QLabel(
            "Belum ada dataset dimuat. Muat berkas XES pada menu 1. Dataset & Konfigurasi."
        )
        self.status_banner.setObjectName("InfoBanner")
        self.status_banner.setWordWrap(True)
        root.addWidget(self.status_banner)

        # Sub-tabs: Diagram Process Map + Tabel Directly-Follows
        self.view_tabs = QTabWidget()

        self.canvas = _ZoomableGraphicsView()
        self.canvas.setScene(QGraphicsScene(self.canvas))
        self.canvas.zoom_changed.connect(
            lambda pct: self.zoom_label.setText(f"{pct:.0f}%")
        )
        self.view_tabs.addTab(self.canvas, "Diagram Process Map (SVG)")

        self.dfg_table = QTableWidget(0, 5)
        self.dfg_table.setHorizontalHeaderLabels(
            [
                "Aktivitas Sumber",
                "Aktivitas Tujuan",
                "Frekuensi Absolut",
                "Frekuensi Case",
                "Rata-rata Durasi",
            ]
        )
        self.dfg_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.dfg_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.dfg_table.verticalHeader().setVisible(False)
        self.dfg_table.setAlternatingRowColors(True)
        hdr = self.dfg_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.view_tabs.addTab(self.dfg_table, "Tabel Transisi Directly-Follows")

        root.addWidget(self.view_tabs, stretch=1)
        self._set_export_enabled(False)

    def set_dfg_statistics(self, dfg_stats: dict[str, Any] | None) -> None:
        """Memperbarui statistik DFG dan merender ulang Process Map."""
        self._dfg_stats = dfg_stats
        if dfg_stats is None or not dfg_stats.get("activity_freq"):
            self.clear()
            return
        self._rerender_from_stats()

    def clear(self) -> None:
        self._dfg_stats = None
        self._digraph = None
        self._svg_renderer = None
        self._svg_item = None
        self.canvas.setScene(QGraphicsScene(self.canvas))
        self.dfg_table.setRowCount(0)
        self.status_banner.setObjectName("InfoBanner")
        self.status_banner.setStyleSheet("")
        self.status_banner.setText(
            "Belum ada dataset dimuat atau hasil filter kosong (0 case)."
        )
        self._set_export_enabled(False)

    def _rerender_from_stats(self) -> None:
        if not self._dfg_stats or not self._dfg_stats.get("activity_freq"):
            self.clear()
            return

        mode = str(self.metric_combo.currentData() or "frequency_abs")
        act_pct = int(self.slider_activities.value())
        path_pct = int(self.slider_paths.value())

        try:
            dot, rows = build_disco_dfg_graph(
                self._dfg_stats,
                metric_mode=mode,
                activity_pct=act_pct,
                path_pct=path_pct,
            )
            self._populate_table(rows)
            self._digraph = dot

            dot_exe = ensure_graphviz_in_path()
            if not dot_exe:
                raise RuntimeError(
                    "Executable Graphviz 'dot' tidak ditemukan. "
                    "Diagram ditampilkan dalam bentuk tabel transisi; "
                    "instal Graphviz (winget install --id Graphviz.Graphviz -e) untuk melihat graf SVG."
                )

            svg_bytes = dot.pipe(format="svg")
            renderer = QSvgRenderer(QByteArray(svg_bytes))
            if not renderer.isValid():
                raise RuntimeError("SVG hasil render Graphviz tidak valid.")

            scene = QGraphicsScene(self.canvas)
            item = QGraphicsSvgItem()
            item.setSharedRenderer(renderer)
            scene.addItem(item)
            self.canvas.setScene(scene)
            self._svg_renderer = renderer
            self._svg_item = item

            total_acts = len(self._dfg_stats["activity_freq"])
            self.status_banner.setObjectName("InfoBanner")
            self.status_banner.setStyleSheet("")
            self.status_banner.setText(
                f"Process Map aktif ({self.metric_combo.currentText()}) | "
                f"Total aktivitas log: {total_acts} | "
                f"Abstraksi: Activities {act_pct}%, Paths {path_pct}% ({len(rows)} transisi tampil). "
                "Gunakan klik-seret (drag) untuk menggeser dan scroll mouse untuk zoom."
            )
            self._set_export_enabled(True)
            self.fit_to_view()
        except Exception as error:
            self._svg_renderer = None
            self._svg_item = None
            self.canvas.setScene(QGraphicsScene(self.canvas))
            self.status_banner.setObjectName("WarnBanner")
            self.status_banner.setStyleSheet("")
            self.status_banner.setText(
                f"Visualisasi SVG tidak tersedia: {error} "
                "(Lihat tab 'Tabel Transisi Directly-Follows')."
            )
            self._set_export_enabled(False)

    def _populate_table(self, rows: list[dict[str, Any]]) -> None:
        self.dfg_table.setRowCount(len(rows))
        for idx, row in enumerate(rows):
            self.dfg_table.setItem(idx, 0, QTableWidgetItem(row["source"]))
            self.dfg_table.setItem(idx, 1, QTableWidgetItem(row["target"]))
            self.dfg_table.setItem(idx, 2, QTableWidgetItem(f"{row['frequency_abs']:,}"))
            self.dfg_table.setItem(idx, 3, QTableWidgetItem(f"{row['frequency_case']:,}"))
            self.dfg_table.setItem(idx, 4, QTableWidgetItem(row["mean_duration_str"]))

    def fit_to_view(self) -> None:
        if self._svg_item is not None:
            bounds = self._svg_item.boundingRect()
            if not bounds.isEmpty():
                self.canvas.fitInView(bounds, Qt.AspectRatioMode.KeepAspectRatio)
                self.zoom_label.setText(f"{self.canvas.transform().m11() * 100.0:.0f}%")

    def _reset_zoom(self) -> None:
        self.canvas.resetTransform()
        self.zoom_label.setText("100%")

    def _scale_view(self, factor: float) -> None:
        if self._svg_item is not None:
            self.canvas.scale(factor, factor)
            self.zoom_label.setText(f"{self.canvas.transform().m11() * 100.0:.0f}%")

    def _set_export_enabled(self, enabled: bool) -> None:
        for btn in (
            self.btn_zoom_in,
            self.btn_zoom_out,
            self.btn_zoom_reset,
            self.btn_fit,
            self.btn_export_png,
            self.btn_export_svg,
        ):
            btn.setEnabled(enabled)

    def _export_dialog(self, fmt: str) -> None:
        if self._digraph is None:
            return
        ext = "png" if fmt.lower() == "png" else "svg"
        file_filter = "PNG (*.png);;SVG (*.svg)" if ext == "png" else "SVG (*.svg);;PNG (*.png)"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Ekspor Process Map",
            f"process_map.{ext}",
            file_filter,
        )
        if not path:
            return
        self.export_to_path(path)

    def export_to_path(self, path: str | Path) -> bool:
        """Menyimpan diagram Process Map ke berkas PNG atau SVG."""
        if self._digraph is None:
            return False
        try:
            ensure_graphviz_in_path()
            dest = Path(path)
            fmt = dest.suffix.lower().lstrip(".")
            if fmt not in ("png", "svg"):
                fmt = "svg"
                dest = dest.with_suffix(".svg")
            raw_bytes = self._digraph.pipe(format=fmt)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw_bytes)
            self.status_banner.setObjectName("InfoBanner")
            self.status_banner.setStyleSheet("")
            self.status_banner.setText(f"Process Map berhasil diekspor ke: {dest}")
            return True
        except Exception as error:
            self.status_banner.setObjectName("ErrorBanner")
            self.status_banner.setStyleSheet("")
            self.status_banner.setText(f"Gagal mengekspor Process Map: {error}")
            return False
