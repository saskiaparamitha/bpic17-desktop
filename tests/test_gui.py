"""
Unit & integration test GUI desktop PySide6 (Desain General-Purpose ala Fluxicon Disco).

Menguji:
- Navigasi Sidebar 6 menu fungsional (tanpa tab bernama "Exercise")
- Impor XES & XES.GZ valid, pemetaan org:group (Sepsis-style), dan penolakan file rusak tanpa crash
- Background workers (LoadXesWorker, PrepareLogWorker, DiscoFilterWorker, ExportWorker)
- Penerapan Filter Case-Level ala Disco (Attribute, Endpoints, Follower/Rework/Same Resource)
  dan verifikasi kecocokan angka dengan backend
- Cases & Variants Explorer (panel Variants, pencarian Case ID, highlight kuning event bukti)
- Process Map (DFG Frequency & Performance), Reset Filter, Subset Preprocessing,
  ganti berkas XES baru, Ekspor CSV dinamis, dan dialog About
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
from src.contracts import create_filter_rule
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


def _write_sepsis_style_xes(tmp_path) -> object:
    """Membuat XES sintetis bergaya Sepsis Cases dengan atribut org:group (tanpa org:resource)."""
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<log xes.version="1.0" xmlns="http://www.xes-standard.org/">
  <trace>
    <string key="concept:name" value="PATIENT_01"/>
    <event>
      <string key="concept:name" value="ER Registration"/>
      <date key="time:timestamp" value="2015-01-01T08:00:00+00:00"/>
      <string key="lifecycle:transition" value="complete"/>
      <string key="org:group" value="A"/>
    </event>
    <event>
      <string key="concept:name" value="Release A"/>
      <date key="time:timestamp" value="2015-01-03T08:00:00+00:00"/>
      <string key="lifecycle:transition" value="complete"/>
      <string key="org:group" value="B"/>
    </event>
  </trace>
</log>
"""
    path = tmp_path / "sepsis_sample.xes"
    path.write_text(xml, encoding="utf-8")
    return path


def test_gui_disco_general_purpose_workflow(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))

    xes_one = write_xes(tmp_path, _sample_traces_one(), "loan_sample.xes")
    xes_sepsis = _write_sepsis_style_xes(tmp_path)
    bad_file = tmp_path / "corrupt.xes"
    bad_file.write_text("<not-valid-xml", encoding="utf-8")

    win = MainWindow()
    win.show()

    # 0. Pastikan Sidebar tidak memakai menu bernomor soal "Exercise"
    nav_texts = [win.sidebar.item(i).text() for i in range(win.sidebar.count())]
    assert len(nav_texts) == 8  # 6 menu Tahap 1 + Process Discovery/Petri Net (F09-F10) + Evaluasi (F11-F12)
    assert all("Exercise" not in txt for txt in nav_texts)

    # 1. Uji impor file rusak -> pesan error jelas, tidak crash
    win.load_xes_file(bad_file)
    _wait_until(qapp, lambda: win._active_worker is None)
    assert win._prepared_info is None
    assert win.dataset_error_banner.isVisible()
    assert "Gagal memuat XES" in win.dataset_error_banner.text()

    # 2. Muat file XES valid pertama
    win.load_xes_file(xes_one)
    _wait_until(qapp, lambda: win._active_worker is None and win._prepared_info is not None)
    assert not win.dataset_error_banner.isVisible()
    assert win.ds_cases_val.text() == "2"
    assert win.ds_events_val.text() == "9"
    assert int(win.ds_activities_val.text()) == 6
    assert "loan_sample.xes" in win.active_dataset_label.text()
    assert win.case_explorer.variant_table.rowCount() == 3  # All Cases + 2 variants

    # 3. Terapkan Follower Filter (O_Cancelled eventually followed by O_Accepted)
    win.apply_filter_rules(
        [
            create_filter_rule(
                "follower",
                "O_Cancelled -> O_Accepted",
                {
                    "first_activity": "O_Cancelled",
                    "second_activity": "O_Accepted",
                    "relation": "eventually",
                },
            )
        ],
        result_code="FOLLOW_CANCEL_ACC",
    )
    _wait_until(
        qapp,
        lambda: win._active_worker is None and win._active_filter_result is not None,
    )
    assert win._active_filter_result["summary"]["case_count"] == 1
    assert win._active_filter_result["summary"]["denominator"] == 2
    assert "1 / 2" in win.st_cases_val.text()

    # 4. Periksa Case Explorer & highlight bukti filter
    assert win.case_explorer.open_case("CASE_MATCH") is True
    assert win.case_explorer.trace_table.rowCount() == 6
    assert "BUKTI" in win.case_explorer.trace_table.item(2, 1).text()
    assert "BUKTI" in win.case_explorer.trace_table.item(5, 1).text()
    win.case_explorer.evidence_only_check.setChecked(True)
    assert win.case_explorer.trace_table.rowCount() == 2
    win.case_explorer.evidence_only_check.setChecked(False)

    # 5. Simpan snapshot filter & Ekspor CSV
    win.snapshot_name_edit.setText("Cancelled_Then_Accepted")
    win.save_current_filter_snapshot()
    export_dir = tmp_path / "gui_exports"
    win.export_dir_edit.setText(str(export_dir))
    win.export_to_csv()
    _wait_until(qapp, lambda: win._active_worker is None)
    assert (export_dir / "loan_sample_summary.csv").is_file()
    assert (export_dir / "loan_sample_case_evidence.csv").is_file()

    # 5.5. Uji Event-Level Prefix Filter (A_) & Ekspor Sublog ke .xes langsung dari GUI
    win.apply_filter_rules(
        [
            create_filter_rule(
                "attribute",
                "Event Keep A_",
                {
                    "scope": "event",
                    "attribute": "concept:name",
                    "mode": "keep",
                    "match_type": "startswith",
                    "values": ["A_"],
                },
            )
        ],
        result_code="EVENT_PREFIX_A",
    )
    _wait_until(
        qapp,
        lambda: win._active_worker is None and win._active_filter_result is not None,
    )
    assert win._active_filter_result["summary"]["case_count"] == 2
    assert win._active_filter_result["summary"]["total_events"] == 2
    exported_xes = tmp_path / "sublog_A.xes"
    win.export_active_log_to_xes(exported_xes)
    _wait_until(qapp, lambda: win._active_worker is None)
    assert exported_xes.is_file()

    # 6. Reset Filter mengembalikan log penuh (2 / 2 cases)
    win.reset_filters()
    _wait_until(
        qapp,
        lambda: win._active_worker is None and win._active_filter_result is None,
    )
    assert "2 / 2" in win.st_cases_val.text()

    # 6.5. Jalankan Process Discovery (Alpha & Inductive Miner) dari GUI pada log yang sama
    win.run_alpha_discovery()
    _wait_until(
        qapp,
        lambda: win._active_worker is None and "Alpha Miner" in win.get_discovery_results(),
    )
    win.run_inductive_discovery(0.0)
    _wait_until(
        qapp,
        lambda: win._active_worker is None and "Inductive Miner" in win.get_discovery_results(),
    )
    results_map = win.get_discovery_results()
    assert set(results_map.keys()) == {"Alpha Miner", "Inductive Miner"}
    assert results_map["Alpha Miner"]["num_cases"] == results_map["Inductive Miner"]["num_cases"] == 2
    assert results_map["Alpha Miner"]["num_events"] == results_map["Inductive Miner"]["num_events"] == 9
    assert win.discovery_model_combo.count() == 2
    active_model = win.get_active_discovery_result()
    assert active_model is not None
    assert active_model["algorithm"] == "Inductive Miner"
    # Berpindah kembali ke Alpha Miner lewat pemilih model tanpa discovery ulang
    win.discovery_model_combo.setCurrentText("Alpha Miner")
    assert win.get_active_discovery_result()["algorithm"] == "Alpha Miner"

    # 6.6. Jalankan Evaluasi Soundness & Kualitas Model (F11-F12) pada kedua model
    assert win.eval_model_combo.count() == 2
    win.evaluate_all_models_from_gui()
    _wait_until(
        qapp,
        lambda: win._active_worker is None and len(win.get_evaluation_results()) == 2,
    )
    eval_map = win.get_evaluation_results()
    assert set(eval_map.keys()) == {"Alpha Miner", "Inductive Miner"}
    assert win.table_eval_comparison.rowCount() == 2

    # Berpindah ke Inductive Miner pada halaman Evaluasi -> KPI Soundness terbaca
    win.eval_model_combo.setCurrentText("Inductive Miner")
    assert win.eval_soundness_val.text() == "Sound"
    assert win.eval_fitness_val.text() != "N/A"
    assert "Ringkasan & Interpretasi Hasil" in win.eval_details_box.toPlainText()

    # Kegagalan discovery menghapus model algoritma tsb dan menampilkan banner error
    win._on_discovery_failed("Alpha Miner", "simulasi gagal")
    assert "Alpha Miner" not in win.get_discovery_results()
    assert "Alpha Miner" not in win.get_evaluation_results()
    assert win.discovery_error_banner.isVisible()
    assert "simulasi gagal" in win.discovery_error_banner.text()

    # 7. Muat dataset kedua bergaya Sepsis (org:group) -> hasil lama dibersihkan & org:group terbaca
    win.load_xes_file(xes_sepsis)
    _wait_until(qapp, lambda: win._active_worker is None and win._prepared_info is not None)
    assert len(win._saved_snapshots) == 0
    assert len(win.get_discovery_results()) == 0
    assert len(win.get_evaluation_results()) == 0
    assert win.get_active_discovery_result() is None
    assert win.ds_cases_val.text() == "1"
    assert win.ds_activities_val.text() == "2"
    assert "org:group" in win.ds_opt_val.text()
    assert win.case_explorer.open_case("PATIENT_01") is True
    assert win.case_explorer.trace_table.item(0, 5).text() == "A"

    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_about_dialog_shows_python_and_pm4py_versions(qapp):
    dlg = AboutDialog()
    labels_text = " ".join(
        lbl.text() for lbl in dlg.findChildren(type(dlg.layout().itemAt(0).widget()))
    )
    assert platform.python_version() in labels_text
    assert pm4py.__version__ in labels_text
    dlg.close()


def test_gui_new_general_purpose_filter_forms_and_xes_export(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: QMessageBox.Ok))

    xml = """<?xml version="1.0" encoding="UTF-8"?>
<log xes.version="1.0" xmlns="http://www.xes-standard.org/">
  <trace>
    <string key="concept:name" value="C1"/>
    <string key="AMOUNT_REQ" value="15000"/>
    <event>
      <string key="concept:name" value="A_SUBMITTED"/>
      <string key="lifecycle:transition" value="COMPLETE"/>
      <date key="time:timestamp" value="2011-11-01T00:30:00+01:00"/>
    </event>
    <event>
      <string key="concept:name" value="W_Task"/>
      <string key="lifecycle:transition" value="SCHEDULE"/>
      <date key="time:timestamp" value="2011-12-02T10:00:00+01:00"/>
    </event>
  </trace>
  <trace>
    <string key="concept:name" value="C2"/>
    <string key="AMOUNT_REQ" value="30000"/>
    <event>
      <string key="concept:name" value="A_SUBMITTED"/>
      <string key="lifecycle:transition" value="COMPLETE"/>
      <date key="time:timestamp" value="2011-10-31T23:30:00+01:00"/>
    </event>
  </trace>
</log>
"""
    xes_path = tmp_path / "bpic12_gui.xes"
    xes_path.write_text(xml, encoding="utf-8")

    win = MainWindow()
    win.show()
    win.load_xes_file(xes_path)
    _wait_until(qapp, lambda: win._active_worker is None and win._prepared_info is not None)

    # 1. Event-Level Prefix Form (A_)
    win.filter_type_combo.setCurrentIndex(win.filter_type_combo.findData("attribute"))
    win.f_attr_scope.setCurrentIndex(win.f_attr_scope.findData("event"))
    win.f_attr_name.setCurrentIndex(win.f_attr_name.findData("concept:name"))
    win.f_attr_mode.setCurrentIndex(win.f_attr_mode.findData("keep"))
    win.f_attr_match.setCurrentIndex(win.f_attr_match.findData("startswith"))
    win.f_attr_value.setCurrentText("A_")
    win.apply_single_current_rule()
    _wait_until(qapp, lambda: win._active_worker is None and win._active_filter_result is not None)
    assert win._active_filter_result["summary"]["case_count"] == 2
    assert win._active_filter_result["summary"]["total_events"] == 2

    # 2. Case Attribute Numeric Range Form (AMOUNT_REQ 10000..20000)
    win.filter_type_combo.setCurrentIndex(win.filter_type_combo.findData("case_attribute"))
    assert win.f_case_attr_name.findData("AMOUNT_REQ") >= 0
    win.f_case_attr_name.setCurrentIndex(win.f_case_attr_name.findData("AMOUNT_REQ"))
    win.f_case_attr_mode.setCurrentIndex(win.f_case_attr_mode.findData("range"))
    win.f_case_use_min.setChecked(True)
    win.f_case_use_max.setChecked(True)
    win.f_case_min_val.setValue(10000.0)
    win.f_case_max_val.setValue(20000.0)
    win.apply_single_current_rule()
    _wait_until(qapp, lambda: win._active_worker is None)
    assert win._active_filter_result["case_ids"] == ["C1"]

    # 3. Timeframe Started in Nov 2011 (Original TZ)
    from PySide6.QtCore import QDateTime

    win.filter_type_combo.setCurrentIndex(win.filter_type_combo.findData("timeframe"))
    win.f_tf_mode.setCurrentIndex(win.f_tf_mode.findData("started_in"))
    win.f_tf_use_start.setChecked(True)
    win.f_tf_use_end.setChecked(True)
    win.f_tf_start.setDateTime(QDateTime(2011, 11, 1, 0, 0, 0))
    win.f_tf_end.setDateTime(QDateTime(2011, 11, 30, 23, 59, 59))
    win.f_tf_orig_tz.setChecked(True)
    win.apply_single_current_rule()
    _wait_until(qapp, lambda: win._active_worker is None)
    assert win._active_filter_result["case_ids"] == ["C1"]

    win.close()
    win.deleteLater()
    qapp.processEvents()
