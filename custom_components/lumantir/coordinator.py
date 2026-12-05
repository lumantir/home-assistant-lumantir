"""Polls Lumantir on a schedule and fires `lumantir_event` for each new event."""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import LumantirApi, LumantirError
from .const import (CONF_API_KEY, CONF_COUNTRY, CONF_REGION, CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES, DOMAIN, EVENT_NAME,
                    MAX_SCAN_MINUTES, MIN_SCAN_MINUTES)
from .logic import Refresher, Snapshot

_LOGGER = logging.getLogger(__name__)


def scan_minutes(entry: ConfigEntry) -> int:
    try:
        minutes = int(entry.options.get(CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES))
    except (TypeError, ValueError):
        minutes = DEFAULT_SCAN_MINUTES
    return max(MIN_SCAN_MINUTES, min(minutes, MAX_SCAN_MINUTES))


class LumantirCoordinator(DataUpdateCoordinator[Snapshot]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=timedelta(minutes=scan_minutes(entry)))
        self.entry = entry
        self.country = (entry.data.get(CONF_COUNTRY) or "").strip() or None
        self.api = LumantirApi(async_get_clientsession(hass), entry.data[CONF_API_KEY])
        self.refresher = Refresher(self.api, country=self.country, region=entry.data.get(CONF_REGION))

    async def _async_update_data(self) -> Snapshot:
        try:
            snap = await self.refresher.refresh(time.time())
        except LumantirError as err:
            raise UpdateFailed(str(err)) from err
        if snap.skipped:
            _LOGGER.info("Lumantir: kept the last values (%s)", snap.skipped)
        for ev in snap.new_events:
            self.hass.bus.async_fire(EVENT_NAME, dict(ev))
        return snap
