<p align="center"><img src="https://raw.githubusercontent.com/lumantir/claude-plugin/main/lumantir/.claude-plugin/icon.png" width="96" alt="Lumantir"></p>

<h1 align="center">L U M A N T I R</h1>
<p align="center"><b>The whole world, live, in Home Assistant.</b><br>We compute the future.</p>

<p align="center">
<a href="https://lumantir.com/en/agente/"><b>Get your key</b></a> ·
<a href="https://lumantir.com">lumantir.com</a> ·
<a href="#install">Install</a> ·
<a href="#sensors">Sensors</a> ·
<a href="#automations">Automations</a>
</p>

---

The world's risk level, the latest events in your country and a Home Assistant event for each new one, ready for your automations: flash a light, send a notification, show a card on the wall tablet.

```text
sensor.lumantir_world_risk            3
  name:        elevated
  answer:      Risk 3 of 5: elevated. Shipping slows near two straits. Slightly more war in 3 months (58%).
  updated_at:  2026-12-05T09:00:00Z

sensor.lumantir_events_in_your_country       3 events
  country:     AA
  events:      - Port closed by storm        2026-12-05T07:40:00+00:00  orange
               - Nationwide internet outage  2026-12-05T06:10:00+00:00  red
               - River above normal          2026-12-05T05:15:00+00:00  yellow

sensor.lumantir_highest_event_level   red

event lumantir_event
  title: Port closed by storm · when: 2026-12-05T07:40:00+00:00 · level: orange · place: Coastal city · country: AA
```

*(Example output. Your numbers are live.)*

## Install

**With HACS** (recommended):

1. HACS → ⋮ → *Custom repositories* → add `https://github.com/lumantir/home-assistant-lumantir` as an **Integration**.
2. Find **Lumantir** in HACS, download it and restart Home Assistant.

**By hand:** copy `custom_components/lumantir` into your `config/custom_components/` folder and restart Home Assistant.

Then go to *Settings → Devices & services → Add integration → Lumantir* and fill in:

| Field | What to put |
|---|---|
| API key | Your key (`lum_...`). Get it at **[lumantir.com/en/agente](https://lumantir.com/en/agente/)**. |
| Country | Where "events in your country" are counted. Defaults to your Home Assistant country. A name or an ISO code. |
| Region (optional) | A region to follow, such as `europe`, `middle east`, `hormuz`, `black sea`, `taiwan` or `baltic`. |

The key is checked with one request before the integration is added. Home Assistant 2024.1 or newer.

## Sensors

| Entity | Icon | State | Attributes |
|---|---|---|---|
| World risk | `mdi:earth` | 1 to 5 | `name`, `answer`, `updated_at` |
| Events in your country | `mdi:alert-decagram` | Events in the last 24 hours in your country (up to 20) | `events` (the latest 5 with `title`, `when`, `level`), `country`, `hours`, `capped` |
| Highest event level | `mdi:alert` | `none`, `green`, `yellow`, `orange` or `red` | |
| Tension | `mdi:radar` | 0 to 100 for your region | `name`, `level`, `answer`, `updated_at` |

The tension sensor is created only when your region has a tension score (Persian Gulf and Hormuz, Black Sea, Baltic, Taiwan) and your plan includes it. On other plans the rest works as usual.

### The `lumantir_event` event

Each new event in your country (or region) fires `lumantir_event` once, with:

```yaml
title: Port closed by storm
when: "2026-12-05T07:40:00+00:00"
level: orange          # green, yellow, orange or red
place: Coastal city
country: AA
```

Events already there when Home Assistant starts are learned quietly, so a restart never fires old ones again.

## Automations

Notify your phone when something orange or red happens:

```yaml
alias: Lumantir alert
triggers:
  - trigger: event
    event_type: lumantir_event
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.level in ['orange', 'red'] }}"
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: "L U M A N T I R · {{ trigger.event.data.level | capitalize }}"
      message: "{{ trigger.event.data.title }} ({{ trigger.event.data.place }}, {{ trigger.event.data.country }})"
mode: queued
```

On Home Assistant before 2024.10, write `trigger: event` as `platform: event`, `triggers`/`actions` as `trigger`/`action` and `action: notify...` as `service: notify...`.

Turn a light red when the world risk reaches 4:

```yaml
alias: Lumantir risk light
triggers:
  - trigger: numeric_state
    entity_id: sensor.lumantir_world_risk
    above: 3
actions:
  - action: light.turn_on
    target:
      entity_id: light.desk
    data:
      rgb_color: [216, 52, 58]
```

## Requests per day

Every update counts against your plan's daily requests (the entry plan has 50 a day). Each update asks for the latest events; the world risk refreshes every 3 hours; tension, when your plan includes it, follows the update interval.

| Update every (*Configure* on the integration) | Requests a day, without tension |
|---|---|
| 30 minutes | about 56 |
| 45 minutes (default) | about 40 |
| 60 minutes | about 32 |

The default of 45 minutes fits the entry plan; keep it at 45 or more there. If the day's requests run out, the sensors keep their last values and catch up after midnight UTC.

## How it works

Every call goes to `https://lumantir.com/mcp` over HTTPS with your key, through Home Assistant's own web session. Nothing else is collected and nothing extra is installed.

The HTTP client (`api.py`) and the parsing and de-duplication (`logic.py`) do not depend on Home Assistant, so they are tested on their own.

## Development

```bash
pip install -r requirements-test.txt
python -m pytest
```

The tests run against a local fake server; no key and no Home Assistant needed. The `validate` workflow also runs `hassfest` and the HACS check.

## License

MIT for this code. The answers belong to Lumantir and follow the [terms of use](https://lumantir.com/en/agente/#termos): personal or internal use, no resale, no model training.

---

<p align="center">
<a href="https://lumantir.com">lumantir.com</a> · <a href="https://x.com/Lumantir">X</a> · <a href="https://www.instagram.com/lumantirtech">Instagram</a> · <a href="https://www.youtube.com/@lumantir">YouTube</a>
</p>
