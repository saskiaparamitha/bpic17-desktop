"""
Unit & integration test GUI desktop PySide6 (Anggota 5).

Menguji:
- Impor XES valid dan penolakan file rusak/invalid tanpa crash
- Background worker threads (LoadXesWorker, AnalysisWorker, ExportWorker)
- Kesesuaian angka di layar GUI dengan output backend Anggota 1-4
- Case Explorer: pencarian Case ID, penandaan event bukti, lifecycle & resource
- Tombol Reset/Re-run dan pembersihan hasil otomatis saat memuat XES baru
- Ekspor CSV dari GUI & dialog About (versi Python dan PM4Py)
"""

from __future__ import annotations

import os
import platform
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pm4py
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from helpers import event, write_xes
from src.analysis_115_118 import run_all_115_118
from src.analysis_117 import run_all_117
from src.analysis_1122 import analyze_1122
from src.data_loader import load_xes
from src.exporter import DEFAULT_EVIDENCE_FILENAME, DEFAULT_SUMMARY_FILENAME
from src.main_window import AboutDialog, MainWindow

FRAUD = "W_Assess Potential Fraud"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _wait_until(app: QApplication, condition, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        app.processEvents()
        if time.monotonic() > deadline:
            raise TimeoutError("Timeout menunggu background worker selesai.")
        time.sleep(0.01)
    app.processEvents()


def _sample_traces_one() -> list[dict]:
    return [
        {
            "case_id": "CASE_MATCH",
            "events": [
                event("A_Create Application", "2017-01-01T00:00:00+00:00", resource="U1"),
                event(FRAUD, "2017-01-02T00:00:00+00:00", lifecycle="complete", resource="U1"),
                event("O_Cancelled", "2017-01-03T00:00:00+00:00", resource="U2"),
                event("W_Call after offers", "2017-01-04T00:00:00+00:00", resource="U3"),
                event(FRAUD, "2017-01-05T00:00:00+00:00", lifecycle="complete", resource="U1"),
                event("O_Accepted", "2017-01-06T00:00:00+00:00", resource="U2"),
            ],
        },
        {
            "case_id": "CASE_CANCEL_END",
            "events": [
                event("A_Create Application", "2017-02-01T00:00:00+00:00", resource="U4"),
                event("O_Refused", "2017-02-02T00:00:00+00:00", resource="U5"),
                event("O_Cancelled", "2017-02-03T00:00:00+00:00", resource="U5"),
            ],
        },
    ]


def _sample_traces_two() -> list[dict]:
    return [
        {
            "case_id": "SECOND_LOG_CASE",
            "events": [
                event("A_Create Application", "2017-03-01T00:00:00+00:00", resource="U9"),
                event("W_Validate application", "2017-03-02T00:00:00+00:00", resource="U9"),
            ],
        }
    ]


def test_gui_full_workflow_load_analyze_explorer_reset_reload_export(
    qapp, tmp_path, monkeypatch
):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))

    xes_one = write_xes(tmp_path, _sample_traces_one(), "one.xes")
    xes_two = write_xes(tmp_path, _sample_traces_two(), "two.xes")
    bad_file = tmp_path / "corrupt.xes"
    bad_file.write_text("<not-valid-xml", encoding="utf-8")

    win = MainWindow()
    win.show()

    # 1. Uji impor file rusak -> error jelas, tidak crash
    win.load_xes_file(bad_file)
    _wait_until(qapp, lambda: win._active_worker is None)
    assert win._loaded_info is None
    assert win.dataset_error_banner.isVisible()
    assert "Gagal memuat XES" in win.dataset_error_banner.text()

    # 2. Muat file XES valid pertama
    win.load_xes_file(xes_one)
    _wait_until(qapp, lambda: win._active_worker is None and win._loaded_info is not None)
    assert not win.dataset_error_banner.isVisible()
    assert win.ds_cases_val.text() == "2"
    assert win.ds_events_val.text() == "9"
    assert "one.xes" in win.active_dataset_label.text()

    # 3. Jalankan semua analisis lewat worker
    win.run_analysis("all")
    _wait_until(
        qapp,
        lambda: win._active_worker is None and len(win._analysis_results) == 8,
    )

    # Cocokkan angka di GUI dengan backend langsung
    raw_log = load_xes(xes_one)["event_log"]
    exp_117 = run_all_117(raw_log)
    exp_115_118 = run_all_115_118(raw_log)
    exp_1122 = analyze_1122(raw_log)

    assert win.table_117_summary.item(0, 3).text() == f"{exp_117['11.7A']['summary']['case_count']:,}"
    assert win.table_117_summary.item(2, 3).text() == f"{exp_117['11.7C']['summary']['case_count']:,}"
    assert win.table_117_summary.item(4, 3).text() == f"{exp_117['11.7E']['summary']['case_count']:,}"
    assert win.val_1122_count.text() == f"{exp_1122['summary']['case_count']:,}"
    assert win.val_1122_denom.text() == f"{exp_1122['summary']['denominator']:,}"
    assert str(exp_115_118["11.15"]["summary"]["case_count"]) in win.val_115_count.text()
    assert str(exp_115_118["11.18"]["summary"]["case_count"]) in win.val_118_count.text()

    # 4. Uji Case Explorer untuk 11.22 (urutan trace + penandaan evidence + lifecycle/resource)
    found = win.case_explorer.open_case("CASE_MATCH", exercise_code="11.22")
    assert found is True
    assert win.case_explorer.trace_table.rowCount() == 6
    # Baris ke-3 (index 2) adalah O_Cancelled (BUKTI #1 cancelled), baris ke-6 (index 5) O_Accepted
    assert "BUKTI" in win.case_explorer.trace_table.item(2, 1).text()
    assert "cancelled" in win.case_explorer.trace_table.item(2, 1).text()
    assert win.case_explorer.trace_table.item(2, 4).text() == "complete"
    assert win.case_explorer.trace_table.item(2, 5).text() == "U2"
    assert "BUKTI" in win.case_explorer.trace_table.item(5, 1).text()
    assert "accepted" in win.case_explorer.trace_table.item(5, 1).text()

    # Toggle "Hanya tampilkan event bukti"
    win.case_explorer.evidence_only_check.setChecked(True)
    assert win.case_explorer.trace_table.rowCount() == 2
    win.case_explorer.evidence_only_check.setChecked(False)
    assert win.case_explorer.trace_table.rowCount() == 6

    # 5. Uji Ekspor CSV dari GUI
    export_dir = tmp_path / "gui_exports"
    win.export_dir_edit.setText(str(export_dir))
    win.export_to_csv()
    _wait_until(qapp, lambda: win._active_worker is None)
    assert (export_dir / DEFAULT_SUMMARY_FILENAME).is_file()
    assert (export_dir / DEFAULT_EVIDENCE_FILENAME).is_file()

    # 6. Uji Reset hasil tanpa membuka ulang file XES, lalu Re-run
    win.reset_all_analyses()
    assert len(win._analysis_results) == 0
    assert win._loaded_info is not None
    assert win.val_1122_count.text() == "-"

    win.run_analysis("11.22")
    _wait_until(
        qapp,
        lambda: win._active_worker is None and "11.22" in win._analysis_results,
    )
    assert win.val_1122_count.text() == "1"

    # 7. Memuat file XES baru otomatis menghapus hasil lama
    win.load_xes_file(xes_two)
    _wait_until(qapp, lambda: win._active_worker is None and win._loaded_info is not None)
    assert len(win._analysis_results) == 0
    assert win.ds_cases_val.text() == "1"
    assert win.val_1122_count.text() == "-"
    assert "two.xes" in win.active_dataset_label.text()

    win.close()


def test_about_dialog_shows_python_and_pm4py_versions(qapp):
    dlg = AboutDialog()
    labels_text = " ".join(
        lbl.text() for lbl in dlg.findChildren(type(dlg.layout().itemAt(0).widget()))
    )
    assert platform.python_version() in labels_text
    assert pm4py.__version__ in labels_text
    dlg.close()
