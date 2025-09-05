bl_info = {
    "name": "AI Geometry Nodes Assistant (prototype)",
    "author": "You + an LLM",
    "version": (0, 1, 0),
    "blender": (4, 0, 0),
    "location": "3D View > Sidebar (N) > AI GN",
    "description": "Round‑trip workflow: serialize active object's Geometry Nodes to JSON, paste AI-generated JSON ops to modify/rebuild nodes, and auto‑expose Group Inputs.",
    "warning": "Prototype. Save before use!",
    "category": "Node"}

import json
from dataclasses import dataclass
from typing import Dict, Any, List
import bpy

# ---------- Utilities ----------

def ensure_geometry_nodes_modifier(obj, name="AI_GN"):
    mod = None
    for m in obj.modifiers:
        if m.type == 'NODES' and m.name == name:
            mod = m
            break
    if not mod:
        mod = obj.modifiers.new(name=name, type='NODES')
    if not mod.node_group:
        ng = bpy.data.node_groups.new(name+"_Group", 'GeometryNodeTree')
        mod.node_group = ng
        # Ensure IO
        if not any(n.bl_idname == 'NodeGroupInput' for n in ng.nodes):
            gi = ng.nodes.new('NodeGroupInput')
            gi.location.x -= 400
        if not any(n.bl_idname == 'NodeGroupOutput' for n in ng.nodes):
            go = ng.nodes.new('NodeGroupOutput')
            go.is_active_output = True
            go.location.x += 400
    return mod


def active_gn_tree(context):
    obj = context.active_object
    if not obj:
        raise RuntimeError("No active object")
    mod = ensure_geometry_nodes_modifier(obj)
    return mod.node_group


def socket_dict(sock):
    return {
        "name": sock.name,
        "identifier": sock.identifier,
        "type": sock.bl_idname,
        "enabled": sock.enabled,
        "hide_value": sock.hide_value,
        "is_linked": sock.is_linked,
    }


def node_to_dict(n):
    props = {}
    # Save RNA props that are simple types
    for k in n.bl_rna.properties.keys():
        if k in {"rna_type", "type", "name", "location", "select", "mute", "parent", "inputs", "outputs", "width", "height", "label", "bl_idname"}:
            continue
        try:
            v = getattr(n, k)
        except Exception:
            continue
        if isinstance(v, (int, float, str, bool)):
            props[k] = v
        # enums
        try:
            enum_items = n.bl_rna.properties[k].enum_items
            if enum_items and isinstance(v, str):
                props[k] = v
        except Exception:
            pass
    return {
        "name": n.name,
        "label": n.label,
        "bl_idname": n.bl_idname,
        "location": [n.location.x, n.location.y],
        "width": n.width,
        "height": n.height,
        "props": props,
        "inputs": [socket_dict(s) for s in n.inputs],
        "outputs": [socket_dict(s) for s in n.outputs],
    }


def link_to_dict(l):
    return {
        "from_node": l.from_node.name,
        "from_socket": l.from_socket.name,
        "to_node": l.to_node.name,
        "to_socket": l.to_socket.name,
    }


def serialize_tree(ng):
    return {
        "name": ng.name,
        "nodes": [node_to_dict(n) for n in ng.nodes],
        "links": [link_to_dict(l) for l in ng.links],
        "group_inputs": [socket_dict(s) for s in ng.inputs],
        "group_outputs": [socket_dict(s) for s in ng.outputs],
    }

# ---------- Apply Ops ----------
# JSON schema (minimal):
# {
#   "ops": [
#     {"op":"clear"},
#     {"op":"add_node","type":"GeometryNodeMeshGrid","name":"Grid","location":[0,0],"props":{"vertices_x":100,"vertices_y":100}},
#     {"op":"add_node","type":"GeometryNodeSetPosition","name":"SetPos","location":[250,0]},
#     {"op":"link","from":"Grid.outputs.Mesh","to":"SetPos.inputs.Geometry"},
#     {"op":"expose_input","name":"Scale","type":"NodeSocketFloat","default":1.0},
#     {"op":"set_input","node":"SetPos","socket":"Offset","value":[0.0,0.0,1.0]},
#     {"op":"link","from":"SetPos.outputs.Geometry","to":"Group Output.inputs.Geometry"}
#   ]
# }


def get_node(ng, name):
    n = ng.nodes.get(name)
    if not n:
        raise RuntimeError(f"Node '{name}' not found")
    return n


def parse_socket(ng, path:str):
    # path like "NodeName.inputs.Socket" or "NodeName.outputs.Socket"
    node_name, ios, sock_name = path.split('.')
    n = get_node(ng, node_name)
    coll = n.inputs if ios == 'inputs' else n.outputs
    s = coll.get(sock_name)
    if not s:
        raise RuntimeError(f"Socket '{sock_name}' not found on {node_name}.{ios}")
    return s


def ensure_group_io(ng):
    gi = next((n for n in ng.nodes if n.bl_idname == 'NodeGroupInput'), None)
    if not gi:
        gi = ng.nodes.new('NodeGroupInput')
        gi.location.x -= 400
    go = next((n for n in ng.nodes if n.bl_idname == 'NodeGroupOutput'), None)
    if not go:
        go = ng.nodes.new('NodeGroupOutput')
        go.is_active_output = True
        go.location.x += 400
    return gi, go


def apply_ops(ng, ops:List[Dict[str,Any]]):
    gi, go = ensure_group_io(ng)
    for op in ops:
        t = op.get('op')
        if t == 'clear':
            # delete all except group I/O
            for n in list(ng.nodes):
                if n not in (gi, go):
                    ng.nodes.remove(n)
            # remove all links
            for l in list(ng.links):
                ng.links.remove(l)
        elif t == 'add_node':
            blid = op['type']
            name = op.get('name', blid)
            n = ng.nodes.new(blid)
            n.name = name
            loc = op.get('location', [0,0])
            n.location = loc
            # set properties
            for k,v in op.get('props', {}).items():
                try:
                    setattr(n, k, v)
                except Exception:
                    pass
        elif t == 'link':
            frm = parse_socket(ng, op['from'])
            to = parse_socket(ng, op['to'])
            ng.links.new(frm, to)
        elif t == 'set_input':
            n = get_node(ng, op['node'])
            s = n.inputs.get(op['socket'])
            if s is None:
                raise RuntimeError(f"Input '{op['socket']}' not on node {n.name}")
            val = op['value']
            try:
                if hasattr(s, 'default_value'):
                    s.default_value = val
            except Exception as e:
                print("Failed set_input", e)
        elif t == 'expose_input':
            name = op['name']
            stype = op.get('type','NodeSocketFloat')
            default = op.get('default', None)
            if stype == 'NodeSocketFloat':
                s = ng.inputs.new('NodeSocketFloat', name)
                if default is not None:
                    s.default_value = float(default)
            elif stype == 'NodeSocketVector':
                s = ng.inputs.new('NodeSocketVector', name)
                if default is not None:
                    s.default_value = default
            elif stype == 'NodeSocketColor':
                s = ng.inputs.new('NodeSocketColor', name)
                if default is not None:
                    s.default_value = default
            else:
                s = ng.inputs.new(stype, name)
            # auto link Group Input to a matching socket if provided
            target = op.get('to')  # e.g. "SetPos.inputs.Offset"
            if target:
                tsock = parse_socket(ng, target)
                src = gi.outputs.get(name)
                if src:
                    ng.links.new(src, tsock)
        elif t == 'rename_node':
            n = get_node(ng, op['node'])
            n.name = op['name']
        elif t == 'set_prop':
            n = get_node(ng, op['node'])
            try:
                setattr(n, op['prop'], op['value'])
            except Exception as e:
                print('set_prop failed', e)
        else:
            print('Unknown op', t)

# ---------- Operators / Panel ----------

class AIGN_OT_Serialize(bpy.types.Operator):
    bl_idname = "aigen.serialize"
    bl_label = "Copy Node Tree JSON"
    bl_description = "Serialize current object's Geometry Nodes to JSON and copy to clipboard"

    def execute(self, ctx):
        ng = active_gn_tree(ctx)
        data = serialize_tree(ng)
        js = json.dumps(data, indent=2)
        ctx.window_manager.clipboard = js
        self.report({'INFO'}, "Geometry Nodes JSON copied to clipboard")
        return {'FINISHED'}

class AIGN_OT_ApplyOps(bpy.types.Operator):
    bl_idname = "aigen.apply_ops"
    bl_label = "Apply AI Ops"
    bl_description = "Apply pasted JSON ops to the current Geometry Nodes group"

    ops_text: bpy.props.StringProperty(name="Ops JSON", description="Paste {\"ops\": [...]} here", default="", options={'MULTILINE'})

    def invoke(self, ctx, event):
        return ctx.window_manager.invoke_props_dialog(self, width=600)

    def draw(self, ctx):
        layout = self.layout
        layout.label(text="Paste AI‑generated JSON ops below:")
        layout.prop(self, "ops_text", text="")

    def execute(self, ctx):
        ng = active_gn_tree(ctx)
        try:
            data = json.loads(self.ops_text)
            ops = data.get('ops', [])
            apply_ops(ng, ops)
            self.report({'INFO'}, f"Applied {len(ops)} ops")
        except Exception as e:
            self.report({'ERROR'}, f"Failed: {e}")
        return {'FINISHED'}

class AIGN_PT_Panel(bpy.types.Panel):
    bl_label = "AI GN"
    bl_idname = "AIGN_PT_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'AI GN'

    def draw(self, ctx):
        col = self.layout.column(align=True)
        col.operator(AIGN_OT_Serialize.bl_idname, icon='COPYDOWN')
        col.operator(AIGN_OT_ApplyOps.bl_idname, icon='FILE_TEXT')
        col.separator()
        col.label(text="Workflow:")
        col.label(text="1) Select object → Copy JSON")
        col.label(text="2) Ask AI to plan ops")
        col.label(text="3) Paste ops → Apply")

classes = [AIGN_OT_Serialize, AIGN_OT_ApplyOps, AIGN_PT_Panel]

def register():
    for c in classes:
        bpy.utils.register_class(c)

def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)

if __name__ == "__main__":
    register()
