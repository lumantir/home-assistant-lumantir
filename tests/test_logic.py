import json

import pytest

from custom_components.lumantir import logic
from custom_components.lumantir.api import AuthError, LumantirApi
from custom_components.lumantir.logic import EventTracker, Refresher, Snapshot


def ev(when, title, level="laranja"):
    return {"quando": when, "titulo": title, "lugar": "Somewhere", "pais": "AA", "nivel": level, "fonte": "SHOULD NEVER BE SHOWN"}


def test_parse_world():
    w = logic.parse_world({"resposta": "Risk 3", "risco": {"nivel": 3, "nome": "elevated", "de": 5}, "atualizado_em": "t",
                           "fonte": ["x"]})
    assert w == {"level": 3, "name": "elevated", "of": 5, "answer": "Risk 3", "updated_at": "t"}
    assert logic.parse_world({"risco": {"nivel": 9}})["level"] is None


def test_parse_events_whitelists_and_translates_levels():
    evs = logic.parse_events({"eventos": [ev("2026-12-05T05:00:00+00:00", "Old", "amarelo"),
                                          ev("2026-12-05T07:00:00+00:00", "New", "vermelho"), {"titulo": ""}, "junk"]})
    assert [e["title"] for e in evs] == ["New", "Old"]
    assert evs[0] == {"title": "New", "when": "2026-12-05T07:00:00+00:00", "level": "red", "place": "Somewhere", "country": "AA"}
    assert "fonte" not in json.dumps(evs)


def test_highest_level():
    assert logic.highest_level([]) == "none"
    assert logic.highest_level([{"level": "yellow"}, {"level": "red"}, {"level": None}]) == "red"


def test_resolve_region():
    assert logic.resolve_region("Black Sea") == {"tension": "mar_negro", "events": "europe"}
    assert logic.resolve_region("europe") == {"events": "europe"}
    assert logic.resolve_region("middle east") == {"events": "middle_east"}
    assert logic.resolve_region("oriente_medio") == {"events": "middle_east"}  # the old id, saved before
    assert logic.resolve_region("") == {}


def test_tracker_primes_then_reports_only_new():
    t = EventTracker()
    a = {"title": "A", "when": "1"}
    b = {"title": "B", "when": "2"}
    assert t.update([a], 0) == []
    assert t.update([a], 10) == []
    assert t.update([b, a], 20) == [b]
    assert t.update([b, a], 30) == []


def test_tracker_expires():
    t = EventTracker(keep_hours=1)
    t.update([{"title": "A", "when": "1"}], 0)
    t.update([], 7200)
    assert t.seen == {}


# ------------------------------------------------------------------ refresh
async def test_first_refresh_entry_plan(api, server):
    r = Refresher(api, country="AA", region="hormuz")
    s = await r.refresh(1000)
    assert s.world["level"] == 3
    assert len(s.events) == 3 and s.new_events == []
    assert s.tension is None and s.tension_locked is True
    assert server.tools() == ["world_state", "events", "tension"]
    # tension is not asked again once the plan said no; the world waits for its slower cadence
    await r.refresh(1000 + 1800)
    assert server.tools()[3:] == ["events"]


async def test_tension_on_paid_plan(paid_api, paid_server):
    s = await Refresher(paid_api, region="persian gulf").refresh(0)
    assert s.tension == {"score": 64, "name": "Persian Gulf", "level": "tension",
                         "answer": "Persian Gulf: tension (64 of 100): GPS jammed and ships dark.", "updated_at": None}
    assert paid_server.args("tension")[0]["region"] == "golfo_persico"
    assert paid_server.args("events")[0]["region"] == "middle_east"


async def test_no_region_means_no_tension_call(api, server):
    await Refresher(api, country="AA").refresh(0)
    assert "tension" not in server.tools()


async def test_new_events_fire_once(api, server):
    r = Refresher(api, country="AA")
    await r.refresh(0)
    server.events.insert(0, ev("2026-12-05T08:30:00+00:00", "Bridge closed", "vermelho"))
    s = await r.refresh(1800)
    assert s.new_events == [{"title": "Bridge closed", "when": "2026-12-05T08:30:00+00:00", "level": "red",
                             "place": "Somewhere", "country": "AA"}]
    assert (await r.refresh(3600)).new_events == []


async def test_world_refreshes_on_its_own_cadence(api, server):
    r = Refresher(api, world_every_minutes=180)
    await r.refresh(0)
    await r.refresh(60 * 60)
    await r.refresh(180 * 60)
    assert server.tools().count("world_state") == 2
    assert server.tools().count("events") == 3


async def test_rate_limit_keeps_last_values(api, server):
    r = Refresher(api, country="AA")
    first = await r.refresh(0)
    server.fail = "day"
    s = await r.refresh(1800)
    assert s.skipped and s.world == first.world and s.events == first.events and s.new_events == []


async def test_rate_limit_on_first_run_raises(api, server):
    server.fail = "day"
    with pytest.raises(Exception):
        await Refresher(api).refresh(0)


async def test_bad_key_raises(server, session):
    with pytest.raises(AuthError):
        await Refresher(LumantirApi(session, "lum_wrong", base_url=server.url)).refresh(0)


async def test_sensor_values(api, server):
    s = await Refresher(api, country="AA").refresh(0)
    level, attrs = logic.risk_state(s)
    assert level == 3 and attrs == {"name": "elevated", "answer": s.world["answer"], "updated_at": "2026-12-05T09:00:00Z"}
    count, attrs = logic.events_state(s, "AA")
    assert count == 3 and len(attrs["events"]) == 3 and attrs["country"] == "AA" and attrs["capped"] is False
    assert set(attrs["events"][0]) == {"title", "when", "level"}
    assert logic.highest_state(s) == "red"
    assert logic.tension_state(Snapshot()) == (None, {"name": None, "level": None, "answer": None, "updated_at": None})
    assert "SHOULD NEVER" not in json.dumps([logic.risk_state(s), logic.events_state(s, "AA")])


def test_latest_five_in_attributes():
    s = Snapshot(events=[{"title": str(i), "when": str(i), "level": "red"} for i in range(20)])
    count, attrs = logic.events_state(s, None)
    assert count == 20 and len(attrs["events"]) == 5 and attrs["capped"] is True
