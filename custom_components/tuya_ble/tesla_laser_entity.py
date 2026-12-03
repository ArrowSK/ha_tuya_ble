"""Experimental local controls for TESLA PTY010 (dcq/chua8b1j).

Power and play-area writes can start the laser. The factory shuts it down
after 300 seconds without reporting that event. All power state is therefore
explicitly assumed, not direct feedback. No writes occur on startup.
"""
from __future__ import annotations

import time
from typing import Any

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from .entity import TuyaBLEEntity
from .tesla_laser_session import LaserSession
from .tuya_ble import TuyaBLEDataPointType

POWER_DP = 105
AREA_DP = 104
AREA_VALUES = {"Small": 1, "Medium": 2, "Large": 3}
PRODUCT = ("dcq", "chua8b1j")


class TeslaState:
    """Per-device state shared by the power and area controls."""

    def __init__(self, hass: Any, coordinator: Any, device: Any) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.device = device
        self.session = LaserSession()
        self.area = None
        self._timer = None
        self._writing = False
        self._expected = None
        self._remove_listener = coordinator.async_add_listener(self._report)

    @callback
    def _report(self) -> None:
        """Forget estimates after unsolicited physical or app activity."""
        if not self.coordinator.connected:
            self.invalidate()
            return
        for dp in self.coordinator.last_updates:
            if dp.dp_id not in (POWER_DP, AREA_DP) or not dp.changed_by_device:
                continue
            if self._expected is not None:
                dp_id, value, deadline = self._expected
                if dp.dp_id == dp_id and dp.value == value and time.monotonic() <= deadline:
                    self._expected = None
                    continue
            self.invalidate()

    def _notify(self) -> None:
        self.coordinator.async_update_listeners()

    @callback
    def _expire(self) -> None:
        self._timer = None
        self._notify()

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    async def write(self, dp_id: int, dp_type: Any, value: Any) -> None:
        """Send an explicitly requested command; never retry it autonomously."""
        if self._writing:
            raise HomeAssistantError("A laser command is already in progress")
        self._writing = True
        self._expected = (dp_id, value, time.monotonic() + 5)
        try:
            datapoint = self.device.datapoints.get_or_create(dp_id, dp_type, value)
            await datapoint.set_value(value)
        except BaseException:
            # Failure can occur after the device accepted a command.
            self._cancel_timer()
            self.session.invalidate()
            self._notify()
            raise
        finally:
            self._writing = False

        self._cancel_timer()
        if dp_id == POWER_DP and value is False:
            self.session.stop()
        else:
            self.session.start(time.monotonic())
            self._timer = self.hass.loop.call_later(300, self._expire)
        if dp_id == AREA_DP:
            self.area = next(k for k, v in AREA_VALUES.items() if v == value)
        self._notify()

    def invalidate(self) -> None:
        self._cancel_timer()
        self._expected = None
        self.area = None
        self.session.invalidate()

    def close(self) -> None:
        self.invalidate()
        self._remove_listener()


def tracker(hass: Any, coordinator: Any, device: Any) -> TeslaState:
    """Reuse one tracker while this config entry is loaded."""
    current = getattr(coordinator, "_tesla_laser_state", None)
    if current is None:
        current = TeslaState(hass, coordinator, device)
        coordinator._tesla_laser_state = current
    return current


class TeslaLaserSwitch(TuyaBLEEntity, SwitchEntity):
    """Power is an estimate; the toy does not report its automatic timeout."""

    _attr_assumed_state = True
    _attr_icon = "mdi:laser-pointer"

    def __init__(self, hass: Any, coordinator: Any, device: Any, product: Any) -> None:
        super().__init__(hass, coordinator, device, product,
                         SwitchEntityDescription(key="laser_power", name="Laser power"))
        self._laser = tracker(hass, coordinator, device)

    @property
    def is_on(self) -> bool | None:
        return self._laser.session.state(time.monotonic())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"state_source": "assumed", "factory_timeout_seconds": 300}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._laser.write(POWER_DP, TuyaBLEDataPointType.DT_BOOL, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._laser.write(POWER_DP, TuyaBLEDataPointType.DT_BOOL, False)

    @callback
    def _handle_coordinator_update(self) -> None:
        if not self.available:
            self._laser.invalidate()
        super()._handle_coordinator_update()

    async def async_will_remove_from_hass(self) -> None:
        self._laser.close()
        await super().async_will_remove_from_hass()


class TeslaLaserArea(TuyaBLEEntity, SelectEntity):
    """Selecting an area starts the laser and resets its factory timer."""

    _attr_options = list(AREA_VALUES)
    _attr_icon = "mdi:arrow-expand-all"

    def __init__(self, hass: Any, coordinator: Any, device: Any, product: Any) -> None:
        super().__init__(hass, coordinator, device, product,
                         SelectEntityDescription(key="play_area", name="Play area"))
        self._laser = tracker(hass, coordinator, device)

    @property
    def current_option(self) -> str | None:
        return self._laser.area

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"note": "Changing play area starts the laser"}

    async def async_select_option(self, option: str) -> None:
        if option not in AREA_VALUES:
            raise HomeAssistantError("Invalid laser play area")
        await self._laser.write(AREA_DP, TuyaBLEDataPointType.DT_VALUE, AREA_VALUES[option])
