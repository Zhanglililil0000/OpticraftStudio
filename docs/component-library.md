# Component Library 与 DLC 设计草案

草图符号负责表达光路角色。型号条目负责描述可采购的实物。装配管理多个实物之间的机械连接。

## 分类、型号和项目实例

| 层级 | 主要数据 | 示例 |
| --- | --- | --- |
| 类别 | 稳定的包内类别 ID、显示名称、元件库分组 | `kinematic-mounts`、Kinematic Mounts、Optomechanics |
| 元件类型 | 稳定的程序类型 ID、参数定义、适用的草图和装配角色 | `optics.mirror`、`optomechanics.mirror_mount` |
| CAD 模型 | 包 ID、包内模型 ID、显示名称、几何尺寸、来源 | 1-inch Mirror、直径 25.4 mm |
| 采购信息 | 项目内填写的品牌、料号和自由文本参数 | HR-1030、1030 nm、HR 镀膜 |
| 几何资产 | 原始文件、轻量 3D 预览、对齐的 2D 俯视图、缩略图、装配接口与校验值 | STEP、VTP、SVG、PNG |
| 项目实例 | 稳定的实例 ID、符号、型号引用、项目实测参数与摆放姿态 | M1、镜面偏航角、测得的光束高度 |
| 装配 | 子件的型号引用、安装关系、可调关节和采购方式 | M1 使用一片镜片和一个镜架 |

分类树共享草图的光学分组，并提供 **Optomechanics**、**DLC Categories** 和 **Unclassified**。DLC 可以在现有分组或 **DLC Categories** 下定义类别。镜架等光机械件可用于装配。草图依据型号的元件类型匹配符号，采购记录可自由填写并随项目保存。

DLC 可记录直径、厚度或镜架座的几何尺寸，以核对装配配合。用户在项目的通用 **Parameters** 字段填写光学和采购说明，草图用这段文本标注元件。

## 元件库界面

左侧提供搜索框、分类树和模型列表。每条显示图标、模型名称和 DLC 来源。

右侧按选择展示 **Details**、**2D**、**3D**、**Interfaces** 和可选的 **Artwork**。元件库只读浏览已启用 DLC 的当前内容。**Manage DLCs** 负责安装、替换、启用和移除。**DLC Editor** 编辑类别、型号、CAD、装配和美术素材。草图按已启用包中的元件类型和几何筛选型号。

## 采购型号、CAD 和装配

采购信息和 CAD 分别保存。镜片、透镜、半波片和四分之一波片的 **Optic** 与 **Mount** 都提供品牌、料号、参数字段及 CAD 选择。同一个 CAD 可以用于多个采购型号。换模时保留已填写的采购信息。

草图 **Properties** 保存用户填写的采购信息。旧档案中的品牌和料号可用于找回历史 CAD 绑定，旧版专用光学字段迁入项目的自由文本参数。

1. **型号匹配** 根据槽位类别、可接纳的外形、尺寸和螺纹判定。未知尺寸标记为待核对。
2. **位置匹配** 根据具名连接面组合变换。镜架有台面定位基准和镜片座。镜片有落座面及镀膜面的光学点和法向。以 mm 保存位置，以度保存界面角度。模型资产转换时统一为右手坐标，`+Z` 向上，光学件的 `+X` 指向定义的光学法向。
3. **光路和采购** 从同一项目实例生成。反射镜的光路端点取反射面，透镜和波片使用光学点。采购展开光学件和支架，按类别、品牌和料号统计。参数随统计结果列出。

更换镜架时，草图实例 ID 和光束连接继续指向 M1。物理光学点由新装配的姿态计算。若有共享位移台，可把多个镜架挂到同一运动件，移动平台时继承其变换。

装配使用 `back_face` 和 `optic_seat` 将光学件落座，反射镜另使用 `reflecting_surface` 定位反射点。各接口的 `point_mm`、`normal` 和可选 `up` 使用原始 CAD 坐标。`normal` 指向表面外侧，`up` 默认指向 CAD 的 +Z。装配面重合且法向相对，机械件的台面对齐确定整组位置。三维布置、俯视轮廓和光束端点共用这个变换。CAD 文件替换后，已标定接口在文件校验值匹配时使用。

项目 v2 按实例 ID 在 `purchase_parts` 保存可选的 `optic` 和 `mount` 采购记录。CAD 绑定由 DLC ID 和包内型号 ID 确定。程序继续读取旧项目里的 `model_revisions`，供识别原来的 CAD。采购清单中的两个槽位都可定位到同一个草图实例。

## DLC v1 草案

DLC 是实体元件资产的发布单元，包含型号、原始 CAD、渲染几何和美术素材。应用本体绘制通用草图符号与光束。默认常用型号也由独立的内置 DLC 提供。

| 内容 | 约定 |
| --- | --- |
| 包容器 | `.opticraft-dlc`，使用 ZIP。根目录含 `manifest.json` 和 `parts.json` |
| 清单 | `format = "opticraft.component-pack"`、`schema_version`、`pack_id`、`publisher`、`app_api`、可选的 `name`、`categories` 和 `component_types` |
| 模型表 | `part_id`、`type_id`、`name`、原始 CAD、预览、几何尺寸、对齐与来源。可选 `category_id` 引用包内类别 |
| 资产 | 部件需提供 `source`、`mesh` 和 `top_view`，可附 `thumbnail`，每个文件记录包内路径及 SHA-256 |
| 对齐与接口 | `alignment` 描述安装点、光学点和轴向。装配接口提供具名连接框架与兼容条件 |
| 来源 | 记录官方产品页、原始 CAD 来源、处理记录及分发权限。仅有产品页的条目可先作为元数据发布 |

兼容性校验先检查结构和应用 API 范围，再检查包内模型 ID、单位、资产校验值、接口字段和几何包络。不同 DLC 可以包含同名模型，列表会附上包名。

`type_id` 决定模型对应的元件类型。DLC 可以定义新的类型名称，并指定基础符号和装配角色。自定义类别决定模型在库中的位置。未定义的类型仍可预览，其原类型 ID 可在详情查看。

草图栏只显示已启用 DLC 中有可用 CAD 的类型。放置时保存 `pack_id` 和 `part_id`，Layout 据此读取几何与装配接口。旧项目仍可读取留存的历史几何。缺少对应型号时，符号、光路和清单仍可读取，台面显示占位或已找到的子件。

## Thorlabs 首包

| 部件 | 拟归类 | 此轮验证的数据 |
| --- | --- | --- |
| `PF10-03-P01` | Mirror | Ø25.4 mm、厚 6 mm 的镀保护银镜片。试包预览使用尺寸生成的圆片 |
| `KM100` | Mirror Mount | 支持 Ø25.4 mm、厚度至少 1.8 mm 的光学件。试包使用本地已有的 CAD 转换网格 |

0.2.0 试包从本地 KM100 网格的环形接触面标定了镜片座。KM100 的 CAD 座心为 `[0, 0, 0] mm`，座面法向为 +X。PF10-03-P01 的示意网格落座后，反射面沿座面法向伸出 6 mm。校准来自网格，实物装配仍待测量确认。厂商原始镜片 CAD 和面向厂商发布时的资产授权仍待补充。

规格来源见 [Thorlabs 镜片目录](https://www.thorlabs.us/catalogpages/v20/680.pdf) 和 [Thorlabs 镜架目录](https://www.thorlabs.com/catalogpages/V21/251.PDF)。

## 当前安装流程

在 **Settings → Manage DLCs** 点击 **Install DLC…**，打开 `dlc/WHFGroup.opticraft-dlc`。包内含 `Lab Custom / CVBGmodule` 和 `Lab Custom / 1mmCuvette`，各自保存 STEP、VTP、SVG 以及安装和光学基准。这两个货号可用于原有项目。

打开 **Component Library**，右侧详情页显示类别、元件类型、DLC 名称和参数。2D 页显示对齐后的俯视图。3D 页加载网格。Interfaces 页显示装配基准。

安装在一个事务中完成。重新安装相同 ID 的包会更新其当前型号。内容相同的包复用已安装条目。旧目录中的用户 CAD 和手调对齐仍可供旧项目读取。

### DLC 编辑器

用 `start_dlc_editor.cmd` 打开独立编辑器。可创建发行包、增删型号、导入和对齐 CAD、生成 VTP 与 SVG、附加美术素材，以及编辑分类和装配基准。编辑器和 OpticraftStudio 共用包校验规则。字段说明、示例和发布步骤见 [DLC 开发与打包](dlc-authoring.md)。

### 在独立库中验证

```powershell
& 'D:\Anaconda\envs\py313\python.exe' tools\preview_component_pack.py .\dlc\thorlabs-mirror-pilot.opticraft-dlc --db .\dlc-preview.sqlite3
.\start.cmd --db .\dlc-preview.sqlite3
```

预览工具通过相同的校验和安装逻辑创建一份新库。已验证较新包格式、超出范围的 API 和错误哈希会被拒绝。
