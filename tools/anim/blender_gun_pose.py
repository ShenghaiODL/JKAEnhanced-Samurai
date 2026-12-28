"""Gun-pose editor for Blender. Start it with "Open Gun Pose.bat", or:

  blender --python blender_gun_pose.py -- <pose.json> <models folder>

Drag the coloured handles; the arms follow. Every value is saved to the pose file.
"""
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gunpose as gp  # noqa: E402
import jkaskel as js  # noqa: E402

E = {}          # the open pose: builder, spec, solved frames, objects
CARRY = ("height", "soft", "lag", "follow", "bob", "sway")
BENDS = ("index", "grip", "thumb")
OBJECTS = {"body": "Body", "gun": "Gun", "carry": "Move the gun", "right": "Right grip", "left": "Left grip",
           "relbow": "Right elbow", "lelbow": "Left elbow"}


def mesh_object(name, model, rgb):
    parts = [n for n in model.parts if n[0] != "*" and not n.endswith("_off")]
    verts, faces, base = [], [], 0
    for n in parts:
        p = model.parts[n]
        verts.append(p["pos"][:, :3])
        faces += (p["tris"] + base).tolist()
        base += len(p["pos"])
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.concatenate(verts).tolist(), [], faces)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.hide_select = True
    return ob, parts


def handle(name, shape, size, parent=None):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type, ob.empty_display_size, ob.show_in_front, ob.show_name = shape, size, True, True
    ob.parent = parent
    bpy.context.scene.collection.objects.link(ob)
    return ob


def open_pose(path, models):
    E.clear()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    stock = js.stock_dir(models)
    sk = js.Skeleton(os.path.join(stock, "_humanoid.gla"))
    b = gp.Builder(sk, js.read_cfg(os.path.join(stock, "animation.cfg")), models)
    spec = gp.load(path)
    E.update(path=path, models=models, stock=stock, b=b, spec=spec, seen=None)
    E["body"], E["body_parts"] = mesh_object("Body", b.char, (0.8, 0.8, 0.77))
    E["gun"], _ = mesh_object("Gun", js.Model(os.path.join(models, spec["gun"])), (0.25, 0.3, 0.4))
    b.build(spec)                                 # fills in the body's average position
    E["carry"] = handle("Move the gun", "ARROWS", 6)
    E["right"] = handle("Right grip", "ARROWS", 2.5, E["gun"])
    E["left"] = handle("Left grip", "ARROWS", 2.5, E["gun"])
    E["relbow"], E["lelbow"] = handle("Right elbow", "SPHERE", 1), handle("Left elbow", "SPHERE", 1)
    s = bpy.context.scene
    E["busy"] = True
    c = spec["carry"]
    E["carry"].location = b.body_mean + np.array(c["at"])
    p, y, r = np.radians(c["turn"])
    E["carry"].rotation_euler = (r, p, y)
    for side in ("right", "left"):
        m = spec[side]
        E[side].matrix_local = Matrix(js.rigid(gp.frame_axes(np.array(m["fingers"], float), np.array(m["palm"], float)), m["point"]))
        E[side[0] + "elbow"].location = b.shoulder_mean[side] + 12 * js.unit(np.array(m["elbow"], float))
        for k in BENDS:
            setattr(s.gun_pose, f"{side}_{k}", m.get(k, (0, 0)))
    for k in CARRY:
        setattr(s.gun_pose, k, c.get(k, 0))
    E["busy"] = False
    s.frame_start, s.render.fps = 0, int(spec["fps"])
    refresh()
    s.frame_end = len(E["worlds"]) - 1
    s.frame_set(0)


def read_handles():
    """Handles and sliders back into the pose."""
    spec, b, pr = E["spec"], E["b"], bpy.context.scene.gun_pose
    r3 = lambda v: [round(float(x), 3) for x in v]
    c = spec["carry"]
    c["at"] = r3(np.array(E["carry"].location) - b.body_mean)
    r, p, y = np.degrees(E["carry"].rotation_euler)
    c["turn"] = r3((p, y, r))
    for k in CARRY:
        c[k] = round(getattr(pr, k), 3)
    for side in ("right", "left"):
        m = np.array(E[side].matrix_basis)
        rot = m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0)
        spec[side].update(point=r3(m[:3, 3]), fingers=r3(rot[:, 0]), palm=r3(rot[:, 1]),
                          elbow=r3(js.unit(np.array(E[side[0] + "elbow"].location) - b.shoulder_mean[side])))
        for k in BENDS:
            spec[side][k] = r3(getattr(pr, f"{side}_{k}"))


def refresh():
    if not E or E["busy"]:
        return False
    bpy.context.view_layer.update()
    pr = bpy.context.scene.gun_pose
    now = [np.array(E[k].matrix_basis).tobytes() for k in ("carry", "right", "left", "relbow", "lelbow")]
    now += [tuple(getattr(pr, k)) if hasattr(getattr(pr, k), "__len__") else getattr(pr, k) for k in pr.__annotations__]
    if now == E["seen"]:
        return False
    E["seen"] = now
    read_handles()
    E["worlds"], E["guns"], _, E["report"] = E["b"].build(E["spec"])
    show()
    return True


def show(*_):
    if not E or "worlds" not in E:
        return
    k = bpy.context.scene.frame_current % len(E["worlds"])
    v = np.concatenate([E["b"].char.skin(n, E["worlds"][k]) for n in E["body_parts"]])
    E["body"].data.vertices.foreach_set("co", v.astype(np.float32).ravel())
    E["body"].data.update()
    E["gun"].matrix_world = Matrix(E["guns"][k])


def relink(*_):
    """Undo and redo replace every object: find ours again. The pose itself is kept."""
    if not E or any(n not in bpy.data.objects for n in OBJECTS.values()):
        return False                              # undone past the start, or a handle deleted: redo brings it back
    E.update({k: bpy.data.objects[n] for k, n in OBJECTS.items()}, seen=None)
    return True


def tick():
    try:
        refresh()
    except ReferenceError:
        relink()
    return 0.05


def first_undo():
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.ed.undo_push(message="Open gun pose")  # so undo stops at the opened pose


def redo(self, context):
    refresh()


class GunPoseProps(bpy.types.PropertyGroup):
    height: bpy.props.FloatProperty(name="Carried by", description="0 follows the hips, 1 follows the chest", min=0, max=1, update=redo)
    soft: bpy.props.FloatProperty(name="Smoothing", description="Frames of blur on the gun's motion", min=0, max=8, update=redo)
    lag: bpy.props.FloatProperty(name="Weight", description="Frames the gun trails the body", min=0, max=6, update=redo)
    follow: bpy.props.FloatProperty(name="Side sway", min=0, max=2, update=redo)
    bob: bpy.props.FloatProperty(name="Bob", min=0, max=2, update=redo)
    sway: bpy.props.FloatProperty(name="Turn with chest", min=0, max=1, update=redo)


for _s in ("right", "left"):
    for _k in BENDS:
        GunPoseProps.__annotations__[f"{_s}_{_k}"] = bpy.props.FloatVectorProperty(
            name={"index": "Index", "grip": "Other fingers", "thumb": "Thumb"}[_k], size=2, min=-30, max=110, update=redo)


class GUNPOSE_OT_save(bpy.types.Operator):
    bl_idname, bl_label = "gunpose.save", "Save pose file"

    def execute(self, context):
        try:
            refresh()
        except ReferenceError:                    # handles gone: save the last good pose
            pass
        js.write_bytes(E["path"], gp.dump(E["spec"]).encode())
        self.report({"INFO"}, "Saved " + os.path.basename(E["path"]))
        return {"FINISHED"}


class GUNPOSE_PT_panel(bpy.types.Panel):
    bl_label, bl_space_type, bl_region_type, bl_category = "Gun Pose", "VIEW_3D", "UI", "Gun Pose"

    def draw(self, context):
        la, p = self.layout, context.scene.gun_pose
        if not E or "report" not in E:
            la.label(text="No pose open")
            return
        la.label(text=E["spec"]["name"])
        for side in ("right", "left"):
            miss, bend = E["report"][side + "_miss"], E["report"][side + "_wrist"]
            bad = miss > 0 or bend > 60
            text = f"{side.title()} hand can't reach ({miss:.1f} short)" if miss > 0 else f"{side.title()} wrist bend {bend:.0f}"
            la.label(text=text, icon="ERROR" if bad else "CHECKMARK")
        col = la.column(align=True)
        for k in CARRY:
            col.prop(p, k)
        for side in ("right", "left"):
            la.label(text=side.title() + " fingers (knuckle, middle)")
            for k in BENDS:
                la.row().prop(p, f"{side}_{k}")
        la.operator("gunpose.save")


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    for c in (GunPoseProps, GUNPOSE_OT_save, GUNPOSE_PT_panel):
        bpy.utils.register_class(c)
    bpy.types.Scene.gun_pose = bpy.props.PointerProperty(type=GunPoseProps)
    bpy.app.handlers.frame_change_post.append(show)
    if len(args) >= 2:
        open_pose(os.path.abspath(args[0]), args[1])
        if not bpy.app.background:
            bpy.app.handlers.undo_post.append(relink)
            bpy.app.handlers.redo_post.append(relink)
            bpy.app.timers.register(first_undo, first_interval=0.2)
            bpy.app.timers.register(tick, first_interval=0.5)


if __name__ == "__main__":
    main()
