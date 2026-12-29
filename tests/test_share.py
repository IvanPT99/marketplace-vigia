import json

import pytest

from app import share
from app.db import Watch


def _watch(**kw):
    base = dict(name="Motos", keywords=["mt 07", "módulo"], excludes=["busco"], must_include=["a2"], min_price=1000,
                max_price=9000, location="madrid", radius_km=20, interval_hours=4.0, notify_telegram=False)
    return Watch(**{**base, **kw})


def _file(**kw):
    return json.dumps({"formato": share.FORMAT, "version": 1,
                       "vigilancias": [{"name": "M", "keywords": ["a"], "location": "madrid", **kw}]})


def test_roundtrip_keeps_config_but_not_internal_state():
    w = _watch(id=7, last_check=123.0, next_check_at=456.0, last_error="boom", enabled=False)
    text = share.dump_watches([w])
    assert "módulo" in text and "boom" not in text and "last_check" not in text
    [got] = share.load_watches(text)
    assert got == _watch()  # sin id ni historial, y activa


def test_optional_fields_use_defaults():
    [w] = share.load_watches(_file())
    assert w.radius_km == 60 and w.interval_hours == 3 and w.max_price is None and w.excludes == []


@pytest.mark.parametrize("text", [
    "no es json", "[]", "{}", '{"formato": "otra-app", "vigilancias": []}',
    json.dumps({"formato": share.FORMAT, "version": 99, "vigilancias": [{}]}),
    json.dumps({"formato": share.FORMAT, "version": 1, "vigilancias": []}),
    json.dumps({"formato": share.FORMAT, "version": 1, "vigilancias": ["x"]}),
    _file(name=" "), _file(name=5), _file(keywords=[]), _file(keywords="moto"), _file(keywords=[1]),
    _file(keywords=[str(i) for i in range(9)]), _file(min_price="100"), _file(min_price=500, max_price=100),
    _file(radius_km=0), _file(radius_km=True), _file(interval_hours=0.01), _file(interval_hours=float("nan")),
    _file(location=""), _file(notify_windows="no"), _file(max_price=10**12),
])
def test_bad_files_are_rejected(text):
    with pytest.raises(share.ShareError):
        share.load_watches(text)


def test_unique_name():
    assert share.unique_name("Motos", {"Casas"}) == "Motos"
    assert share.unique_name("Motos", {"Motos", "Motos (2)"}) == "Motos (3)"


def test_file_name_is_safe():
    assert share.file_name("Casas: 3/4 hab?") == "Casas 34 hab.json"
    assert share.file_name("???") == "vigilancia.json"
