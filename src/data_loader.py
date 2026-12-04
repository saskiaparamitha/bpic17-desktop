
from pathlib import Path
import pm4py


# Atribut wajib pada setiap event
REQUIRED_EVENT_ATTRIBUTES = [
    "concept:name",
    "time:timestamp"
]

# Atribut tambahan yang dideteksi jika tersedia
OPTIONAL_ATTRIBUTES = [
    "lifecycle:transition",
    "org:resource",
    "org:group"
]


def get_trace_case_id(trace):
    """
    Mengambil Case ID dari atribut trace.
    Mendukung dua kemungkinan nama atribut.
    """

    case_id = trace.attributes.get("concept:name")

    if case_id is None:
        case_id = trace.attributes.get(
            "case:concept:name"
        )

    return case_id


def load_xes(file_path):
    """
    Membaca file XES menggunakan PM4Py,
    memvalidasi atribut, dan mengembalikan
    informasi dataset.
    """

    path = Path(file_path)

    # 1. Memeriksa ekstensi file
    if path.suffix.lower() != ".xes":
        raise ValueError(
            "File harus berformat .xes"
        )

    # 2. Memeriksa keberadaan file
    if not path.is_file():
        raise FileNotFoundError(
            f"File XES tidak ditemukan: {path}"
        )

    # 3. Membaca dataset menggunakan PM4Py
    try:
        event_log = pm4py.read_xes(
            str(path),
            return_legacy_log_object=True
        )

    except Exception as error:
        raise ValueError(
            f"Gagal membaca file XES: {error}"
        ) from error

    # 4. Memeriksa apakah log kosong
    if len(event_log) == 0:
        raise ValueError(
            "Event log kosong: tidak memiliki case/trace."
        )

    # 5. Memeriksa Case ID pada setiap trace
    missing_case_ids = []

    for index, trace in enumerate(event_log):

        case_id = get_trace_case_id(trace)

        if case_id is None or not str(case_id).strip():
            missing_case_ids.append(index + 1)

    if missing_case_ids:
        raise ValueError(
            "Case ID tidak ditemukan pada trace: "
            + str(missing_case_ids[:10])
        )

    # 6. Memvalidasi atribut event
    event_attributes = set()
    trace_attributes = set()

    missing_event_attributes = {
        attr: 0
        for attr in REQUIRED_EVENT_ATTRIBUTES
    }

    total_events = 0

    for trace in event_log:

        trace_attributes.update(
            trace.attributes.keys()
        )

        for event in trace:

            total_events += 1

            event_attributes.update(event.keys())

            for attr in REQUIRED_EVENT_ATTRIBUTES:

                value = event.get(attr)

                if value is None or (
                    isinstance(value, str) and not value.strip()
                ):
                    missing_event_attributes[attr] += 1

    if total_events == 0:
        raise ValueError(
            "Event log tidak memiliki event."
        )

    # 7. Memastikan atribut wajib tersedia
    invalid_attributes = {
        attr: count
        for attr, count in missing_event_attributes.items()
        if count > 0
    }

    if invalid_attributes:

        details = ", ".join(
            f"{attr} ({count} event)"
            for attr, count in invalid_attributes.items()
        )

        raise ValueError(
            "Atribut wajib tidak tersedia atau kosong: "
            + details
        )

    # 8. Mendeteksi atribut opsional
    detected_optional = [
        attr
        for attr in OPTIONAL_ATTRIBUTES
        if attr in event_attributes
    ]

    # 9. Menggabungkan informasi atribut
    available_attributes = sorted(
        event_attributes | trace_attributes
    )

    # 10. Menghitung jumlah case dan event
    total_cases = len(event_log)

    # 11. Mengembalikan informasi dataset
    return {
        "event_log": event_log,
        "file_name": path.name,
        "file_path": str(path.resolve()),
        "status": "Berhasil diimpor",
        "total_cases": total_cases,
        "total_events": total_events,
        "attributes": available_attributes,
        "event_attributes": sorted(event_attributes),
        "trace_attributes": sorted(trace_attributes),
        "optional_attributes_detected": detected_optional
    }
