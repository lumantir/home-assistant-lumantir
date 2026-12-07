"""Parsing, de-duplication and the refresh plan for the Lumantir integration.

Pure module: no Home Assistant import. Only whitelisted fields of each answer are kept.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .api import LumantirApi, PlanError, RateLimitError
from .const import EVENTS_HOURS, EVENTS_LIMIT, KEEP_SEEN_HOURS, LATEST_IN_ATTRIBUTES, WORLD_EVERY_MINUTES

LEVELS = ("verde", "amarelo", "laranja", "vermelho")
LEVEL_NAMES = {"verde": "green", "amarelo": "yellow", "laranja": "orange", "vermelho": "red"}
LEVEL_OPTIONS = ["none", "green", "yellow", "orange", "red"]
TENSION_LEVELS = {"calmo": "calm", "atencao": "watch", "tensao": "tension", "alerta": "alert"}
EVENT_REGIONS = ("americas", "europe", "africa", "middle_east", "asia", "oceania", "ocean")
# The Portuguese region ids the events tool used before: a region saved as "oriente_medio" keeps working.
OLD_EVENT_REGIONS = {"europa": "europe", "oriente_medio": "middle_east", "oceano": "ocean"}

# Region names in plain words -> what the events tool and the tension tool understand.
REGIONS: dict[str, dict[str, str]] = {
    "hormuz": {"tension": "golfo_persico", "events": "middle_east"},
    "strait of hormuz": {"tension": "golfo_persico", "events": "middle_east"},
    "persian gulf": {"tension": "golfo_persico", "events": "middle_east"},
    "gulf": {"tension": "golfo_persico", "events": "middle_east"},
    "red sea": {"events": "middle_east"},
    "bab el mandeb": {"events": "middle_east"},
    "suez": {"events": "middle_east"},
    "black sea": {"tension": "mar_negro", "events": "europe"},
    "bosphorus": {"tension": "mar_negro", "events": "europe"},
    "baltic": {"tension": "baltico", "events": "europe"},
    "baltic sea": {"tension": "baltico", "events": "europe"},
    "taiwan": {"tension": "taiwan", "events": "asia"},
    "taiwan strait": {"tension": "taiwan", "events": "asia"},
    "malacca": {"events": "asia"},
    "panama": {"events": "americas"},
    "panama canal": {"events": "americas"},
    "middle east": {"events": "middle_east"},
    "europe": {"events": "europe"},
    "africa": {"events": "africa"},
    "asia": {"events": "asia"},
    "oceania": {"events": "oceania"},
    "americas": {"events": "americas"},
    "ocean": {"events": "ocean"},
}


def resolve_region(region: str | None) -> dict[str, str]:
    """'Black Sea' -> {'tension': 'mar_negro', 'events': 'europe'}. A server id ('europe') is accepted as is."""
    key = re.sub(r"\s+", " ", str(region or "").strip().lower())
    if not key:
        return {}
    if key in REGIONS:
        return dict(REGIONS[key])
    rid = key.replace(" ", "_")
    rid = OLD_EVENT_REGIONS.get(rid, rid)
    if rid in EVENT_REGIONS:
        return {"events": rid}
    return {"tension": key.replace(" ", "_")}


def normalize_level(value) -> str | None:
    v = str(value or "").strip().lower()
    if v in LEVELS:
        return v
    return next((pt for pt, en in LEVEL_NAMES.items() if en == v), None)


def level_name(value) -> str | None:
    lv = normalize_level(value)
    return LEVEL_NAMES[lv] if lv else None


def level_rank(value) -> int:
    lv = normalize_level(value)
    return LEVELS.index(lv) if lv else -1


# ---------------------------------------------------------------------------------------------------------------- parsing
def parse_world(d: dict) -> dict:
    risk = d.get("risco") or {}
    lvl = risk.get("nivel")
    return {"level": lvl if isinstance(lvl, int) and 1 <= lvl <= 5 else None, "name": str(risk.get("nome") or ""),
            "of": int(risk.get("de") or 5), "answer": str(d.get("resposta") or ""), "updated_at": d.get("atualizado_em")}


def parse_events(d: dict) -> list[dict]:
    """Events as {title, when, level, place, country}, newest first. Level is green/yellow/orange/red or None."""
    out = []
    for e in (d or {}).get("eventos") or []:
        if not isinstance(e, dict) or not str(e.get("titulo") or "").strip():
            continue
        out.append({"title": str(e["titulo"]).strip(), "when": str(e.get("quando") or ""), "level": level_name(e.get("nivel")),
                    "place": str(e.get("lugar") or "").strip(), "country": str(e.get("pais") or "").strip()})
    return sorted(out, key=lambda x: x["when"], reverse=True)


def parse_tension(d: dict) -> dict | None:
    r = (d or {}).get("regiao")
    if not isinstance(r, dict) or r.get("nota") is None:
        return None
    return {"score": r.get("nota"), "name": str(r.get("nome") or r.get("id") or ""), "level": TENSION_LEVELS.get(str(r.get("nivel") or ""), str(r.get("nivel") or "")),
            "answer": str(d.get("resposta") or ""), "updated_at": d.get("atualizado_em")}


def highest_level(events: list[dict]) -> str:
    best = max((level_rank(e.get("level")) for e in events), default=-1)
    return LEVEL_NAMES[LEVELS[best]] if best >= 0 else "none"


def event_key(e: dict) -> str:
    return f"{e.get('when')}|{e.get('title')}"


class EventTracker:
    """Remembers events already announced. The first update only learns (so a restart never re-fires old events)."""

    def __init__(self, keep_hours: int = KEEP_SEEN_HOURS):
        self.keep_seconds = keep_hours * 3600
        self.seen: dict[str, float] = {}
        self.primed = False

    def update(self, events: list[dict], now: float) -> list[dict]:
        new = [e for e in events if event_key(e) not in self.seen]
        for e in events:
            self.seen.setdefault(event_key(e), now)
        for k in [k for k, t in self.seen.items() if now - t > self.keep_seconds]:
            del self.seen[k]
        if not self.primed:
            self.primed = True
            return []
        return sorted(new, key=lambda e: e["when"])


# ---------------------------------------------------------------------------------------------------------------- refresh
@dataclass
class Snapshot:
    world: dict | None = None
    events: list[dict] = field(default_factory=list)
    tension: dict | None = None
    tension_locked: bool = False
    new_events: list[dict] = field(default_factory=list)
    world_at: float = 0.0
    events_at: float = 0.0
    tension_at: float = 0.0
    skipped: str | None = None  # why this cycle kept the last values, when it did


class Refresher:
    """Decides what to ask on each update and keeps the last good values when the plan or the daily limit says no."""

    def __init__(self, api: LumantirApi, *, country: str | None = None, region: str | None = None,
                 world_every_minutes: int = WORLD_EVERY_MINUTES, tracker: EventTracker | None = None):
        self.api = api
        self.country = (country or "").strip() or None
        r = resolve_region(region)
        self.events_region = r.get("events")
        self.tension_region = r.get("tension")
        self.world_every = world_every_minutes * 60
        self.tracker = tracker or EventTracker()
        self.last = Snapshot()

    def event_query(self) -> dict:
        return {"country": self.country, "region": None if self.country else self.events_region,
                "hours": EVENTS_HOURS, "limit": EVENTS_LIMIT}

    async def refresh(self, now: float) -> Snapshot:
        """One update. Raises only when there is nothing to show at all (first run) or the key is bad."""
        prev = self.last
        snap = Snapshot(world=prev.world, events=prev.events, tension=prev.tension, tension_locked=prev.tension_locked,
                        world_at=prev.world_at, events_at=prev.events_at, tension_at=prev.tension_at)
        try:
            if snap.world is None or now - snap.world_at >= self.world_every:
                snap.world, snap.world_at = parse_world(await self.api.world()), now
            data = await self.api.events(**self.event_query())
            snap.events, snap.events_at = parse_events(data), now
            snap.new_events = self.tracker.update(snap.events, now)
            if self.tension_region and not snap.tension_locked:
                try:
                    snap.tension, snap.tension_at = parse_tension(await self.api.tension(self.tension_region)), now
                except PlanError:
                    snap.tension_locked, snap.tension = True, None
        except RateLimitError as e:
            if snap.world is None:
                raise
            snap.skipped = str(e)
        self.last = snap
        return snap


# ---------------------------------------------------------------------------------------------------------------- sensor values
def risk_state(s: Snapshot) -> tuple[int | None, dict]:
    w = s.world or {}
    return w.get("level"), {"name": w.get("name"), "answer": w.get("answer"), "updated_at": w.get("updated_at")}


def events_state(s: Snapshot, country: str | None) -> tuple[int, dict]:
    latest = [{"title": e["title"], "when": e["when"], "level": e["level"]} for e in s.events[:LATEST_IN_ATTRIBUTES]]
    return len(s.events), {"country": country, "hours": EVENTS_HOURS, "events": latest,
                           "capped": len(s.events) >= EVENTS_LIMIT}


def highest_state(s: Snapshot) -> str:
    return highest_level(s.events)


def tension_state(s: Snapshot) -> tuple[float | None, dict]:
    t = s.tension or {}
    return t.get("score"), {"name": t.get("name"), "level": t.get("level"), "answer": t.get("answer"), "updated_at": t.get("updated_at")}
