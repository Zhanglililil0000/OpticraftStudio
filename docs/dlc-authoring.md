# OpticraftStudio DLC 开发与打包

首次制作请先阅读[可运行示例和扩展边界](dlc-quickstart.md)。安装版可直接启动 DLC Editor，下文的脚本路径供源码用户使用。

DLC 安装到本机元件库，用于提供绘图和装配模型。项目通过包 ID 和包内模型 ID 读取几何和安装基准。采购品牌、料号和参数在主程序的 **Properties** 中填写。

可让 agent 根据现有 CAD 准备草稿、生成预览并验证安装。入口见 [项目技能索引](../skills/README.md)。

## 用编辑器制作 DLC

在 Windows 中双击根目录的 [start_dlc_editor.cmd](../start_dlc_editor.cmd)，也可从 PowerShell 传入已有包或草稿目录。编辑器和 OpticraftStudio 使用同一个 Python 环境。

```powershell
.\start_dlc_editor.cmd .\dlc\WHFGroup.opticraft-dlc
.\start_dlc_editor.cmd .\my-dlc-draft
```

1. 用 **New DLC** 建立草稿并填写发布者和包 ID。可用 **DLC Name** 指定界面显示名，留空时使用发布者。用 **Open DLC…** 可打开已有包，用 **Open Folder…** 可打开含 `manifest.json` 和 `parts.json` 的目录。
2. 用 **DLC Categories…** 定义浏览分类，用 **DLC Component Types…** 定义新元件类型并选择基础类型。点击 **Add Model**，填写名称和 **Model ID**，选择 **Component Type** 和可选的 **Category**。类别和类型支持批量分配。
3. 点击 **Import / Align CAD…** 导入 STEP、STP、STL 或 PLY，设置 +X、+Z、安装点与光学点。可用 **Estimate Points from Bounds** 给出初值，在 3D 预览核对后勾选 **Alignment checked**。保存时生成 VTP 和对齐 SVG。更换原始几何后，具名装配面标记为待标定，可在 **Geometry / Interfaces…** 更新。
4. 点击 **Choose Top View…** 可选择自绘对齐 SVG，点击 **Choose Thumbnail…** 可添加 PNG、JPEG 或 WebP 缩略图。重新导入 CAD 或调整对齐会生成新的俯视图，之后可再选择自绘图。编辑器把文件和校验值写入导出的包。
5. 用 **Validate** 核对声明、哈希和预览，再用 **Save As…** 写入新的 `.opticraft-dlc`。保留原包 ID，导入时就会更新该 DLC 的当前内容。原始包和 CAD 保留完整。
6. 在主程序的 **Settings → Manage DLCs → Install DLC…** 安装发行包。用 **Component Library** 核对分类、2D、3D、Artwork 和装配接口。启用包后，有 CAD 且支持相应符号的型号会进入草图选型。

## 包结构

`.opticraft-dlc` 是 ZIP 文件。`manifest.json` 和 `parts.json` 采用 UTF-8 编码，放在 ZIP 根目录。路径使用正斜杠和包内相对位置，文件名拼写须与声明一致。以下是推荐的素材目录结构。

| 路径 | 内容 |
| --- | --- |
| `manifest.json` | 包 ID、显示名称、发布者和兼容范围 |
| `parts.json` | 型号数组，每个条目描述一个型号 |
| `geometry/<part_id>/` | 该型号的原始 CAD、VTP、SVG 与可选缩略图 |
| `LICENSE.txt` | 可随包提供的资产使用说明 |

目录名称可自定，程序根据 `assets.*.path` 查找文件。包内路径须唯一，避免仅大小写不同的文件名。编辑器导出当前型号引用的文件和许可证。重新打包已有 ZIP 时保留其他附加文件，被移除型号的专属资产随条目退出新版本。

## 最小可验证示例

以下示例用 WHFGroup 比色皿的几何定义 **Flow Cell** 类型。示例使用独立的包 ID 和模型 ID，可在同一个测试库中与 WHFGroup 一起验证。

将 WHFGroup 包中 `geometry/whfgroup.1mm-cuvette/1/` 的三个文件复制到草稿目录的 `geometry/example.1mm-cuvette/1/`。只调整路径时，下文的 SHA-256 可直接用于核对原始字节。

### manifest.json

```json
{
  "format": "opticraft.component-pack",
  "schema_version": 1,
  "pack_id": "example.cuvette-preview",
  "name": "Example Lab Cuvettes",
  "publisher": "Example Lab",
  "app_api": {
    "min": 1,
    "max_exclusive": 2
  },
  "units": {
    "length": "mm",
    "angle": "deg",
    "wavelength": "nm"
  },
  "categories": {
    "flow-cells": {
      "name": "Flow Cells",
      "group": "Samples and General"
    }
  },
  "component_types": {
    "example.flow-cell": {
      "name": "Flow Cell",
      "base_type": "samples.cuvette"
    }
  }
}
```

| 字段 | 约定 |
| --- | --- |
| `format` | 固定为 `opticraft.component-pack` |
| `schema_version` | 当前包结构版本为整数 `1` |
| `pack_id` | 包的稳定 ID，建议用发布者命名空间加用途 |
| `name` | 可选。库中显示的包名，用于区分不同包的同名型号 |
| `publisher` | 发布者，可以与产品品牌不同。省略包名时用此字段作为显示名 |
| `version` | 可选的旧格式字段 |
| `app_api.min`、`app_api.max_exclusive` | 兼容区间的闭合下限与开放上限。当前应用 API 为 `1` |
| `units` | 长度为 `mm`，角度为 `deg`，波长为 `nm` |
| `categories` | 可选。以包内类别 ID 为键，每项提供显示名称 `name` 和界面分组 `group` |
| `component_types` | 可选。以包内类型 ID 为键，每项提供显示名称 `name` 和基础角色 `base_type` |

### parts.json

```json
[
  {
    "part_id": "example.1mm-cuvette",
    "type_id": "example.flow-cell",
    "category_id": "flow-cells",
    "name": "1 mm Cuvette and Holder",
    "geometry_parameters": {
      "nominal_path_length_mm": 1
    },
    "provenance": {
      "geometry": "WHFGroup DLC geometry used for a local development example"
    },
    "alignment": {
      "anchor": [-0.088, -3.105, -12.36],
      "optical_point": [-0.088, -3.105, 18.14],
      "forward": "+Y",
      "up": "+Z"
    },
    "assets": {
      "source": {
        "path": "geometry/example.1mm-cuvette/1/1mmCuvette.STEP",
        "sha256": "4134eb56964b83995d730e602a10f8a13a88cf7f580695089e80ea9375c328ba"
      },
      "mesh": {
        "path": "geometry/example.1mm-cuvette/1/mesh.vtp",
        "sha256": "2a53ad0208d451d9cffa422bdb3df7587debf8b70f35ff7cbfa9cb36aa86c91b"
      },
      "top_view": {
        "path": "geometry/example.1mm-cuvette/1/top.svg",
        "sha256": "39facc09b0810043ec403aec26d4af9c3e2677ed7e8b42e90f94426dd5ef12eb"
      }
    }
  }
]
```

| 字段 | 含义 |
| --- | --- |
| `part_id` | 型号的稳定 ID，在同一个 DLC 内唯一 |
| `revision` | 可选的旧格式字段 |
| `type_id` | 元件类型 ID，用于草图选型、装配角色和默认库分类 |
| `category_id` | 可选。引用同一清单的 `categories` 条目 |
| `name` | 元件库和 CAD 选型列表的模型名称 |
| `brand_id`、`brand`、`number` | 旧包的兼容字段，用于还原早期项目的模型绑定 |
| `category_hint` | 可选。保留品牌方原始分类，例如 `Kinematic mounts` |
| `geometry_parameters` | 可选。记录尺寸或配合信息，例如 `diameter_mm` |
| `provenance` | 可选对象。记录产品页、CAD 来源、几何处理和适用的使用范围 |
| `interfaces` | 可选对象。记录具名安装或光学接口 |
| `alignment` | 原始坐标到组件坐标的安装基准 |
| `assets` | `source`、`mesh`、`top_view` 及可选 `thumbnail` 的包内路径与 SHA-256 |

## 分类和草图角色

`category_id` 决定库中的浏览位置。`type_id` 可引用包内 `component_types`，也可直接引用 [library_types.py](../app/library_types.py) 的基础类型。自定义类型拥有独立的名称，并复用基础类型的符号和装配角色。省略 `category_id` 时，程序按类型归入默认类别。

自定义类型 ID 在当前 DLC 内有效，使用小写英文字母、数字和分隔符。一个类型可供多个模型使用。WHFGroup 在包内定义了 **CVBG Module** 和 **Cuvette**。

**DLC Categories…** 允许在四个现有分组或 **DLC Categories** 分组下定义新类别。类别 ID 在包内唯一，使用小写英文字母、数字与 `-`、`_`、`.` 分隔符。多个型号可以引用同一个类别。库会合并显示同一分组中的同名类别，每个包保留自己的类别定义。修改名称或分组时可沿用 ID。移除已使用的类别前，请先为相应型号改选类别。

| 默认元件库分组 | 元件类型 ID |
| --- | --- |
| Sources and Detection | `instruments.light_source`、`general.beam_entry`、`instruments.detector`、`optics.beam_dump`、`optics.fiber_coupler` |
| Beam Optics | `optics.lens`、`optics.mirror`、`optics.beam_splitter`、`optics.polarizing_beam_splitter`、`optics.half_wave_plate`、`optics.quarter_wave_plate`、`optics.wave_plate`、`optics.aperture`、`optics.grating`、`optics.cvbg_module`、`instruments.aom`、`instruments.shutter`、`instruments.chopper` |
| Samples and General | `optics.crystal`、`optics.nonlinear_crystal`、`samples.cuvette`、`general.component` |
| Optomechanics | `optomechanics.mirror_mount`、`optomechanics.lens_mount`、`optomechanics.rotation_mount`、`optomechanics.translation_stage`、`optomechanics.component` |
| Unclassified | `general.unclassified`，或缺少自定义类别的未知元件类型 |

例如，`optics.mirror` 可作为草图 Mirror 的 **Optic CAD**，`optomechanics.mirror_mount` 可作为 **Mount CAD**。透镜使用 `optomechanics.lens_mount`，半波片与四分之一波片使用 `optomechanics.rotation_mount`。通用 `optics.wave_plate` CAD 可用于两种波片。尚无对应类型的型号仍可按自定义类别浏览并预览。需要通用草图符号时，可在编辑器为适合的器件指定 `general.component`。

## 几何、坐标和装配接口

| 资产 | 当前格式和校验 |
| --- | --- |
| `source` | STEP、STP、STL 或 PLY。安装时核对路径、扩展名和 SHA-256 |
| `mesh` | VTP，以 mm 表示原始 CAD 坐标。安装时解码并检查网格及坐标 |
| `top_view` | 自包含 SVG。使用对齐后的 mm 坐标绘制，SVG 的 Y 轴朝下。校验拒绝 `script`、`foreignObject` 和指向外部的 `href` |
| `thumbnail` | 可选 PNG、JPEG 或 WebP。安装后在元件库的 **Artwork** 中查看 |

`anchor` 是原始 CAD 坐标系中的安装基准，通常取接杆孔轴和支撑面的交点。`optical_point` 使用同一坐标系，决定 Layout 的光学摆位参考和默认光束端点。程序根据两者之间的偏移解算实体和支撑杆。`forward` 和 `up` 选择两个互相垂直的有向 CAD 轴，分别映射到组件的 +X 与 +Z。合法轴包括 `+X`、`-X`、`+Y`、`-Y`、`+Z`、`-Z`。组件使用右手坐标，台面偏航角从 +X 逆时针测量。

光学件的 `back_face`、支架的 `optic_seat` 和反射镜的 `reflecting_surface` 可用如下结构描述。`point_mm` 使用原始 CAD 坐标。`normal` 指向表面外侧。可选的 `up` 给出平面内的上方向，省略时采用原始 CAD 的 +Z。法向和上方向应能定义一个平面。

```json
{
  "optic_seat": {
    "point_mm": [0, 0, 0],
    "normal": [1, 0, 0],
    "up": [0, 0, 1]
  }
}
```

装配将光学件的落座面放到支架座面，使两个外法向相对。反射镜的光路端点取落座后的反射面，透镜和波片使用随光学件一起变换的 `alignment.optical_point`。光学件可在 `geometry_parameters` 中填写 `shape`、`diameter_mm` 和 `thickness_mm`。支架可填写 `optic_shape`、`optic_diameter_mm`、`min_optic_thickness_mm` 和 `max_optic_thickness_mm`。缺少尺寸时，界面会提示配合待核对。

`interfaces` 还可以用同一结构保存 `optical_input`、`optical_output`、`reflected_output` 和 `transmitted_output`。`normal` 指向所在表面的外侧。2D、3D 和测距共用这些点，出射端口按 Schematic 的 **Source Exit** 匹配。端口缺省时使用主光学点，透射端口缺省时优先采用已标定的默认出射点。平面镜可用同一个反射面点接收入射与反射光束。端口随光学件和支架的装配变换一起移动。 [光学端口规则](model-assets.md#光学端口与光高)

### 平移台行程

对 `optomechanics.translation_stage` 类型，在 `geometry_parameters` 中填写 `"stage_travel": {"min_mm": -12.5, "max_mm": 12.5}`。范围使用 mm，两端为有限数值且包含 CAD 零位。滑台沿对齐后的局部 +X 轴移动，底座的 `anchor` 定义台面位置。将 `optical_point` 填成同一基准点。

按实体分出底座与滑台，保留零位的原始 CAD 坐标。用同一个 VTP 保存两组完整三角面，在整数型逐面数组 `StageMoving` 中用 `0` 标记固定件、`1` 标记随滑台平移的部件。两组都必须存在。原始 CAD 随包保留，`top_view` 使用零位总成。Layout 从同一 VTP 提取两组的轮廓，会随滑台位置刷新。

用已分组的 VTP 填写 `assets.mesh`，再用 [构建脚本](../skills/build-opticraft-dlc/scripts/build_dlc.py) 生成零位俯视图，或用 DLC Editor **Open Folder… → Validate → Save As…** 导出包含现成几何的草稿。修改 CAD 时重新核对分组、原点和行程。按零位、最小和最大行程验证 2D、3D 和项目保存，并在 90° 偏航下复测移动方向。 [内置 OCS-TS25 示例](../dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc)

### 从已有 CAD 生成预览

在项目根目录通过同一个 Python 环境运行下列代码。按实际素材位置修改 `source`，并把验证过的基准写回 `parts.json`。`Alignment.from_bounds` 给出检查用初值，发布前应在主程序核对安装高度、光学点和轴向。

```python
from pathlib import Path
from types import SimpleNamespace
import sys

sys.path[:0] = [str(Path("app").resolve()), str(Path("tools").resolve())]
from build_asset_views import top_view
from cad_assets import Alignment, encode_mesh, import_cad

source = Path("my-dlc-draft/geometry/example.1mm-cuvette/1/1mmCuvette.STEP")
_, mesh = import_cad(source)
alignment = Alignment.from_bounds(mesh.bounds, forward="+Y", up="+Z")
source.with_name("mesh.vtp").write_bytes(encode_mesh(mesh))
source.with_name("top.svg").write_text(
    top_view(SimpleNamespace(spec_label=source.stem), mesh, alignment),
    encoding="utf-8",
)
print(alignment.to_json())
```

生成文件后更新三个资产的路径和 SHA-256。用编辑器的 **Refresh Selected Checksums** 可批量完成哈希更新，也可以用 PowerShell 独立核对。

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\my-dlc-draft\geometry\example.1mm-cuvette\1\mesh.vtp
```

## 更新 DLC 和项目兼容

| 变更 | 发布做法 |
| --- | --- |
| 新增模型 | 在包内分配新的 `part_id` |
| 修改已有模型的名称、类型、几何或基准 | 保持包 ID 和 `part_id`，更新完整包 |
| 只修改类别的显示名称或分组 | 保持类别 ID，更新清单 |
| 补全已标记的待校准接口 | 核对装配基准后更新接口，并重新导出整个包 |

每个包 ID 在库中只有一套当前内容。重新导入相同包 ID 的文件会替换当前内容。各包可以使用相同的模型名称和包内模型 ID。出现重名时，元件库和选型列表在模型名称后显示 DLC 名称。

新项目绑定到具体的包和包内型号。更新包后，绑定读取该型号的当前几何和基准。来自旧项目的历史几何仍可从本机已留存的记录中读取。跨计算机打开项目时，应安装项目引用的 DLC。

### 制作程序内置默认包

内置模型使用保留的 `pack_id = "opticraftstudio.defaults"`，建议发布者填写 `OpticraftStudio`。使用 [项目技能索引](../skills/README.md) 构建并验证后，保存至 `dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc`。正常启动会识别此文件，已有用户也可从 **Settings → Manage DLCs… → Install / Replace Built-in…** 选择新发行版。

每个内置包应包含默认选型所需的完整型号集。替换内置包会更新默认选型。可以停用内置包，内置包受到删除保护。

外部 DLC 按包启用、停用或移除。元件库保留历史来源记录，便于项目显示缺失的 DLC。再次安装该包可重新启用相关模型。

项目保存所用的 DLC 和模型。打开项目遇到缺失或停用的 DLC 时，程序会列出包名和所需模型。

## 安装验证和常见问题

先在独立数据库验证包可以被实际安装，然后用主程序看图和试装。`--db` 请指定一个新的文件路径。

```powershell
& 'D:\Anaconda\envs\py313\python.exe' tools\preview_component_pack.py .\example-cuvette.opticraft-dlc --db .\dlc-preview.sqlite3
.\start.cmd --db .\dlc-preview.sqlite3
```

| 编辑器或安装器提示 | 检查方法 |
| --- | --- |
| Missing asset / 找不到资产 | 检查相对路径、扩展名和实际文件。`manifest.json` 与 `parts.json` 必须位于打开的目录或 ZIP 根目录 |
| Asset checksum differs | 确认文件是否预期被替换，再更新哈希 |
| Duplicate part identity | 检查包内是否重复使用 `part_id` |
| Define category … in the DLC manifest | 在 **DLC Categories…** 定义该 ID，或将型号分配到已有类别 |
| Unsupported format or API | 检查结构版本和应用 API 兼容范围 |
| Invalid SVG top view / The top view needs inline SVG geometry | 检查 SVG 根元素、命名空间与文件内引用 |
| Invalid alignment / interface | 检查坐标点、轴方向、法向以及与预览网格使用的单位 |
| Stage travel needs triangle cell data | 检查 VTP 的三角面及两个 `StageMoving` 分组 |

当前每个包的 `manifest.json` 上限为 1 MiB，`parts.json` 上限为 4 MiB，每个资产上限为 128 MiB。验证会报告第一个可定位的问题。通过安装后，再按需要检查俯视轮廓、光束端点、装配间隙和实物尺寸。

## 代码入口

| 文件 | 开发时关注的入口 |
| --- | --- |
| [dlc_editor.py](../app/dlc_editor.py) | 编辑器窗口、批量选择、文本编辑和发布流程 |
| [dlc_draft.py](../app/dlc_draft.py) | 读取 ZIP 或草稿目录、更新校验值和另存 |
| [component_pack.py](../app/component_pack.py) | `validate_pack` 共用校验，`load_pack` 打开 ZIP 并返回经校验的数据 |
| [catalog.py](../app/catalog.py) | `Catalog.install_pack` 原子安装和 DLC 型号查询 |
| [cad_assets.py](../app/cad_assets.py) | CAD 读取、网格编解码和坐标变换 |
| [build_asset_views.py](../tools/build_asset_views.py) | 生成与安装基准对齐的 SVG |
| [component-library.md](component-library.md) | 元件库、型号绑定与装配设计 |
