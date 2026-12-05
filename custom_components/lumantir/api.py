"""Async Lumantir client for Home Assistant: one HTTPS POST per call, with the shared aiohttp session.

Pure module: it imports aiohttp but not Home Assistant, so it can be tested on its own.
"""
from __future__ import annotations

import itertools
import json
from typing import Any

import aiohttp

from .const import DEFAULT_URL, KEY_URL, VERSION

PROTOCOL_VERSION = "2025-06-18"


class LumantirError(Exception):
    """Anything that kept Lumantir from answering."""


class AuthError(LumantirError):
    """Missing, invalid or revoked key."""


class PlanError(LumantirError):
    """The tool is not part of your plan."""


class RateLimitError(LumantirError):
    """Too many requests for now."""

    def __init__(self, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class ToolUnavailable(LumantirError):
    """The server does not offer this tool."""


MSG_NO_KEY = f"No Lumantir key. Get yours at {KEY_URL}"
MSG_BAD_KEY = f"This Lumantir key is invalid or revoked. Get a new one at {KEY_URL}"
MSG_PLAN = "This part needs the Agents plan. See the plans at " + KEY_URL
MSG_RATE = "Lumantir asks you to slow down a little."
MSG_DAY = "This key has used today's requests. The limit resets at midnight UTC."


def classify(text: str, retry_after: int | None = None) -> LumantirError:
    t = text.lower()
    if "paid plan" in t or "planos pagos" in t:
        return PlanError(MSG_PLAN)
    if "today's" in t or "de hoje" in t:
        return RateLimitError(MSG_DAY, retry_after)
    if "too many" in t or "muitos pedidos" in t or "slowed" in t or "ritmo reduzido" in t:
        return RateLimitError(MSG_RATE, retry_after)
    if "unknown tool" in t or "not found" in t:
        return ToolUnavailable(text)
    return LumantirError(text)


def parse_body(text: str, content_type: str) -> dict:
    """JSON or Server-Sent Events (the last `data:` line wins)."""
    if "text/event-stream" in (content_type or ""):
        last: dict = {}
        for line in text.splitlines():
            if line.startswith("data:"):
                try:
                    last = json.loads(line[5:].strip())
                except ValueError:
                    continue
        return last
    try:
        msg = json.loads(text)
    except ValueError as e:
        raise LumantirError("Lumantir sent an answer that is not JSON.") from e
    if not isinstance(msg, dict):
        raise LumantirError("Unexpected answer from Lumantir.")
    if "erro" in msg and "result" not in msg:
        raise LumantirError(str(msg["erro"]))
    return msg


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


class LumantirApi:
    """`await api.call("estado_do_mundo")`. Takes any aiohttp-like session (Home Assistant's shared one in production)."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str, *, base_url: str = DEFAULT_URL, timeout: float = 30.0):
        self.session = session
        self.api_key = (api_key or "").strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self._ids = itertools.count(1)

    async def call(self, tool: str, **arguments: Any) -> dict:
        if not self.api_key:
            raise AuthError(MSG_NO_KEY)
        args = {k: v for k, v in arguments.items() if v is not None}
        args.setdefault("lingua", "en")
        body = {"jsonrpc": "2.0", "id": next(self._ids), "method": "tools/call", "params": {"name": tool, "arguments": args}}
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": PROTOCOL_VERSION,
                   "Accept-Language": "en", "User-Agent": f"home-assistant-lumantir/{VERSION}"}
        try:
            async with self.session.post(self.base_url, json=body, headers=headers, timeout=self.timeout) as r:
                status, ctype, retry = r.status, r.headers.get("Content-Type", ""), _int(r.headers.get("Retry-After"))
                text = await r.text()
        except (aiohttp.ClientError, TimeoutError) as e:
            raise LumantirError(f"Could not reach Lumantir: {e}") from e
        if status == 401:
            raise AuthError(MSG_BAD_KEY)
        if status == 429:
            raise RateLimitError(MSG_RATE, retry)
        if status >= 400:
            raise LumantirError(f"Lumantir answered HTTP {status}.")
        msg = parse_body(text, ctype)
        if msg.get("error"):
            err = msg["error"]
            etext = str(err.get("message") or err) if isinstance(err, dict) else str(err)
            if isinstance(err, dict) and err.get("code") in (-32601, -32602) and tool.lower() in etext.lower():
                raise ToolUnavailable(etext)
            raise classify(etext, retry)
        res = msg.get("result") or {}
        out = "".join(c.get("text", "") for c in res.get("content") or [] if c.get("type") == "text")
        if res.get("isError"):
            raise classify(out, retry)
        data = res.get("structuredContent")
        if not isinstance(data, dict) or not data:
            try:
                data = json.loads(out)
            except ValueError:
                data = {"resposta": out}
        if not isinstance(data, dict):
            data = {"resposta": str(data)}
        if data.get("erro") and not data.get("resposta"):
            raise LumantirError(str(data["erro"]))
        return data

    # The three calls the integration makes.
    async def world(self) -> dict:
        return await self.call("estado_do_mundo")

    async def events(self, *, country: str | None = None, region: str | None = None, hours: int = 24, limit: int = 20) -> dict:
        return await self.call("eventos", horas=hours, limite=limit, pais=country or None, regiao=None if country else region)

    async def tension(self, region_id: str) -> dict:
        return await self.call("tensao", regiao=region_id)
