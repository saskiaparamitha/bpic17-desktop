
from collections import Counter


def get_event_timestamp(event):
    """
    Mengambil timestamp event.
    """

    timestamp = event.get("time:timestamp")

    if timestamp is None:
        raise ValueError(
            "Event tidak memiliki time:timestamp."
        )

    return timestamp


def format_timestamp(timestamp):
    """
    Mengubah objek timestamp menjadi string ISO-8601 yang konsisten.
    """

    if hasattr(timestamp, "isoformat"):
        return timestamp.isoformat()

    return str(timestamp)


def calculate_case_duration(trace):
    """
    Menghitung durasi case:
    timestamp terakhir dikurangi timestamp pertama.
    Hasil dalam hari.
    """

    if len(trace) == 0:
        return None

    timestamps = [
        get_event_timestamp(event)
        for event in trace
    ]

    first_timestamp = min(timestamps)
    last_timestamp = max(timestamps)

    duration = last_timestamp - first_timestamp

    return duration.total_seconds() / 86400



def get_case_trace(event_log, case_id):
    """
    Mengambil trace berdasarkan Case ID.
    Pencarian dilakukan menggunakan atribut trace.
    """

    target_id = str(case_id).strip()

    for trace in event_log:

        # Mengambil Case ID dari atribut trace
        current_id = trace.attributes.get(
            "concept:name"
        )

        # Alternatif nama atribut
        if current_id is None:
            current_id = trace.attributes.get(
                "case:concept:name"
            )

        # Membandingkan Case ID
        if (
            current_id is not None
            and str(current_id).strip() == target_id
        ):
            return trace

    return None



def generate_overview(event_log):
    """
Menghasilkan statistik dasar event log.
    """

    total_cases = len(event_log)

    total_events = 0
    activity_counter = Counter()

    all_timestamps = []

    case_durations = []

    # Memeriksa seluruh trace
    for trace in event_log:

        total_events += len(trace)

        for event in trace:

            activity = event.get("concept:name")

            if activity is not None:
                activity_counter[activity] += 1

            all_timestamps.append(
                get_event_timestamp(event)
            )

        # Menghitung durasi case
        duration = calculate_case_duration(trace)

        if duration is not None:
            case_durations.append(duration)

    # Rata-rata cycle time dalam hari
    mean_cycle_time = (
        sum(case_durations) / len(case_durations)
        if case_durations else None
    )

    # Rentang timestamp
    if all_timestamps:
        start_time = min(all_timestamps)
        end_time = max(all_timestamps)
    else:
        start_time = None
        end_time = None

    return {
        "total_cases": total_cases,
        "total_events": total_events,
        "activity_frequency": dict(
            activity_counter.most_common()
        ),
        "start_time": start_time,
        "end_time": end_time,
        "case_durations": case_durations,
        "mean_cycle_time_days": mean_cycle_time
    }
