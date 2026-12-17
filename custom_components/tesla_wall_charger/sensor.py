from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from .entity import WallChargerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([UntilSensor(entry, "charge_now_until"), ResultSensor(entry, "last_result")])


class UntilSensor(WallChargerEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:timer-sand"

    @property
    def native_value(self):
        return self.mgr.charge_now_until


class ResultSensor(WallChargerEntity, SensorEntity):
    _attr_icon = "mdi:information-outline"

    @property
    def native_value(self):
        return self.mgr.last_result[:250]

    @property
    def extra_state_attributes(self):
        return {"last_applied": self.mgr.last_applied, "wall_connectors": self.mgr.dins, "energy_site_id": self.mgr.site_id}
