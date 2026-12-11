# OpticraftStudio assets

| Path | Role |
| --- | --- |
| `catalog.json` | Historical model index for compatibility with earlier builds and development tools. |
| `../dlc/` | Physical component packages with model metadata, original CAD, meshes, aligned top views and artwork. The default package uses the same format. |
| `schematic/<symbol>.svg` | Reusable schematic symbols. Multiple models can refer to the same symbol ID. |
| `schematic/reference/` | 19 SVGs generated from the reference schematic drawings. |
| `reference/` | Source license, migration inventory, and metadata for resolving earlier bundled model identities. |
| `../asset_archive/catalog-sources/` | Archived source CAD, preview assets and reference Layout SVGs. |

## WHFGroup models and archived drawings

The application supplies drawing symbols and beam graphics. `WHFGroup.opticraft-dlc` defines two lab-specific component types and provides their CAD models.

| Schematic type | Model ID | Base type |
| --- | --- | --- |
| Cuvette | `whfgroup.1mm-cuvette` | `samples.cuvette` |
| CVBG Module | `whfgroup.cvbg-module` | `optics.cvbg_module` |

`reference/inventory.json` records legacy asset origins and SHA-256 checksums. Entries with `storage` set to `archive` resolve under `../asset_archive/catalog-sources/`. The inventory also records the locations of the archived Layout SVGs and shared schematic drawings.

Model top views project the same geometry used for the preview mesh. The SVG view box is in millimeters in the aligned frame, with the mounting point at the origin and SVG Y pointing down. Layout uses an installed drawing when its source and alignment match the catalog record.

Install WHFGroup from **Settings → Manage DLCs → Install DLC**. The enabled package supplies the matching schematic choices. Each new placement records the selected DLC and model ID. Use DLC Editor to author the models and their artwork.

See [Component Library and DLC design](../docs/component-library.md) for the package format and independent preview tool.

