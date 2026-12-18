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
from beam_preferences import FEATURE
BUNDLE = Path(__file__).resolve().parents[2] / "dlc" / "BeamPropagation.opticraft-dlc"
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
            window.preferences.install(window, BUNDLE)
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
            window.preferences.install(window, BUNDLE)
            window.preferences.change(window)
            window.set_project(self.project)
            window.tabs.setCurrentWidget(window.layout_workspace)
            view = window.layout_workspace.view
            window.sim_action.trigger()
            self.assertEqual(len(view.envelope.items), 3)
            width = view.envelope.items[0].polygon().boundingRect().height()
            before = view.envelope.spans.copy()
            window.preferences.update(window, {"display/beamScale": "10×"})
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
            self.assertIn("outside", view.envelope.details)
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
            self.assertEqual(len(view.envelope.spans),5, (prefs.state, prefs.simulating, getattr(view.envelope,"issues",None)))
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
            w.preferences.install(w, BUNDLE)
            w.preferences.change(w)
            w.set_project(self.project)
            fields = w.schematic.inspector.component.beam_editor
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
            w.preferences.install(w, BUNDLE)
            w.preferences.change(w)
            p=Project.load(Path(__file__).resolve().parents[2]/"Test"/"Conversion_P3.opticraft")
            w.set_project(p)
            w.items["X1"].setSelected(True)
            fields=w.schematic.inspector.component.beam_editor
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
            window.preferences.install(window, BUNDLE)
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
            window.preferences.install(window, BUNDLE)
            window.preferences.change(window)
            p = Project.load(root / "Test" / "CrossedSHG_P6.opticraft")
            host = ComponentFields(cat)
            host.set_feature(plugin)
            fields = host.beam_editor
            fields.host.set_part(p.components["L1"])
            self.assertEqual(fields.lens_path.currentText(),"Shared focus")
            fields.host.set_part(p.components["X1"])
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
            self.assertTrue(focus.controls.collimate.isHidden())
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
                    for actor in scene.envelope_actors]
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
            self.assertIsNone(panel.controls)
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
            w.preferences.install(w, BUNDLE)
            self.assertFalse(w.sim_action.isVisible())
            self.assertFalse(w.sim_action.isEnabled())
            w.preferences.change(w)
            self.assertTrue(w.sim_action.isEnabled())
            self.assertFalse(panel.controls.collimate.isHidden())
            panel.controls.collimate.click()
            self.assertIn("No flat",panel.note.text())
            self.assertAlmostEqual(p.placements["L"].x_mm,170)
            w.preferences.change(w,remove=True)
            w.tabs.setCurrentWidget(w.schematic)
            w.tabs.setCurrentWidget(ws)
            self.assertFalse(w.sim_action.isVisible())
            self.assertIsNone(panel.controls)

    def test_diagonal_collimation_and_undo(self):
        with TemporaryDirectory() as tmp:
            w = MainWindow(Catalog(Path(tmp)/"catalog.sqlite3"))
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            w.preferences.install(w, BUNDLE)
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
            panel.controls.collimate.click()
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
            panel.controls.collimate.click()
            self.assertAlmostEqual(p.placements["L"].x_mm,240-.6*distance)
            self.assertIn("target",panel.note.text().lower())

    def test_cylindrical_collimation_uses_s_axis(self):
        with TemporaryDirectory() as tmp:
            w = MainWindow(Catalog(Path(tmp)/"catalog.sqlite3"))
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            w.preferences.install(w, BUNDLE)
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
            self.assertFalse(panel.controls.axis.isEnabled())
            self.assertEqual(panel.controls.axis.currentText(),"S")
            panel.controls.collimate.click()
            s = next(s for s in ws.view.envelope.spans if s.edge=="LM")
            self.assertAlmostEqual(s.sagittal.real,0)
            self.assertAlmostEqual(s.q.real,50+2275**.5)

    def test_source_band_roundtrip(self):
        spectral_edges = plugin.beam_spectrum.spectral_edges
        p = self.project
        for kind,symbol in enumerate(("source","beam_entry"),1):
            p.components["S"].symbol = symbol
            cfg = p.components["S"].beam_parameters
            cfg.update(spectrum=kind,min_nm=450,max_nm=1600)
            with TemporaryDirectory() as tmp:
                file = Path(tmp)/"band.opticraft"
                p.save(file)
                copy = Project.load(file)
            self.assertEqual(len(spectral_edges(copy)),3)
            routes,issues = propagate(copy,self.lines)
            self.assertFalse(issues)
            self.assertTrue(all(s.band.kind==kind and s.nm==800 for s in routes[0].spans))
            for low,high in ((0,1600),(900,1600),(800,800),(900,700),(400,700)):
                cfg.update(min_nm=low,max_nm=high)
                self.assertTrue(propagate(p,self.lines)[1])
                self.assertFalse(spectral_edges(p))

    def test_wlg_independent_waist(self):
        cfg = self.medium_project(6)
        cfg.update(min_nm=450,max_nm=1600,generated_nm=1200,gen_diameter=.04)
        waist = 1j*pi*1.7*.02**2/.0012
        for depth in (4,0,10):
            cfg["depth"] = depth
            for size in (1,3):
                self.project.components["S"].beam_parameters.update(diameter=size,diameter_s=2)
                routes,issues = propagate(self.project,self.lines)
                self.assertFalse(issues)
                spans = routes[0].spans
                self.assertIsNone(spans[0].band)
                self.assertEqual(spans[0].nm,800)
                if depth<10:
                    start = next(s for s in spans if s.visit==3)
                    self.assertAlmostEqual(start.q,waist)
                    self.assertAlmostEqual(start.width(0),.04)
                    self.assertEqual(start.band.ref,1200)
                self.assertAlmostEqual(spans[-1].q,(waist+10-depth)/1.7)
                self.assertEqual(spans[-1].band.ref,1200)
                self.assertEqual(spans[-1].nm,1200)

    def test_wlg_same_reference_as_pump(self):
        cfg = self.medium_project(6)
        cfg.update(min_nm=450,max_nm=1600,generated_nm=800,gen_diameter=.04)
        self.project.store_beam(Beam("MD","M","D",wavelength_nm=800))
        routes,issues = propagate(self.project,self.lines)
        self.assertFalse(issues)
        generated = next(s for s in routes[0].spans if s.visit==3)
        self.assertAlmostEqual(generated.width(0),.04)
        self.assertEqual(generated.band.ref,800)

    def test_wlg_errors(self):
        cfg = self.medium_project(6)
        cfg.update(min_nm=450,max_nm=1600,generated_nm=1200,gen_diameter=.04)
        for key,value in (("depth",-1),("depth",11),("generated_nm",1700),("gen_diameter",0),("min_nm",1800)):
            old = cfg[key]
            cfg[key] = value
            self.assertTrue(propagate(self.project,self.lines)[1])
            cfg[key] = old
        self.project.store_beam(Beam("MD","M","D",wavelength_nm=400))
        self.assertTrue(propagate(self.project,self.lines)[1])

    def test_nopa_white_light(self):
        spectral_edges = plugin.beam_spectrum.spectral_edges
        from component_pack import load_pack
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            cat = Catalog(Path(tmp)/"catalog.sqlite3")
            install_builtin_file(cat)
            cat.install_pack(load_pack(root/"dlc/ThorlabsModels.opticraft-dlc"))
            w = MainWindow(cat)
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            p = Project.load(root/"Test/WhiteLight_P8.opticraft")
            w.set_project(p)
            w.tabs.setCurrentWidget(w.layout_workspace)
            bands = spectral_edges(p)
            self.assertEqual(len(bands),6)
            w.preferences.install(w, BUNDLE)
            w.preferences.change(w)
            w.sim_action.trigger()
            ws = w.layout_workspace
            o = ws.view.envelope
            self.assertFalse(o.issues)
            self.assertEqual({s.edge for s in o.spans if s.band},set(bands))
            lens = next(k for k,c in p.components.items() if c.display_label.startswith("L2"))
            ws.pick_marker(lens)
            self.assertTrue(ws.focus_position.controls.collimate.isEnabled())
            ws.focus_position.controls.collimate.click()
            exit_span = next(s for s in o.spans if p.beams[s.edge].source==lens)
            self.assertEqual(exit_span.nm,1200)
            self.assertAlmostEqual(exit_span.q.real,0,places=4)
            w.preferences.change(w)
            self.assertEqual(spectral_edges(p),bands)
            w.preferences.change(w)
            self.assertEqual(spectral_edges(p),bands)

    def filters(self):
        p = self.project
        p.components["S"].beam_parameters.update(spectrum=2,min_nm=450,max_nm=1600,nm=1200)
        for key,cfg in (("L",dict(filter_mode=1,cut_on=1000)),("M",dict(filter_mode=2,cut_off=1300))):
            p.components[key].symbol="filter"
            p.components[key].beam_parameters=cfg
        for a,b in zip("SLM","LMD"):
            p.store_beam(Beam(a+b,a,b))
        self.lines["MD"]=QLineF(200,0,300,0)
        return p

    def test_ideal_filter_cascade(self):
        spectral_edges = plugin.beam_spectrum.spectral_edges
        p = self.filters()
        for nm in (1000,1200,1300):
            routes,issues = propagate(p,self.lines,samples={"S":nm})
            self.assertFalse(issues)
            a,b,c = routes[0].spans
            self.assertEqual([(s.band.low,s.band.high) for s in (a,b,c)],
                             [(450,1600),(1000,1600),(1000,1300)])
            self.assertEqual(c.band,spectral_edges(p)["MD"])
            self.assertEqual(c.nm,nm)
        for nm,end in ((800,"SL"),(1500,"LM")):
            routes,issues = propagate(p,self.lines,samples={"S":nm})
            self.assertIn("blocked",issues[0])
            self.assertEqual(routes[0].spans[-1].edge,end)
        p.components["S"].beam_parameters["nm"]=800
        automatic,issues=propagate(p,self.lines)
        self.assertFalse(issues)
        self.assertEqual(automatic[0].spans[-1].nm,1000)
        explicit=propagate(p,self.lines,samples={"S":1000})[0][0]
        self.assertEqual(automatic[0].spans,explicit.spans)
        self.assertEqual(p.components["S"].beam_parameters["nm"],800)
        self.assertFalse(propagate(p,self.lines,samples={"S":1250})[1])
        p.components["M"].beam_parameters["cut_off"]=900
        self.assertIn("No overlap",propagate(p,self.lines,samples={"S":1000})[1][0])
        self.assertNotIn("MD",spectral_edges(p))

    def test_filter_singleton_and_monochromatic(self):
        p=self.filters()
        p.components["S"].beam_parameters.update(diameter_s=1.4)
        f=p.components["L"]
        f.beam_parameters=dict(filter_mode=3,cut_on=1200,cut_off=1200)
        routes,issues=propagate(p,self.lines)
        self.assertFalse(issues)
        span=routes[0].spans[-1]
        self.assertEqual(span.band.low,span.band.high)
        p.components["S"].beam_parameters.pop("spectrum")
        mono=propagate(p,self.lines)[0][0].spans[-1]
        self.assertEqual(span.widths(50),mono.widths(50))
        f.beam_parameters.update(cut_on=1210,cut_off=1350)
        self.assertIn("blocked",propagate(p,self.lines)[1][0])
        f.beam_parameters.update(cut_off=1000)
        self.assertIn("exceeds",propagate(p,self.lines)[1][0])
        f.beam_parameters=None
        self.assertFalse(propagate(p,self.lines)[1])

    def test_filter_pbs_isolation(self):
        p=self.filters()
        p.components["L"].symbol="pbs"
        p.components["M"].beam_parameters=dict(filter_mode=1,cut_on=1000)
        p.components["R"]=Component("R","Optics","R","","",0,0,symbol="detector")
        p.store_beam(Beam("LR","L","R"))
        self.lines["LR"]=QLineF(100,0,100,100)
        for wave in (800,1200):
            routes,issues=propagate(p,self.lines,samples={"S":wave})
            spans={s.edge:s for r in routes for s in r.spans}
            self.assertEqual(spans["LR"].band.low,450)
            self.assertEqual(spans["LR"].nm,wave)
            self.assertEqual("MD" in spans,wave==1200)
            self.assertEqual(bool(issues),wave==800)

        p.components["S"].beam_parameters["nm"]=800
        routes,issues=propagate(p,self.lines)
        self.assertFalse(issues)
        self.assertEqual({r.spans[-1].edge:r.nm for r in routes},{"MD":1000,"LR":800})

    def test_filter_cascade_layout(self):
        from component_pack import load_pack
        root=Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            cat=Catalog(Path(tmp)/"catalog.sqlite3")
            install_builtin_file(cat)
            cat.install_pack(load_pack(root/"dlc/ThorlabsModels.opticraft-dlc"))
            w=MainWindow(cat)
            self.addCleanup(w.close)
            p=Project.load(root/"Test/FilterCascade.opticraft")
            w.set_project(p)
            w.preferences.install(w, BUNDLE)
            w.preferences.change(w)
            ws=w.layout_workspace
            w.tabs.setCurrentWidget(ws)
            w.sim_action.trigger()
            v=ws.view
            o=v.envelope
            self.assertFalse(o.issues)
            self.assertFalse(w.beam_details.isHidden())
            self.assertIn("auto 1300",o.details)
            self.assertEqual(sorted(r.nm for r in o.routes),[800,1300])
            r=next(r for r in o.routes if r.nm==1300)
            band=r.spans[-1].band
            self.assertEqual((band.low,band.high,band.ref),(1300,1600,1200))
            self.assertFalse(w.samples)
            ref,_=propagate(p,o.lines,planes=o.planes,samples={band.origin:1300})
            self.assertEqual(r.spans,next(x.spans for x in ref if x.nm==1300))
            profile=ProfileDialog(v)
            profile.route.setCurrentIndex(o.routes.index(r))
            self.assertEqual(profile.wave.active,1300)
            self.assertEqual(profile.points,[1300,1600])
            lens=next(k for k,c in p.components.items() if c.display_label.startswith("L3 "))
            ws.pick_marker(lens)
            self.assertEqual(ws.focus_position.controls.wave.active,1300)
            w.choose_wavelength(band.origin,1200)
            self.assertIn("blocked",o.details)
            self.assertFalse(any(s.edge=="FL1-BBO" for s in o.spans))
            w.choose_wavelength(None,None)
            self.assertFalse(o.issues)
            w.sim_action.trigger()
            self.assertTrue(w.beam_details.isHidden())

    def test_nopa_filter_profile_and_probe(self):
        from component_pack import load_pack
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            cat = Catalog(Path(tmp)/"catalog.sqlite3")
            install_builtin_file(cat)
            cat.install_pack(load_pack(root/"dlc/ThorlabsModels.opticraft-dlc"))
            w = MainWindow(cat)
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            self.addCleanup(setattr,w,"non_schematic_modified",False)
            p = Project.load(root/"Test/Filters_P9.opticraft")
            w.set_project(p)
            w.preferences.install(w, BUNDLE)
            w.preferences.change(w)
            ws=w.layout_workspace
            w.tabs.setCurrentWidget(ws)
            w.sim_action.trigger()
            o=ws.view.envelope
            profile=ProfileDialog(ws.view)
            profile.route.setCurrentIndex(next(i for i,r in enumerate(o.routes) if r.nm==1200))
            self.assertEqual(profile.points,[1200,1000,1600])
            self.assertEqual(len(profile.profile.cfg["comparisons"]),2)
            poses=p.placements.copy()
            profile.wave.combo.setEditText("1350")
            profile.wave.apply()
            self.assertEqual(profile.current.nm,1350)
            self.assertEqual(p.placements,poses)
            origin=profile.wave.band.origin
            lens=next(k for k,c in p.components.items() if c.display_label.startswith("L2"))
            ws.pick_marker(lens)
            panel=ws.focus_position
            self.assertEqual(panel.controls.wave.active,1350)
            panel.controls.collimate.click()
            after=next(s for s in o.spans if p.beams[s.edge].source==lens)
            self.assertEqual(after.nm,1350)
            self.assertAlmostEqual(after.q.real,0,places=4)
            w.tabs.setCurrentWidget(w.maintenance_workspace)
            v=w.maintenance_workspace.view
            probe=ProbeDialog(v)
            probe.route.setCurrentIndex(next(i for i,r in enumerate(probe.routes) if r.nm==1350))
            probe.segment.setCurrentIndex(len(probe.spans)-1)
            w.save_probes(probe.result_probes)
            w.choose_wavelength(origin,1200)
            probe=ProbeDialog(v)
            self.assertEqual(probe.wave.active,1350)
            path=Path(tmp)/"saved.opticraft"
            p.save(path)
            self.assertEqual(plugin.network.saved_probes(Project.load(path))[0]["nm"],1350)
            filt=next(c for c in p.components.values() if c.symbol=="filter")
            filt.beam_parameters["cut_on"]=1400
            v.envelope.refresh()
            probe=ProbeDialog(v)
            self.assertFalse(probe.save.isEnabled())
            self.assertIn("unavailable",probe.summary.text())
            self.assertEqual(probe.result_probes[0]["nm"],1350)
            w.choose_wavelength(origin,800)
            self.assertTrue(any("blocked" in msg for msg in v.envelope.issues))
            self.assertFalse(any(s.band and s.band.low>=1000 for s in v.envelope.spans))
            recovery=ProfileDialog(v)
            recovery.route.setCurrentIndex(next(i for i,r in enumerate(recovery.routes) if r.spans[-1].band))
            self.assertEqual(recovery.wave.band.low,1400)
            recovery.wave.combo.setEditText("1500")
            recovery.wave.apply()
            self.assertEqual(recovery.current.spans[-1].nm,1500)
            self.assertFalse(v.envelope.issues)

    def test_filter_properties(self):
        with TemporaryDirectory() as tmp:
            w=MainWindow(Catalog(Path(tmp)/"catalog.sqlite3"))
            self.addCleanup(w.close)
            w.preferences.install(w, BUNDLE)
            w.preferences.change(w)
            fields=w.schematic.inspector.component.beam_editor
            f=self.project.components["L"]
            f.symbol="filter"
            f.beam_parameters=None
            fields.host.set_part(f)
            self.assertEqual(fields.filter_mode.currentText(),"Transparent")
            self.assertFalse(fields.beam_card.isHidden())
            f.beam_parameters=dict(filter_mode=3,cut_on=900,cut_off=1300)
            fields.host.set_part(f)
            self.assertEqual(fields.filter_mode.currentText(),"Band Pass")
            self.assertEqual(fields.beam_keys,("cut_on","cut_off"))

    def opa_project(self):
        cfg=self.medium_project(2)
        cfg.update(process=7,n_idler=1.63,idler_diameter=.12,idler_r=-25)
        p=self.project
        for k,y in (("I",80),("R",-80)):
            p.components[k]=Component(k,"Optics",k,"","",0,0,symbol="detector")
            p.store_beam(Beam("M"+k,"M",k))
            self.lines["M"+k]=QLineF(170,0,270,y)
        p.components["M"].opa_ports=dict(pump="LM",seed="BM",signal="MD",idler="MI",residual="MR")
        return p

    def test_opa_order_and_geometry(self):
        p=self.opa_project()
        p.components["B"].beam_parameters["diameter_s"]=.75
        for _ in range(2):
            routes,issues=propagate(p,self.lines)
            self.assertFalse(issues)
            self.assertEqual(len(routes),3)
            outs={r.spans[-1].edge:r.spans for r in routes}
            self.assertEqual({key:v[-1].nm for key,v in outs.items()},dict(MD=1200,MI=2400,MR=800))
            seed,signal=outs["MD"][-3:-1]
            for a,b in zip(seed.widths(seed.length),signal.widths(0)):
                self.assertAlmostEqual(a,b)
            self.assertAlmostEqual((1/(seed.q+seed.length)).real,(1/signal.q).real)
            idler=outs["MI"][-2]
            self.assertAlmostEqual(idler.width(0),.12)
            self.assertAlmostEqual((1/idler.q).real,-1/25)
            pump=outs["MR"][-3]
            self.assertAlmostEqual(outs["MR"][-1].q,pump.q+pump.length+10/1.6)
            p.components=dict(reversed(list(p.components.items())))
            p.beams=dict(reversed(list(p.beams.items())))

    def test_opa_bad_bindings(self):
        p=self.opa_project()
        crystal=p.components["M"]
        ports=crystal.opa_ports.copy()
        for role,key in (("pump","BM"),("seed","deleted"),("signal","MI"),("idler","BM")):
            crystal.opa_ports={**ports,role:key}
            routes,issues=propagate(p,self.lines)
            self.assertTrue(issues)
            self.assertFalse(any(r.spans[-1].edge in ("MD","MI","MR") for r in routes))
        crystal.opa_ports=ports
        p.components["S"].beam_parameters.update(spectrum=1,min_nm=750,max_nm=850)
        self.assertIn("monochromatic"," ".join(propagate(p,self.lines)[1]))

    def test_opa_optional_idler_and_mismatch(self):
        p=self.opa_project()
        cfg=p.components["M"].beam_parameters
        del cfg["idler_diameter"]
        routes,issues=propagate(p,self.lines)
        self.assertIn("Idler 2400 nm",issues[0])
        self.assertEqual({r.nm for r in routes},{800,1200})
        cfg["idler_diameter"]=.12
        p.store_beam(Beam("MI","M","I",wavelength_nm=1200))
        routes,issues=propagate(p,self.lines)
        self.assertIn("expects 2400",issues[0])
        self.assertEqual({r.nm for r in routes},{800,1200})

    def test_opa_invalid_and_degenerate(self):
        p=self.opa_project()
        for nm in (700,800):
            p.components["B"].beam_parameters["nm"]=nm
            routes,issues=propagate(p,self.lines)
            self.assertIn("longer than pump",issues[0])
            self.assertEqual({r.spans[-1].edge for r in routes},{"MR","BM"})
        p.components["B"].beam_parameters.update(nm=1600,spectrum=1,min_nm=1000,max_nm=1600)
        routes,issues=propagate(p,self.lines)
        self.assertFalse(issues)
        self.assertEqual({r.spans[-1].edge for r in routes if r.nm==1600},{"MD","MI"})
        self.lines.pop("BM")
        routes,issues=propagate(p,self.lines)
        self.assertEqual([r.nm for r in routes],[800])
        self.assertIn("missing upstream Seed"," ".join(issues))

    def test_opa_ports_edit_and_copy(self):
        opa_ports = plugin.beam_spectrum.opa_ports
        p=self.opa_project()
        with TemporaryDirectory() as tmp:
            w=MainWindow(Catalog(Path(tmp)/"catalog.sqlite3"))
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            w.set_project(p)
            w.items["M"].setSelected(True)
            w.preferences.install(w, BUNDLE)
            w.preferences.change(w)
            fields=w.schematic.inspector.component.beam_editor
            fields.host.set_part(p.components["M"])
            self.assertEqual(fields.process.currentText(),"OPA / NOPA")
            combo=fields.ports["signal"]
            combo.setCurrentIndex(combo.findData("MI"))
            fields.commit_beam()
            self.assertEqual(p.components["M"].opa_ports["signal"],"MI")
            w.project_history.undo()
            self.assertEqual(p.components["M"].opa_ports["signal"],"MD")
            parts=p.components.copy()
            parts["N"]=Component("N","Optics","N","","",0,0,symbol="filter")
            edges=w.split_beam("BM","N",parts)
            self.assertEqual(edges[parts["M"].opa_ports["seed"]].source,"N")
            w.insert_fragment(list(p.components.values()),list(p.beams.values()),"Copy")
            copy=next(c for c in p.components.values() if c.opa_ports and c.id!="M")
            opa_ports(copy,[e for e in p.beams.values() if e.target==copy.id],
                      [e for e in p.beams.values() if e.source==copy.id])
            path=Path(tmp)/"opa.opticraft"
            p.save(path)
            self.assertEqual(Project.load(path).components[copy.id].opa_ports,copy.opa_ports)

    def test_opa_white_light_example(self):
        from component_pack import load_pack
        root=Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            cat=Catalog(Path(tmp)/"catalog.sqlite3")
            install_builtin_file(cat)
            cat.install_pack(load_pack(root/"dlc/ThorlabsModels.opticraft-dlc"))
            w=MainWindow(cat)
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            p=Project.load(root/"Test/NOPA_P10.opticraft")
            w.set_project(p)
            w.preferences.install(w, BUNDLE)
            w.preferences.change(w)
            w.tabs.setCurrentWidget(w.layout_workspace)
            w.sim_action.trigger()
            v=w.layout_workspace.view
            o=v.envelope
            self.assertFalse(o.issues)
            dialog=ProfileDialog(v)
            dialog.route.setCurrentIndex(next(i for i,r in enumerate(o.routes) if r.nm==2400))
            self.assertEqual(dialog.points,[2400,1600,4000])
            self.assertEqual(len(dialog.profile.cfg["comparisons"]),2)
            for nm,seed in ((4000,1000),(1600,1600),(2400,1200)):
                dialog.wave.combo.setEditText(str(nm))
                dialog.wave.apply()
                self.assertEqual(dialog.current.nm,nm)
                self.assertEqual(sorted(r.nm for r in o.routes),sorted((800,seed,nm)))
                self.assertFalse(o.issues)
            w.choose_wavelength(dialog.wave.band.origin,800)
            self.assertTrue(any("blocked" in msg for msg in o.issues))
            self.assertTrue(any("Residual pump" in r.name for r in o.routes))

    @staticmethod
    def curve(rows,**extra):
        data=dict(mode="table",rows=rows,temperature="20",polarization="isotropic",source="unit test")
        data.update(extra)
        return data

    def test_dispersion_tables_and_material(self):
        validate = plugin.dispersion.validate; optical_value = plugin.dispersion.optical_value; SILICA = plugin.dispersion.SILICA
        lens=self.project.components["L"]
        lens.dispersion={"f":self.curve([[600,90],[800,100],[1000,120]])}
        validate(lens.dispersion)
        for nm,f in ((600,90),(800,100),(900,110),(1000,120)):
            self.assertEqual(optical_value(lens,"f",nm),f)
        with self.assertRaisesRegex(ValueError,"outside"):
            optical_value(lens,"f",1001)
        for rows in ([[800,100]],[[700,100],[700,120]],[[600,100],[900,-120]],[[600,0],[900,100]]):
            with self.assertRaises(ValueError):
                validate({"f":self.curve(rows)})
        lens.dispersion={"f":dict(mode=SILICA,ref=800)}
        validate(lens.dispersion)
        self.assertAlmostEqual(optical_value(lens,"f",800),100)
        self.assertGreater(optical_value(lens,"f",1550),100)
        with self.assertRaises(ValueError):
            optical_value(lens,"f",4000)
        lens.dispersion={"f":self.curve([[600,1.6],[800,1.5]],mode="index_table",ref=800)}
        self.assertAlmostEqual(optical_value(lens,"f",600),100*.5/.6)
        lens.beam_parameters.clear()
        with self.assertRaisesRegex(ValueError,"reference focal length"):
            optical_value(lens,"f",600)

    def test_dispersion_focus_direction_and_fixed_fallback(self):
        p=self.project
        p.components["S"].beam_parameters.update(spectrum=1,min_nm=600,max_nm=1100,diameter_s=1.5)
        lens=p.components["L"]
        original=propagate(p,self.lines)[0][0].spans[1]
        lens.dispersion={"f":self.curve([[600,90],[800,100],[1000,110]])}
        lens.beam_parameters.clear()
        focus=[]
        for nm in (600,800,1000):
            routes,issues=propagate(p,self.lines,samples={"S":nm})
            self.assertFalse(issues)
            span=routes[0].spans[1]
            focus.append(-span.q.real)
            if nm==800:
                self.assertEqual(span.q,original.q)
                self.assertEqual(span.sagittal,original.sagittal)
        self.assertLess(focus[0],focus[1])
        self.assertLess(focus[1],focus[2])
        routes,issues=propagate(p,self.lines,samples={"S":1050})
        self.assertIn("outside dispersion range",issues[0])
        self.assertEqual([s.edge for s in routes[0].spans],["SL"])

    def test_dispersion_indices_at_conversion(self):
        cfg=self.medium_project(6)
        cfg.update(min_nm=450,max_nm=1600,generated_nm=1200,gen_diameter=.04)
        crystal=self.project.components["M"]
        crystal.dispersion=dict(n_a=self.curve([[700,1.9],[900,1.7]]),
                                 n_out=self.curve([[1000,1.7],[1400,1.5]]))
        routes,issues=propagate(self.project,self.lines,samples={"M":1300})
        self.assertFalse(issues)
        inside=[s for s in routes[0].spans if s.visit in (2,3)]
        self.assertAlmostEqual(inside[0].n,1.8)
        self.assertAlmostEqual(inside[1].n,1.55)
        self.assertAlmostEqual(inside[1].q.imag,pi*1.55*.02**2/.0013)
        self.assertIn("outside dispersion range",propagate(self.project,self.lines,samples={"M":1500})[1][0])

    def test_dispersion_opa_indices(self):
        p=self.opa_project()
        p.components["M"].dispersion={
            "n_a":self.curve([[700,1.6],[900,1.62]]),
            "n_b":self.curve([[1000,1.7],[1400,1.6]]),
            "n_out":self.curve([[1000,1.5],[1400,1.6]]),
            "n_idler":self.curve([[2000,1.48],[2800,1.5]])}
        routes,issues=propagate(p,self.lines)
        self.assertFalse(issues)
        spans={r.nm:r.spans for r in routes}
        self.assertAlmostEqual(spans[800][-2].n,1.61)
        self.assertAlmostEqual(spans[1200][-3].n,1.65)
        self.assertAlmostEqual(spans[1200][-2].n,1.55)
        self.assertAlmostEqual(spans[2400][-2].n,1.49)

    def test_dispersion_editor(self):
        DispersionDialog = plugin.dispersion_ui.DispersionDialog
        lens=self.project.components["L"]
        data={"f":self.curve([[600,90],[800,100],[1000,110]])}
        lens.dispersion=data
        dlg=DispersionDialog(lens,{"f":"Focal length"})
        dlg.save()
        self.assertEqual(dlg.models,data)
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"saved.opticraft"
            self.project.save(path)
            self.assertEqual(Project.load(path).components["L"].dispersion,data)
        dlg=DispersionDialog(lens,{"f":"Focal length"})
        dlg.tabs.widget(0).mode.setCurrentIndex(0)
        dlg.save()
        self.assertIsNone(dlg.models)

    def test_dispersion_preview_and_undo(self):
        from component_pack import load_pack
        BalanceDialog = plugin.balance_ui.BalanceDialog
        root=Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            cat=Catalog(Path(tmp)/"catalog.sqlite3")
            install_builtin_file(cat)
            cat.install_pack(load_pack(root/"dlc/ThorlabsModels.opticraft-dlc"))
            w=MainWindow(cat)
            self.addCleanup(w.close)
            self.addCleanup(w.project_history.setClean)
            p=Project.load(root/"Test/Dispersion_P11.opticraft")
            w.set_project(p)
            w.preferences.install(w, BUNDLE)
            w.preferences.change(w)
            ws=w.layout_workspace
            w.tabs.setCurrentWidget(ws)
            w.sim_action.trigger()
            v=ws.view
            i=next(i for i,r in enumerate(v.envelope.routes) if r.nm==1200)
            profile=ProfileDialog(v)
            profile.route.setCurrentIndex(i)
            self.assertIn("+248.035",profile.focus.text())
            probe=ProbeDialog(v)
            probe.route.setCurrentIndex(i)
            probe.segment.setCurrentIndex(next(i for i,s in enumerate(probe.spans)
                if s.visit==1 and p.components[p.beams[s.edge].source].display_label.startswith("L3 ")))
            self.assertEqual([r[0] for r in probe.sample_rows()],["1000","1200","1600"])
            key=next(k for k,c in p.components.items() if c.display_label.startswith("L2 "))
            ws.pick_marker(key)
            panel=ws.focus_position
            before=p.placements.copy()
            dlg=BalanceDialog(panel.controls)
            self.assertTrue(dlg.apply.isEnabled(),dlg.status.text())
            self.assertEqual(before,p.placements)
            dlg.entries.setPlainText("1200 1")
            self.assertFalse(dlg.apply.isEnabled())
            dlg.preview()
            direct=plugin.beam_overlay.collimation_move(v,key,0)
            self.assertAlmostEqual(dlg.move_by[0],direct[0])
            dlg.entries.setPlainText("1000 1\n1200 2\n1600 1")
            dlg.preview()
            self.assertTrue(dlg.apply.isEnabled(),dlg.status.text())
            residuals=[float(dlg.table.item(i,3).text()) for i in range(3)]
            self.assertTrue(min(residuals)<0<max(residuals))
            panel.move_optic(*dlg.move_by,"Balance test")
            for nm,residual in zip((1000,1200,1600),residuals):
                w.choose_wavelength(panel.controls.wave.band.origin,nm)
                span=next(s for s in v.envelope.spans if p.beams[s.edge].source==key)
                self.assertAlmostEqual(1000*(1/span.q).real,residual,places=5)
            w.project_history.undo()
            self.assertEqual(before,p.placements)
            ws.pick_marker(key)
            with self.assertRaisesRegex(ValueError,"beyond"):
                panel.controls.check_balance(-5000,0)
            with self.assertRaisesRegex(ValueError,"overlaps"):
                panel.controls.check_balance(-99.5,0)
            p.position_locks.add(key)
            with self.assertRaisesRegex(ValueError,"Unlock"):
                panel.controls.check_balance(0,0)

    def test_spectrum_outside_3d_canvas(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QWidget
        import pyvista as pv
        from scene3d import LayoutPreview, TableScene
        from component_pack import load_pack
        root=Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            cat=Catalog(Path(tmp)/"catalog.sqlite3")
            install_builtin_file(cat)
            cat.install_pack(load_pack(root/"dlc/ThorlabsModels.opticraft-dlc"))
            p=Project.load(root/"Test/NOPA_P10.opticraft")
            p.spectrum_provider = plugin.beam_spectrum.spectral_edges
            plot=pv.Plotter(off_screen=True)
            self.addCleanup(plot.close)
            with patch.object(plot,"add_text",side_effect=AssertionError("Unexpected 3D overlay")):
                scene=TableScene(plot,p,cat,{})
                note=scene.update_envelopes(p,(plugin.beam_surface.draw,2))
            self.assertIn("Envelope 2×",note)
            self.assertTrue(scene.envelope_actors)
            self.assertEqual(len(scene.spectrum_labels),4)
            with patch("scene3d.make_plotter") as factory:
                factory.return_value.interactor=QWidget()
                preview=LayoutPreview(p,cat)
                self.addCleanup(preview.close)
                preview.set_spectrum(scene.spectrum_labels)
                self.assertFalse(preview.spectrum.isHidden())
                self.assertFalse(preview.spectrum_menu.isVisible())
                self.assertEqual([a.defaultWidget().text() for a in preview.spectrum_menu.actions()],
                                 list(scene.spectrum_labels))
                preview.set_spectrum(())
                self.assertTrue(preview.spectrum.isHidden())
