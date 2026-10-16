"""Repeatable unit tests for geometry operations and PLY export."""
import tempfile
import unittest
from pathlib import Path
import numpy as np
import trimesh
from backend.services.geometry import load_geometry, inspect_geometry, process_geometry, export_geometry

class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.points = trimesh.points.PointCloud(np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[1.,1.,1.],[1.,1.,1.]]))
        self.ply = self.root / 'cloud.ply'
        self.points.export(self.ply)

    def tearDown(self): self.tmp.cleanup()

    def test_01_load_ascii_or_binary_ply(self):
        g = load_geometry(self.ply); self.assertEqual(len(g.vertices), 5)
    def test_02_metadata_point_count(self):
        m = inspect_geometry(load_geometry(self.ply)); self.assertEqual(m['vertex_count'], 5); self.assertEqual(m['kind'], 'point_cloud')
    def test_03_translate(self):
        g = process_geometry(load_geometry(self.ply), 'translate', {'offset':[2,0,-1]}); self.assertTrue(np.allclose(g.vertices[0], [2,0,-1]))
    def test_04_scale(self):
        g = process_geometry(load_geometry(self.ply), 'scale', {'factor':2}); self.assertAlmostEqual(np.ptp(g.vertices[:,0]), 2)
    def test_05_rotate(self):
        g = process_geometry(load_geometry(self.ply), 'rotate', {'axis':[0,1,0], 'degrees':90}); self.assertEqual(g.vertices.shape, (5,3)); self.assertTrue(np.isfinite(g.vertices).all())
    def test_06_voxel_downsample_reduces_duplicates(self):
        g = process_geometry(load_geometry(self.ply), 'voxel_downsample', {'voxel_size':0.1}); self.assertLess(len(g.vertices), 5)
    def test_07_remove_duplicates(self):
        g = process_geometry(load_geometry(self.ply), 'remove_duplicates'); self.assertEqual(len(g.vertices), 4)
    def test_08_crop(self):
        g = process_geometry(load_geometry(self.ply), 'crop', {'min':[0,0,0], 'max':[0.5,0.5,0.5]}); self.assertEqual(len(g.vertices), 1)
    def test_09_invalid_crop_rejected(self):
        with self.assertRaises(ValueError): process_geometry(load_geometry(self.ply), 'crop', {'min':[2,2,2], 'max':[1,1,1]})
    def test_10_export_roundtrip(self):
        out = export_geometry(load_geometry(self.ply), self.root/'out.ply', 'ply'); self.assertGreater(out.stat().st_size, 0); self.assertEqual(len(load_geometry(out).vertices), 5)
    def test_11_pointcloud_obj_rejected(self):
        with self.assertRaises(ValueError): export_geometry(load_geometry(self.ply), self.root/'out.obj', 'obj')
    def test_12_invalid_scale_rejected(self):
        with self.assertRaises(ValueError): process_geometry(load_geometry(self.ply), 'scale', {'factor':0})
    def test_13_mesh_metadata_and_obj_export(self):
        mesh = trimesh.creation.box()
        mesh_path = self.root / 'box.ply'; mesh.export(mesh_path)
        loaded = load_geometry(mesh_path)
        self.assertEqual(inspect_geometry(loaded)['kind'], 'mesh')
        obj = export_geometry(loaded, self.root / 'box.obj', 'obj')
        self.assertGreater(obj.stat().st_size, 0)
    def test_14_mesh_stl_export(self):
        mesh = trimesh.creation.box()
        out = export_geometry(mesh, self.root / 'box.stl', 'stl')
        self.assertGreater(out.stat().st_size, 0)
    def test_15_unknown_operation_rejected(self):
        with self.assertRaises(ValueError): process_geometry(load_geometry(self.ply), 'magic')

if __name__ == '__main__': unittest.main(verbosity=2)
