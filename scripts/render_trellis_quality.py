"""Render a GLB in a separate background Blender, preserving the user's scene."""
import math
import sys
from pathlib import Path
import bpy
from mathutils import Vector

arguments = sys.argv[sys.argv.index("--") + 1:]
source, destination = map(Path, arguments)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(source.resolve()))
meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
corners = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
low = Vector(tuple(min(point[axis] for point in corners) for axis in range(3)))
high = Vector(tuple(max(point[axis] for point in corners) for axis in range(3)))
center = (low + high) * .5
height = max(high.z - low.z, .01)

scene = bpy.context.scene
engines = scene.render.bl_rna.properties["engine"].enum_items
eevee = next((item.identifier for item in engines if "EEVEE" in item.identifier), None)
scene.render.engine = eevee or "CYCLES"
if scene.render.engine == "CYCLES":
    scene.cycles.samples = 24
    scene.cycles.device = "CPU"
scene.render.resolution_x = 800
scene.render.resolution_y = 1000
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(destination.resolve())
scene.world = bpy.data.worlds.new("Studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.15, .17, .21, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = .65

camera_data = bpy.data.cameras.new("Camera")
camera = bpy.data.objects.new("Camera", camera_data)
scene.collection.objects.link(camera)
camera.location = center + Vector((height * .36, -height * 1.9, height * .12))
camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
camera.data.type = "ORTHO"
camera.data.ortho_scale = height * 1.12
scene.camera = camera

for name, offset, energy, size in [
    ("Key", (-1, -1, 1.5), 500, 1.0),
    ("Fill", (1, -.5, .6), 200, 1.2),
    ("Rim", (.3, 1, 1.0), 350, .8),
]:
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy * height * height
    data.shape = "DISK"
    data.size = size * height
    light = bpy.data.objects.new(name, data)
    scene.collection.objects.link(light)
    light.location = center + Vector(offset) * height
    light.rotation_euler = (center - light.location).to_track_quat("-Z", "Y").to_euler()
scene.view_settings.view_transform = "AgX"
bpy.ops.render.render(write_still=True)
print(f"Rendered {destination}")
