# PointForge 3D — PLY Visualization & Editing Studio

A local web application for loading PLY point clouds/meshes, inspecting geometry in a 3D viewport, applying basic geometric operations, and exporting compatible formats.

## Features
- Upload and validate `.ply` files (ASCII and binary support depends on Trimesh's PLY parser).
- Interactive Three.js viewport: orbit, pan, zoom, fit view, axes, wireframe for meshes, point size, background presets.
- Geometry metadata: vertex count, mesh faces, bounds, dimensions, vertex-color presence.
- Backend operations: translate, uniform scale, rotate, voxel downsample, remove duplicate points.
- Export active geometry as PLY; export OBJ/STL when the active geometry is a polygon mesh.
- Clean React-free frontend architecture with plain JavaScript modules and Python backend modules.

## Requirements
- Python 3.10 or newer
- Internet connection for the Three.js browser modules from jsDelivr on first page load
- A modern WebGL-capable browser

## Run on Windows
Project execution : First Open a terminal in the **PointForge3D** root folder:

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt
python backend\main.py
```

Open `http://127.0.0.1:5000`.

## How to use
1. Upload a `.ply` file.
2. Wait for validation and the 3D preview.
3. Use the view controls to change point size/background, toggle axes or mesh wireframe, and fit the camera.
4. Use transform controls or point-cloud cleanup operations. Processing runs on the backend and updates the active geometry only after a successful operation.
5. Export the result. PLY supports point clouds and meshes. OBJ/STL export requires polygon faces.

## Scope and limitations
- This is geometry processing, not AI reconstruction. It cannot infer missing surfaces from a point cloud automatically.
- Voxel downsampling converts geometry to a point cloud because preserving original mesh topology through generic point reduction would be invalid.
- Cropping and surface reconstruction are not included in this initial release. Mesh reconstruction is a separate algorithm and needs quality checks before export.
- The session registry is in memory for local single-user use; restarting the server clears active sessions. This is not intended as a public multi-user deployment.
- Three.js is loaded from a CDN; the browser needs internet access. Backend file processing remains local.

## Code map
- `backend/main.py` — Flask routes, upload/session handling, and downloads.
- `backend/services/geometry.py` — PLY validation, metadata, geometric operations, and export rules.
- `frontend/index.html` — interface layout.
- `frontend/static/app.js` — Three.js viewer, UI events, and API integration.
- `frontend/static/style.css` — responsive dashboard styles.
- `tests/test_geometry.py` — repeatable geometry tests.
