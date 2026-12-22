"""Moonfactory for Blender.

A Moonfactory panel in the 3D Viewport sidebar. Two actions:

- Generate from this view renders the scene camera to a PNG
  and sends it to Moonfactory as the first frame of a video
  job. The finished clip downloads into the save folder.
- Make a 3D model quotes, then submits, a Moonfactory 3D job
  from words. The finished GLB downloads and imports into
  the current scene.

All API work lives in api_client.py, which never imports
Blender and is covered by the tests beside this add-on.
Every refusal and error lands in the panel's status line in
plain words. Nothing fails silently.
"""

import os
import tempfile
import textwrap

import bpy
from bpy.props import EnumProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

try:
    from .api_client import ApiError, MoonfactoryClient
except ImportError:  # the folder read as loose files
    from api_client import ApiError, MoonfactoryClient

bl_info = {
    "name": "Moonfactory",
    "author": "Moonfactory",
    "version": (1, 0, 0),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar > Moonfactory",
    "description": "Turn a camera view into a Moonfactory video, "
                   "and build 3D models from words.",
    "doc_url": "https://moonfactory.app/api-docs",
    "category": "3D View",
}

# The picker choices, filled by the Load my models operator.
# EnumProperty reads these through the callbacks below, so a
# fresh catalog lands in the pickers without a restart.
_VIDEO_ITEMS = []
_THREED_ITEMS = []


def _video_items(self, context):
    if _VIDEO_ITEMS:
        return _VIDEO_ITEMS
    return [("none", "Load my models first", "")]


def _threed_items(self, context):
    if _THREED_ITEMS:
        return _THREED_ITEMS
    return [("none", "Load my models first", "")]


def _set_status(settings, text):
    settings.status_text = text or ""


def _client_for(settings):
    """The client for the pasted key, or None with the
    reason already standing in the status line."""
    if not (settings.api_key or "").strip():
        _set_status(settings, "Paste your Moonfactory API key first. "
                              "Find it in your account menu under API.")
        return None
    return MoonfactoryClient(settings.api_key)


class MoonfactorySettings(PropertyGroup):
    api_key: StringProperty(
        name="API key",
        description="Your Moonfactory API key. It shows once when "
                    "you create it in your account menu under API",
        subtype="PASSWORD",
        default="",
    )
    save_folder: StringProperty(
        name="Save folder",
        description="Finished clips and models download here",
        subtype="DIR_PATH",
        default="//",
    )
    video_prompt: StringProperty(
        name="Prompt",
        description="What happens in the clip",
        default="",
    )
    video_model: EnumProperty(
        name="Video model",
        description="The Moonfactory video model that makes the clip",
        items=_video_items,
    )
    threed_prompt: StringProperty(
        name="Describe the model",
        description="The 3D model to build, in words",
        default="",
    )
    threed_model: EnumProperty(
        name="3D model",
        description="The Moonfactory 3D model that builds it",
        items=_threed_items,
    )
    status_text: StringProperty(
        name="Status",
        default="Paste your API key, then load your models.",
    )


class MOONFACTORY_OT_fetch_models(Operator):
    bl_idname = "moonfactory.fetch_models"
    bl_label = "Load my models"
    bl_description = "Read the live Moonfactory catalog into the pickers"

    def execute(self, context):
        settings = context.scene.moonfactory
        client = _client_for(settings)
        if client is None:
            return {"CANCELLED"}
        try:
            catalog = client.get_catalog()
        except ApiError as exc:
            _set_status(settings, exc.detail)
            return {"CANCELLED"}
        videos = MoonfactoryClient.video_models(catalog)
        threeds = MoonfactoryClient.threed_models(catalog)
        _VIDEO_ITEMS[:] = [
            (mid, label, "") for mid, label in videos]
        _THREED_ITEMS[:] = [
            (mid, label, "") for mid, label in threeds]
        if not videos and not threeds:
            _set_status(settings, "Moonfactory returned no models. "
                                  "Try again in a moment.")
            return {"CANCELLED"}
        _set_status(settings, "Models loaded. Pick one and create.")
        return {"FINISHED"}


def _render_camera_view(context):
    """The scene camera's current view as PNG bytes. The
    render settings the customer already had are put back
    exactly as they were."""
    scene = context.scene
    if scene.camera is None:
        raise RuntimeError("Add a camera to the scene first, "
                           "then aim it at your shot.")
    render = scene.render
    saved = (render.filepath, render.image_settings.file_format)
    fd, tmp = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        render.filepath = tmp
        render.image_settings.file_format = "PNG"
        bpy.ops.render.render(write_still=True)
        landed = tmp if os.path.exists(tmp) else tmp + ".png"
        with open(landed, "rb") as handle:
            return handle.read()
    finally:
        render.filepath, render.image_settings.file_format = saved
        for path in (tmp, tmp + ".png"):
            try:
                os.remove(path)
            except OSError:
                pass


class _PollingOperator(Operator):
    """The shared poll loop: a timer reads the job every two
    seconds and the panel status follows it, until the job
    lands or fails. Subclasses set the job up and say what a
    finished job means."""

    _timer = None
    _client = None
    _job_id = ""
    _dest = ""

    def _begin_poll(self, context, client, job_id, dest):
        self._client = client
        self._job_id = job_id
        self._dest = dest
        window_manager = context.window_manager
        self._timer = window_manager.event_timer_add(
            2.0, window=context.window)
        window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _stop(self, context):
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        return {"FINISHED"}

    def cancel(self, context):
        self._stop(context)

    def modal(self, context, event):
        settings = context.scene.moonfactory
        if event.type == "ESC":
            _set_status(settings, "Stopped watching. The job keeps "
                                  "running on Moonfactory.")
            return self._stop(context)
        if event.type != "TIMER":
            return {"PASS_THROUGH"}
        try:
            job = self._client.get_job(self._job_id)
        except ApiError as exc:
            _set_status(settings, exc.detail)
            return self._stop(context)
        status = job.get("status") or ""
        if status == "done":
            try:
                self._client.download_job_file(self._job_id, self._dest)
            except ApiError as exc:
                _set_status(settings, exc.detail)
                return self._stop(context)
            self._on_downloaded(context, settings)
            return self._stop(context)
        if status in ("error", "failed"):
            _set_status(settings, job.get("error")
                        or "The job failed on Moonfactory.")
            return self._stop(context)
        _set_status(settings, self._working_text())
        return {"PASS_THROUGH"}

    def _working_text(self):
        return "Working."

    def _on_downloaded(self, context, settings):
        raise NotImplementedError


class MOONFACTORY_OT_previz(_PollingOperator):
    bl_idname = "moonfactory.generate_from_view"
    bl_label = "Generate from this view"
    bl_description = "Render the camera view and send it to Moonfactory " \
                     "as the first frame of a video job"

    def _working_text(self):
        return "Working. Your clip is being made."

    def _on_downloaded(self, context, settings):
        _set_status(settings, f"Saved your clip to {self._dest}")

    def invoke(self, context, event):
        settings = context.scene.moonfactory
        client = _client_for(settings)
        if client is None:
            return {"CANCELLED"}
        if settings.video_model in ("", "none"):
            _set_status(settings, "Load your models and pick a "
                                  "video model first.")
            return {"CANCELLED"}
        if not (settings.video_prompt or "").strip():
            _set_status(settings, "Write what happens in the clip first.")
            return {"CANCELLED"}
        try:
            png = _render_camera_view(context)
            created = client.create_video_job(
                settings.video_model, settings.video_prompt, png)
        except ApiError as exc:
            _set_status(settings, exc.detail)
            return {"CANCELLED"}
        except Exception as exc:  # a render problem, in its own words
            _set_status(settings, str(exc))
            return {"CANCELLED"}
        job_id = created.get("job_id") or ""
        if not job_id:
            _set_status(settings, "Moonfactory did not return a job. "
                                  "Try again.")
            return {"CANCELLED"}
        folder = bpy.path.abspath(settings.save_folder or "//")
        dest = os.path.join(folder, f"moonfactory-{job_id}.mp4")
        _set_status(settings, self._working_text())
        return self._begin_poll(context, client, job_id, dest)


class MOONFACTORY_OT_make_threed(_PollingOperator):
    bl_idname = "moonfactory.make_threed"
    bl_label = "Make a 3D model"
    bl_description = "Quote, then build, a Moonfactory 3D model from " \
                     "your words and drop it into this scene"

    def _working_text(self):
        return "Working. Your model is being built."

    def _on_downloaded(self, context, settings):
        bpy.ops.import_scene.gltf(filepath=self._dest)
        _set_status(settings, "Your model is in the scene. "
                              f"Its file is {self._dest}")

    def invoke(self, context, event):
        settings = context.scene.moonfactory
        client = _client_for(settings)
        if client is None:
            return {"CANCELLED"}
        if settings.threed_model in ("", "none"):
            _set_status(settings, "Load your models and pick a "
                                  "3D model first.")
            return {"CANCELLED"}
        if not (settings.threed_prompt or "").strip():
            _set_status(settings, "Describe the model to build first.")
            return {"CANCELLED"}
        try:
            _quote, created = client.make_threed(
                settings.threed_model, settings.threed_prompt)
        except ApiError as exc:
            _set_status(settings, exc.detail)
            return {"CANCELLED"}
        job_id = created.get("job_id") or ""
        if not job_id:
            _set_status(settings, "Moonfactory did not return a job. "
                                  "Try again.")
            return {"CANCELLED"}
        folder = bpy.path.abspath(settings.save_folder or "//")
        dest = os.path.join(folder, f"moonfactory-{job_id}.glb")
        _set_status(settings, self._working_text())
        return self._begin_poll(context, client, job_id, dest)


class VIEW3D_PT_moonfactory(Panel):
    bl_label = "Moonfactory"
    bl_idname = "VIEW3D_PT_moonfactory"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Moonfactory"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.moonfactory
        layout.prop(settings, "api_key")
        layout.prop(settings, "save_folder")
        layout.operator("moonfactory.fetch_models", icon="FILE_REFRESH")
        layout.separator()
        layout.label(text="Video from this view", icon="RENDER_ANIMATION")
        layout.prop(settings, "video_prompt")
        layout.prop(settings, "video_model")
        layout.operator("moonfactory.generate_from_view",
                        icon="PLAY")
        layout.separator()
        layout.label(text="Make a 3D model", icon="MESH_CUBE")
        layout.prop(settings, "threed_prompt")
        layout.prop(settings, "threed_model")
        layout.operator("moonfactory.make_threed", icon="IMPORT")
        layout.separator()
        for line in textwrap.wrap(settings.status_text, 36) or [""]:
            layout.label(text=line)


CLASSES = (
    MoonfactorySettings,
    MOONFACTORY_OT_fetch_models,
    MOONFACTORY_OT_previz,
    MOONFACTORY_OT_make_threed,
    VIEW3D_PT_moonfactory,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.moonfactory = PointerProperty(
        type=MoonfactorySettings)


def unregister():
    del bpy.types.Scene.moonfactory
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
