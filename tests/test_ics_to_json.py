import json

import pytest

from auto_update.ics_to_json import ics_to_json


@pytest.mark.parametrize(
    ("properties", "expected"),
    [
        (
            "DTSTART;VALUE=DATE:20261212\nDTEND;VALUE=DATE:20261213",
            ("2026-12-12 00:00:00", "2026-12-12 23:59:59"),
        ),
        (
            "DTSTART;VALUE=DATE:20261024\nDTEND;VALUE=DATE:20261027",
            ("2026-10-24 00:00:00", "2026-10-26 23:59:59"),
        ),
        (
            "DTSTART;VALUE=DATE:20261204\nDURATION:P3D",
            ("2026-12-04 00:00:00", "2026-12-06 23:59:59"),
        ),
        (
            "DTSTART;VALUE=DATE:20261212",
            ("2026-12-12 00:00:00", "2026-12-12 23:59:59"),
        ),
        (
            "DTSTART;TZID=Europe/Madrid:20260703T180000\nDTEND:20260703T181500Z",
            ("2026-07-03 18:00:00", "2026-07-03 20:15:00"),
        ),
        (
            "DTSTART:20260703T180000",
            ("2026-07-03 18:00:00", "2026-07-03 18:00:00"),
        ),
    ],
)
def test_import_event_dates(tmp_path, properties, expected):
    source = tmp_path / "calendar.ics"
    source.write_text(
        "BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nSUMMARY:Example\n"
        f"{properties}\nEND:VEVENT\nEND:VCALENDAR\n",
        encoding="utf-8",
    )

    (event,) = json.loads(ics_to_json(source))

    assert (event["start_date"], event["end_date"]) == expected
