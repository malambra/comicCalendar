import json
import shutil
import subprocess
import sys
from pathlib import Path


def test_generate_data_groups_imported_dates_by_year(tmp_path):
    graphs = tmp_path / "generate_graphs"
    graphs.mkdir()
    root = Path(__file__).resolve().parents[1]
    script = root / "generate_graphs" / "generate_data.py"
    shutil.copyfile(script, graphs / script.name)
    catalog = tmp_path / "comiccalendar-events"
    catalog.mkdir()
    event = {"community": "Cataluña", "province": "Barcelona", "type": "Evento"}
    events = [
        {**event, "start_date": "2025-12-31 18:00:00"},
        {**event, "start_date": "2026-01-01 00:00:00+00:00"},
        {**event, "start_date": "2026-1-2 9:00:00"},
        {**event, "start_date": "2026-12-04"},
    ]
    (catalog / "events.json").write_text(json.dumps(events), encoding="utf-8")

    subprocess.run(
        [sys.executable, "-I", "-B", "-S", script.name], cwd=graphs, check=True
    )

    data = json.loads((graphs / "events_by_year.json").read_text(encoding="utf-8"))
    expected = {"2025": 1, "2026": 3}
    assert data["eventos_totales_por_provincia_y_año"]["Barcelona"] == expected
    assert data["eventos_por_comunidad_tipo_y_año"]["Cataluña"]["Evento"] == expected
