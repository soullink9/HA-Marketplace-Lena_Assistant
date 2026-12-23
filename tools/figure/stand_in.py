#!/usr/bin/env python3
"""Makes a stand-in for Lena's 3D model: a gray mannequin with every animation and expression she uses, to try the
app and the preview with while there's no real one. It isn't a design for her, and no release has it in it.

    pip install bpy                                        (Blender as a Python package, needs the Python it names)
    python3 tools/figure/stand_in.py stand-in.glb          everything
    python3 tools/figure/stand_in.py bare.glb --bare       a shape with no animations or expressions at all

It's also an example of the names and the export settings docs/development/Figure.md asks for.
"""

import argparse
from math import radians, sin

import bpy
from mathutils import Matrix, Vector

FRAMES = 48  # two seconds of each animation, at Blender's usual 24 frames a second


def material(name: str, color: tuple[float, float, float], alpha: float = 1.0) -> bpy.types.Material:
    """A plain color, see-through below an alpha of 1."""
    made = bpy.data.materials.new(name)
    made.use_nodes = True
    shader = next(node for node in made.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Alpha"].default_value = alpha
    shader.inputs["Roughness"].default_value = 0.6
    if alpha < 1:
        made.surface_render_method = "BLENDED"
        made.use_backface_culling = False
    return made


def part(kind: str, bone: str, look: bpy.types.Material, at, scale, turn: float = 0) -> bpy.types.Object:
    """One simple shape, moved by one bone."""
    if kind == "ball":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, location=at)
    elif kind == "cone":
        bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=1, radius2=0.35, depth=2, location=at)
    else:
        bpy.ops.mesh.primitive_circle_add(
            vertices=24, radius=1, fill_type="NGON", location=at, rotation=(radians(90), 0, 0)
        )
    made = bpy.context.object
    made.scale = scale
    made.rotation_euler.y += turn
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.shade_smooth()
    made.data.materials.append(look)
    made.vertex_groups.new(name=bone).add(range(len(made.data.vertices)), 1, "REPLACE")
    return made


def joined(parts: list[bpy.types.Object], name: str) -> bpy.types.Object:
    """Several shapes as one mesh."""
    bpy.ops.object.select_all(action="DESELECT")
    for one in parts:
        one.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    parts[0].name = name
    return parts[0]


def skeleton() -> bpy.types.Object:
    """Six bones: her body, head, arms and wings."""
    bpy.ops.object.armature_add()
    rig = bpy.context.object
    rig.name = "Skeleton"
    bpy.ops.object.mode_set(mode="EDIT")
    bones = rig.data.edit_bones
    bones.remove(bones[0])
    for name, head, tail, parent in (
        ("body", (0, 0, 0), (0, 0, 1), None),
        ("head", (0, 0, 1.3), (0, 0, 1.8), "body"),
        ("arm.L", (0.25, 0, 1.2), (0.75, 0, 0.8), "body"),
        ("arm.R", (-0.25, 0, 1.2), (-0.75, 0, 0.8), "body"),
        ("wing.L", (0.1, 0.15, 1.1), (0.9, 0.15, 1.5), "body"),
        ("wing.R", (-0.1, 0.15, 1.1), (-0.9, 0.15, 1.5), "body"),
    ):
        bone = bones.new(name)
        bone.head, bone.tail = head, tail
        bone.parent = bones[parent] if parent else None
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


EYES = (Vector((0.13, -0.36, 1.68)), Vector((-0.13, -0.36, 1.68)))
MOUTH = Vector((0, -0.38, 1.47))


def face(dark: bpy.types.Material) -> bpy.types.Object:
    """Two eyes and a mouth, with an expression for each name the app knows."""
    made = joined(
        [part("ball", "head", dark, eye, (0.05, 0.03, 0.07)) for eye in EYES]
        + [part("ball", "head", dark, MOUTH, (0.12, 0.02, 0.012))],
        "Face",
    )
    made.shape_key_add(name="Basis")

    def expression(name: str, eye=lambda d, side: d, mouth=lambda d: d) -> None:
        """A shape key: where each point goes, from its distance to its eye or to the mouth."""
        key = made.shape_key_add(name=name)
        for vertex, point in zip(made.data.vertices, key.data, strict=True):
            if vertex.co.z > 1.57:
                side = 0 if vertex.co.x > 0 else 1
                point.co = EYES[side] + eye(vertex.co - EYES[side], 1 if side == 0 else -1)
            else:
                point.co = MOUTH + mouth(vertex.co - MOUTH)

    def lids(tall: float, slant: float = 0):
        """Eyes this tall, and sloping toward or away from the nose."""
        return lambda d, side: Vector((d.x, d.y, d.z * tall + slant * d.x * side))

    def bent(up: float, wide: float = 1):
        """Corners of the mouth this much higher than its middle."""
        return lambda d: Vector((d.x * wide, d.y, d.z + up * (d.x / 0.12) ** 2))

    expression("Blink", eye=lids(0.08))
    expression("MouthOpen", mouth=lambda d: Vector((d.x * 0.7, d.y, d.z * 7)))
    expression("Happy", eye=lids(0.8), mouth=bent(0.07, 1.2))
    expression("Sad", eye=lids(0.8, -0.5), mouth=bent(-0.05))
    expression("Annoyed", eye=lids(0.5, 0.7), mouth=bent(-0.03, 0.8))
    expression("Worried", eye=lids(1.2, -0.4), mouth=bent(-0.03, 0.6))
    expression("Sleepy", eye=lids(0.3), mouth=bent(0, 0.6))
    expression("Smug", eye=lids(0.6), mouth=lambda d: Vector((d.x, d.y, d.z + d.x * 0.4)))
    expression("Curious", eye=lambda d, side: Vector((d.x, d.y, d.z * (1.5 if side > 0 else 1))))
    return made


def animations(rig: bpy.types.Object) -> None:
    """One action for each thing she does, each starting and ending the same way, so it can repeat."""
    rig.animation_data_create()
    for bone in rig.pose.bones:
        bone.rotation_mode = "XYZ"
    # For each action, how far each bone turns: always (degrees), and back and forth (degrees, times per action).
    moves = {
        "Idle": {"wing.L": (0, 12, 2), "wing.R": (0, -12, 2), "arm.L": (0, 3, 1), "arm.R": (0, -3, 1)},
        "Listening": {"head": (12, 3, 1), "arm.L": (50, 2, 1), "wing.L": (0, 8, 2), "wing.R": (0, -8, 2)},
        "Thinking": {"head": (-12, 6, 1), "arm.R": (-70, 4, 1), "wing.L": (0, 8, 2), "wing.R": (0, -8, 2)},
        "Talking": {
            "head": (0, 5, 2),
            "arm.L": (25, 15, 2),
            "arm.R": (-25, 15, 1),
            "wing.L": (0, 10, 2),
            "wing.R": (0, -10, 2),
        },
        "Flying": {"arm.L": (-25, 3, 2), "arm.R": (25, 3, 2), "wing.L": (0, 35, 8), "wing.R": (0, -35, 8)},
    }
    for name, bones in moves.items():
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        rig.animation_data.action = action
        for frame in range(0, FRAMES + 1, 2):
            for bone in rig.pose.bones:
                always, swing, times = bones.get(bone.name, (0, 0, 1))
                bone.rotation_euler.z = radians(always + swing * sin(2 * 3.14159265 * times * frame / FRAMES))
                bone.keyframe_insert("rotation_euler", frame=frame)
    rig.animation_data.action = bpy.data.actions["Idle"]


def main() -> None:
    """Builds the mannequin and exports it the way the guide says."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    parser.add_argument("--bare", action="store_true", help="no skeleton, animations or expressions")
    asked = parser.parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)

    gray, dark = material("Gray", (0.45, 0.47, 0.5)), material("Dark", (0.03, 0.03, 0.04))
    glass = material("Wings", (0.6, 0.8, 1.0), alpha=0.35)
    body = joined(
        [
            part("cone", "body", gray, (0, 0, 0.65), (0.42, 0.3, 0.65)),
            part("ball", "head", gray, (0, 0, 1.6), (0.38, 0.38, 0.42)),
            part("ball", "arm.L", gray, (0.5, 0, 1.0), (0.32, 0.07, 0.07), turn=radians(39)),
            part("ball", "arm.R", gray, (-0.5, 0, 1.0), (0.32, 0.07, 0.07), turn=radians(-39)),
        ],
        "Body",
    )
    wings = joined(
        [
            part("disc", "wing.L", glass, (0.55, 0.15, 1.35), (0.5, 0.25, 1), turn=radians(-27)),
            part("disc", "wing.R", glass, (-0.55, 0.15, 1.35), (0.5, 0.25, 1), turn=radians(27)),
        ],
        "Wings",
    )
    meshes = [body, wings, face(dark)]
    if asked.bare:
        meshes[2].shape_key_clear()
    else:
        rig = skeleton()
        for mesh in meshes:
            mesh.parent = rig
            mesh.matrix_parent_inverse = Matrix.Identity(4)
            mesh.modifiers.new("Skeleton", "ARMATURE").object = rig
        animations(rig)

    bpy.ops.export_scene.gltf(
        filepath=asked.file,
        export_format="GLB",
        export_yup=True,
        export_apply=False,  # applying modifiers would drop the shape keys
        export_animations=not asked.bare,
        export_animation_mode="ACTIONS",
        export_morph=True,
        export_cameras=False,
        export_lights=False,
    )


if __name__ == "__main__":
    main()
