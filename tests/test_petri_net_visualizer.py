from __future__ import annotations

import gc
import os
import shutil
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
import pm4py
import pytest
from PySide6.QtWidgets import QApplication

from src.event_log_filter import EventLogFilterWidget, filter_event_log
from src.main_window import MainWindow
from src.petri_net_visualizer import PetriNetVisualizerWidget
from src.preprocessing import ensure_graphviz_in_path


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _model():
    frame = pd.DataFrame(
        {
            "case:concept:name": ["1", "1", "2", "2"],
            "concept:name": ["A", "B", "A", "B"],
            "time:timestamp": pd.date_range("2024-01-01", periods=4, freq="h"),
        }
    )
    frame = pm4py.format_dataframe(
        frame,
        case_id="case:concept:name",
        activity_key="concept:name",
        timestamp_key="time:timestamp",
    )
    return pm4py.discover_petri_net_inductive(frame)


_VALID_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50"><rect width="100" height="50"/></svg>'


@pytest.fixture
def viz_widget(qapp):
    widget = PetriNetVisualizerWidget()
    yield widget
    widget.clear_model()
    widget.close()
    widget.deleteLater()
    qapp.processEvents()


def test_visualizer_renders_valid_model_mocked(viz_widget):
    net, im, fm = _model()
    mock_gviz = MagicMock()
    mock_gviz.pipe.return_value = _VALID_SVG

    widget = viz_widget
    with patch("src.petri_net_visualizer.visualizer.apply", return_value=mock_gviz):
        ok = widget.set_discovery_result(
            {"algorithm": "Alpha Miner", "net": net, "im": im, "fm": fm},
            algorithm="Alpha Miner",
        )
    assert ok is True
    assert widget._svg_item is not None
    assert widget.btn_zoom_in.isEnabled()
    assert widget.btn_zoom_out.isEnabled()
    assert widget.btn_fit.isEnabled()
    assert widget.btn_export_png.isEnabled()
    assert widget.btn_export_svg.isEnabled()
    assert "Places:" in widget.status_label.text()
    assert "Transitions:" in widget.status_label.text()
    assert "Arcs:" in widget.status_label.text()
    assert "Initial marking:" in widget.status_label.text()
    assert "Final marking:" in widget.status_label.text()
    assert "Initial marking:" in widget.marking_label.text()
    assert "Final marking:" in widget.marking_label.text()
    assert "[" in widget.marking_label.text()
    active = widget.get_active_model()
    assert active is not None
    assert active["algorithm"] == "Alpha Miner"
    assert active["net"] is net


def test_visualizer_reads_algorithm_from_result_and_enables_pan(viz_widget):
    net, im, fm = _model()
    mock_gviz = MagicMock()
    mock_gviz.pipe.return_value = _VALID_SVG

    widget = viz_widget
    from PySide6.QtWidgets import QGraphicsView

    assert widget.view.dragMode() == QGraphicsView.DragMode.ScrollHandDrag
    with patch("src.petri_net_visualizer.visualizer.apply", return_value=mock_gviz):
        ok = widget.set_discovery_result({"algorithm": "Inductive Miner", "net": net, "im": im, "fm": fm})
    assert ok is True
    assert "Inductive Miner" in widget.algorithm_label.text()
    assert widget.get_active_model()["algorithm"] == "Inductive Miner"
    widget.clear_model()
    assert widget.get_active_model() is None


def test_visualizer_rejects_empty_model(viz_widget):
    empty_net = pm4py.objects.petri_net.obj.PetriNet("empty")
    marking = pm4py.objects.petri_net.obj.Marking()
    widget = viz_widget
    assert widget.set_model(empty_net, marking, marking) is False
    assert "Model Petri Net kosong" in widget.status_label.text()


def test_visualizer_rejects_incomplete_discovery_result(viz_widget):
    net, im, _ = _model()
    widget = viz_widget
    assert widget.set_discovery_result({}) is False
    assert "net, im, dan fm" in widget.status_label.text()
    assert widget.set_discovery_result({"net": net, "im": im}) is False
    assert "net, im, dan fm" in widget.status_label.text()


def test_visualizer_handles_render_error(viz_widget):
    net, im, fm = _model()
    widget = viz_widget
    with patch("src.petri_net_visualizer.visualizer.apply", side_effect=RuntimeError("dot failed")):
        ok = widget.set_model(net, im, fm, "Alpha Miner")
    assert ok is False
    assert "dot failed" in widget.status_label.text()
    assert not widget.btn_export_png.isEnabled()


def test_visualizer_handles_export_error(viz_widget, tmp_path):
    net, im, fm = _model()
    mock_gviz = MagicMock()
    mock_gviz.pipe.return_value = _VALID_SVG
    widget = viz_widget
    with patch("src.petri_net_visualizer.visualizer.apply", return_value=mock_gviz):
        assert widget.set_model(net, im, fm, "Alpha Miner") is True

    with patch("src.petri_net_visualizer.visualizer.save", side_effect=OSError("disk full")):
        assert widget.export_to_path(tmp_path / "out.png") is False
    assert "Gagal mengekspor diagram" in widget.status_label.text()


@pytest.mark.skipif(
    ensure_graphviz_in_path() is None and shutil.which("dot") is None,
    reason="Graphviz executable 'dot' belum tersedia",
)
def test_visualizer_renders_and_exports_png_svg_with_graphviz(qapp, tmp_path):
    net, im, fm = _model()
    widget = PetriNetVisualizerWidget()
    try:
        assert widget.set_model(net, im, fm, "Inductive Miner") is True
        png_path = tmp_path / "petri.png"
        svg_path = tmp_path / "petri.svg"
        assert widget.export_to_path(png_path) is True
        assert widget.export_to_path(svg_path) is True
        assert png_path.exists() and png_path.stat().st_size > 0
        assert svg_path.exists() and svg_path.stat().st_size > 0
    finally:
        widget.clear_model()
        widget.close()
        widget.deleteLater()
        qapp.processEvents()


def test_main_window_set_petri_net_result(qapp):
    net, im, fm = _model()
    mock_gviz = MagicMock()
    mock_gviz.pipe.return_value = _VALID_SVG
    window = MainWindow()
    try:
        with patch("src.petri_net_visualizer.visualizer.apply", return_value=mock_gviz):
            ok = window.set_petri_net_result({"net": net, "im": im, "fm": fm}, algorithm="Alpha Miner")
        assert ok is True
        assert "Alpha Miner" in window.petri_net_visualizer.algorithm_label.text()
    finally:
        window.clear_discovery_results()
        window.close()
        window.deleteLater()
        qapp.processEvents()


def test_filter_event_log_and_reset_preserves_original(qapp):
    df = pd.DataFrame(
        {
            "case:concept:name": ["C1", "C1", "C2", "C2", "C3"],
            "concept:name": ["Start", "Approve", "Start", "Reject", "Start"],
            "org:resource": ["Alice", "Bob", "Alice", "Charlie", "Alice"],
            "time:timestamp": pd.to_datetime(
                [
                    "2024-01-01 08:00:00",
                    "2024-01-01 09:00:00",
                    "2024-01-02 10:00:00",
                    "2024-01-02 11:00:00",
                    "2024-01-03 12:00:00",
                ]
            ),
        }
    )
    original_copy = df.copy()

    # Filter aktivitas
    f_act, s_act = filter_event_log(df, activities=["Approve"])
    assert len(f_act) == 1
    assert s_act.cases_before == 3 and s_act.events_before == 5
    assert s_act.cases_after == 1 and s_act.events_after == 1

    # Filter case ID
    f_case, s_case = filter_event_log(df, case_ids=["C2"])
    assert len(f_case) == 2
    assert s_case.cases_after == 1

    # Filter atribut
    f_attr, s_attr = filter_event_log(df, attribute_name="org:resource", attribute_value="ali")
    assert len(f_attr) == 3
    assert s_attr.cases_after == 3

    # Filter rentang waktu
    f_time, _ = filter_event_log(df, start_time="2024-01-02 00:00:00", end_time="2024-01-02 23:59:59")
    assert len(f_time) == 2

    # Pastikan event log asli tidak rusak
    pd.testing.assert_frame_equal(df, original_copy)

    # Uji widget & reset filter
    widget = EventLogFilterWidget()
    widget.set_dataframe(df)
    widget.activity_input.setText("Approve")
    summary = widget.apply_filter()
    assert summary is not None and summary.events_after == 1
    widget.reset_filter()
    assert "Sebelum filter: 3 case, 5 event | Sesudah filter: 3 case, 5 event" in widget.summary_label.text()
