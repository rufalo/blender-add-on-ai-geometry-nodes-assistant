# AI Geometry Nodes Assistant (Prototype)

A Blender add-on that enables AI-assisted Geometry Nodes editing through JSON serialization and operation-based modifications.

## Features

- **Serialize Geometry Node trees** to JSON format for AI processing
- **Apply AI-generated operations** to rebuild and modify node trees
- **Auto-expose Group Inputs** for easy parameter control
- **Round-trip workflow** between Blender and AI tools

## Installation

1. Download the `blender_add_on_ai_geometry_nodes_assistant_prototype.py` file
2. In Blender, go to Edit > Preferences > Add-ons
3. Click "Install..." and select the downloaded file
4. Enable the "AI Geometry Nodes Assistant (prototype)" add-on

## Usage

1. Select an object with Geometry Nodes modifier
2. Open the 3D Viewport sidebar (N key) and go to the "AI GN" tab
3. Click "Copy Node Tree JSON" to serialize your current node tree
4. Paste the JSON to an AI assistant for modifications
5. Copy the AI-generated operations JSON
6. Click "Apply AI Ops" and paste the operations to rebuild the node tree

## JSON Operations

The add-on supports these operation types:

- `clear` - Clear all nodes except Group I/O
- `add_node` - Add a new node with properties
- `link` - Create connections between nodes
- `set_input` - Set input values
- `expose_input` - Create group inputs
- `rename_node` - Rename existing nodes
- `set_prop` - Set node properties

## Example JSON Operations

```json
{
  "ops": [
    {"op": "clear"},
    {"op": "add_node", "type": "GeometryNodeMeshGrid", "name": "Grid", "location": [0,0], "props": {"vertices_x": 100, "vertices_y": 100}},
    {"op": "add_node", "type": "GeometryNodeSetPosition", "name": "SetPos", "location": [250,0]},
    {"op": "link", "from": "Grid.outputs.Mesh", "to": "SetPos.inputs.Geometry"},
    {"op": "expose_input", "name": "Scale", "type": "NodeSocketFloat", "default": 1.0},
    {"op": "set_input", "node": "SetPos", "socket": "Offset", "value": [0.0,0.0,1.0]},
    {"op": "link", "from": "SetPos.outputs.Geometry", "to": "Group Output.inputs.Geometry"}
  ]
}
```

## Requirements

- Blender 4.0+
- Python 3.x

## Warning

This is a prototype add-on. Always save your work before using it!

## License

MIT License
