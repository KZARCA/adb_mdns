"""The Android TV ADB integration."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, callback

from .const import CONF_PRIVATE_KEY, DOMAIN
from .coordinator import AndroidTvAdbCoordinator
from .core import AndroidTvAdbClient, load_private_key
from .services import async_setup_services, async_unload_services

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.MEDIA_PLAYER,
    Platform.REMOTE,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SWITCH,
]

type AndroidTvAdbConfigEntry = ConfigEntry[AndroidTvAdbCoordinator]


async def async_migrate_entity_unique_ids(hass: HomeAssistant, entry: AndroidTvAdbConfigEntry) -> None:
    """Migrate entity registry entries from legacy IP-based unique_ids to entry_id-based."""
    if not isinstance(getattr(entry, "entry_id", None), str):
        return

    try:
        from homeassistant.helpers import entity_registry as er

        ent_reg = er.async_get(hass)
        if not hasattr(ent_reg, "entities") or not hasattr(ent_reg.entities, "get_entries_for_config_entry_id"):
            return

        @callback
        def _migrate_callback(entity_entry: er.RegistryEntry) -> dict[str, Any] | None:
            old_uid = entity_entry.unique_id
            if old_uid.startswith(f"{entry.entry_id}_"):
                return None

            if "_" in old_uid:
                host = entry.data.get(CONF_HOST, "")
                if host and old_uid.startswith(f"{host}_"):
                    suffix = old_uid[len(host) + 1 :]
                else:
                    parts = old_uid.split("_", 1)
                    suffix = parts[1]
                new_uid = f"{entry.entry_id}_{suffix}"
                _LOGGER.info(
                    "Migrating entity %s unique_id from %s to %s",
                    entity_entry.entity_id,
                    old_uid,
                    new_uid,
                )
                return {"new_unique_id": new_uid}
            return None

        await er.async_migrate_entries(hass, entry.entry_id, _migrate_callback)
    except Exception as err:
        _LOGGER.debug("Entity unique_id migration skipped or deferred: %s", err)


@callback
def async_migrate_device_identifiers(hass: HomeAssistant, entry: AndroidTvAdbConfigEntry) -> None:
    """Ensure existing device registry entry is linked with entry.entry_id identifier."""
    if not isinstance(getattr(entry, "entry_id", None), str):
        return

    try:
        from homeassistant.helpers import device_registry as dr

        dev_reg = dr.async_get(hass)
        if hasattr(dr, "async_entries_for_config_entry"):
            entries = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
            for dev in entries:
                new_ids = {(DOMAIN, entry.entry_id)}
                if serial := (entry.data.get("serialno") or getattr(dev, "serial_number", None)):
                    new_ids.add((DOMAIN, serial))
                dev_reg.async_update_device(dev.id, merge_identifiers=new_ids)
    except Exception as err:
        _LOGGER.debug("Device registry identifier migration skipped or deferred: %s", err)


async def async_setup_entry(hass: HomeAssistant, entry: AndroidTvAdbConfigEntry) -> bool:
    """Set up Android TV ADB from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    host = entry.data[CONF_HOST]
    port = entry.data.get(CONF_PORT, 0)
    pem = entry.data[CONF_PRIVATE_KEY]

    # Offload crypto key load from event loop
    loop = asyncio.get_running_loop()
    key = await loop.run_in_executor(None, load_private_key, pem)

    client = AndroidTvAdbClient(host=host, port=port, key=key)
    coordinator = AndroidTvAdbCoordinator(hass=hass, entry=entry, client=client)

    await coordinator.async_setup()
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    hass.data[DOMAIN][entry.entry_id] = coordinator

    # Migrate legacy unique_ids and device registry identifiers
    await async_migrate_entity_unique_ids(hass, entry)
    async_migrate_device_identifiers(hass, entry)

    # Forward setup to all entity platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Perform live device registry enrichment after entity platforms are registered
    coordinator.async_update_device_registry()

    # Register custom services
    async_setup_services(hass)

    # Attach update listener for options flow
    entry.async_on_unload(entry.add_update_listener(update_listener))

    return True


async def update_listener(hass: HomeAssistant, entry: AndroidTvAdbConfigEntry) -> None:
    """Handle options update."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: AndroidTvAdbConfigEntry) -> bool:
    """Unload an Android TV ADB config entry."""
    coordinator: AndroidTvAdbCoordinator = (
        entry.runtime_data
        if hasattr(entry, "runtime_data") and isinstance(entry.runtime_data, AndroidTvAdbCoordinator)
        else hass.data[DOMAIN].get(entry.entry_id)
    )
    if coordinator is not None:
        await coordinator.async_unload()

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    hass.data[DOMAIN].pop(entry.entry_id, None)

    if not hass.data[DOMAIN]:
        async_unload_services(hass)

    return unload_ok
