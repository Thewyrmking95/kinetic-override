"""Opened with the preview scene: look through the camera and start playing (space bar pauses)."""
import bpy

def go():
    wm = bpy.context.window_manager
    if not wm.windows:
        return 0.5
    win = wm.windows[0]
    for area in win.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces[0].region_3d.view_perspective = "CAMERA"
            area.spaces[0].overlay.show_bones = False
    with bpy.context.temp_override(window=win):
        if not win.screen.is_animation_playing:
            bpy.ops.screen.animation_play()
    return None

bpy.app.timers.register(go, first_interval=1.5)
