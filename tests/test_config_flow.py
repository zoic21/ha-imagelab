"""Exercise Image Lab setup and source edits through Home Assistant's flow manager."""

import asyncio
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from homeassistant import loader
from homeassistant.components.file_upload import FileUploadData
from homeassistant.config_entries import ConfigEntries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import get_internal_store_manager
from homeassistant.util.file import WriteError
from PIL import Image

from custom_components.image_lab import config_flow
from custom_components.image_lab.const import DOMAIN, INSTALLATION_ID, PANEL_FLOW
from custom_components.image_lab.images import get_image_storage


async def create_hass(tmp_path, monkeypatch):
    """Set up the real config entry manager with no network or frontend dependencies."""
    custom_components = tmp_path / "custom_components"
    custom_components.mkdir()
    integration = Path(config_flow.__file__).parent
    (custom_components / DOMAIN).symlink_to(integration, target_is_directory=True)
    hass = HomeAssistant(str(tmp_path))
    hass.config_entries = ConfigEntries(hass, {})
    loader.async_setup(hass)
    hass.config.skip_pip = True
    dr.async_setup(hass)
    await get_internal_store_manager(hass).async_initialize()
    await dr.async_load(hass, load_empty=True)
    await hass.config_entries.async_initialize()
    await er.async_load(hass, load_empty=True)
    await ir.async_load(hass, load_empty=True)
    integration = await loader.async_get_integration(hass, DOMAIN)
    await integration.async_get_platform("config_flow")
    monkeypatch.setattr(hass.config_entries, "async_setup", AsyncMock(return_value=True))
    monkeypatch.setattr(hass.config_entries, "async_reload", AsyncMock(return_value=True))
    hass.data["file_upload"] = FileUploadData(tmp_path / "uploads", {})
    return hass


async def start_analysis(hass, name, module):
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user", PANEL_FLOW: True})
    assert result["step_id"] == "analysis"
    result = await flow.async_configure(result["flow_id"], {"name": name, "module": module})
    assert result["step_id"] == "source"
    return result["flow_id"]


def stage_upload(hass, content):
    upload = hass.data["file_upload"]
    file_id = uuid4().hex
    upload.files[file_id] = "image.jpg"
    path = upload.file_path(file_id)
    path.parent.mkdir(parents=True)
    path.write_bytes(content)
    return {"file": file_id}


def sample_image():
    buffer = BytesIO()
    Image.new("RGB", (40, 30), color="blue").save(buffer, format="JPEG")
    return buffer.getvalue()


def test_installation_is_unique_and_links_to_panel(tmp_path, monkeypatch):
    async def run():
        hass = await create_hass(tmp_path, monkeypatch)
        flow = hass.config_entries.flow
        created = await flow.async_init(DOMAIN, context={"source": "user"})
        assert created["type"] is FlowResultType.CREATE_ENTRY
        assert created["result"].unique_id == INSTALLATION_ID
        duplicate = await flow.async_init(DOMAIN, context={"source": "user"})
        assert duplicate["reason"] == "already_configured"
        options = await hass.config_entries.options.async_init(created["result"].entry_id)
        assert options["reason"] == "open_panel"

    asyncio.run(run())


def test_palette_creation_recovers_from_invalid_fields_and_upload(tmp_path, monkeypatch):
    async def run():
        hass = await create_hass(tmp_path, monkeypatch)
        flow = hass.config_entries.flow
        draft = await flow.async_init(DOMAIN, context={"source": "user", PANEL_FLOW: True})
        flow_id = draft["flow_id"]
        invalid = await flow.async_configure(flow_id, {"name": " ", "module": "palette"})
        assert invalid["errors"] == {"name": "name_required"}
        await flow.async_configure(flow_id, {"name": " Palette ", "module": "palette"})
        invalid = await flow.async_configure(flow_id, {"source_type": "upload", "palette_size": 2.5})
        assert invalid["errors"] == {"palette_size": "invalid_palette_size"}
        step = await flow.async_configure(flow_id, {"source_type": "upload", "palette_size": 3})
        assert step["step_id"] == "upload_image"
        invalid = await flow.async_configure(flow_id, stage_upload(hass, b"invalid jpeg"))
        assert invalid["errors"] == {"file": "invalid_image"}
        too_large = await flow.async_configure(flow_id, stage_upload(hass, b"x" * (10 * 1024 * 1024 + 1)))
        assert too_large["errors"] == {"file": "image_too_large"}
        image = sample_image()
        created = await flow.async_configure(flow_id, stage_upload(hass, image))
        entry = created["result"]
        assert entry.title == "Palette"
        assert entry.unique_id is None
        assert entry.data["palette_size"] == 3
        assert await get_image_storage(hass).async_read(entry.data["image_key"]) == image

    asyncio.run(run())


@pytest.mark.parametrize("registered", [False, True])
def test_meter_validates_entity_and_publishes_to_its_own_sensor(tmp_path, monkeypatch, registered):
    async def run():
        hass = await create_hass(tmp_path, monkeypatch)
        camera = "camera.meter"
        if registered:
            camera_entry = er.async_get(hass).async_get_or_create("camera", "demo", "meter")
            camera = camera_entry.entity_id
        flow = hass.config_entries.flow
        flow_id = await start_analysis(hass, "Meter", "meter")
        step = await flow.async_configure(flow_id, {"source_type": "camera"})
        assert step["step_id"] == "select_entity"
        with pytest.raises(InvalidData):
            await flow.async_configure(flow_id, {"entity_id": "switch.meter"})
        invalid = await flow.async_configure(flow_id, {"entity_id": uuid4().hex})
        assert invalid["errors"] == {"entity_id": "invalid_entity"}
        created = await flow.async_configure(flow_id, {"entity_id": camera})
        entry = created["result"]
        assert entry.unique_id is None
        assert entry.data["entity_id"] == (camera_entry.id if registered else camera)
        assert entry.options["output"] == "meter_index"
        second_analysis_id = await start_analysis(hass, "Second analysis", "meter")
        await flow.async_configure(second_analysis_id, {"source_type": "camera"})
        second = (await flow.async_configure(second_analysis_id, {"entity_id": camera}))["result"]
        assert second.entry_id != entry.entry_id

    asyncio.run(run())


def test_rename_recovers_and_preserves_analysis_identity(tmp_path, monkeypatch):
    async def run():
        hass = await create_hass(tmp_path, monkeypatch)
        flow = hass.config_entries.flow
        installation = (await flow.async_init(DOMAIN, context={"source": "user"}))["result"]
        context = {"source": "reconfigure", "entry_id": installation.entry_id}
        assert (await flow.async_init(DOMAIN, context=dict(context)))["reason"] == "profile_not_found"
        assert (await flow.async_init(DOMAIN, context={**context, PANEL_FLOW: True}))["reason"] == "profile_not_found"

        flow_id = await start_analysis(hass, "Original", "comparison")
        await flow.async_configure(flow_id, {"source_type": "camera"})
        entry = (await flow.async_configure(flow_id, {"entity_id": "camera.original"}))["result"]
        context = {"source": "reconfigure", "entry_id": entry.entry_id, PANEL_FLOW: True}
        rename = await flow.async_init(DOMAIN, context=context)
        assert rename["step_id"] == "rename"
        invalid = await flow.async_configure(rename["flow_id"], {"name": " "})
        assert invalid["errors"] == {"name": "name_required"}
        renamed = await flow.async_configure(rename["flow_id"], {"name": " New title "})
        assert renamed["reason"] == "rename_successful"
        assert hass.config_entries.async_get_entry(entry.entry_id) is entry
        assert entry.title == "New title"
        assert entry.data["entity_id"] == "camera.original"

    asyncio.run(run())


def test_reconfigure_recovers_after_storage_error(tmp_path, monkeypatch):
    async def run():
        hass = await create_hass(tmp_path, monkeypatch)
        flow = hass.config_entries.flow
        flow_id = await start_analysis(hass, "Gallery", "comparison")
        await flow.async_configure(flow_id, {"source_type": "camera"})
        entry = (await flow.async_configure(flow_id, {"entity_id": "camera.original"}))["result"]
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, "region": {"x": 0, "y": 0, "width": 1, "height": 1}},
            options={"interval_minutes": 5, "confirmation_seconds": 10},
        )
        gallery = config_flow.get_comparison_store(hass, entry.entry_id)
        context = {"source": "reconfigure", "entry_id": entry.entry_id}
        draft = await flow.async_init(DOMAIN, context=dict(context))
        assert draft["step_id"] == "source"
        flow_id = draft["flow_id"]
        step = await flow.async_configure(flow_id, {"source_type": "upload"})
        assert step["step_id"] == "upload_image"
        image = sample_image()
        original_key = entry.data["image_key"]
        with monkeypatch.context() as patch:
            patch.setattr(gallery, "async_mutate", AsyncMock(side_effect=WriteError))
            draft = await flow.async_configure(flow_id, stage_upload(hass, image))
        assert draft["errors"] == {"base": "storage_error"}
        assert entry.data["source_type"] == "camera"
        reconfigured = await flow.async_configure(flow_id, stage_upload(hass, image))
        assert reconfigured["reason"] == "reconfigure_successful"
        assert entry.data["source_type"] == "upload"
        assert entry.data["image_key"] == original_key
        assert "region" not in entry.data
        assert "entity_id" not in entry.data
        assert entry.options == {"interval_minutes": 0}

        replace_flow = await flow.async_init(DOMAIN, context=dict(context))
        flow_id = replace_flow["flow_id"]
        step = await flow.async_configure(flow_id, {"source_type": "upload"})
        assert step["step_id"] == "replace_image"
        revision = entry.data["image_revision"]
        assert (await flow.async_configure(flow_id, {}))["reason"] == "reconfigure_successful"
        assert entry.data["image_revision"] == revision
        assert await get_image_storage(hass).async_read(original_key) == image

        reconfigure = await flow.async_init(DOMAIN, context=dict(context))
        flow_id = reconfigure["flow_id"]
        await flow.async_configure(flow_id, {"source_type": "camera"})
        assert (await flow.async_configure(flow_id, {"entity_id": "camera.new"}))["reason"] == "reconfigure_successful"
        assert entry.data["entity_id"] == "camera.new"
        assert "image_revision" not in entry.data

    asyncio.run(run())


def test_image_import_recovers_after_write_failure(tmp_path, monkeypatch):
    async def run():
        hass = await create_hass(tmp_path, monkeypatch)
        flow_id = await start_analysis(hass, "Objects", "object_detection")
        flow = hass.config_entries.flow
        settings = {
            "source_type": "upload", "object_labels": ["person"],
            "object_confidence": 42.5, "object_detailed": True,
        }
        invalid = await flow.async_configure(flow_id, settings)
        assert invalid["errors"] == {"object_confidence": "invalid_object_confidence"}
        await flow.async_configure(flow_id, {**settings, "object_confidence": 42})
        image = sample_image()
        with monkeypatch.context() as patch:
            patch.setattr(get_image_storage(hass), "async_import", AsyncMock(side_effect=WriteError))
            failed = await flow.async_configure(flow_id, stage_upload(hass, image))
        assert failed["errors"] == {"file": "storage_error"}
        entry = (await flow.async_configure(flow_id, stage_upload(hass, image)))["result"]
        assert entry.data["object_confidence"] == 42
        assert entry.data["object_labels"] == ["person"]
        assert await get_image_storage(hass).async_read(entry.data["image_key"]) == image

    asyncio.run(run())


@pytest.mark.parametrize("remove_during_submit", [False, True])
def test_source_edit_aborts_when_analysis_is_removed(tmp_path, monkeypatch, remove_during_submit):
    async def run():
        hass = await create_hass(tmp_path, monkeypatch)
        flow = hass.config_entries.flow
        flow_id = await start_analysis(hass, "Gallery", "comparison")
        await flow.async_configure(flow_id, {"source_type": "camera"})
        entry = (await flow.async_configure(flow_id, {"entity_id": "camera.original"}))["result"]
        draft = await flow.async_init(DOMAIN, context={"source": "reconfigure", "entry_id": entry.entry_id})
        flow_id = draft["flow_id"]
        await flow.async_configure(flow_id, {"source_type": "camera"})
        if remove_during_submit:
            gallery = config_flow.get_comparison_store(hass, entry.entry_id)

            async def remove_entry(*_args):
                await hass.config_entries.async_remove(entry.entry_id)

            monkeypatch.setattr(gallery, "async_mutate", remove_entry)
        else:
            await hass.config_entries.async_remove(entry.entry_id)

        result = await flow.async_configure(flow_id, {"entity_id": "camera.new"})
        assert result["reason"] == "profile_not_found"
        assert hass.config_entries.async_get_entry(entry.entry_id) is None

    asyncio.run(run())
