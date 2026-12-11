---
name: build-opticraft-dlc
description: 将 STEP、STP、STL 或 PLY 模型制作为 OpticraftStudio 的 .opticraft-dlc 文件。用于新建 DLC，为 WHFGroup 等已有包增加模型或修订，生成 VTP 和 SVG，调整分类与装配基准，以及验证 DLC 安装。
---

# 制作 OpticraftStudio DLC

在现有 OpticraftStudio 工作区执行。先读 [DLC 开发与打包说明](../../docs/dlc-authoring.md) 的包结构、分类、坐标和修订规则。使用项目固定的 Windows Python 环境 `D:\Anaconda\envs\py313\python.exe`。

## 准备草稿

1. 核对用户提供的模型文件及目标包。从厂商、用户提供的 CAD、已有 DLC 或本项目素材归档取得所需原件。把原件复制到单独草稿目录并记录来源。
2. 根据文件和用户提供的规格落实品牌、料号、名称和 `type_id`。待确认类别用 `general.unclassified`，可在 `category_hint` 保留原来的分类。区分镜片与镜架，分别使用 `optics.mirror` 和 `optomechanics.mirror_mount`。
3. 参照开发说明写 `manifest.json` 与 `parts.json`。每个待转换条目填写 `part_id`、`revision`、`type_id`、`brand_id`、`brand`、`number`、`name`、`provenance` 及 `assets.source.path`。路径以草稿根目录为基准。STL 和 PLY 源文件使用 mm，先确认比例再打包。
4. 把已确认的安装点、光学点和文件轴写入 `alignment`。只有已核对的镜片背面、反射面或镜架座面才写成装配接口。基准不足时可省略 `alignment` 字段，用显式估算选项制作待校准预览。

5. 平移台先按刚体划分固定件和活动件，提供带 `StageMoving` 整数逐面分组的 VTP，并按 [平移台行程](../../docs/dlc-authoring.md#平移台行程) 写入实际行程和轴向。验证两端位置与底座摆位。

## 从 CAD 生成并打包

在项目根目录运行 [build_dlc.py](scripts/build_dlc.py)。把命令中的草稿路径、输出名和验证库路径替换为本次任务的实际路径。

```powershell
$OpticraftPython = 'D:\Anaconda\envs\py313\python.exe'
& $OpticraftPython .\skills\build-opticraft-dlc\scripts\build_dlc.py .\my-dlc-draft --out .\my-components.opticraft-dlc
& $OpticraftPython .\tools\preview_component_pack.py .\my-components.opticraft-dlc --db .\my-components-preview.sqlite3
```

构建脚本复用项目的 CAD 导入、VTP 网格与对齐 SVG 生成逻辑，计算 SHA-256，再交给 DLC 编辑器所用的校验与打包逻辑。平移台行程模型使用草稿里已标记分组的 VTP 生成零位俯视图。脚本输出到新的 DLC 文件。

若用户接受待校准预览，在构建命令末尾加 `--estimate-alignment`。该选项仅对缺少整段 `alignment` 的型号生效，使用网格边界和默认文件轴 +X、+Z 生成初值，并在 `provenance.alignment_status` 标记 `estimated_from_bounds`。交付时列出受影响的型号。

## 更新已有包

- 读取目标包的真实 `pack_id`、发布版本和型号修订。保留同一商品的品牌、料号与 `part_id`。变更已发布型号的资产、分类或基准时递增型号修订，并使用新包版本。
- 用 `start_dlc_editor.cmd` 或 `app/dlc_draft.py` 中的 `PackDraft` 打开原包，编辑现有条目后另存。仅修改分类或说明时直接复用原有几何。
- 若需新增原始 CAD，先在单独草稿中生成该型号的三类资产，再把目标包解入独立草稿。将生成的文件放入目标草稿的 `geometry/<part_id>/<revision>/` 专属目录，同步更新 `assets.*.path`。路径改名时可用相同的文件哈希。
- 按 `part_id` 新增或替换 `parts.json` 中的条目。每个包发行中，一个 SKU 只保留要交付的那个修订。保留其余条目、原有资产与来源说明，使用原包 ID 和新版本号，再校验并另存完整目标包。

## 制作程序内置默认包

使用保留的 `pack_id` `opticraftstudio.defaults`，并在同一发行版中准备完整的默认型号集。验证通过后，将发行包放在 [内置包目录](../../dlc/builtin/README.md) 约定的位置。内置版本切换与旧项目验证见 [制作程序内置默认包](../../docs/dlc-authoring.md#制作程序内置默认包)。

## 验证与交付

1. 实际运行 `preview_component_pack.py`，使用新的验证数据库。核对包 ID、版本、已登记的型号数、类别和修订。
2. 对新增的已校准模型，在 `start.cmd --db <验证库>` 中检查 **Component Library** 的 2D 和 3D 视图。镜片与镜架有实测接口时，再检查装配位置和光束端点。
3. 更新已有包时，在另一份隔离库先安装原包，再安装新包。确认新旧修订可以共存，且旧项目能继续解析锁定的修订。保存正式用户库的安装操作按用户给定的目标执行。
4. 交付 DLC 路径、包 ID 与版本、型号与修订、实际通过的校验，以及仍需核对的分类、基准或装配配合。
