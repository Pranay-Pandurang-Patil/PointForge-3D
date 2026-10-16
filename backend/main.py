from __future__ import annotations
from pathlib import Path
from uuid import uuid4
from flask import Flask, jsonify, request, send_from_directory, render_template
from werkzeug.utils import secure_filename
import trimesh
from services.geometry import load_geometry, inspect_geometry, process_geometry, export_geometry

ROOT = Path(__file__).resolve().parent.parent
UPLOAD_DIR = ROOT / 'uploads'
EXPORT_DIR = ROOT / 'exports'
UPLOAD_DIR.mkdir(exist_ok=True)
EXPORT_DIR.mkdir(exist_ok=True)
app = Flask(__name__, template_folder=str(ROOT / 'frontend'), static_folder=str(ROOT / 'frontend' / 'static'))
app.config['MAX_CONTENT_LENGTH'] = 300 * 1024 * 1024
SESSIONS = {}

@app.get('/')
def home():
    return render_template('index.html')

@app.get('/api/health')
def health():
    return jsonify(status='ok', app='PointForge 3D')

@app.post('/api/upload')
def upload():
    file = request.files.get('file')
    if not file or not file.filename:
        return jsonify(error='Choose a PLY file.'), 400
    if Path(secure_filename(file.filename)).suffix.lower() != '.ply':
        return jsonify(error='Only .ply files are supported as input.'), 400
    file_id = uuid4().hex
    path = UPLOAD_DIR / f'{file_id}.ply'
    file.save(path)
    try:
        geometry = load_geometry(path)
        meta = inspect_geometry(geometry)
    except ValueError as exc:
        path.unlink(missing_ok=True)
        return jsonify(error=str(exc)), 400
    SESSIONS[file_id] = {'geometry': geometry, 'name': secure_filename(file.filename), 'path': path}
    return jsonify(id=file_id, name=secure_filename(file.filename), metadata=meta, preview_url=f'/api/files/{file_id}')

@app.get('/api/files/<file_id>')
def get_original(file_id):
    item = SESSIONS.get(file_id)
    if not item:
        return jsonify(error='File session not found. Upload the PLY again.'), 404
    return send_from_directory(UPLOAD_DIR, item['path'].name, mimetype='application/octet-stream')

@app.post('/api/process/<file_id>')
def process(file_id):
    item = SESSIONS.get(file_id)
    if not item:
        return jsonify(error='File session not found. Upload the PLY again.'), 404
    body = request.get_json(silent=True) or {}
    try:
        updated = process_geometry(item['geometry'], str(body.get('operation', '')), body.get('params') or {})
        # Replace session geometry only after successful processing.
        item['geometry'] = updated
        output = EXPORT_DIR / f'{file_id}_current.ply'
        export_geometry(updated, output, 'ply')
        item['current_path'] = output
        return jsonify(metadata=inspect_geometry(updated), preview_url=f'/api/current/{file_id}?v={uuid4().hex}')
    except (ValueError, TypeError, OverflowError) as exc:
        return jsonify(error=str(exc)), 400

@app.get('/api/current/<file_id>')
def get_current(file_id):
    item = SESSIONS.get(file_id)
    path = item.get('current_path') if item else None
    if not path or not Path(path).is_file():
        return jsonify(error='No processed geometry yet.'), 404
    return send_from_directory(EXPORT_DIR, Path(path).name, mimetype='application/octet-stream')

@app.post('/api/export/<file_id>')
def export(file_id):
    item = SESSIONS.get(file_id)
    if not item:
        return jsonify(error='File session not found. Upload the PLY again.'), 404
    body = request.get_json(silent=True) or {}
    fmt = str(body.get('format', 'ply')).lower()
    try:
        path = export_geometry(item['geometry'], EXPORT_DIR / f'{file_id}_export.{fmt}', fmt)
        return jsonify(url=f'/api/download/{path.name}', filename=path.name, format=fmt.upper())
    except (ValueError, TypeError) as exc:
        return jsonify(error=str(exc)), 400

@app.get('/api/download/<path:filename>')
def download(filename):
    return send_from_directory(EXPORT_DIR, filename, as_attachment=True)

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
