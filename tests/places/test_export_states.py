"""The export_states command (ADR 0025)."""

import json

import pytest
from django.core.management import CommandError, call_command

from stations.normalization import CONTIGUOUS_US
from tests.places.test_territory import layer, layer_line, square


def run(tmp_path, lines) -> str:
    osm = tmp_path / "osm"
    osm.mkdir(exist_ok=True)
    (osm / "us-test.states.geojsonseq").write_text("\n".join(lines) + "\n")
    call_command("export_states", snapshot="us-test", osm_dir=osm, data_dir=tmp_path)
    return (tmp_path / "contiguous_states.geojson").read_text()


def test_it_writes_one_state_per_line(tmp_path):
    text = run(tmp_path, layer())

    lines = text.splitlines()
    assert lines[0] == '{"type":"FeatureCollection","features":['
    assert lines[-1] == "]}"
    assert len(lines) == len(CONTIGUOUS_US) + 2
    collection = json.loads(text)
    assert collection["features"][0]["properties"] == {"state": "AL"}


def test_it_reports_what_it_wrote(tmp_path, capsys):
    run(tmp_path, layer())

    assert f"{len(CONTIGUOUS_US)} areas, {5 * len(CONTIGUOUS_US)} vertices" in (
        capsys.readouterr().out
    )


def test_the_output_does_not_change_between_runs(tmp_path):
    assert run(tmp_path, layer()) == run(tmp_path, layer())


def test_a_missing_layer_is_reported(tmp_path):
    with pytest.raises(CommandError, match="Run make osm-extract first"):
        call_command(
            "export_states", snapshot="us-test", osm_dir=tmp_path, data_dir=tmp_path
        )


def test_a_missing_state_is_reported(tmp_path):
    lines = [line for line in layer() if "US-WY" not in line]
    lines.append(
        layer_line("HI", {"type": "Polygon", "coordinates": [square(0, 0, 1)]})
    )

    with pytest.raises(CommandError, match="no boundary in the OSM layer for: WY"):
        run(tmp_path, lines)
