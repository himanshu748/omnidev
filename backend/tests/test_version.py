"""One version everywhere: backend, macOS app, and the latest CHANGELOG release."""

import re
from pathlib import Path

import pytest

import app as app_package
from app.version import VERSION

ROOT = Path(__file__).resolve().parents[2]


def test_macos_and_backend_versions_match():
    settings = (ROOT / "macos/Sources/OmniDevMac/Support/AppSettings.swift").read_text(
        encoding="utf-8"
    )
    match = re.search(r'static let version = "([^"]+)"', settings)
    assert match, "AppSettings.version not found"
    assert match.group(1) == VERSION


def test_backend_matches_latest_changelog_release():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    released = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", changelog, flags=re.MULTILINE)
    assert released, "no released version in CHANGELOG.md"
    assert released[0] == VERSION


def test_package_version_is_the_same_value():
    assert app_package.__version__ == VERSION


@pytest.mark.asyncio
async def test_health_and_openapi_report_the_version():
    import httpx

    from app.main import app

    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as ac:
        assert (await ac.get("/health")).json()["version"] == VERSION
        assert (await ac.get("/openapi.json")).json()["info"]["version"] == VERSION
