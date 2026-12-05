import json
from pathlib import Path

import pytest
from fake_server import KEY, FakeServer

from custom_components.lumantir.api import AuthError, LumantirApi, PlanError, RateLimitError, parse_body

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "lumantir"


async def test_wire_format(api, server):
    d = await api.world()
    assert d["risco"]["nivel"] == 3
    call = server.calls[0]
    assert call["body"]["method"] == "tools/call" and call["body"]["params"]["name"] == "estado_do_mundo"
    assert call["body"]["params"]["arguments"] == {"lingua": "en"}
    assert call["headers"]["Authorization"] == f"Bearer {KEY}"
    assert server.tools() == ["estado_do_mundo"]  # no initialize


async def test_events_arguments(api, server):
    await api.events(country="BR")
    await api.events(region="europa")
    a, b = server.args("eventos")
    assert a == {"horas": 24, "limite": 20, "pais": "BR", "lingua": "en"}
    assert b == {"horas": 24, "limite": 20, "regiao": "europa", "lingua": "en"}


async def test_sse(session):
    s = FakeServer(sse=True)
    try:
        assert (await LumantirApi(session, KEY, base_url=s.url).world())["risco"]["nivel"] == 3
    finally:
        s.close()


async def test_bad_and_missing_key(server, session):
    with pytest.raises(AuthError):
        await LumantirApi(session, "lum_wrong", base_url=server.url).world()
    with pytest.raises(AuthError):
        await LumantirApi(session, "", base_url=server.url).world()


async def test_plan_and_limits(api, server):
    with pytest.raises(PlanError):
        await api.tension("golfo_persico")
    server.fail = "day"
    with pytest.raises(RateLimitError):
        await api.world()
    server.fail = "429"
    with pytest.raises(RateLimitError) as e:
        await api.world()
    assert e.value.retry_after == 30


def test_parse_body_sse_last_data_wins():
    raw = 'event: message\ndata: {"a": 1}\n\ndata: not json\ndata: {"b": 2}\n'
    assert parse_body(raw, "text/event-stream") == {"b": 2}


# ------------------------------------------------------------------ packaging
def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def test_manifest():
    m = load("custom_components/lumantir/manifest.json")
    assert m["domain"] == "lumantir" and m["name"] == "Lumantir" and m["version"] == "0.1.0"
    assert m["iot_class"] == "cloud_polling" and m["config_flow"] is True and m["requirements"] == []
    assert m["codeowners"] == ["@lumantir"]
    assert m["documentation"] == "https://github.com/lumantir/home-assistant-lumantir"
    assert m["issue_tracker"] == "https://github.com/lumantir/home-assistant-lumantir/issues"
    assert list(m)[:2] == ["domain", "name"] and list(m)[2:] == sorted(list(m)[2:])


def test_hacs_and_translations():
    assert load("hacs.json") == {"name": "Lumantir", "render_readme": True, "homeassistant": "2024.1.0"}
    assert load("custom_components/lumantir/strings.json") == load("custom_components/lumantir/translations/en.json")


def test_pure_modules_do_not_import_home_assistant():
    for f in ("api.py", "logic.py", "const.py"):
        src = (PKG / f).read_text(encoding="utf-8")
        assert "homeassistant" not in src, f
