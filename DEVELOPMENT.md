# OpticraftStudio development checkpoint

## 2026-12-18 · Beam Propagation 0.14.0 · awaiting user review

- Separated [development sources](extensions/BeamPropagation/README.md) from the [portable archive](dlc/BeamPropagation.opticraft-dlc). The host keeps project validation, optional view hooks and manual distance editing. Spectral propagation, dispersion evaluation, parameter editors, scale preview and collimation controls load from the verified archive.
- Removed implicit installation from the distribution directory. Only the local verified copy can run. Inactive projects retain parameters and probes without showing simulation actions or notifications. Older archives require an update. See the [user guide](docs/user-guide.md#光束模拟功能包).
- Replaced the inspector summary event filter with a label click signal after reproducing a teardown error during workspace changes.
- Checked five independent launches using an app-only copy with [NOPA_P10.opticraft](regression/fixtures/NOPA_P10.opticraft). Open and save succeeded before installation, at installation, on restart without the source archive, after disabling, and after removal.
- Final release passed all 113 tests. A separate repeat of the beam-related suite passed 56 tests. Two live offscreen enable/disable cycles with the NOPA example switched spectral annotations between 9 and 0. All 15 archive entries matched the source files.
- Manual review requested for the layout toolbar, component properties, maintenance probes, 3D spectrum menu and manual distance controls across enable, disable and remove. No further feature work scheduled.

## 2026-12-17 · Layout and filter cascade · 0.13.2

- [FilterCascade.opticraft](regression/fixtures/FilterCascade.opticraft) · [Layout](docs/filter-cascade.png) · [Beam details](docs/beam-status.png)
- Moved the viewport message to an on-demand status bar dialog in Layout and Maintenance.
- When a broadband reference is excluded, retrace at the nearest transmitted wavelength for that branch. Explicit selections and monochromatic inputs stay fixed. Empty intersections still stop the branch.
- All 111 tests passed. The LP 1000 and FL1 1300 nm example reached BBO at 1300 nm with the same spans as a manual trace. The pump remained at 800 nm.

## 2026-12-17 · 3D Layout · 0.13.1

- Moved wavelength ranges and reference wavelengths to an on-demand Spectrum menu in the footer. Envelope is shown once in the status line. Both text overlays are absent from the [PNG export](docs/preview-clean.png).
- 110 tests passed. Verified the off-screen 3D export with the P11 example, and checked menu contents and visibility with a simulated Qt interactor.

## 2026-12-17 · Beam Propagation P11 · 0.13.0 awaiting review

- [Review guide and model limits](docs/beam-propagation-p8-p11.md) · [Synthetic dispersion case](regression/fixtures/Dispersion_P11.opticraft) · [Focus shift](docs/dispersion-profile.png) · [Probe](docs/dispersion-probe.png) · [Weighted preview](docs/dispersion-balance.png)
- Added validated component-specific focal length and index tables, a versioned fused silica model, and per-wavelength propagation through lenses and media. Older files keep fixed parameters.
- Weighted collimation previews signed axial travel and residual curvature per wavelength. Apply moves the selected optic once. Lock, footprint overlap and board boundary checks run before application.
- All 109 tests passed with unittest discovery in Test. Covered interpolation, rejected extrapolation, T/S propagation, WLG and OPA indices, saved data, single-wave agreement, residuals after application and one-step undo. Rebuilt the feature archive and verified its SHA-256 against the host trust record.
- The P11 project uses synthetic tables for validation. No temperature compensation, automatic polarization selection or swept-volume collision analysis.

## 2026-12-17 · Beam Propagation P10 · 0.12.0 awaiting review

- [Review guide](docs/beam-propagation-p8-p11.md) · [NOPA example](regression/fixtures/NOPA_P10.opticraft) · [Paired curves](docs/opa-profile.png) · [3D](docs/opa-3d.png)
- Crystal Properties bind Pump, Seed, Signal, Idler and Residual pump to beam IDs. Copy and insertion remap the bindings. Signal inherits seed diameter and curvature. Idler uses independent equivalent inputs. The pump still propagates when LP 1000 blocks the seed.
- 103 tests passed with unittest discovery in Test. Verified reversed input order, 800 nm pump with 1200/2400 nm and 1600/1600 nm pairs, missing and duplicate ports, invalid wavelengths, optional idler spot, editing and persistence.
- Candidate bands only. No gain, phase matching, angular prediction, pulse overlap, or dispersion calculations. P11 remains pending.

## 2026-12-17 · Beam Propagation P9 · 0.11.0 awaiting review

- [Review guide and screenshots](docs/beam-propagation-p8-p11.md) · [NOPA with LP 1000](regression/fixtures/Filters_P9.opticraft)
- Ideal inclusive long, short and band pass filters. Source-specific wavelength selection for Profile, Probe, Layout, 3D and collimation. Profile compares up to seven wavelengths. Saved probes keep their wavelength and position when a filter changes.
- 97 tests passed using unittest discovery in Test, including cascaded filters, singleton and empty intersections, PBS isolation, blocked reference recovery and collimation at 1350 nm.
- Fixed focal lengths and refractive indices. No measured transmission curves, OPA gain or material dispersion. P10 and P11 remain pending.

## 2026-12-17 · Beam Propagation P8 · 0.10.0 awaiting review

- [Review steps and screenshots](docs/beam-propagation-p8-p11.md) · [Independent NOPA example](regression/fixtures/WhiteLight_P8.opticraft)
- Spectrum inputs for Light Source and Beam Entry, equivalent WLG waist for crystals, spectral labels in Schematic, Layout, 3D, Profile and Probe. Rebuilt the feature archive and host trust record together.
- 92 tests passed with unittest discovery in Test. Checked 800 nm pump to 1200 nm reference, 40 µm waist to 51.01 µm exit diameter, L2 collimation, wavelength validation, project reload and feature toggling.
- Reference wavelength only. The illustrative seed passes LP 1000 unchanged and ends at the BBO entrance. P9–P11 remain pending.

## 2026-12-16 · Layout position locks

- Selection → Lock position applies to placed components individually or in groups. Locking freezes coordinates, orientation and stage travel. A locked payload also prevents carriage motion. Mixed groups stay together on attempted moves.
- Stored as optional layout.position_locks. Previous projects open unlocked. Undo and redo restore the selection and locks, including after schematic deletion. No feature DLC update required.
- All 87 tests passed, including drag prevention, keyboard controls, distance panel, group and stage guards, persistence and history.

## 2026-12-16 · P7 label correction and future plan

- Beam path distance now describes the selected optic relative to the reference. Verified L2 at After X1 (175 mm) and Before BD1 (75.4 mm) in CVBGSHBC. Movement and saved data are unchanged. All 84 tests passed, including shared-lens labels.
- [P8–P11 plan](docs/beam-propagation-p8-p11.md) is documentation only. No new propagation modes or project migrations were implemented.

## 2026-12-16 · Beam Propagation P7 · 0.9.0 awaiting review

- [Verification guide](docs/beam-propagation-plan.md) · [Layout inspector](docs/focus-p7.png)
- Layout exposes Beam Simulation only after installation. The new focus inspector measures geometric path distances from upstream and downstream references without requiring the feature. Enabled Beam Propagation can collimate a single incident beam independently of the overlay toggle.
- Collimation uses the broad output waist solution on the selected axis. Movement follows the incoming ray and participates in Layout undo and redo. Multiple incident axes are excluded. Projected overlaps appear after movement.
- All 84 tests passed. A temporary trial on CVBGSHBC moved L2 by 56.8142 mm along negative X to a planar wavefront and flagged FL1 overlap. Undo restored the original placement. No changes saved to the project.

## 2026-12-16 · Defaults 1.8.0 · Stage platform and component retirement

- Added OCS-PLT-486-LP revision 1 with a flat underside and recessed holes. The existing adjustable mount remains the default. Removed the solid right-angle reflector from the current archive, schematic and library. Ordinary prisms and hollow roof mirrors remain.
- [CVBGSHBC](regression/fixtures/CVBGSHBC.opticraft) changes only the HRM1 mount and dependency. [3D check](docs/cvbg-stage-low.png) confirms M3, HRM1 and I3 at 60 mm with no height issues. The preview uses a 12.3 mm support between ST2 and the plate. Hole locations and hardware are illustrative.
- Checked new installation and upgrade from 1.7.0 in isolated catalogs, 36 models. Unchanged assets are byte-identical. All 81 tests passed.

## 2026-12-16 · Beam Propagation 0.8.1 · 3D reflector continuity

- The 3D core now draws the internal return with or without the feature. Changes to the reflector pose update both contacts. No project edges are added.
- A height step above 0.005 mm previously stopped the entire downstream envelope. Map XY stations onto the 3D contacts and report the height mismatch while retaining the original planar Gaussian calculation.
- 80 tests passed. Verified the same 19 overlay actors at 60 mm and 35 mm nominal height on a staged roof mirror with a 35.701 mm minimum. [3D render](docs/return-stage-3d.png). The reported ST2 project was unavailable for direct measurement.

## 2026-12-16 · Beam Propagation P6 · 0.8.0 awaiting review

- [Verification guide](docs/beam-propagation-plan.md) · [Two-inch lens example](regression/fixtures/CrossedSHG_P6.opticraft) · [Layout](docs/crossed-p6.png)
- Shared focus splits two drawn input axes at one lens plane for independent propagation and probes. Crossed SHG multiplies the two local Gaussian fields. Single-input SHG and reference-based SFG are unchanged.
- All 79 tests passed, including UI settings, focus trial, aperture diagnostics, equal and unequal spot sizes and wavelength validation. Verified 1037 nm to 518.5 nm in the new example. The screenshot project was unavailable locally.
- Drawn central rays remain fixed. Small-angle overlap assumes coincident centers and omits spectral conversion, phase matching and efficiency.

## 2026-12-16 · Beam Propagation P5 · 0.7.0 awaiting review

- [Verification guide](docs/beam-propagation-plan.md) · [Dual return example](regression/fixtures/ReturnPaths_P5.opticraft) · [Layout](docs/return-p5.png)
- Matched reciprocal PBS arms, straight passes and independent CVBG returns by directed connections. Internal return spans use the two optical contacts for Layout, Probe, Profile and 3D. This model ignores polarization and grating dispersion. Prism returns use an air approximation.
- 77 tests passed. The two-arm example yielded two routes with no issues. A 10 mm roof displacement added 20 mm at the receiver. The P1 Fourier test restores its 100 mm spacing in memory because the editable file has 120 mm spacing.
- AI_NOPA now traces through RR to P2 and L4. YAG and BBO require medium thickness. The saved TestSetup differs from the reported dual-arm layout, so the new example reproduces that topology without editing the original projects.

## 2026-12-16 · Beam Propagation P4 · 0.6.0 awaiting review

- [Verification guide](docs/beam-propagation-plan.md) · [Example](regression/fixtures/CurvedMirrors_P4.opticraft) · [3D mesh render](docs/3d-p4.png) · [Profile](docs/profile-p4.png) · [Probe](docs/probe-p4.png)
- Added two principal-axis Gaussian states, elliptical source inputs, cylindrical lenses, spherical mirrors and ideal design-angle parabolic mirrors. Layout shows T. Profile and Probe report both axes. The 3D preview and PNG export build sampled elliptical meshes with probe rings and a display factor.
- 75 tests passed. Independent q checks, normal and oblique incidence, sign, design-angle mismatch, two-axis conversion and mesh cross-sections are covered. Verified the offscreen preview on/off/on sequence (9/0/9 envelope actors), PNG export, and zero layout issues for nine components. The editable P3 example had an obsolete After binding. Regression checks rebind it only in memory.
- Limits include planar axes, no aberration or cross-axis coupling, and no arbitrary-height tracing. The default parabolic mirror lacks calibrated surface alignment. M2 uses manual orientation and idealized reflected focal length. Incidence comes from drawn directions.

## 2026-12-16 · Beam Propagation P3 · 0.5.0

- [Acceptance guide](docs/beam-propagation-plan.md) · [Project](regression/fixtures/Conversion_P3.opticraft) · [Layout](docs/conversion-p3.png) · [Properties](docs/medium-p3.png) · [Profile](docs/profile-p3.png) · [Probe](docs/probe-p3.png)
- Added linear media, SHG, SFG, DFG and custom output wavelengths to crystal and cuvette Properties. The feature propagates each parent to the generation plane and rebuilds the local q parameter from a reference beam or manual diameter and curvature. Parent transmission can coexist with conversion.
- The profile, overlay and probe use per-segment vacuum wavelength, index and geometric distance. The demo checks 800 → 400 nm and 800 + 1200 → 480 nm. The SHG generation-plane diameter is 639.531 µm immediately before and after conversion.
- Rebuilt the independent archive and verified the host digest. 71 tests passed including linear slab accounting, reference switching, surface generation, manual mode, residual transmission, missing inputs, invalid depth and lens motion. Strict layout validation found zero issues for nine components and seven connections.
- Normal-incidence single-layer approximation only. No phase matching, efficiency, walk-off or noncollinear overlap calculation. P4 remains pending review.

## 2026-12-16 · Beam Propagation 0.4.0 · Automatic propagation

- [Acceptance guide](docs/beam-propagation-plan.md) · [No-path example](regression/fixtures/AutomaticBeams.opticraft) · [Simultaneous branches](docs/auto-beams.png)
- Schematic Properties stores numeric source and lens settings on each component. Existing path values are imported when consistent. Conflicts prompt review. The new optional component field requires an updated reader.
- Beam Simulation is a checkable action. The feature walks directed connections from every source, resolves cube exits, draws each reachable edge once, and reports local failures in Beam Profile. Profile and Maintenance selectors inspect computed branches without changing propagation.
- Rebuilt the independent archive and host trust record. 66 offscreen tests passed. The sample has six components, five edges, no named paths and zero layout issues. The original P2 example was left untouched. The telescope regression explicitly sets a 200 mm separation.
- Remaining limits include planar circular Gaussian beams, idealized zero-thickness inline elements, no coherent merging, no closed cavities and no nonlinear conversion. P3 remains pending.

## 2026-12-16 · Beam Propagation P2 · Superseded by automatic propagation

- Moved the propagation engine, overlays, profile, simulation and probe dialogs, build script and optical tests into [BeamPropagationDevelop](dlc/BeamPropagationDevelop/README.md). The host retains preferences, the manager, verification and workspace integration.
- Shipped [BeamPropagation.opticraft-dlc](dlc/BeamPropagation.opticraft-dlc) v0.3.0. Previous registration alone no longer enables code. Install and enable once. The host checks the archive against its trusted SHA-256 record before loading it.
- [P2 sample](Test/BeamBranches_P2.opticraft) · [Lens comparison](docs/beam-profile-p2.png) · [Probe editor](docs/probes-p2.png). One active route at a time, explicit reflected/transmitted edges, independent named probes, actual-distance profiles and a saved-lens comparison. P1 single probes remain readable.
- 63 offscreen tests passed. Verified the two-lens complex q transform, routing between identical endpoints, missing-edge errors, probe editing, uninstall, project round trips and rejection of altered packages. An isolated copy of app/ opened a project without any DLC, installed and ran the release without development sources, then removed it. Strict layout inspection found zero issues.
- P3 pending review. No power division, substrate propagation or nonlinear conversion yet.

## 2026-12-16 · Beam Propagation P1 · Superseded by P2

- [Plan](docs/beam-propagation-plan.md) · [DLC list](docs/dlc-list-p1.png) · [Simulation](docs/simulation-p1.png) · [Layout](docs/beam-focus-p1.png) · [Probe](docs/probe-p1.png)
- Incorporated P0 feedback. Manage DLCs now uses one table with Model and Feature types and shared controls. Local registration v0.1.0 is recognized by v0.2.0.
- Layout → Beam Simulation runs one named, directed path in air. The circular Gaussian q model supports signed thin lenses, flat mirrors, a waist position relative to the starting plane, and optional diametral clear-aperture margins. Missing links, ambiguous exits, wavelength changes and unsupported intermediate elements stop the simulation with an explanation.
- The overlay follows placement edits. Auto targets roughly 18 pixels at the widest diameter on the active path. The display factor is copied into SVG/PNG exports. Maintenance supports one named probe per path, positioned at a segment end or at a fixed offset from its start. Saving stores settings and probes under `feature_extensions.beam-propagation.paths`. The running state resets when a project opens.
- Verified 60 offscreen tests including the actual default lens, focal plane, negative lens, fold, scaling, SVG, out-of-range probe, undo and save/reopen. The [acceptance project](Test/BeamFocus_P1.opticraft) passed the strict layout check with zero table issues. The beam entry is a virtual origin, so its direction follows the first segment.
- P2 is pending user review. Branch propagation, multiple probes on one path and the profile plot remain out of scope for P1.

## 2026-12-16 · Beam Propagation P0 · Reviewed, list revision delivered in P1

- [Plan](docs/beam-propagation-plan.md) · [Preferences preview](docs/beam-preferences-p0.png)
- Settings → Manage DLCs registers the bundled feature manifest locally. Install leaves it disabled. Enable, Disable and Remove are independent of the component catalog. No external scripts are loaded.
- Settings → Preferences → Display previews six scale choices. Apply and OK persist to `preferences.ini` next to the catalog. Cancel discards changes since the last Apply. Auto uses the sample viewport only.
- Optional v3 `feature_extensions` retains beam inputs, probes and unknown feature payloads even when unavailable. Older application builds may discard these fields on save.
- Verified 56 tests with py313 and offscreen Qt, including two new tests in `regression/test_beam_preferences.py`. Used a writable workspace temp directory after Windows denied cleanup under the sandbox temp path.
- Pending manual review of menu placement, feature controls and preview. P1 has not started. Layout still draws centerlines. Propagation and Maintenance probes are pending.

## Scope

Develop and verify features against the [OpticraftStudio design and acceptance standards](docs/README.md). Keep the UI in English, use the fixed light appearance, and launch through `start.cmd` in the existing py313 environment.

The distributable application includes `start.cmd`, `app/`, `assets/` and the OpticraftStudio DLCs. The Windows local application data directory holds `catalog.sqlite3` with CAD source bytes, meshes and alignments. Projects are separate `.opticraft` files at user-selected paths. Test new geometry and DLC changes in an isolated catalog before updating a project.

## Working workflow

| Area | Implemented in OpticraftStudio |
| --- | --- |
| Schematic | Place shared optical symbols from searchable groups. Set optical parameters and choose or enter a model in the fixed inspector. Draw directed links through optical anchors and insert symbols on the optical path. Snap symbol centers to 25.4 mm or 12.7 mm, or move freely. Navigate with the overview and export as PNG or SVG. |
| Layout | Reuse the schematic component IDs and beam links. Arrange unplaced parts on the 25 mm grid using schematic positions and CAD envelopes. Edit placements in millimeters and show aligned CAD footprints and optical endpoints in Layout and Maintenance. |
| Beam paths | Record and reorder named component visits, including repeat visits. Compare millimeter lengths against a saved reference. Use CAD optical points projected into the board plane and fall back to mounting points. |
| 3D and CAD | Assign a catalog model from Layout or Schematic and import STEP/STP, STL and PLY with model-frame alignment and optical point. Focus individual meshes in 3D and inspect CAD coverage. Export the current 3D camera view as a 2× PNG. |
| Inventory | Browse categories, specifications and models in a two-panel Component Library. Install DLCs into the local catalog. View specifications, typed model assignments, 2D, 3D and interfaces. Derive parts list and CSV quantities from schematic instances. |
| Maintenance | Read-only layout, component search / selection, named measurement points, append-only average power and pulse energy history. |
| Persistence | Project records open independently of the global catalog. CAD geometry resolves through the local catalog by brand and part number. Missing geometry falls back to a visible proxy. |

## Current development plan

See the [roadmap and architecture review](docs/roadmap.md) and [baseline cleanup inventory](docs/baseline-cleanup.md). The workflow table above and dated entries below are historical checkpoints. The current operating instructions are in the [user guide](docs/user-guide.md).

## Verification targets

- Run with start.cmd and an isolated catalog during automated checks. Exercise the normal UI entry points and reopen saved projects.
- Keep version 1 and version 2 project files readable. Keep catalogs created before CAD support readable.
- For 3D, test valid imported geometry and a missing-asset proxy in the same project. Verify a PNG with real pixels and confirm the source CAD remains available in the catalog. A STEP import does not infer the exact mounting or optical axes. Users can preview and set those coordinates.

## Initial development pass — 2026-12-08, Asia/Shanghai

- The actual local 1mmCuvette.STEP (312 triangles) and CVBGmodule.STEP (146,770 triangles) were read and the resulting VTK meshes round-tripped. Neither file was copied into the deliverable.
- Verified the CAD import worker, brand/model association, raw source retention, alignment save/reopen and detection of an existing catalog requiring the schema upgrade.
- Verified a nonblank 2× PNG from the VTK offscreen renderer, a CAD mesh and a proxy in one preview model, and CSV quantities from the live schematic. Interactive orbit still needs a check on a visible native Windows desktop.
- Verified real Qt mouse drag events, grid snapping and an unchanged placement when attempting the same drag in Maintenance.

## 2D board labels and CAD footprints — 2026-12-08, Asia/Shanghai

- Layout and Maintenance display numbered labels for placed schematic instances. Imported CAD footprints show the convex top-view envelope at the stored mounting anchor and yaw. Models without a usable footprint display a circular marker. The displayed envelope can cover recesses and gaps in the model.
- Ran Windows `start.cmd` in the existing py313 environment with an isolated catalog and offscreen Qt. Imported the reference `1mmCuvette.STEP` and compared its board footprint bounds against the 3D placement transform at 0 and 90 degrees. Verified alignment refresh, label selection, 25 mm snap dragging, the missing-CAD marker and read-only Maintenance.
- Saved and reopened a version 2 project with a beam, recorded measurement and mixed CAD availability. Opened a version 1 fixture and checked that the parts list still included the unplaced schematic instance. The sandbox temporary directory rejected Qt's atomic save, so the save/reopen test used a disposable project file in the writable workspace.
- Native visual inspection of dense labels and interactive 3D orbit remain pending.

## Reference JSON import and standalone runtime — 2026-12-08, Asia/Shanghai

- Added a Project menu import with a review dialog. The converter reads only the selected file. It joins physical placements to schematic instances via source IDs and generates schematic instances for board-only records. It keeps explicit part numbers without assigning a brand and reports converted, merged and omitted fields. Board Y changes from a top-left origin to a bottom-left origin, with stored physical yaw preserved as an equivalent angle. Schematic cards use approximate spacing to keep labels readable.
- Read ten unchanged reference project JSON files, including the 54-component Dy1-lowpower and 93-component AOM5-FC8 examples. Verified placement counts, coordinates, directed beam counts and duplicate link merging. The files were read as development fixtures.
- Ran Windows `start.cmd` with an isolated catalog from a temporary runtime containing `start.cmd` and `app/` without the reference directory. Exercised the menu, preview cancellation, invalid version rejection, safe Save As, and reload after removing the synthetic source JSON. Imported a generated STL into the standalone catalog and verified its 2D footprint and inclusion in the 3D scene after removing the STL.
- The importer leaves reference hole patterns, measurement/logbook data, named paths and experiment fields in the source and reports the corresponding omitted fields when present.

## Named beam path comparison — 2026-12-08, Asia/Shanghai

- Added a modeless Beam Paths window in Layout. Paths accept board clicks or explicit component visits, preserve repeated visits, and save the visit order and comparison reference in the project. Totals use straight segments in the board plane and update as placements or CAD alignments change. Missing directed links leave distances available with a warning. Missing placements and deleted components make the total unavailable until the path can be repaired.
- Ran Windows `start.cmd` in py313 with an isolated catalog and offscreen Qt. Tested actual board clicks, including a mount overlapped by a neighboring label, and verified create, rename, reorder, repeat and remove. A synthetic CAD alignment and mounting points gave hand-calculated totals of 100 and 70 mm and a signed difference of −30 mm. Rotating and unplacing components updated the results. Verified version 2 save/reopen with paths and a reference, opening older version 1 and 2 files without paths, and reopening a path with a deleted component.
- Annotated 2D layout export and measurement log CSV remain pending. Native 3D orbit still needs interactive verification.

## Schematic editing workflow

- Added canvas placement with a preview, automatic component designators and standalone optical symbols. Component properties include annotations and a catalog selector. Symbol rotation is independent of board yaw. The parts list continues to group schematic instances by model or specification.
- Added chained and branching connections, live beam preview, new-beam wavelength, editable endpoints and direction reversal. Clicking a beam during placement splits it as one edit. It preserves the source beam ID on the first segment and carries name and wavelength to both. For tight gaps the editor offsets the inserted card to keep both segments visible.
- Added group drag, grid snapping, keyboard nudge, pan, zoom, fit, cut/copy/paste, duplication, and schematic undo and redo. Undo restores deleted placements within the current board limits and preserves independent board edits, beam path visits and measurement history. Optional annotations use an extension in version 2 project files.
- Added complete-drawing PNG and SVG export. Ran Windows `start.cmd` in py313 with an isolated catalog. Verified canvas workflows, project save/reopen, Parts List, both image formats, and rollback after a deletion. Exercised clipboard editing in offscreen Qt. Also tested the drawing workflow with the native Windows Qt platform from a standalone copy containing only `start.cmd` and `app/`. Verified schematic serialization with ten unchanged reference project files and version 1 and 2 projects without annotations.
- Next is annotated 2D layout export, followed by measurement log CSV.

## Physical CAD assignment and initial placement

- Added a CAD Model action in Layout and the schematic component editor. A component can be assigned an existing exact catalog model or a registered brand and part number. The existing CAD import dialog handles source storage and alignment. Catalog model choices indicate whether a file is attached.
- Added CAD Coverage and component focus to 3D Preview. Records with a usable CAD mesh render their geometry. Items without a usable mesh show a wireframe placeholder and a reason. The 2D and 3D views use the same aligned CAD optical point for beam endpoints.
- Arrange from Schematic places unplaced components on the 25 mm grid, anchored by current placements when present. It checks board bounds and rotated CAD envelopes when looking for space. New placements start at zero yaw and can be refined in Layout.
- Ran `start.cmd` in the Windows py313 environment from a standalone copy with an isolated catalog. Imported a generated, asymmetric STEP through the CAD dialog and assigned it to two components. Verified world-coordinate endpoints and footprint clearance, a fixed 90-degree placement, two actual 3D meshes and one placeholder, camera focus, coverage, and project save/reopen after removing the source file. The demo catalog starts without vendor meshes. Actual lab components require the matching CAD in the independent catalog.
- Next is annotated 2D layout export, followed by measurement log CSV.

## Independent bundled assets

- Added `assets/components/<category>/<model>/` for original CAD, a preview mesh and a model-specific top view. `assets/catalog.json` binds the part identity and alignment to those files and to a reusable SVG in `assets/schematic/`.
- Copied the authorized 1 mm cuvette and CVBG STEP files and verified the original and copied checksums. Generated 312- and 146,770-triangle meshes and aligned top-view line drawings from the copied files. The independent runtime reads the packaged assets and the local catalog.
- Normal startup registers the bundled models and fills missing CAD. Existing saved CAD and alignment take precedence. Layout can display each bundled top-view drawing with the same mount and yaw as the 3D model. The schematic continues to support a shared symbol for multiple physical models.
- Verified ordinary `start.cmd` startup in a standalone Windows copy containing `app/`, `assets/` and the launcher. Selected the bundled models by their catalog entry, arranged both, checked the rotated 2D drawing and both actual 3D meshes, reopened the project, and confirmed a custom CAD alignment survived repeated catalog initialization.

## Schematic workspace and asset migration

- Added the top workspace toolbar and Layout menu. The Schematic workspace has a searchable component palette with collapsible icon-and-name groups, a central drawing with an interactive overview, and a fixed Properties inspector for components and beams. Exact part-number searches prioritize the matching model.
- Component rows support native Qt drag and drop. Dropping a catalog part on a beam or Shift-dragging an existing component onto another beam splits the link in one undoable edit. The first segment keeps the original ID and both keep the name and wavelength. A component's + handle starts a directed beam. The toolbar Beam tool still chains links across several endpoints.
- Copied 68 CAD and mesh files, 16 PNGs and their accompanying metadata and license into `assets/`. Exported 35 layout SVGs and 19 schematic SVGs. Registered 42 physical models with aligned top views and meshes. `assets/reference/inventory.json` records the 88 original file hashes and both sets of drawings.
- Exercised Windows `start.cmd` with the py313 environment and isolated catalogs. Verified category expansion, search across model changes, drop and cancel, component and beam validation, direct and chained beam gestures, both split operations and undo/redo. Verified the overview, the schematic-derived parts list, Layout and Maintenance, PNG/SVG export, project save/reopen, and the sidebar layout at 850×540.
- Ran a standalone copy with the launcher, `app/` and `assets/`. Checked all 88 original hashes and 54 migrated SVGs, decoded all 42 meshes, and opened a version 1 project. Arranged KM100, SR475, CVBGmodule and 1mmCuvette on Layout, opened their four real mesh actors in native 3D Preview, focused a component, rotated the camera with a mouse drag, switched views and exported a nonblank 3D PNG. Repeated catalog initialization preserved a custom pose.
- Next is annotated 2D layout export, followed by measurement log CSV. Hardware mounting points estimated from mesh bounds still need physical calibration.

## Symbol-first schematic

- The palette contains shared symbols grouped by optical role. PBS, HWP, QWP, Beam Entry, Beam Dump, Cuvette, Nonlinear Crystal and CVBG have dedicated drawings. A new symbol starts with an unassigned model. The right inspector applies type-specific parameters and catalog bindings while retaining the selected drawing. Its Apply button stays available when the fields scroll.
- Replaced component cards with rotated glyphs and instance labels. Directed beams use the lens center, mirror interaction point, source exit, detector face or other matching optical anchor. Arrowheads indicate propagation along the trace. Labels move around intersecting incident beams, and inserted symbols follow the beam trace.
- Added 25.4 mm, 12.7 mm and Free schematic snap modes. Placement and dragging snap the symbol center, with an Alt override. Arrow keys use the selected spacing. The status bar shows the selected symbol's schematic position.
- Reduced the starter catalog to 1mmCuvette and CVBGmodule. Archived 40 model bundles and companion drawings outside the release paths. Previously saved CAD can still resolve from the local catalog, and unchanged archived models are omitted from new assignments. The installation copy uses the two starter models and shared glyphs.
- Verified through Windows `start.cmd` and Python 3.13 on a standalone copy with an isolated catalog. Tested all three snap modes, Alt override, lens parameter validation and registration, bundled cuvette assignment, direct and chained beams, rotated detector ports, wave-plate insertion, undo/redo, overview position after zoom and resize, PNG/SVG export and save/reopen. Verified version 1 coordinates, legacy CAD resolution, custom CAD metadata and all 88 copied source hashes.
- Next is a dense lab schematic with several parallel branches to check visual legibility and calibrate the model list to the experiment.

## Translation stage and procurement list

- Doubled the translation stage glyph's drawing scale and updated its rotated hit area and label placement. Its optical center stays aligned with the symbol placement. The stage draws below the optics and beams it can support.
- Added an editable Model field beside Label and Symbol. Catalog choices preserve brand and CAD bindings. Manually entered model text uses the existing project model fields. A unique matching part number for the selected symbol type can resolve to its catalog entry.
- The Parts List has expandable categories based on schematic symbol type, with quantities for each model and brand. It locates category or model instances in the schematic and tracks undo and redo. CSV exports category, model, brand and quantity. Unassigned model cells export blank.
- Exercised Windows `start.cmd` from a standalone copy with an isolated catalog. Checked stage scaling, rotation, hit testing and rendering across a beam. Verified keyboard model entry, selection of bundled CAD, category counts, live updates, CSV, PNG/SVG, project save/reopen and version 1 component grouping.
- Next is to check overlapping mounts and dense labels in a representative lab schematic and add confirmed physical models individually.

## Component Library and first DLC pilot

- Aligned the Model dropdown and the CAD catalog picker with the selected symbol. Optical mirrors omit mount-only records. Symbol changes refresh the available models. An older component can show its saved model with a type-check message if that model falls outside its current symbol type.
- Wrote the component library design for the two-panel browser, explicit type IDs, model records, project revisions, asset packs and separate optic and mount slots. The design and preview workflow are in `docs/component-library.md`.
- Built the local Thorlabs mirror pilot in `dlc/thorlabs-mirror-pilot.opticraft-dlc`. It contains a dimension-based PF10-03-P01 mirror preview and a KM100 mesh derived from the locally archived CAD. The pilot tool verifies the manifest, API, hashes, preview geometry and SVGs before staging a separate catalog. It preserves an existing database at the requested output path.
- Ran native Windows `start.cmd` with the staged catalog and a standalone copy of the launcher, application and core assets. Verified strict model filtering, manual entry, existing project bindings, aligned 2D footprints and two mesh actors in 3D Preview. Also checked incompatible versions and changed asset bytes.
- Next is the two-panel Component Library backed by explicit type IDs and application-managed pack versions. Calibrate the mirror seating plane before implementing the first assembled mirror instance.

## WHFGroup DLC and Component Library installation

- Built `dlc/WHFGroup.opticraft-dlc` 0.1.0 with the original STEP files, aligned top views and meshes for CVBGmodule and 1mmCuvette. Both retain their Lab Custom identities. Their original files remain in the development archive. A fresh core catalog contains shared symbols and awaits optional model packs.
- Added a two-panel Component Library with a category tree, specification and model selection, Details, 2D, lazy 3D, Interfaces, and an installed-pack list. Component type IDs control schematic and CAD model pickers. The v2 catalog gained additive tables for package metadata and top views.
- Both the application installer and the preview tool validate pack data before a transaction. Identical installations are idempotent. Existing CAD and custom alignment take precedence, and conflicting model revisions roll back the new pack.
- Ran native Windows `start.cmd` with only the core runtime and an isolated catalog. Verified both DLCs install through the UI, type filters, details, both WHFGroup top view renderers and 3D meshes, Layout drawing reuse, version 1 project display, save/reopen, and preservation of an existing custom alignment. Verified an intentionally conflicting pack left no partial models.
- Next is the first calibrated mirror assembly with optic and mount slots. Project-level revision selection and DLC removal are separate follow-up work.

## Mirror optic and mount assembly

- Added separate Optic and Mount selections to the Mirror inspector. The mount may come from the typed catalog or be entered manually. Known fit conflicts are reported before applying the edit. Existing mirrors keep their single-model assignments.
- Added the optional mirror mount records to project v2 and the schematic clipboard. A mirror keeps the same ID, beam connections and placement while its mount changes. The parts list and CSV count both purchases under their respective categories and locate the same schematic instance.
- Upgraded the Thorlabs pilot to 0.2.0 using the KM100 seating annulus in the local CAD mesh. A compatible reinstall can complete this interface while retaining custom CAD alignment. The PF10-03-P01 optic uses its nominal cylinder. The calibration is based on CAD and awaits a physical fit check.
- Used the assembly's shared transform for the two board outlines, combined placement bounds, individual 3D bodies, mirror surface beam endpoints and path lengths. Maintenance can find an assembly by mount model. A missing DLC leaves the schematic and procurement records usable.
- Verified native Windows `start.cmd` and Python 3.13 from a standalone copy with isolated databases. Exercised the DLC installer and 0.1.0 upgrade, size mismatch, manual models, clear/undo and copy, both quantities in CSV, 90-degree board yaw, mating-face coincidence, 2D and 3D models, 3D PNG export, beam path distance, Maintenance search, save/reopen, and v1 and missing-DLC compatibility. Also tested rollback on an incompatible interface change and a replacement CAD file with a different checksum.
- Next is saving stable library part IDs and revisions for both slots so projects can choose when to adopt later model revisions.

## Project model revisions

- Stored stable DLC part IDs and revisions for the normal model and the mirror mount in project v2 and clipboard data. The inspector can switch each slot explicitly. New assignments use the highest installed revision. Old brand and SKU assignments resolve their existing catalog entry.
- Added parallel revisions to the SQLite catalog without rewriting existing CAD. The same SKU can use different meshes, alignments and interfaces in one project. Catalog previews and edits use the visible revision. A missing pinned revision is reported and the project retains its schematic and parts list.
- Verified native Windows `start.cmd` on an existing v2 catalog copy. Installed synthetic revisions of both Thorlabs test models, compared 2D and 3D geometry and path endpoints, checked incompatible fit, local CAD edits, undo, clipboard and save/reopen. Verified conflict rollback and missing-revision behavior.

## Component Library categories

- Added a fixed category tree using the schematic optical groups, with Optomechanics and Unclassified. The tree is present on an empty catalog. DLC model type IDs place parts directly in the tree, and an optional category hint preserves the publisher's label.
- Added library category edits that retain the original DLC type and can be reset to it. Category Settings adjusts built-in icons in the library and schematic palette. Support parts such as mirror and lens mounts are available from Optomechanics. The existing translation stage has its own schematic symbol.
- Verified native Windows `start.cmd` from an independent copy. Checked the empty category tree, both shipped DLCs, group and leaf filters, importing and reclassifying an unknown category, model picker role updates, icon changes and persistence. Opened the existing test project read-only.
- Next is a standalone DLC editor for batch category changes, package validation and exporting a new DLC file.

## Standalone DLC editor

- Added `start_dlc_editor.cmd` and a light PySide6 editor for existing archives and draft folders. It supports category filtering and batch assignment, per-model identity and asset paths, explicit SHA-256 refresh, validation and export to a new file.
- Shared the pack validator between the editor and installer. Export of edited releases can advance individual model revisions. A new release can change a model's declared category while projects resolve the selected revision's category and geometry.
- Ran the Windows editor entry point and normal `start.cmd` from an independent copy. Exercised archive and folder editing, version checks, checksum failure and correction, separate output, and installation of both old and edited releases into the same catalog. Opened the test project from a read-only copy.
- Documented the package layout, fields, aligned geometry, revisions, validation and source code in `docs/dlc-authoring.md`. Built and installed the guide's sample package, and ran its STEP conversion and SVG generation example.
- Next is authoring new models from raw CAD directly in the editor, including a preview and editable alignment.

## Project skills for DLC authoring

- Added the project skill index and an agent entry point for preparing, updating and validating DLC packages.
- Added a skill helper that builds a pack from CAD in a draft folder using the existing mesh, SVG and pack validation code. Models with provisional alignment carry a provenance flag.
- Verified a two-model STEP and STL package in Windows Python 3.13. Checked the original CAD, generated previews, provisional marker, preview catalog installation and protection of an existing output file.

## DLC management and the built-in model package

- Added Manage DLCs with installed releases and persistent package-level enable, disable and removal. Removal detaches distributed CAD assets that match the published copy and retains local CAD edits, project references and release provenance.
- Reserved the built-in package ID and startup path. The built-in package supports installation, version selection and replacement, with removal blocked. The current release controls new selections. Installed older revisions remain available for project bindings.
- Projects now record the package and version of their model dependencies. Opening a project reports missing or disabled sources, including revised models and mounts. Legacy files use the catalog's source history when available.
- Verified Windows startup and the native manager with two built-in test releases and WHFGroup. Checked version replacement and rollback, enable and disable, removal and restore, retained user alignment and a reopened project that displayed the missing package and version. Also verified migration of an existing catalog, a removal and reinstall across multiple releases, and portable reporting for mirror optics and mounts.
- Next is producing the default model assets in the reserved built-in DLC slot.

## Schematic beam-driven orientation

- Added a default-on **Auto Orient** checkbox to each component's **Properties**. Clearing it enables manual symbol rotation. The `R` shortcut also disables automatic orientation on the selected components. Project files and copied components retain their individual settings. Legacy projects open at their saved angles.
- Beam connection, insertion, endpoint edits and connected moves orient the affected schematic symbols in the same undo step. Inline optics align to the beam axis, mirrors use the incident and reflected segments, and splitter diagonals follow the reflected branch. The setting controls schematic rotation.
- Verified native Windows `start.cmd` with Python 3.13 in an independent copy. Exercised dragging the beam handle, chaining connections with `B`, mirror and PBS orientation, moving and inserting optics, independent settings, undo and redo, copy and duplication, and saving and reopening. Read the existing test project and verified its stored angles and parts list.
- Next is testing schematic-to-layout placement and model matching with the default model pack.

## Purchase parts and optic assemblies

- Added separate purchase and CAD assignments in schematic properties. Catalog purchase entries can be saved, edited and removed from the drawing or Component Library. Projects retain purchase snapshots and previously assigned local CAD on catalog edits or removal.
- Parts List and CSV distinguish variants by brand, part number, coating and parameters, including variants sharing one CAD revision. The schematic instance remains the source of quantities. Removed Clear Aperture and migrate the obsolete field on project load.
- Lens, half-wave plate and quarter-wave plate now have optic and mount slots. Lens mounts and rotation mounts have their own catalog types. Calibrated assemblies use shared transforms across the 2D board, 3D preview and optical points. The existing mirror mount and revision records remain readable.
- Verified native Windows `start.cmd` with an isolated catalog, the Thorlabs mirror pilot and test lens and wave plate assemblies. Checked shared CAD for gold, silver and HR entries, catalog create/edit/delete, quantities and CSV, typed mount selection, 2D and 3D rendering, clipboard, legacy file loading and project save/reopen.
- Next is validating the default DLC release against lens and wave plate seating interfaces and the schematic-to-layout workflow.

## Automatic component property commits

- Removed the Apply Component button. Text and numeric edits commit on Enter or focus loss. Multiline notes commit on leaving the editor. Selectors, checkboxes and accepted purchase or CAD dialogs apply each edit to the schematic history.
- Kept label, parameter and assembly validation in the editor. Save and project close checks first submit text or rotation edits still in focus.
- Verified native Windows `start.cmd` and Python 3.13 with the existing test project and an isolated catalog. Exercised text, notes, numeric validation, CAD and mount revisions, purchase dialogs, rotation, undo and redo, and saving and reopening with an edit still focused.
- Next is verifying schematic-to-layout assembly with the default DLC release.

## Grouped schematic properties and library CAD editing

- Added a component summary, a primary optic or part group, a mount group, and a schematic group. The default view shows purchase details, applicable optical parameters and Auto Orient. CAD details, mount details and notes expand on demand. Revision status stays visible in the collapsed summary.
- The Component Library is the entry point for CAD registration, import and alignment. The import action targets the model and revision selected in the library details. Schematic and Layout select saved library models for project instances.
- Verified native Windows `start.cmd` with a read-only legacy project and an isolated catalog. Checked the compact mirror and wave plate panels, grouped purchase and parameter editing, revision changes, undo and redo, and project save/reopen. Registered a local model in the library, imported an STL, assigned it in the schematic and tested alignment changes to one of two installed revisions.
- Next is consolidating the optical specification fields shared by the inspector and catalog.

## DLC-owned models and artwork

- The schematic palette lists component types backed by enabled DLC geometry. Click and drag placement save the selected model revision. Schematic and Layout select installed DLC models, including mount options. Built-in defaults use the same package path at startup. The application supplies shared symbols and beam graphics.
- Component Library browses and installs DLCs, previews their artwork and manages local purchasing records. DLC Editor creates and removes models, imports and aligns CAD, generates VTP and SVG, attaches top views and thumbnails, and edits assembly metadata. Package export keeps source files intact.
- Each active release controls new choices. Already saved instances can resolve older enabled revisions. Missing-package projects retain their schematic, measurements and procurement data.
- Verified Windows `start_dlc_editor.cmd` and `start.cmd` with isolated catalogs. Created and updated a test default pack, imported STL, generated VTP and SVG, attached artwork, removed a model, and loaded both revisions. Verified empty and disabled DLC filters, click and drag placement, 2D and 3D rendering without placeholders for the test placements, a saved project's dependencies, and the read-only legacy project. Converted a WHFGroup STEP file, and installed the test release with the preview CLI.
- Next is verifying the authored default package and calibrated mount interfaces with the new placement workflow.

## DLC categories and read-only Component Library

- Component Library now browses and previews models from the active release of each enabled DLC. Legacy specifications and local purchasing models leave the browser and new model selectors. Existing project links and purchase snapshots remain readable. Purchase details can be entered per instance or copied from a DLC model.
- DLC Editor and the application share the category registry and validation. Each release can define reusable named categories in `manifest.json`. Models select them through `category_id` and retain a separate `type_id` for schematic and assembly behavior. Package categories can be defined, renamed and assigned in the editor, including batch changes. An unknown type can be browsed and previewed in its published category. An unknown type without a custom category appears under Unclassified.
- Settings → Manage DLCs handles installation and release selection. Library Details show the package version and model revision. Preview Revision appears when multiple revisions are available. Renaming a category definition requires a new release, and assignments saved in projects keep their model revisions.
- Verified Windows Python 3.13.18 with `start.cmd` and `start_dlc_editor.cmd` using isolated catalogs. Tested the 15 default models, read-only browsing, new categories, fallback classification, 2D and 3D preview, artwork, purchase and CAD selection, package enable and disable, category rename, release rollback and saved revision resolution. The preview CLI installed a custom-category release and the existing WHFGroup package. The bundled DLC and TestSetup project checksums match their pre-test values.
- Verified the empty startup without the reference folder. The schematic shortcut opened Manage DLCs for install, removal and reinstall. The updated palette appeared after closing the manager, and the application exited normally.
- Next is validating the remaining default-pack optic and mount combinations on the Layout board.

## One current DLC package and same-name models

- Removed model revision and package version controls from Component Library, Schematic properties, CAD assignment, DLC requirements, Manage DLCs and the DLC Editor. Installing the same package ID replaces its current contents. The built-in package remains protected from removal.
- Scoped model IDs and manufacturer SKUs to a DLC. Library, CAD and purchase selectors append the DLC name when labels collide across packages. New project bindings store the DLC and model IDs. The catalog preserves old references and their stored geometry for project compatibility.
- Verified Windows Python 3.13.18 through `start.cmd` and `start_dlc_editor.cmd`. Migrated a v2 catalog and reopened legacy and current projects. Two packages with the same names, SKUs and part IDs kept separate optic and mount assignments, geometry and 2D and 3D previews. Reimported a changed package, tested restart, checked an older SKU-only project with its saved package source, and exercised disable, removal and reinstall. The preview CLI installed WHFGroup in an isolated catalog.
- Next is checking the remaining default lens and wave-plate assemblies in Layout.

## DLC geometry, component types and project purchase fields

- DLC models use their package and model IDs for CAD binding. The Library and DLC Editor show model names, geometry, assembly data and component types. Legacy brand and SKU metadata remains available for recovering old CAD links.
- Added package-owned component types that reuse the symbol and assembly role of a base type. The schematic palette, project snapshots and Parts List use the new type name. WHFGroup now defines Cuvette and CVBG Module in its manifest. The existing model IDs, CAD, previews and alignment are preserved.
- Properties provide inline Brand, Part Number and free-text Parameters for the optic and mount. Model selection preserves these project fields. The schematic and image export display the optic parameter text. The Parts List groups by category, brand and part number and retains the parameter text. Old typed parameters and coating entries migrate into the free-text field.
- Verified Windows Python 3.13.18 through `start.cmd` and `start_dlc_editor.cmd` with isolated data. Checked default-only placement, shared CAD with different purchases, grouped Parts List and CSV, SVG parameter labels, CAD replacement, a separately purchased mount, custom types, 2D and 3D previews, project reopen and missing-DLC handling. Tested type creation, assignment, validation, export and editor close. Installed the two WHFGroup types and the brand-free editor export with the preview CLI. Verified old WHFGroup CAD links after installing the updated package.
- Next is confirming the default lens and wave-plate mount combinations in Layout.

## Changing the component type of a placed schematic instance

- Properties now lists installed DLC types individually alongside the standard types. Types that share a schematic symbol remain distinct, and duplicate names carry a DLC suffix. A type change records the selected package and type on the existing instance. A CAD-only change keeps that type and the project's brand, part number and parameters.
- Verified Windows Python 3.13 through `start.cmd` with an isolated catalog. Checked default-only purchase entry and grouping, two Cuvette types sharing a symbol, switching between packages, matching and swapping CAD, undo and redo, reopening, and the saved type fallback when its source DLC is disabled. Opened TestSetup read-only.
- Further Layout and 3D work will follow its separate plan.

## Schematic beam labels and Parts List part numbers

- The Schematic and PNG and SVG exports display optional beam names. Wavelength remains editable in Properties and controls the beam style.
- Parts List shows the project's part numbers in a dedicated column. The dialog and CSV count optics and mounts by category, brand and part number and retain distinct parameter descriptions.
- Verified Windows Python 3.13 through start.cmd with an isolated catalog. Opened TestSetup read-only, edited a beam wavelength, checked named and unnamed beams, exported PNG and SVG, and verified optic and mount quantities, CSV, and project save and reopen.
- Next is reviewing the next lab schematic with populated purchasing details for further Parts List adjustments.

## Layout 3D preview lifecycle

- Reproduced the first-open flash on Windows. The Qt OpenGL widget caused the main window to hide and recreate its native handle within the same application process.
- Moved the VTK widget into a separate top-level preview with the main window as its native owner. The existing 3D Preview button opens the modeless window. Scene updates reuse the renderer and decoded meshes, and the preview keeps its camera when reopened.
- Verified the Windows Qt application startup and the Layout button with TestSetup in an isolated catalog. Checked native window stability, live placement updates, project replacement, camera retention, closing the application with the preview open, and exporting the current view at twice the viewport resolution.

## Layout and 3D development plan

- Rebuilt the true-scale board around persistent component and beam items. The Layout and Maintenance canvases share footprint drawing, labels and beam geometry. Layout adds a staging tray, cancellable drag previews, board and optics fitting, and footprint warnings. Cross-probing uses project instance IDs.
- Kept the VTK preview modeless. Working and Presentation use the same scene and camera. The display material preserves valid VTP face colors and distinguishes available assembly pieces. Presentation adds environment lighting and contact occlusion. Placement changes update actor transforms and incident lines. A model or topology change rebuilds the scene and reuses matching meshes.
- Added a mirror yaw suggestion for calibrated reflecting surfaces. The solver uses the two neighboring optical points and rotates the offset optical point with the mirror. Applying the suggestion uses the existing placement command.
- Verified native Windows editing, popup stability, camera and profile changes, PNG export, CAD placeholders, CVBG offsets at 0° and 90°, and a v1 to v2 project round-trip. The 60-part layout used eight distinct cached meshes and kept its 54 beam objects during placement edits. The [development plan](docs/layout-3d-plan.md) records the acceptance samples and scope.
- Run the reflection geometry regression cases with `D:/Anaconda/envs/py313/python.exe -B -m unittest discover -s regression -v`.

## Optical placement, beam height and ports

- Layout edits store the optical reference. Legacy placements preserve their stored mounting coordinates until edited. Project v3 records placement references, the shared beam height and optical exit roles.
- The table transform keeps the optical point fixed under yaw. A shared beam height elevates the optics and sets the post length at each mounting anchor. The board footprint includes the post base. The 3D scene updates posts and beam endpoints in place when the height changes.
- Existing models continue to use their calibrated interaction points. Optional optical interfaces define input, output, reflected and transmitted contacts. The beam inspector can identify the reflected branch used to aim a mirror with several outgoing beams.
- Verified Windows Layout and the modeless 3D preview with TestSetup. Checked mirror rotation and snap, reflection aiming, clearance feedback, level beams at 50.8 and 68 mm, post placement, legacy height mode and project round-trip.

## Schematic sync and workspace controls

- Initial layout estimates mirror headings before reserving angled footprints, then aims from settled optical points. Explicit reflected branches take priority. Clear forward and folded branches can be distinguished in the schematic geometry.
- Layout starts with 25 mm snap and new projects start at 60 mm beam height. The shared toolbar shows workspace-specific commands. Layout table settings, display and sync live in the toolbar. The right inspector shows the current selection and placement controls.
- Verified Windows sync with both TestSetup mirrors, toolbar changes, rubber-band selection, group movement and cancellation, return to the staging tray, settings validation, 3D preview and save/reopen. Batch placement checks every member before applying changes.

## General tabletop editing and calibrated defaults

- Schematic and Layout now share chronological undo and redo. Group placement, removal from the table, automatic arrangement and table settings each use a single command.
- Table Check lists each overlapping pair, out-of-bounds footprints, unplaced items, incomplete geometry and clearance or port-height issues. The list can locate the components and refreshes after committed edits.
- Default DLC 1.1.0 contains 16 models and adds a generic 1-inch plano-convex lens, lens mount specifications and calibrated optical contacts. WHFGroup 0.1.1 defines the CVBG end-face ports. Fresh installs and upgrades resolved active and legacy model references in isolated catalogs.
- Ran 15 automated tests. Windows testing covered the toolbar, keyboard undo/redo, issue location and refresh, mixed editing order, six models in Component Library, 3D popup lifecycle, cached geometry, live height changes and project save/reopen. [Layout standards](docs/layout-workflow.md)

## Table holes and positioning increments

- The project saves a 25 or 25.4 mm table hole pattern with a datum and edge margin. Layout, Maintenance and 3D use the same hole centers. Changing the pattern refreshes the open 3D view and preserves placed component actors.
- The Layout Snap menu selects the board pitch or an explicit 12.5, 12.7, 25 or 25.4 mm increment. Dragging can snap either the optical point or the mounting datum. With the mount datum and matching pitch selected, dragging considers only holes inside the edge margin. Group movement preserves offsets, and Table Check locates generic post centers away from a hole.
- Ran 18 automated tests and verified the dialog, toolbar menus, drag, nudge, rotated mount, live 3D refresh and project round trip in the native Windows app. The essential Layout controls fit at 850 px.

## Installation dimensions and layout drawings

- The Layout dimension panel captures ordered pairs of table holes, component mounting anchors and optical points. Stored references resolve against the current layout and provide signed X and Y offsets and a planar distance. Capture, removal and positioning work with the shared undo history.
- Project export uses a separate view of the committed layout. SVG records physical millimeters. PNG records the matching density. Both include placed components, hole centers, resolved dimensions and a 100 mm scale bar.
- Ran 22 automated tests and verified picking each reference type, updating a dimension during positioning, undo, project round trip and both export actions with TestSetup in the native Windows app. The test used a separate project copy.

## Layout and Maintenance interaction

- Layout, placement checks, exported drawings and 3D share a single 12.5 mm support rod. The rod extends from the table to the mounting datum.
- Layout commits coordinate edits on Enter or focus loss. Delete and Backspace return selected tabletop components to the staging area. A mirror can track its incident and reflected beams during a drag and after committed layout or schematic edits. The setting and any resulting placements participate in undo and redo. Mount-anchor snapping keeps that anchor on its selected hole.
- Maintenance has independent Components and Details sidebars. The selected component shows its geometry and purchase information, measured values over time grouped by point and quantity, and notes. The project can save standalone notes alongside readings.
- Ran 24 automated tests. Verified native Windows Layout and Maintenance with TestSetup, including the reflection law, drag cancellation, branch edits, both unplace keys, 3D rod dimensions and height updates, mixed measurement units, note-only records, an 850 px window, and project save/reopen. TestSetup was read without editing the original file.

## Beam alignment for inline and splitting optics

- Layout can align lenses, waveplates, apertures, plates and beam-splitter cubes. The solver uses the assembled port directions and the saved placement reference. It follows the inlet when present and reports mismatched or unspecified exits in Table Check.
- The alignment option can be cleared to edit yaw manually. Live previews, history, schematic edits and 3D updates share the mirror-tracking workflow. Project files retain their existing mirror settings and save the additional alignment preferences.
- Ran 27 automated tests. A native Windows check with the default library verified a lens in its XY mount, a waveplate, both calibrated PBS exits, drag and cancellation, manual yaw, Table Check, live 3D and save/reopen. Repeated the previous mirror and Maintenance regression on TestSetup.

## Laser glow and brushed aluminum

- The 3D beam combines a narrow bright core with a soft wavelength-colored halo anchored to the same endpoints. Working uses a narrower halo and Presentation uses a wider one. Placement edits update the existing actors.
- The table uses a brushed top, beveled edges and shaded hole rims. Presentation adds anisotropic reflection and a normal map. Edge holes and dense arrays retain their positions using point markers.
- Ran 27 automated tests. The native Windows preview verified both profiles, the visible contribution from the halo, beam movement and actor reuse, hole-grid changes and the 2× PNG export. The exported Presentation image uses TestSetup.

## XR25P/M translation stages

- The built-in DLC (1.9.0+) provides the left- and right-handed CAD variants as separate model IDs. The aligned carriage moves along local +X over 25 mm total travel. The stage base has its own table coordinates and yaw.
- The 2D canvas, layout drawings and 3D preview share the fixed and moving groups from the DLC mesh. Stage positions support the shared undo history and are stored as an optional per-component map in the project layout.
- The runtime and CAD authoring instructions use OpticraftStudio APIs and fixtures. The repository and migration utilities used during early development were moved into the local source archive. [DLC stage standard](docs/dlc-authoring.md#平移台行程)
