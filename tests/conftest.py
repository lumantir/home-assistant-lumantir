"""Test the pure modules (api, logic, const) without the `homeassistant` package.

`custom_components/lumantir/__init__.py` imports Home Assistant, so the package is registered here as an empty
module pointing at its folder: `custom_components.lumantir.api` then imports without running `__init__.py`.
"""
import sys
import types
from pathlib import Path

import aiohttp
import pytest

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "lumantir"

for name, path in (("custom_components", ROOT / "custom_components"), ("custom_components.lumantir", PKG)):
    if name not in sys.modules:
        mod = types.ModuleType(name)
        mod.__path__ = [str(path)]
        sys.modules[name] = mod

sys.path.insert(0, str(Path(__file__).parent))
from fake_server import KEY, FakeServer  # noqa: E402

from custom_components.lumantir.api import LumantirApi  # noqa: E402


@pytest.fixture
def server():
    s = FakeServer()
    yield s
    s.close()


@pytest.fixture
def paid_server():
    s = FakeServer(plan="agents")
    yield s
    s.close()


@pytest.fixture
async def session():
    async with aiohttp.ClientSession() as s:
        yield s


@pytest.fixture
def api(server, session):
    return LumantirApi(session, KEY, base_url=server.url)


@pytest.fixture
def paid_api(paid_server, session):
    return LumantirApi(session, KEY, base_url=paid_server.url)
