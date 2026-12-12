"""Run a configured Image Lab module on its selected source."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceResponse
from homeassistant.helpers import entity_registry as er

from .comparison import Settings
from .comparison_store import get_comparison_store
from .const import (
    CONF_IMAGE_KEY,
    CONF_MODULE,
    CONF_OBJECT_CONFIDENCE,
    CONF_OBJECT_DETAILED,
    CONF_OBJECT_LABELS,
    CONF_PALETTE_SIZE,
    CONF_PROFILE_ID,
    CONF_SOURCE_TYPE,
    DEFAULT_OBJECT_CONFIDENCE,
    DEFAULT_PALETTE_SIZE,
    DOMAIN,
    SourceType,
)
from .images import ImageError, ImageFrame, async_get_frame, validate_image
from .meter import METER, METER_SEED, METER_SETTINGS, async_read_meter, meter_source
from .models import ModuleResult
from .object_detection import ObjectDetector
from .palette import extract_palette
from .result_store import get_result_store, observation_response


async def _async_palette(
    hass: HomeAssistant,
    entry: ConfigEntry,
    frame: ImageFrame,
    settings: Settings | None,
) -> tuple[ModuleResult, ImageFrame]:
    size = entry.data.get(CONF_PALETTE_SIZE, DEFAULT_PALETTE_SIZE)
    return await hass.async_add_executor_job(extract_palette, frame, size, entry.data.get("region"))


async def _async_compare(
    hass: HomeAssistant,
    entry: ConfigEntry,
    frame: ImageFrame,
    settings: Settings | None,
) -> tuple[ModuleResult, ImageFrame]:
    return await get_comparison_store(hass, entry.entry_id).async_run(frame, settings)


async def _async_detect_objects(
    hass: HomeAssistant,
    entry: ConfigEntry,
    frame: ImageFrame,
    settings: Settings | None,
) -> tuple[ModuleResult, ImageFrame]:
    key = f"{DOMAIN}.object_detector"
    if key not in hass.data:
        hass.data[key] = ObjectDetector()
    return await hass.data[key].async_detect(
        hass,
        frame,
        entry.data.get(CONF_OBJECT_LABELS, []),
        entry.data.get(CONF_OBJECT_CONFIDENCE, DEFAULT_OBJECT_CONFIDENCE),
        entry.data.get(CONF_OBJECT_DETAILED, False),
        entry.data.get("region"),
    )


async def _async_meter(
    hass: HomeAssistant,
    entry: ConfigEntry,
    frame: ImageFrame,
    settings: Settings | None,
) -> tuple[ModuleResult, ImageFrame]:
    config = entry.data.get(METER_SETTINGS)
    if config is None or config["source"] != meter_source(entry.data):
        # This result still archives the original, even without running the reader.
        await hass.async_add_executor_job(validate_image, frame.content)
        return ModuleResult({}, "meter_needs_calibration"), frame
    store = get_result_store(hass, entry.entry_id)
    state = await store.async_meter_state() or entry.data.get(METER_SEED)
    return await async_read_meter(hass, frame, config, state), frame


@dataclass(frozen=True)
class AnalysisModule:
    """Sources and image processor for a configured module."""

    sources: tuple[SourceType, ...]
    process: Callable[
        [HomeAssistant, ConfigEntry, ImageFrame, Settings | None],
        Awaitable[tuple[ModuleResult, ImageFrame]],
    ]


MODULES = {
    "comparison": AnalysisModule(
        (SourceType.CAMERA, SourceType.UPLOAD), _async_compare
    ),
    "palette": AnalysisModule(tuple(SourceType), _async_palette),
    METER: AnalysisModule((SourceType.CAMERA, SourceType.UPLOAD), _async_meter),
    "object_detection": AnalysisModule(
        (SourceType.CAMERA, SourceType.UPLOAD), _async_detect_objects
    ),
}


@dataclass(frozen=True)
class AnalysisResult:
    """Common result and the optional frame for the authenticated panel."""

    response: ServiceResponse
    frame: ImageFrame | None = None
    meter_state: dict | None = None


def resolve_entity_id(hass: HomeAssistant, value: str | None) -> str | None:
    """Resolve a registry ID, keeping a configured source valid after a rename."""
    return er.async_resolve_entity_id(er.async_get(hass), value) if value else None


async def async_run_preview(entry: ConfigEntry) -> dict:
    """Return the saved observation for a manual panel test over HTTP or WebSocket."""
    result, observation = await entry.runtime_data.async_run_manual()
    if observation is not None:
        return observation_response(observation)
    if result.frame is not None:
        raise ImageError("storage_error")
    return {**result.response, "image_id": None}


async def async_analyze(
    hass: HomeAssistant,
    profile_id: str,
    *,
    settings_override: Settings | None = None,
    scheduled_capture: Awaitable[ImageFrame] | None = None,
) -> AnalysisResult:
    """Load a profile, acquire its source and run its module outside the event loop."""
    response: ServiceResponse = {
        CONF_PROFILE_ID: profile_id,
        "status": "error",
        "data": {},
    }
    entry = hass.config_entries.async_get_entry(profile_id)
    if entry is None or entry.domain != DOMAIN or CONF_MODULE not in entry.data:
        return AnalysisResult({**response, "reason": "profile_not_found"})

    settings = entry.data
    source = SourceType(settings[CONF_SOURCE_TYPE])
    module_id = settings[CONF_MODULE]
    response.update({CONF_MODULE: module_id, CONF_SOURCE_TYPE: source})
    if entry.state is not ConfigEntryState.LOADED or entry.disabled_by is not None:
        return AnalysisResult({**response, "reason": "profile_unavailable"})

    if module_id != "comparison" and settings_override is not None:
        return AnalysisResult({**response, "reason": "profile_unavailable"})

    def is_loaded() -> bool:
        return (
            entry.state is ConfigEntryState.LOADED
            and entry.disabled_by is None
            and hass.config_entries.async_get_entry(profile_id) is entry
        )

    def same_settings_except_zone() -> bool:
        return module_id in ("palette", "object_detection") and all(
            settings.get(key) == entry.data.get(key)
            for key in (settings.keys() | entry.data.keys()) - {"region"}
        )

    try:
        if scheduled_capture is not None:
            original = await scheduled_capture
        else:
            original = await async_get_frame(
                hass,
                source,
                resolve_entity_id(hass, settings.get(CONF_ENTITY_ID)),
                settings[CONF_IMAGE_KEY],
                for_analysis=True,
            )
        # An edit during capture can use the same full image. An edit during
        # processing gets one retry so the old crop is never published.
        for _ in range(2):
            if not is_loaded() or (entry.data is not settings and not same_settings_except_zone()):
                break
            settings = entry.data
            result, frame = await MODULES[module_id].process(hass, entry, original, settings_override)
            if not is_loaded():
                break
            if entry.data is settings:
                response.update(status="unknown" if result.reason else "ok", data=result.data)
                if result.reason:
                    response["reason"] = result.reason
                return AnalysisResult(response, frame, result.meter_state)
            if not same_settings_except_zone():
                break
        else:
            return AnalysisResult({**response, "status": "unknown", "reason": "analysis_settings_changed"})
    except ImageError as err:
        return AnalysisResult({**response, "reason": err.reason})
    except OSError:
        return AnalysisResult({**response, "reason": "storage_error"})

    return AnalysisResult({**response, "reason": "profile_unavailable"})
