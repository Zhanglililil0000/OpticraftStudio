"""P1 optical reference cases, overlay and Maintenance integration."""

from math import pi
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
from PySide6.QtWidgets import QApplication
from beam_preferences import BUNDLE, FEATURE
from feature_loader import load
plugin = load(BUNDLE, FEATURE)
ProfileDialog = plugin.beam_simulation_ui.ProfileDialog
ProbeDialog = plugin.beam_simulation_ui.ProbeDialog
from PySide6.QtCore import QLineF
propagate = plugin.network.propagate
from catalog import Catalog
from dlc_support import install_builtin_file
diameter, locate, source_q = (getattr(plugin.gaussian_beam, f) for f in ("diameter","locate","source_q"))
from layout_export import export_layout
from main import MainWindow
from project import Beam, BeamPath, Component, OPTICAL_REFERENCE, Placement, Project


def example():
    project = Project()
    for i, (key, symbol) in enumerate(zip("SLMD", ("source", "lens", "mirror", "detector"))):
        project.components[key] = Component(key, "Optics", key, "", "", 160*i, 0, symbol=symbol)
        project.place(key, Placement(50 + i*100, 100, 0, OPTICAL_REFERENCE))
    for a, b in zip("SLM", "LMD"):
        project.store_beam(Beam(a+b, a, b, wavelength_nm=800))
    project.components["S"].beam_parameters = dict(nm=800,diameter=2)
    project.components["L"].beam_parameters = dict(f=100)
    project.place("D",Placement(250,200,0,OPTICAL_REFERENCE))
    return project


class GaussianTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.project = example()
        self.cfg = dict(path="p", nm=800, diameter=2, lenses={"L": 100})
        self.lines = dict(SL=QLineF(0,0,100,0), LM=QLineF(100,0,200,0), MD=QLineF(200,0,200,100))

    def test_waist_and_fold(self):
        q = source_q(self.cfg)
        self.assertAlmostEqual(diameter(q+50, 800), diameter(q-50, 800))
        self.assertAlmostEqual(diameter(q, 800), 2)
        spans = propagate(self.project,self.lines)[0][0].spans
        # Waist one focal length before the lens: Fourier plane exactly 100 mm after it.
        self.assertAlmostEqual(spans[2].q.real, 0)
        self.assertAlmostEqual(diameter(spans[2].q, 800), 2*100*.0008/pi)
        self.project.components["L"].beam_parameters["f"] = -100
        self.assertGreater(spans[1].length, 0)
        self.assertGreater(propagate(self.project,self.lines)[0][0].spans[1].q.real, 0)

    def test_invalid_path(self):
        for k, change in (("S",dict(nm=400)), ("L",dict(f=0)), ("S",dict(diameter=-1))):
            part = self.project.components[k]
            original = part.beam_parameters
            part.beam_parameters = original | change
            self.assertTrue(propagate(self.project, self.lines)[1])
            part.beam_parameters = original
        del self.lines["MD"]
        self.assertIn("place both",propagate(self.project,self.lines)[1][0])

    def test_real_lens_planes_and_example(self):
        with TemporaryDirectory() as tmp:
            catalog = Catalog(Path(tmp) / "catalog.sqlite3")
            install_builtin_file(catalog)
            window = MainWindow(catalog)
            window.preferences.change(window)
            window.preferences.change(window)
            project = Project.load(Path(__file__).resolve().parents[2] / "Test" / "BeamFocus_P1.opticraft")
            # This demo is editable. Recreate the Fourier case in memory.
            leg = project.beams["leg0"]
            lens = project.placements[leg.target]
            project.place(leg.source, Placement(lens.x_mm-100,lens.y_mm,0,OPTICAL_REFERENCE))
            window.set_project(project)
            window.tabs.setCurrentWidget(window.layout_workspace)
            cfg = project.feature_extensions[FEATURE]["paths"]["demo"]
            window.sim_action.trigger()
            view = window.layout_workspace.view
            self.assertAlmostEqual(view.envelope.spans[0].length, 100)
            span, x = locate(view.envelope.spans, cfg["probe"])
            self.assertAlmostEqual((span.q + x).real, 0)
            self.assertAlmostEqual(diameter(span.q + x, 800)*1000, 50.93, places=2)
            window.close()

    def test_controls_export_and_probe(self):
        with TemporaryDirectory() as tmp:
            window = MainWindow(Catalog(Path(tmp) / "catalog.sqlite3"))
            window.preferences.change(window)
            window.preferences.change(window)
            window.set_project(self.project)
            window.tabs.setCurrentWidget(window.layout_workspace)
            view = window.layout_workspace.view
            window.sim_action.trigger()
            self.assertEqual(len(view.envelope.items), 3)
            width = view.envelope.items[0].polygon().boundingRect().height()
            before = view.envelope.spans.copy()
            window.preferences.update(window, {"features/beam-propagation": window.preferences.version,
                                               "features/beamEnabled": True, "display/beamScale": "10×"})
            self.assertAlmostEqual(view.envelope.items[0].polygon().boundingRect().height(), width*10)
            self.assertEqual(view.envelope.spans, before)
            window.tabs.setCurrentWidget(window.maintenance_workspace)
            probe = ProbeDialog(window.maintenance_workspace.view)
            probe.segment.setCurrentIndex(1)
            probe.anchor.setCurrentIndex(0)
            probe.distance.setText("110")
            self.assertFalse(probe.save.isEnabled())
            probe.distance.setText("90")
            self.assertTrue(probe.save.isEnabled())
            window.save_probes(probe.result_probes)
            window.tabs.setCurrentWidget(window.layout_workspace)
            destination = Path(tmp) / "beam.svg"
            export_layout(view, destination)
            self.assertIn("10×", destination.read_text(encoding="utf8"))
            window.layout_workspace.commit_placements({"L": Placement(180, 100, 0, OPTICAL_REFERENCE)})
            self.assertIn("outside", view.envelope.note.text())
            window.project_history.undo()
            self.assertEqual(locate(view.envelope.spans, probe.result_probes[0])[1], 90)
            path = Path(tmp) / "probe.opticraft"
            self.assertTrue(window.write_project(path))
            restored = Project.load(path)
            self.assertEqual(plugin.network.saved_probes(restored), probe.result_probes)
            window.set_project(restored)
            self.assertFalse(view.envelope.items)
            window.close()

    def test_parallel_exits_and_rebinding(self):
        project = self.project
        project.components["M"].symbol = "splitter"
        project.store_beam(Beam("MD", "M", "D", "T", 800, "transmitted"))
        project.store_beam(Beam("alt", "M", "D", "R", 800, "reflected"))
        lines = self.lines | {"MD": QLineF(200,0,300,0), "alt": QLineF(200,0,200,170)}
        routes, errors = propagate(project,lines)
        self.assertEqual(len(routes),2)
        self.assertEqual(routes[0].spans[-1].q,routes[1].spans[-1].q)
        self.assertEqual({r.spans[-1].edge for r in routes},{"MD","alt"})
        project.store_beam(Beam("alt","M","D","R",800,"auto"))
        routes,errors = propagate(project,lines)
        self.assertEqual(len(routes),2)
        lines["alt"] = QLineF(200,0,300,100)
        routes,errors = propagate(project,lines)
        self.assertEqual(routes[0].spans[-1].edge,"MD")
        self.assertIn("Source Exit",errors[0])

    def test_two_lenses_profile_and_probes(self):
        with TemporaryDirectory() as tmp:
            cat = Catalog(Path(tmp) / "catalog.sqlite3")
            install_builtin_file(cat)
            window = MainWindow(cat)
            prefs = window.preferences
            prefs.install(window, BUNDLE)
            prefs.change(window)
            p = Project.load(Path(__file__).resolve().parents[2] / "Test" / "BeamBranches_P2.opticraft")
            p.place("L1",Placement(255,200,0,OPTICAL_REFERENCE))
            p.place("L2",Placement(455,200,0,OPTICAL_REFERENCE))
            window.set_project(p)
            window.tabs.setCurrentWidget(window.layout_workspace)
            view = window.layout_workspace.view
            p.beam_paths.clear()
            p.beam_path_reference = None
            window.sim_action.trigger()
            self.assertEqual(len(view.envelope.spans),5)
            self.assertEqual(view.envelope.issues,[])
            setup = ProfileDialog(view)
            i = next(i for i,r in enumerate(setup.routes) if r.spans[-1].edge=="L2DT")
            setup.route.setCurrentIndex(i)
            q2 = 9*(source_q(p.components["IN"].beam_parameters)+205)-600
            self.assertAlmostEqual(abs(setup.spans[-1].q - q2), 0, places=6)
            self.assertAlmostEqual(diameter(complex(0,q2.imag),800), 6)
            setup.lens.setCurrentIndex(1)
            setup.trial.setText("125")
            self.assertTrue(setup.profile.baseline)
            self.assertEqual(p.components["L2"].beam_parameters["f"],150)
            self.assertFalse(setup.grab().isNull())
            setup.route.setCurrentIndex(1-i)
            self.assertEqual(len(setup.profile.spans),2)
            probe = ProbeDialog(view)
            probe.selector.setCurrentIndex(probe.selector.findText("Focus"))
            probe.name.setText("Waist")
            window.save_probes(probe.result_probes)
            self.assertEqual({v["name"] for v in plugin.network.saved_probes(p)},{"Input","Waist","Output","Reflection"})
            probe = ProbeDialog(view)
            probe.selector.setCurrentIndex(probe.selector.findText("Output"))
            probe.remove()
            window.save_probes(probe.result_probes)
            self.assertEqual(len(plugin.network.saved_probes(p)),3)
            p.components["L1"].beam_parameters={}
            view.envelope.refresh()
            self.assertIn("BSDR",[s.edge for s in view.envelope.spans])
            self.assertNotIn("L1L2",[s.edge for s in view.envelope.spans])
            self.assertIn("focal length",view.envelope.issues[0])
            prefs.change(window, remove=True)
            self.assertFalse(prefs.installed.exists())
            self.assertFalse(view.envelope.items)
            self.assertTrue(window.write_project(Path(tmp)/"copy.opticraft"))
            self.assertEqual(Project.load(Path(tmp)/"copy.opticraft").feature_extensions, p.feature_extensions)
            window.close()

    def test_multiple_sources_and_bad_branch(self):
        p = self.project
        p.components["B"] = Component("B","Optics","B","","",0,0,symbol="beam_entry",
                                      beam_parameters=dict(nm=532,diameter=1))
        p.components["C"] = Component("C","Optics","C","","",0,0,symbol="detector")
        p.store_beam(Beam("BC","B","C"))
        self.lines["BC"] = QLineF(0,100,100,100)
        routes,issues = propagate(p,self.lines)
        self.assertEqual({r.nm for r in routes},{800,532})
        self.assertFalse(issues)
        self.lines["LM"] = QLineF(100,0,100,100)
        routes,issues = propagate(p,self.lines)
        self.assertIn("align",issues[0])
        self.assertEqual({s.edge for r in routes for s in r.spans},{"SL","BC"})
        p.components["S"].beam_parameters = {}
        routes,issues = propagate(p,self.lines)
        self.assertEqual([r.nm for r in routes],[532])
        self.assertIn("Properties",issues[0])

    def test_properties_and_toggle(self):
        with TemporaryDirectory() as tmp:
            w = MainWindow(Catalog(Path(tmp)/"catalog.sqlite3"))
            w.preferences.change(w)
            w.preferences.change(w)
            w.set_project(self.project)
            fields = w.schematic.inspector.component
            for k,key,value in (("S","diameter",3),("L","f",75)):
                w.schematic.scene.clearSelection()
                w.items[k].setSelected(True)
                fields.beam_fields[key].setText(str(value))
                fields.beam_fields[key].editingFinished.emit()
                self.assertEqual(w.project.components[k].beam_parameters[key],value)
            w.project_history.undo()
            self.assertEqual(w.project.components["L"].beam_parameters["f"],100)
            w.project_history.redo()
            path=Path(tmp)/"props.opticraft"
            w.write_project(path)
            self.assertEqual(Project.load(path).components["L"].beam_parameters["f"],75)
            w.sim_action.trigger()
            self.assertEqual(len(w.layout_workspace.view.envelope.spans),3)
            w.sim_action.trigger()
            self.assertFalse(w.layout_workspace.view.envelope.items)
            self.assertFalse(w.isWindowModified())
            w.close()

    def test_conflicting_legacy_values(self):
        p=self.project
        p.components["L"].beam_parameters=None
        for key in ("a","b"):
            p.store_beam_path(BeamPath(key,key,tuple("SLMD")))
        p.feature_extensions[FEATURE]={"paths":{"a":{"lenses":{"L":100}},"b":{"lenses":{"L":125}}}}
        p.import_path_optics()
        self.assertIn("conflict",p.components["L"].beam_parameters)
        self.assertIn("focal length",propagate(p,self.lines)[1][0])

    def medium_project(self, process=1):
        p=self.project
        p.components["M"].symbol="crystal"
        p.components["M"].beam_parameters=dict(process=process,thickness=10,depth=4,
                                                n_a=1.6,n_b=1.55,n_out=1.7)
        p.store_beam(Beam("MD","M","D"))
        self.lines["LM"]=QLineF(100,0,170,0)
        self.lines["MD"]=QLineF(170,0,270,0)
        if process in (2,3):
            p.components["B"]=Component("B","Optics","B","","",0,0,symbol="beam_entry",
                                         beam_parameters=dict(nm=1200,diameter=1.2))
            p.store_beam(Beam("BM","B","M"))
            self.lines["BM"]=QLineF(170,100,170,0)
        return p.components["M"].beam_parameters

    def test_linear_cell(self):
        c=self.medium_project(0)
        self.project.components["M"].symbol="cuvette"
        routes,issues=propagate(self.project,self.lines)
        self.assertFalse(issues)
        spans=routes[0].spans
        self.assertAlmostEqual(sum(s.length for s in spans),270)
        self.assertAlmostEqual(abs(spans[-1].q-(spans[1].q+65+10/c["n_a"])),0)
        self.assertAlmostEqual(spans[-2].width(10),spans[-1].width(0))

    def test_shg_and_residual(self):
        cfg=self.medium_project()
        p=self.project
        p.components["F"]=Component("F","Optics","F","","",0,0,symbol="detector")
        p.store_beam(Beam("MF","M","F",wavelength_nm=800))
        self.lines["MF"]=QLineF(170,0,280,0)
        routes,issues=propagate(p,self.lines)
        self.assertFalse(issues)
        self.assertEqual({r.nm for r in routes},{400,800})
        before,after=routes[0].spans[2:4]
        self.assertEqual((before.length,after.length),(4,6))
        self.assertAlmostEqual(before.width(4),after.width(0))
        self.assertAlmostEqual((1/(before.q+4)).real,(1/after.q).real)
        self.assertLess(after.q.real,0)
        self.assertNotEqual(before.q+4,after.q)
        cfg["depth"]=11
        routes,issues=propagate(p,self.lines)
        self.assertIn("depth",issues[0])
        self.assertEqual([r.nm for r in routes],[800])

    def test_mixing_and_reference(self):
        cfg=self.medium_project(2)
        cfg.update(reference=1)
        routes,issues=propagate(self.project,self.lines)
        self.assertFalse(issues)
        generated=next(r for r in routes if r.nm==480)
        self.assertIn("1200 nm",generated.name)
        self.assertIn("800 nm",generated.name)
        self.assertEqual(generated.spans[0].edge,"BM")
        self.assertEqual(generated.spans[1].n,1.55)
        self.assertEqual(next(r for r in routes if r.nm==800).spans[-1].visit,2)
        cfg.update(process=3)
        routes,issues=propagate(self.project,self.lines)
        self.assertAlmostEqual(next(r.nm for r in routes if r.spans[-1].edge=="MD"),2400)
        self.project.components["B"].beam_parameters["nm"]=800
        self.assertIn("distinct",propagate(self.project,self.lines)[1][0])
        del self.lines["BM"]
        routes,issues=propagate(self.project,self.lines)
        self.assertTrue(any("parent" in e for e in issues))
        self.assertFalse(any(s.edge=="MD" for r in routes for s in r.spans))

    def test_custom_manual_and_surfaces(self):
        cfg=self.medium_project(4)
        cfg.update(manual=1,gen_diameter=.7,gen_curvature=-55,generated_nm=550)
        for depth in (0,5,10):
            cfg.update(depth=depth)
            routes,issues=propagate(self.project,self.lines)
            self.assertFalse(issues)
            out=next(s for s in routes[0].spans if s.edge=="MD")
            self.assertAlmostEqual(out.width(0),.7)
            self.assertAlmostEqual((1/out.q).real,(-1/55)*(1 if depth<10 else 1.7))
            self.assertAlmostEqual(sum(s.length for s in routes[0].spans),270)
        del cfg["n_out"]
        self.assertIn("refractive index",propagate(self.project,self.lines)[1][0])

    def test_medium_editor_and_probes(self):
        with TemporaryDirectory() as tmp:
            cat=Catalog(Path(tmp)/"catalog.sqlite3")
            install_builtin_file(cat)
            w=MainWindow(cat)
            w.preferences.change(w)
            w.preferences.change(w)
            p=Project.load(Path(__file__).resolve().parents[2]/"Test"/"Conversion_P3.opticraft")
            w.set_project(p)
            w.items["X1"].setSelected(True)
            fields=w.schematic.inspector.component
            fields.process.setCurrentIndex(0)
            fields.process.activated.emit(0)
            self.assertEqual(p.components["X1"].beam_parameters["process"],0)
            w.project_history.undo()
            w.sim_action.trigger()
            view=w.layout_workspace.view
            self.assertFalse(view.envelope.issues)
            probe=ProbeDialog(view)
            self.assertIn("800 nm",probe.summary.text())
            probe.selector.setCurrentIndex(1)
            # A user may replace the output edge in the editable example.
            output = next(e.id for e in p.beams.values() if e.source=="X1")
            if probe.segment.currentIndex()<0:
                self.assertFalse(probe.save.isEnabled())
                probe.switch((output,3))
                self.assertEqual(probe.result_probes[1]["edge"],output)
            self.assertIn("400 nm",probe.summary.text())
            self.assertIn("1.7",probe.summary.text())
            old=next(s for s in view.envelope.spans if s.key==(output,3)).width(0)
            w.layout_workspace.commit_placements({"L1":Placement(145,275,0,OPTICAL_REFERENCE)})
            new=next(s for s in view.envelope.spans if s.key==(output,3)).width(0)
            self.assertNotAlmostEqual(old,new)
            w.project_history.undo()
            w.close()

    def test_mirror_design(self):
        foci = plugin.network.mirror_foci
        self.assertEqual(foci("concave_mirror",dict(radius=200),180),(100,100))
        self.assertEqual(foci("convex_mirror",dict(radius=200),180),(-100,-100))
        t,s=foci("concave_mirror",dict(radius=200),90)
        self.assertAlmostEqual(t,100/2**.5)
        self.assertAlmostEqual(s,100*2**.5)
        self.assertEqual(foci("parabolic_mirror",dict(rfl=120,oaa=90),90),(120,120))
        with self.assertRaises(ValueError):
            foci("parabolic_mirror",dict(rfl=120,oaa=90),60)
        with self.assertRaises(ValueError):
            foci("concave_mirror",dict(radius=200),0)

    def test_astigmatic_mirror_ring(self):
        import numpy as np
        # Leave the incident beam nearly collimated instead of imaging a waist at M.
        self.project.components["L"].symbol="window"
        m=self.project.components["M"]
        m.symbol="concave_mirror"
        m.beam_parameters=dict(radius=200)
        routes,issues=propagate(self.project,self.lines)
        self.assertFalse(issues)
        span=routes[0].spans[-1]
        self.assertTrue(span.split)
        self.assertLess(-span.q.real,-span.sagittal.real)
        incident=200+1j*pi/.0008
        self.assertAlmostEqual(abs(span.q-1/(1/incident-2**.5/100)),0)
        self.assertAlmostEqual(abs(span.sagittal-1/(1/incident-1/(100*2**.5))),0)
        for x in (0,50,100):
            ring=plugin.beam_surface.rings(span,(0,0,50),(0,100,50),10,[x])[0]
            t,s=span.widths(x)
            self.assertAlmostEqual(np.ptp(ring[:,0]),10*t)
            self.assertAlmostEqual(np.ptp(ring[:,2]),10*s)
            self.assertAlmostEqual(ring[:,1].mean(),x)
            self.assertIn(f"{s*1000:.3f}",plugin.gaussian_beam.reading(span,x,800))
        m.symbol="convex_mirror"
        self.assertGreater(propagate(self.project,self.lines)[0][0].spans[-1].q.real,0)

    def test_cylinder_and_elliptical_source(self):
        p=self.project
        p.components["S"].beam_parameters.update(diameter_s=4,waist_s=20)
        p.components["L"].symbol="cylindrical_lens"
        p.components["L"].beam_parameters.update(cylinder_axis=1)
        routes,issues=propagate(p,self.lines)
        self.assertFalse(issues)
        a,b,c=routes[0].spans
        self.assertAlmostEqual(a.widths(20)[1],4)
        self.assertAlmostEqual(b.q.real,100)
        self.assertLess(b.sagittal.real,0)
        p.components["S"].beam_parameters["diameter_s"]=-1
        self.assertTrue(propagate(p,self.lines)[1])

    def test_two_axis_inheritance(self):
        self.medium_project()
        self.project.components["S"].beam_parameters.update(diameter_s=3)
        routes,issues=propagate(self.project,self.lines)
        self.assertFalse(issues)
        a,b=routes[0].spans[2:4]
        for before,after in zip(a.widths(4),b.widths(0)):
            self.assertAlmostEqual(before,after)
        self.assertTrue(b.split)

    def test_two_sided_cvbg_and_roof_return(self):
        from component_pack import load_pack
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            cat = Catalog(Path(tmp) / "catalog.sqlite3")
            install_builtin_file(cat)
            cat.install_pack(load_pack(root / "dlc" / "WHFGroup.opticraft-dlc"))
            window = MainWindow(cat)
            self.addCleanup(window.close)
            window.preferences.change(window)
            window.preferences.change(window)
            p = Project.load(root / "Test" / "ReturnPaths_P5.opticraft")
            window.set_project(p)
            window.tabs.setCurrentWidget(window.layout_workspace)
            window.sim_action.trigger()
            view = window.layout_workspace.view
            o = view.envelope
            self.assertFalse(o.issues)
            self.assertEqual(len(o.routes),2)
            for i in (1,2):
                route = next(r for r in o.routes if r.name.endswith(f"BD{i}"))
                edges = [s.edge for s in route.spans if s.visit==1]
                self.assertEqual(edges[3 if i==1 else 4:][:4], [
                    f"PBS{i}-QWP{i}", f"QWP{i}-CVBG1", f"CVBG1-QWP{i}", f"QWP{i}-PBS{i}"])
                self.assertIn(f"PBS{i} transmitted / PBS{i} reflected",route.name)
            internal,x = locate(o.spans,dict(edge="RR-BD1",visit=5,anchor="end"))
            self.assertAlmostEqual(x,25.4)
            self.assertEqual(o.segments[internal.key].p1(),o.lines["PBS1-RR"].p2())
            self.assertEqual(o.segments[internal.key].p2(),o.lines["RR-BD1"].p1())
            after = next(s for s in o.spans if s.key==("RR-BD1",1))
            self.assertAlmostEqual(after.start,900.4)
            self.assertAlmostEqual(after.q.real,after.start)
            self.assertAlmostEqual(after.sagittal,internal.sagittal+x)
            probe = ProbeDialog(view)
            probe.route.setCurrentIndex(next(i for i,r in enumerate(o.routes) if internal in r.spans))
            self.assertTrue(any("internal return" in probe.segment.itemText(i)
                                for i in range(probe.segment.count())))
            probe.close()
            lines = dict(o.lines)
            # Moving the roof 10 mm adds 20 mm to the downstream distance.
            lines["PBS1-RR"] = QLineF(0,235,0,0)
            lines["RR-BD1"] = QLineF(25.4,0,25.4,135)
            moved,issues = propagate(p,lines)
            self.assertFalse(issues)
            end = next(r.spans[-1] for r in moved if r.name.endswith("BD1"))
            self.assertAlmostEqual(end.q+end.length,after.q+after.length+20)
            lines["RR-BD1"] = QLineF(0,0,100,0)
            routes,issues = propagate(p,lines)
            self.assertTrue(any("antiparallel" in msg for msg in issues))
            self.assertTrue(any(r.name.endswith("BD2") for r in routes))

    def test_double_pass_lens(self):
        p = self.project
        p.components["M"].symbol = "cvbg"
        p.beams.pop("MD")
        p.store_beam(Beam("ML","M","L"))
        p.store_beam(Beam("LD","L","D"))
        lines = dict(self.lines,ML=QLineF(200,0,100,0),LD=QLineF(100,0,0,0))
        routes,issues = propagate(p,lines)
        self.assertFalse(issues)
        a,b,c,d = routes[0].spans
        self.assertAlmostEqual(d.q,1/(1/(b.q+200)-1/100))
        lines["LD"] = lines["LM"]
        self.assertTrue(propagate(p,lines)[1])

    def test_shared_lens_and_crossed_shg(self):
        from schematic_properties import ComponentFields
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            cat = Catalog(Path(tmp) / "catalog.sqlite3")
            install_builtin_file(cat)
            window = MainWindow(cat)
            self.addCleanup(window.close)
            window.preferences.change(window)
            window.preferences.change(window)
            p = Project.load(root / "Test" / "CrossedSHG_P6.opticraft")
            fields = ComponentFields(cat)
            fields.set_part(p.components["L1"])
            self.assertEqual(fields.lens_path.currentText(),"Shared focus")
            fields.set_part(p.components["X1"])
            self.assertEqual(fields.process.currentText(),"Crossed SHG")
            window.set_project(p)
            window.tabs.setCurrentWidget(window.layout_workspace)
            window.sim_action.trigger()
            view = window.layout_workspace.view
            o = view.envelope
            self.assertFalse(o.issues)
            self.assertEqual(len(o.routes),2)
            profile = ProfileDialog(view)
            self.assertEqual(profile.lens.currentData(),"L1")
            profile.trial.setText("300")
            self.assertNotEqual(profile.spans[-1].q,profile.current.spans[-1].q)
            profile.close()
            for edge in ("M6-X1","M9-X1"):
                a,b = [next(s for s in o.spans if s.key==(edge,v)) for v in (6,1)]
                self.assertAlmostEqual(1/b.q,1/(a.q+a.length)-1/250)
                self.assertAlmostEqual(o.segments[a.key].p2().x(),450)
                self.assertEqual(o.segments[a.key].p2(),o.segments[b.key].p1())
            generated = next(s for s in o.spans if s.visit==3)
            incident = next(s for s in o.spans if s.visit==2)
            self.assertEqual(generated.nm,518.5)
            self.assertAlmostEqual(generated.width(0),incident.width(incident.length)/2**.5)
            ws = window.layout_workspace
            ws.pick_marker("L1")
            focus = ws.focus_position
            self.assertEqual(len(focus.refs),4)
            self.assertEqual({focus.reference.itemText(i) for i in range(4)},
                             {"After M6","After M9","Before X1 via M6","Before X1 via M9"})
            self.assertTrue(focus.collimate.isHidden())
            focus.reference.setCurrentIndex(1)
            focus.distance.setValue(240)
            focus.apply.click()
            self.assertAlmostEqual(focus.distance.value(),240,places=4)
            self.assertFalse(o.issues)
            window.project_history.undo()
            self.assertAlmostEqual(p.placements["L1"].x_mm,450)
            moved = dict(L1=(450,250,180))
            routes,issues = propagate(p,o.lines,planes=moved)
            self.assertTrue(issues)
            self.assertFalse(any(r.nm==518.5 for r in routes))
            p.components["IN2"].beam_parameters["diameter"]=3
            routes,issues = propagate(p,o.lines,planes=o.planes)
            self.assertFalse(issues)
            spans = [s for r in routes for s in r.spans]
            widths = [s.width(s.length) for s in spans if s.visit==2]
            self.assertNotAlmostEqual(*widths)
            self.assertAlmostEqual(next(s.width(0) for s in spans if s.visit==3),
                                   sum(w**-2 for w in widths)**-.5)

    def test_equal_sfg_and_crossed_shg_validation(self):
        cfg = self.medium_project(2)
        cfg["process"] = 5
        self.assertIn("equal wavelengths",propagate(self.project,self.lines)[1][0])
        self.project.components["B"].beam_parameters["nm"] = 800
        for mode in (2,5):
            cfg["process"] = mode
            routes,issues = propagate(self.project,self.lines)
            self.assertFalse(issues)
            self.assertTrue(any(r.nm==400 for r in routes))

    def test_raised_roof_3d_continuity(self):
        import numpy as np
        import pyvista as pv
        from component_pack import load_pack
        from scene3d import TableScene
        from dataclasses import replace
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            cat = Catalog(Path(tmp) / "catalog.sqlite3")
            install_builtin_file(cat)
            for name in ("ThorlabsModels","WHFGroup"):
                cat.install_pack(load_pack(root / "dlc" / (name+".opticraft-dlc")))
            p = Project.load(root / "Test" / "ReturnPaths_P5.opticraft")
            model = next(m for m in cat.drawing_models() if m.symbol=="translation_stage")
            stage = p.make_component(model.snapshot(),(0,0))
            p.components[stage.id] = stage
            p.place(stage.id,Placement(237.7,427,-90,"mount"))
            p.stage_payloads[stage.id] = ("RR",)
            p.beam_height_mm = 60
            plot = pv.Plotter(off_screen=True)
            self.addCleanup(plot.close)
            scene = TableScene(plot,p,cat,{})
            renderer = plugin.beam_surface.draw,5
            self.assertNotIn("XY profile",scene.update_envelopes(p,renderer))
            count = len(scene.envelope_actors)
            p.beam_height_mm = 35
            self.assertTrue(scene.update_placements(p))
            self.assertIn("RR",scene.height_issues)
            self.assertIn("XY profile",scene.update_envelopes(p,renderer))
            self.assertEqual(len(scene.envelope_actors),count)
            entry = scene.beam_contact("RR","input")
            exit_point = scene.beam_contact("RR","auto")
            core = scene.internal_returns["RR-BD1"].line
            np.testing.assert_allclose(core.points,[entry,exit_point])
            ends = [actor.mapper.dataset.points[-40:].mean(axis=0)
                    for actor in scene.envelope_actors[:-1]]
            for pt in (entry,exit_point,scene.beam_contact("BD1","input")):
                self.assertTrue(any(np.allclose(end,pt) for end in ends))
            scene.update_envelopes(p,None)
            p.place("RR",replace(p.placements["RR"],y_mm=430))
            scene.update_placements(p)
            np.testing.assert_allclose(core.points[:,1],[430,430])

    def test_focus_controls_and_install_visibility(self):
        with TemporaryDirectory() as tmp:
            w = MainWindow(Catalog(Path(tmp)/"catalog.sqlite3"))
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            p = self.project
            w.set_project(p)
            ws = w.layout_workspace
            w.tabs.setCurrentWidget(ws)
            ws.pick_marker("L")
            panel = ws.focus_position
            self.assertFalse(w.sim_action.isVisible())
            self.assertTrue(panel.collimate.isHidden())
            self.assertEqual(panel.reference.currentText(),"After "+p.components["S"].display_label)
            self.assertAlmostEqual(panel.distance.value(),100)
            panel.distance.setValue(120)
            panel.apply.click()
            self.assertAlmostEqual(p.placements["L"].x_mm,170)
            panel.reference.setCurrentIndex(next(i for i,r in enumerate(panel.refs) if r.key=="D"))
            self.assertEqual(panel.reference.currentText(),"Before "+p.components["D"].display_label)
            self.assertAlmostEqual(panel.distance.value(),180)
            panel.distance.setValue(150)
            panel.apply.click()
            self.assertAlmostEqual(p.placements["L"].x_mm,200)
            w.project_history.undo()
            self.assertAlmostEqual(p.placements["L"].x_mm,170)
            w.preferences.change(w)
            self.assertTrue(w.sim_action.isVisible())
            self.assertFalse(w.sim_action.isEnabled())
            w.preferences.change(w)
            self.assertTrue(w.sim_action.isEnabled())
            self.assertFalse(panel.collimate.isHidden())
            panel.collimate.click()
            self.assertIn("No flat",panel.note.text())
            self.assertAlmostEqual(p.placements["L"].x_mm,170)
            w.preferences.change(w,remove=True)
            w.tabs.setCurrentWidget(w.schematic)
            w.tabs.setCurrentWidget(ws)
            self.assertFalse(w.sim_action.isVisible())
            self.assertTrue(panel.collimate.isHidden())

    def test_diagonal_collimation_and_undo(self):
        with TemporaryDirectory() as tmp:
            w = MainWindow(Catalog(Path(tmp)/"catalog.sqlite3"))
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            w.preferences.change(w)
            w.preferences.change(w)
            p = self.project
            for k,x,y in [("S",240,240),("L",192,176),("M",120,80),("D",50,80)]:
                p.place(k,Placement(x,y,0,OPTICAL_REFERENCE))
            p.components["S"].beam_parameters.update(diameter=2*(10*.0008/pi)**.5)
            w.set_project(p)
            ws = w.layout_workspace
            w.tabs.setCurrentWidget(ws)
            ws.pick_marker("L")
            panel = ws.focus_position
            panel.collimate.click()
            self.assertFalse(w.preferences.simulating)
            distance = 50+2400**.5
            self.assertAlmostEqual(p.placements["L"].x_mm,240-.6*distance)
            self.assertAlmostEqual(p.placements["L"].y_mm,240-.8*distance)
            w.sim_action.trigger()
            span = next(s for s in ws.view.envelope.spans if s.edge=="LM")
            self.assertAlmostEqual((1/span.q).real,0)
            self.assertGreater(span.q.imag,900)
            w.project_history.undo()
            self.assertEqual(p.placements["L"].x_mm,192)
            w.project_history.redo()
            self.assertAlmostEqual(p.placements["L"].x_mm,240-.6*distance)
            p.components["L"].beam_parameters["f"] = 300
            panel.collimate.click()
            self.assertAlmostEqual(p.placements["L"].x_mm,240-.6*distance)
            self.assertIn("target",panel.note.text().lower())

    def test_cylindrical_collimation_uses_s_axis(self):
        with TemporaryDirectory() as tmp:
            w = MainWindow(Catalog(Path(tmp)/"catalog.sqlite3"))
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            w.preferences.change(w)
            w.preferences.change(w)
            p = self.project
            p.components["S"].beam_parameters["diameter_s"]=2*(15*.0008/pi)**.5
            p.components["L"].symbol="cylindrical_lens"
            p.components["L"].beam_parameters["cylinder_axis"]=1
            w.set_project(p)
            w.sim_action.trigger()
            ws = w.layout_workspace
            ws.pick_marker("L")
            panel = ws.focus_position
            self.assertFalse(panel.axis.isEnabled())
            self.assertEqual(panel.axis.currentText(),"S")
            panel.collimate.click()
            s = next(s for s in ws.view.envelope.spans if s.edge=="LM")
            self.assertAlmostEqual(s.sagittal.real,0)
            self.assertAlmostEqual(s.q.real,50+2275**.5)
