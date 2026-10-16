"""Core geometry operations for PLY point clouds and triangle meshes."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import trimesh

SUPPORTED_EXTENSIONS = {'.ply'}


def load_geometry(path: str | Path):
    path = Path(path)
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError('Only .ply input files are supported in this version.')
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError('The uploaded file is missing or empty.')
    try:
        geometry = trimesh.load(path, file_type='ply', process=False)
    except Exception as exc:
        raise ValueError(f'Could not parse PLY file: {exc}') from exc
    if isinstance(geometry, trimesh.Scene):
        geometries = tuple(geometry.geometry.values())
        if not geometries:
            raise ValueError('The PLY file contains no geometry.')
        if all(isinstance(g, trimesh.Trimesh) for g in geometries):
            geometry = trimesh.util.concatenate(geometries)
        else:
            points = [np.asarray(g.vertices) for g in geometries if hasattr(g, 'vertices')]
            if not points:
                raise ValueError('The PLY file contains no vertices.')
            geometry = trimesh.points.PointCloud(np.vstack(points))
    vertices = get_vertices(geometry)
    if vertices.ndim != 2 or vertices.shape[1] != 3 or len(vertices) == 0:
        raise ValueError('The PLY file does not contain valid 3D vertices.')
    if not np.isfinite(vertices).all():
        raise ValueError('The PLY file contains NaN or infinite coordinates.')
    return geometry


def get_vertices(geometry) -> np.ndarray:
    if isinstance(geometry, trimesh.Trimesh):
        return np.asarray(geometry.vertices, dtype=np.float64)
    if isinstance(geometry, trimesh.points.PointCloud):
        return np.asarray(geometry.vertices, dtype=np.float64)
    if hasattr(geometry, 'vertices'):
        return np.asarray(geometry.vertices, dtype=np.float64)
    raise ValueError('Unsupported geometry type in PLY file.')


def inspect_geometry(geometry) -> dict:
    vertices = get_vertices(geometry)
    bounds = np.asarray(geometry.bounds, dtype=float) if hasattr(geometry, 'bounds') else np.array([vertices.min(0), vertices.max(0)])
    is_mesh = isinstance(geometry, trimesh.Trimesh) and len(geometry.faces) > 0
    return {
        'kind': 'mesh' if is_mesh else 'point_cloud',
        'vertex_count': int(len(vertices)),
        'face_count': int(len(geometry.faces)) if is_mesh else 0,
        'has_colors': bool(getattr(geometry, 'visual', None) is not None and getattr(geometry.visual, 'vertex_colors', np.empty((0,))).size),
        'bounds': {'min': bounds[0].round(6).tolist(), 'max': bounds[1].round(6).tolist()},
        'size': np.ptp(vertices, axis=0).round(6).tolist(),
        'file_format': 'PLY',
    }


def _pointcloud(vertices, colors=None):
    cloud = trimesh.points.PointCloud(vertices)
    if colors is not None and len(colors) == len(vertices):
        cloud.colors = colors
    return cloud


def process_geometry(geometry, operation: str, params: dict | None = None):
    params = params or {}
    vertices = get_vertices(geometry)
    colors = None
    if isinstance(geometry, trimesh.Trimesh) and len(geometry.visual.vertex_colors) == len(vertices):
        colors = np.asarray(geometry.visual.vertex_colors)
    elif isinstance(geometry, trimesh.points.PointCloud) and len(geometry.colors) == len(vertices):
        colors = np.asarray(geometry.colors)

    if operation == 'translate':
        offset = np.asarray(params.get('offset', [0, 0, 0]), dtype=float)
        if offset.shape != (3,) or not np.isfinite(offset).all():
            raise ValueError('Translation offset must contain three finite numbers.')
        result = geometry.copy()
        result.apply_translation(offset)
        return result

    if operation == 'scale':
        factor = float(params.get('factor', 1))
        if not np.isfinite(factor) or factor <= 0 or factor > 1000:
            raise ValueError('Scale factor must be greater than 0 and at most 1000.')
        result = geometry.copy()
        center = get_vertices(result).mean(axis=0)
        result.vertices = (get_vertices(result) - center) * factor + center
        return result

    if operation == 'rotate':
        axis = np.asarray(params.get('axis', [0, 1, 0]), dtype=float)
        angle = float(params.get('degrees', 0))
        if axis.shape != (3,) or np.linalg.norm(axis) == 0 or not np.isfinite(axis).all() or not np.isfinite(angle):
            raise ValueError('Rotation requires a non-zero 3D axis and finite angle.')
        result = geometry.copy()
        matrix = trimesh.transformations.rotation_matrix(np.deg2rad(angle), axis / np.linalg.norm(axis), point=get_vertices(result).mean(axis=0))
        result.apply_transform(matrix)
        return result

    if operation == 'voxel_downsample':
        voxel = float(params.get('voxel_size', 0.02))
        if not np.isfinite(voxel) or voxel <= 0:
            raise ValueError('Voxel size must be greater than zero.')
        origin = vertices.min(axis=0)
        keys = np.floor((vertices - origin) / voxel).astype(np.int64)
        _, inverse = np.unique(keys, axis=0, return_inverse=True)
        count = np.bincount(inverse)
        reduced = np.column_stack([np.bincount(inverse, weights=vertices[:, i]) / count for i in range(3)])
        if colors is not None:
            color_reduced = np.column_stack([np.bincount(inverse, weights=colors[:, i]) / count for i in range(colors.shape[1])]).clip(0, 255).astype(np.uint8)
        else:
            color_reduced = None
        # Downsampling a mesh changes topology; return a point cloud explicitly instead of broken faces.
        return _pointcloud(reduced, color_reduced)

    if operation == 'crop':
        lower = np.asarray(params.get('min', vertices.min(axis=0).tolist()), dtype=float)
        upper = np.asarray(params.get('max', vertices.max(axis=0).tolist()), dtype=float)
        if lower.shape != (3,) or upper.shape != (3,) or not np.isfinite(lower).all() or not np.isfinite(upper).all() or np.any(lower >= upper):
            raise ValueError('Crop minimum must be lower than crop maximum on all three axes.')
        keep = np.all((vertices >= lower) & (vertices <= upper), axis=1)
        if not keep.any():
            raise ValueError('Crop removed every point. Widen the crop bounds.')
        # For a mesh, keep only faces whose three vertices survive; remap indices.
        if isinstance(geometry, trimesh.Trimesh) and len(geometry.faces):
            vertex_map = np.full(len(vertices), -1, dtype=np.int64)
            vertex_map[np.flatnonzero(keep)] = np.arange(int(keep.sum()))
            face_keep = keep[geometry.faces].all(axis=1)
            faces = vertex_map[geometry.faces[face_keep]]
            if len(faces):
                mesh = trimesh.Trimesh(vertices=vertices[keep], faces=faces, process=False)
                return mesh
        return _pointcloud(vertices[keep], colors[keep] if colors is not None else None)

    if operation == 'remove_duplicates':
        unique, indices = np.unique(vertices, axis=0, return_index=True)
        indices.sort()
        if len(unique) == len(vertices):
            return geometry.copy()
        return _pointcloud(vertices[indices], colors[indices] if colors is not None else None)

    raise ValueError(f'Unknown operation: {operation}')


def export_geometry(geometry, destination: str | Path, file_format: str = 'ply') -> Path:
    destination = Path(destination)
    fmt = file_format.lower()
    is_mesh = isinstance(geometry, trimesh.Trimesh) and len(geometry.faces) > 0
    if fmt in {'obj', 'stl'} and not is_mesh:
        raise ValueError(f'{fmt.upper()} requires a polygon mesh. Reconstruct a mesh first; point clouds cannot be directly exported as surfaces.')
    if fmt not in {'ply', 'obj', 'stl'}:
        raise ValueError('Supported export formats are PLY, OBJ, and STL.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        geometry.export(destination, file_type=fmt)
    except Exception as exc:
        raise ValueError(f'Could not export {fmt.upper()}: {exc}') from exc
    if not destination.exists() or destination.stat().st_size == 0:
        raise ValueError('Export failed: output file is empty.')
    return destination
