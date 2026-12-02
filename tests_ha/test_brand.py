"""The icon and logo must be served by Home Assistant (needs 2026.3 or newer)."""

import struct
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

pytest.importorskip("homeassistant.components.brands")

BRAND = Path(__file__).parent.parent / "custom_components" / "nuliga" / "brand"


def png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


@pytest.mark.parametrize(
    "name",
    [
        "icon.png",
        "icon@2x.png",
        "dark_icon.png",
        "dark_icon@2x.png",
        "logo.png",
        "logo@2x.png",
        "dark_logo.png",
        "dark_logo@2x.png",
    ],
)
async def test_brand_image_is_served(hass: HomeAssistant, hass_client, name: str) -> None:
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "brands", {})
    client = await hass_client()
    response = await client.get(f"/api/brands/integration/nuliga/{name}")
    assert response.status == 200, name
    assert response.content_type == "image/png"
    # the dark icon is the same as the light one, so it is not shipped: HA falls back to it
    shipped = BRAND / name if (BRAND / name).exists() else BRAND / name.replace("dark_", "")
    assert await response.read() == shipped.read_bytes()


def test_brand_image_sizes_follow_the_documentation() -> None:
    assert png_size((BRAND / "icon.png").read_bytes()) == (256, 256)
    assert png_size((BRAND / "icon@2x.png").read_bytes()) == (512, 512)
    width, height = png_size((BRAND / "logo.png").read_bytes())
    assert 128 <= min(width, height) <= 256 and width > height
    width, height = png_size((BRAND / "logo@2x.png").read_bytes())
    assert 256 <= min(width, height) <= 512 and width > height
