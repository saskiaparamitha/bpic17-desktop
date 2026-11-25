
from datetime import datetime
from xml.sax.saxutils import escape

import pytest

from src.data_loader import load_xes


def write_test_xes(file_path, traces):
    """
    Membuat file XES sederhana untuk pengujian.
    Data yang dibuat hanya data sintetis, bukan BPIC17 asli.
    """

    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<log xes.version="1.0" '
        'xes.features="nested-attributes" '
        'xmlns="http://www.xes-standard.org/">'
    ]

    for trace_data in traces:

        xml.append("<trace>")

        # Menambahkan Case ID jika tersedia
        case_id = trace_data.get("case_id")

        if case_id is not None:
            xml.append(
                f'<string key="concept:name" '
                f'value="{escape(str(case_id))}"/>'
            )

        # Menambahkan event
        for event_data in trace_data.get("events", []):

            xml.append("<event>")

            activity = event_data.get("activity")
            timestamp = event_data.get("timestamp")
            lifecycle = event_data.get("lifecycle")
            resource = event_data.get("resource")

            if activity is not None:
                xml.append(
                    f'<string key="concept:name" '
                    f'value="{escape(str(activity))}"/>'
                )

            if timestamp is not None:
                xml.append(
                    f'<date key="time:timestamp" '
                    f'value="{escape(str(timestamp))}"/>'
                )

            if lifecycle is not None:
                xml.append(
                    f'<string key="lifecycle:transition" '
                    f'value="{escape(str(lifecycle))}"/>'
                )

            if resource is not None:
                xml.append(
                    f'<string key="org:resource" '
                    f'value="{escape(str(resource))}"/>'
                )

            xml.append("</event>")

        xml.append("</trace>")

    xml.append("</log>")

    file_path.write_text(
        "\n".join(xml),
        encoding="utf-8"
    )

    return file_path


def sample_trace():
    """
    Membuat satu trace sintetis yang valid.
    """

    return {
        "case_id": "CASE001",
        "events": [
            {
                "activity": "A_Create Application",
                "timestamp": "2020-01-01T08:00:00.000+00:00",
                "lifecycle": "complete",
                "resource": "User001"
            },
            {
                "activity": "A_Submitted",
                "timestamp": "2020-01-01T09:00:00.000+00:00",
                "lifecycle": "complete",
                "resource": "User001"
            }
        ]
    }


# ==========================================
# TEST 1: FILE XES TIDAK DITEMUKAN
# ==========================================

def test_file_not_found(tmp_path):

    file_path = tmp_path / "tidak_ada.xes"

    with pytest.raises(FileNotFoundError):
        load_xes(file_path)


# ==========================================
# TEST 2: EKSTENSI FILE TIDAK VALID
# ==========================================

def test_invalid_extension(tmp_path):

    file_path = tmp_path / "file.txt"

    file_path.write_text(
        "Contoh file dengan format salah",
        encoding="utf-8"
    )

    with pytest.raises(ValueError, match="berformat"):
        load_xes(file_path)


# ==========================================
# TEST 3: FILE XES RUSAK
# ==========================================

def test_corrupt_file(tmp_path):

    file_path = tmp_path / "corrupt.xes"

    file_path.write_text(
        "<log><trace><event>",
        encoding="utf-8"
    )

    with pytest.raises(ValueError, match="Gagal membaca"):
        load_xes(file_path)


# ==========================================
# TEST 4: FILE XES VALID
# ==========================================

def test_valid_xes(tmp_path):

    file_path = tmp_path / "valid.xes"

    write_test_xes(
        file_path,
        [sample_trace()]
    )

    result = load_xes(file_path)

    assert result["status"] == "Berhasil diimpor"
    assert result["total_cases"] == 1
    assert result["total_events"] == 2

    assert result["file_name"] == "valid.xes"

    assert "concept:name" in result["event_attributes"]
    assert "time:timestamp" in result["event_attributes"]

    assert "lifecycle:transition" in (
        result["optional_attributes_detected"]
    )

    assert "org:resource" in (
        result["optional_attributes_detected"]
    )


# ==========================================
# TEST 5: ATRIBUT WAJIB HILANG
# ==========================================

def test_missing_required_attribute(tmp_path):

    file_path = tmp_path / "missing_attribute.xes"

    trace = {
        "case_id": "CASE002",
        "events": [
            {
                # concept:name sengaja tidak diberikan
                "timestamp": "2020-01-01T08:00:00.000+00:00"
            }
        ]
    }

    write_test_xes(
        file_path,
        [trace]
    )

    with pytest.raises(
        ValueError,
        match="concept:name"
    ):
        load_xes(file_path)


# ==========================================
# TEST 6: CASE ID TIDAK TERSEDIA
# ==========================================

def test_missing_case_id(tmp_path):

    file_path = tmp_path / "missing_case_id.xes"

    trace = {
        # Case ID sengaja tidak diberikan
        "events": [
            {
                "activity": "A_Create Application",
                "timestamp": "2020-01-01T08:00:00.000+00:00"
            }
        ]
    }

    write_test_xes(
        file_path,
        [trace]
    )

    with pytest.raises(
        ValueError,
        match="Case ID"
    ):
        load_xes(file_path)


# ==========================================
# TEST 7: EVENT LOG KOSONG
# ==========================================

def test_empty_log(tmp_path):

    file_path = tmp_path / "empty.xes"

    write_test_xes(
        file_path,
        []
    )

    with pytest.raises(
        ValueError,
        match="Event log kosong"
    ):
        load_xes(file_path)


# ==========================================
# TEST 8: PARSING TIMESTAMP
# ==========================================

def test_timestamp_parsing(tmp_path):

    file_path = tmp_path / "timestamp.xes"

    write_test_xes(
        file_path,
        [sample_trace()]
    )

    result = load_xes(file_path)

    event_log = result["event_log"]

    timestamp = event_log[0][0].get(
        "time:timestamp"
    )

    assert timestamp is not None
    assert isinstance(timestamp, datetime)
