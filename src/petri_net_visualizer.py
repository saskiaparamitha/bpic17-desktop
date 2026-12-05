"""Widget PySide6 untuk menampilkan hasil discovery Petri Net PM4Py."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pm4py.visualization.petri_net import visualizer
from PySide6.QtCore import QByteArray, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import (
    QFileDialog,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.inductive_miner import format_marking_text, summarize_petri_net
from src.preprocessing import ensure_graphviz_in_path


class PetriNetVisualizerWidget(QWidget):
    """Panel visualisasi Petri Net dengan pan, zoom, fit-to-view, detail marking, dan ekspor."""

    render_failed = Signal(str)
    model_changed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._gviz: Any = None
        self._svg_renderer: Any = None
        self._svg_item: QGraphicsSvgItem | None = None
        self._algorithm = ""
        self._active_result: dict[str, Any] | None = None

        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        toolbar = QHBoxLayout()
        self.algorithm_label = QLabel("Algoritma: belum ada model")
        self.algorithm_label.setObjectName("SubtleMeta")
        toolbar.addWidget(self.algorithm_label, stretch=1)
        self.btn_zoom_in = QPushButton("Zoom +")
        self.btn_zoom_out = QPushButton("Zoom −")
        self.btn_fit = QPushButton("Fit to view")
        self.btn_export_png = QPushButton("Ekspor PNG")
        self.btn_export_svg = QPushButton("Ekspor SVG")
        for button in (
            self.btn_zoom_in,
            self.btn_zoom_out,
            self.btn_fit,
            self.btn_export_png,
            self.btn_export_svg,
        ):
            toolbar.addWidget(button)
        self.btn_zoom_in.clicked.connect(lambda: self._scale_view(1.2))
        self.btn_zoom_out.clicked.connect(lambda: self._scale_view(1 / 1.2))
        self.btn_fit.clicked.connect(self.fit_to_view)
        self.btn_export_png.clicked.connect(lambda: self.export_dialog("png"))
        self.btn_export_svg.clicked.connect(lambda: self.export_dialog("svg"))
        layout.addLayout(toolbar)

        self.status_label = QLabel(
            "Belum ada hasil discovery. Jalankan Alpha Miner atau Inductive Miner untuk menampilkan model."
        )
        self.status_label.setObjectName("WarnBanner")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.marking_label = QLabel("Initial marking: - | Final marking: -")
        self.marking_label.setObjectName("SubtleMeta")
        self.marking_label.setWordWrap(True)
        self.marking_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.marking_label)

        self.view = QGraphicsView()
        self.view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.view.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.view.setScene(QGraphicsScene(self.view))
        self.view.setBackgroundBrush(Qt.GlobalColor.white)
        layout.addWidget(self.view, stretch=1)
        self._set_controls_enabled(False)

    def get_active_model(self) -> dict[str, Any] | None:
        """
        Titik serah-terima untuk Anggota 5 (F11–F12):
        mengembalikan salinan dictionary hasil discovery aktif (`net`, `im`, `fm`, `algorithm`, dll.),
        atau `None` jika belum ada model valid yang sedang ditampilkan.
        """
        if self._active_result is None:
            return None
        return dict(self._active_result)

    def set_discovery_result(self, result: Mapping[str, Any], algorithm: str | None = None) -> bool:
        """Render hasil discovery yang sudah tersedia tanpa menjalankan discovery."""
        try:
            net = result.get("net")
            initial_marking = result.get("im")
            final_marking = result.get("fm")
            if net is None or initial_marking is None or final_marking is None:
                raise ValueError("Hasil discovery harus memiliki net, im, dan fm.")
            raw_algo = result.get("algorithm")
            resolved_algorithm = algorithm or (str(raw_algo) if raw_algo else None)
            extra = dict(result)
            return self._render_model(
                net,
                initial_marking,
                final_marking,
                resolved_algorithm,
                source_result=extra,
            )
        except Exception as error:
            self._invalidate_active_model()
            self._show_render_error(str(error))
            return False

    def set_model(
        self,
        net: Any,
        initial_marking: Any,
        final_marking: Any,
        algorithm: str | None = None,
    ) -> bool:
        """Render objek Petri Net PM4Py yang telah dibuat oleh modul discovery."""
        return self._render_model(net, initial_marking, final_marking, algorithm, source_result=None)

    def _render_model(
        self,
        net: Any,
        initial_marking: Any,
        final_marking: Any,
        algorithm: str | None,
        *,
        source_result: dict[str, Any] | None,
    ) -> bool:
        try:
            if net is None or (not getattr(net, "places", None) and not getattr(net, "transitions", None)):
                raise ValueError("Model Petri Net kosong.")

            ensure_graphviz_in_path()
            gviz = visualizer.apply(net, initial_marking, final_marking)
            svg_data = gviz.pipe(format="svg")
            if not svg_data:
                raise ValueError("PM4Py menghasilkan diagram kosong.")

            from PySide6.QtSvg import QSvgRenderer

            scene = QGraphicsScene(self.view)
            renderer = QSvgRenderer(QByteArray(svg_data), scene)
            if not renderer.isValid():
                raise ValueError("SVG hasil render tidak valid.")
            item = QGraphicsSvgItem()
            item.setSharedRenderer(renderer)
            scene.addItem(item)
            self.view.setScene(scene)

            self._gviz = gviz
            self._svg_renderer = renderer
            self._svg_item = item
            self._algorithm = algorithm or "Petri Net"

            active_payload = dict(source_result) if source_result is not None else {}
            active_payload.update(
                {
                    "algorithm": self._algorithm,
                    "net": net,
                    "im": initial_marking,
                    "fm": final_marking,
                }
            )
            self._active_result = active_payload

            summary = summarize_petri_net(net, initial_marking, final_marking)
            im_text = format_marking_text(initial_marking)
            fm_text = format_marking_text(final_marking)
            im_places = len(initial_marking) if initial_marking is not None else 0
            fm_places = len(final_marking) if final_marking is not None else 0

            self.algorithm_label.setText(f"Algoritma: {self._algorithm}")
            self.status_label.setObjectName("InfoBanner")
            self.status_label.setStyleSheet("")
            self.status_label.setText(
                f"Model berhasil dirender. Places: {summary['place_count']} | "
                f"Transitions: {summary['transition_count']} "
                f"(Visible: {summary['visible_transition_count']}, "
                f"Silent/τ: {summary['silent_transition_count']}) | "
                f"Arcs: {summary['arc_count']} | "
                f"Initial marking: {im_text} ({im_places} token place(s)) | "
                f"Final marking: {fm_text} ({fm_places} token place(s))."
            )
            self.marking_label.setText(
                f"Initial marking: {im_text}  |  Final marking: {fm_text}  |  "
                "Tip: tarik diagram dengan mouse (pan) atau gunakan Zoom / Fit to view."
            )
            self._set_controls_enabled(True)
            self.fit_to_view()
            self.model_changed.emit(self.get_active_model())
            return True
        except Exception as error:
            self._invalidate_active_model()
            self._show_render_error(str(error))
            return False

    def _invalidate_active_model(self) -> None:
        had_model = self._active_result is not None
        self._gviz = None
        self._svg_item = None
        self._algorithm = ""
        self._active_result = None
        self.view.setScene(QGraphicsScene(self.view))
        self._svg_renderer = None
        self.algorithm_label.setText("Algoritma: belum ada model")
        self.marking_label.setText("Initial marking: - | Final marking: -")
        if had_model:
            self.model_changed.emit(None)

    def clear_model(self) -> None:
        self._invalidate_active_model()
        self.status_label.setObjectName("WarnBanner")
        self.status_label.setStyleSheet("")
        self.status_label.setText("Belum ada hasil discovery.")
        self._set_controls_enabled(False)

    def fit_to_view(self) -> None:
        if self._svg_item is not None:
            bounds = self._svg_item.boundingRect()
            if not bounds.isEmpty():
                self.view.fitInView(bounds, Qt.AspectRatioMode.KeepAspectRatio)

    def export_dialog(self, default_format: str = "svg") -> None:
        if self._gviz is None:
            return
        ext = "png" if default_format.lower() == "png" else "svg"
        file_filter = "PNG (*.png);;SVG (*.svg)" if ext == "png" else "SVG (*.svg);;PNG (*.png)"
        path, selected_filter = QFileDialog.getSaveFileName(
            self, "Ekspor Diagram Petri Net", f"petri_net.{ext}", file_filter
        )
        if not path:
            return
        suffix = Path(path).suffix.lower()
        if suffix not in {".svg", ".png"}:
            suffix = ".png" if "PNG" in selected_filter else ".svg"
            path = f"{path}{suffix}"
        self.export_to_path(path)

    def export_to_path(self, path: str | Path) -> bool:
        """Ekspor diagram Petri Net ke berkas PNG atau SVG tanpa crash jika gagal."""
        if self._gviz is None:
            self._show_render_error("Belum ada model untuk diekspor.")
            return False
        try:
            ensure_graphviz_in_path()
            visualizer.save(self._gviz, str(path))
            self.status_label.setObjectName("InfoBanner")
            self.status_label.setStyleSheet("")
            self.status_label.setText(f"Diagram berhasil diekspor: {path}")
            return True
        except Exception as error:
            self._show_render_error(f"Gagal mengekspor diagram: {error}")
            return False

    def _scale_view(self, factor: float) -> None:
        if self._svg_item is not None:
            self.view.scale(factor, factor)

    def _set_controls_enabled(self, enabled: bool) -> None:
        for button in (
            self.btn_zoom_in,
            self.btn_zoom_out,
            self.btn_fit,
            self.btn_export_png,
            self.btn_export_svg,
        ):
            button.setEnabled(enabled)

    def _show_render_error(self, message: str) -> None:
        self._set_controls_enabled(False)
        self.status_label.setObjectName("ErrorBanner")
        self.status_label.setStyleSheet("")
        self.status_label.setText(f"Gagal menampilkan Petri Net: {message}")
        self.render_failed.emit(message)
