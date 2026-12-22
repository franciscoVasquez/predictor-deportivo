import json
from pathlib import Path

import pytest

from predictor import schema
from predictor.export import write_json

DOCS_DATA = Path(__file__).resolve().parents[1] / "docs" / "data"


@pytest.mark.parametrize("path", sorted(DOCS_DATA.glob("*.json")), ids=lambda p: p.name)
def test_published_json_matches_schema(path):
    schema.validate(path.name, json.loads(path.read_text(encoding="utf-8")))


def test_every_published_json_has_a_schema():
    missing = [p.name for p in DOCS_DATA.glob("*.json") if schema.schema_for(p.name) is None]
    assert missing == []


def football_payload():
    """JSON de LaLiga con al menos un partido: en los parones no hay próximos y se usa uno de los últimos jugados."""
    data = json.loads((DOCS_DATA / "predictions_SP1.json").read_text(encoding="utf-8"))
    data["matches"] = data["matches"] or data["recent"][:1]
    assert data["matches"], "hace falta algún partido en el JSON publicado"
    return data


def test_missing_field_names_file_and_path():
    data = football_payload()
    del data["matches"][0]["model"]["home"]
    with pytest.raises(schema.SchemaError, match=r"predictions_SP1\.json.*matches\[0\]\.model\.home: falta"):
        schema.validate("predictions_SP1.json", data)


def test_wrong_type_is_reported():
    data = football_payload()
    data["matches"][0]["home"] = 3
    with pytest.raises(schema.SchemaError, match=r"matches\[0\]\.home: debería ser texto"):
        schema.validate("predictions_SP1.json", data)


def test_bool_is_not_a_number_and_null_needs_opt():
    assert schema.errors(True, schema.NUM)
    assert schema.errors(None, str)
    assert not schema.errors(None, schema.Opt(str))
    assert not schema.errors({"a": 1}, {"a": int, "b?": str})


def test_write_json_refuses_broken_payload(tmp_path):
    data = football_payload()
    data.pop("matches")
    with pytest.raises(schema.SchemaError, match="matches: falta"):
        write_json(tmp_path / "predictions_SP1.json", data)
    assert not (tmp_path / "predictions_SP1.json").exists()
    write_json(tmp_path / "otro.json", {"libre": 1})     # sin esquema: se escribe tal cual


def test_leagues_json_follows_config():
    from predictor.config import load_config
    from predictor.export import leagues_payload

    data = leagues_payload(load_config()["football"])
    schema.validate("leagues.json", data)
    codes = [lg["code"] for lg in data["football"]]
    assert codes[:3] == ["SP1", "E0", "D1"] and {"I1", "F1"} <= set(codes)
    assert next(lg for lg in data["football"] if lg["code"] == "E0")["short"] == "Premier"
