"""Tests for the TESLA laser tracker; no real radio calls."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.tuya_ble.tesla_laser_entity import TeslaState


@pytest.fixture
def laser(hass):
    coordinator = SimpleNamespace(
        connected=True, last_updates=(), async_add_listener=lambda callback: Mock(),
        async_update_listeners=Mock(),
    )
    dp = SimpleNamespace(set_value=AsyncMock())
    device = SimpleNamespace(datapoints=SimpleNamespace(get_or_create=Mock(return_value=dp)))
    state = TeslaState(hass, coordinator, device)
    yield state, dp, coordinator, device
    state.close()


async def test_creation_does_not_send_command(laser):
    state, dp, coordinator, device = laser
    assert state.session.state(0) is None
    device.datapoints.get_or_create.assert_not_called()


async def test_area_starts_play_and_off_stops(laser):
    state, dp, coordinator, device = laser
    await state.write(104, 2, 3)
    assert state.area == "Large"
    assert state.session.state(state.session.deadline - 1) is True
    dp.set_value.assert_awaited_with(3)
    await state.write(105, 1, False)
    assert state.session.state(0) is False


async def test_failed_write_leaves_unknown(laser):
    state, dp, coordinator, device = laser
    dp.set_value.side_effect = ValueError("write failed")
    with pytest.raises(ValueError):
        await state.write(105, 1, True)
    assert state.session.state(0) is None


async def test_disconnect_discards_estimate(laser):
    state, dp, coordinator, device = laser
    await state.write(105, 1, True)
    coordinator.connected = False
    state._report()
    assert state.session.state(0) is None
