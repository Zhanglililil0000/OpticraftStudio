# OpticraftStudio

OpticraftStudio 是独立的光学实验工作台应用。打开后进入草图设计。全局元件库使用 SQLite 数据库，每个项目保存为独立的 `.opticraft` 文件。

## 启动

双击项目根目录中的 `start.cmd`，或在 PowerShell 中运行 `.\start.cmd`。后续开发和测试都使用这个入口。脚本固定调用 `D:\Anaconda\envs\py313\python.exe`。

启动窗口显示元件库、内置 DLC、俯视资源和工作区的准备进度。平移台和 CVBG 的毫米俯视图在启动时准备，3D 预览打开后再读实体网格。

测试空元件库时，可指定一份新的独立数据库，并跳过启动时的默认 DLC 安装。

```powershell
.\start.cmd --empty --db .\test.sqlite3
```

常规启动使用系统为 OpticraftStudio 分配的本地应用数据目录。项目依赖记录在 `app/requirements.txt`。需要安装或更新项目依赖时，使用同一个环境：

```powershell
& 'D:\Anaconda\envs\py313\python.exe' -m pip install -r app/requirements.txt
```

## 界面和操作

程序使用固定浅色英文界面。**New / Open / Save** 在三个工作区共用，其余顶部工具按 Schematic、Layout 和 Maintenance 切换。

### Schematic

1. 左侧 **Schematic Symbols** 按已启用 DLC 中有 CAD 几何的型号显示符号。把符号拖入画布，或点击 **Place Symbol** 后点放，程序会关联选中的 DLC 型号。存在多个匹配型号时，程序优先选用匹配该元件类型的默认 DLC 型号。可在 **Properties** 换用其他已安装型号。
2. 单击符号，在 **Properties** 填写 **Brand**、**Part Number** 和 **Parameters**。草图在标号旁显示 **Parameters** 的自由文本，可用换行控制排版。用 **Component Type** 给已有元件选择类型，同名类型会附上 DLC 名称。展开 **CAD** 可为当前类型切换绘图模型。支持支架的元件可在 **Mount** 独立填写采购资料和选择 CAD。属性自动应用，用 **Project → Save** 写入 `.opticraft` 文件。
3. 在工具栏 **New Beam** 填写波长，例如 `532 nm` 或 `3.4 µm`。把元件旁的 `+` 拖到目标符号可建立有向光路。也可点击 **Beam** 或按 `B` 后按传播顺序连续点选符号，按 `Esc` 结束。单击光束可编辑起止元件、名称、波长和 **Source Exit**。同一对元件之间的往返光束共用一条直线，点击相应的箭头即可选中该方向。多支路元件可分别指定 **Reflected** 或 **Transmitted**。草图和导出的图像标注手动填写的光束名称。
4. 每个元件的 **Auto Orient** 默认开启。建立或调整光路时，透镜和波片等符号沿光轴对齐，反射镜随入射和反射光路转向，PBS 的对角线随反射支路调整。在元件的 **Properties** 取消勾选即可手动设置 **Symbol rotation**。按 `R` 手动旋转也会关闭所选元件的自动转向。各元件的设置随项目保存。
5. 将新符号拖到高亮的光路上即可沿光路插入。按住 `Shift` 也可将画布中的一个元件拖入另一条光路。拆分沿用原名称、波长和传播方向，一次撤销可恢复原光路和符号角度。
6. 工具栏的 **Snap** 可选 **25.4 mm**、**12.7 mm** 或 **Free**。拖放和方向键按当前间距定位符号中心，按住 `Alt` 可临时自由移动。右下角显示所选符号的草图坐标。用 **Overview** 可定位到图中其他区域，按 `F` 或点 **Fit** 查看全图。
7. **Project → Export Schematic PNG / SVG** 导出完整草图。**Parts List** 分为 **Optical Components**、**Optomechanics** 和 **Other Components**，在各组内按类别、品牌和料号汇总。未填写料号的元件以 **Unspecified** 显示，并按参数区分。选中清单行可定位实例，**Export CSV** 同时导出 **Section**。

### Layout

1. 顶部 **Sync from Schematic** 批量摆放待放置元件，并根据实尺摆位计算新镜片的偏航。反射支路可在 Schematic 的 **Source Exit** 中指定。从台面下方的 **Unplaced components** 也可单独拖入元件。
2. 从画布空白处拖框选择。`Shift` 添加到当前选择，`Ctrl` 切换所框选元件的选中状态。**Snap** 默认开启并跟随孔距。可直接选 **12.5、12.7、25 或 25.4 mm**。方向键按当前步长移动，`Shift` 加方向键作 1 mm 微调，按住 `Alt` 可自由拖动。`Esc` 取消当前拖动或框选。
3. 右侧 **Selection** 可编辑单件的 **Optical X/Y** 和 **Yaw**，按 Enter 或移开焦点即提交。在台面上选中一件或多件后，按 `Delete` 或 `Backspace` 送回待摆放区。可用 `R` / `Shift+R` 将手动偏航旋转 45°。勾选镜子的 **Auto Aim from Beams** 后，偏航跟随反射支路及相邻元件位置更新。可框选多面镜子一起设置。该选项随项目保存。CAD 型号在 **Schematic → Properties** 中选择。
4. 顶部 **Table Settings** 设置台面尺寸、**Beam Height**、**Hole Pitch**、孔阵 X/Y 原点和孔心边距。窄窗口中按钮显示为 **Table**。孔距支持 **25 mm** 和 **25.4 mm**，从台面左下角量取原点。孔阵随项目保存。新项目默认光高为 **60 mm**，已有项目沿用其设置。输入 `0` 可切回 **CAD heights**。
5. **Display** 菜单提供 **Fit Table**、**Fit Optics** 和 **Beam Lengths**。滚轮缩放，中键拖动平移。Layout 和 3D 使用直径 12.5 mm 的通用细杆表示支撑。红色虚线提示投影占位重叠或越界。**Table Check** 汇总待放置、几何、光高和安装点对孔情况。选择一条后用 **Locate on Table** 定位元件。双击台面元件可跳到 Schematic，反向定位用 **Layout → Locate Selected Component**。
6. 顶部 **3D Preview** 打开独立窗口，可同时编辑 Layout。关闭后重新打开会保留视角。在 **Full Table** 下拉框切换全台、已摆放元件或单件。**Isometric** 和 **Top** 切换斜视和正交俯视。右下角 **Breadboard** 和 **Support Rods** 分别控制面包板和支撑杆。同时关闭可悬空展示元件和光路。**Presentation** 加强光晕与金属反光。**CAD Coverage** 可查看模型、占位及光高检查。**Export PNG** 按当前取景、样式和显示选项导出双倍像素尺寸的 PNG。
7. 顶部 **Beam Paths** 打开路径编辑器。用 **New Path** 建立具名光路，开启 **Record board clicks** 后按传播顺序点击台面元件。也可在元件下拉框选好实例，用 **Append Visit** 添加，再用 **Move Up**、**Move Down** 和 **Remove Visit** 调整顺序。

透镜、波片、光阑和分光立方体可在右侧勾选 **Auto Align from Beams**。存在入射连接时，偏航以入射端口为基准。可在 Schematic 为分光支路指定 **Reflected** 或 **Transmitted**，检查端口与后续元件的方向。**Table Check** 会报告待指定的分支和偏离端口轴线的连线。清除勾选即可手动设置偏航。

在 **Compare against** 选择参照光路后，表格显示各条光路的总长度和带正负号的差值。长度为台面平面内从各上游出射点到下一入口的段长之和，缺少 CAD 时使用已保存的定位点。未摆放或已删除的元件会让整条路径的长度暂时不可用。缺少对应方向的草图连线时，几何段长仍计入总长度，表格会提示。路径、访问顺序和参照随项目保存。

**Snap → Optical Point** 以光学点吸附。选择 **Mount Anchor** 时，绿色方框标示安装基准。用 **Match Hole Pitch** 拖动可将安装点对准实际孔中心。12.5 mm 和 12.7 mm 可用于孔间微调。2D、3D 和台面检查使用同一组孔中心。

**Undo** 和 **Redo** 按操作顺序处理 Schematic 和 Layout。整组摆位、移回待放置区、一次草图初排及同次台面尺寸、光高和孔阵修改各占一个编辑步骤。Windows 快捷键为 `Ctrl+Z` 和 `Ctrl+Y`。

### 平移台

1. 在 **Settings → Manage DLCs → Install DLC** 安装 [ThorlabsModels.opticraft-dlc](dlc/ThorlabsModels.opticraft-dlc)。包内有 **XR25P/M Left-Handed** 和 **XR25P/M Right-Handed** 两款模型。
2. 在 **Schematic Symbols → Samples and Stages** 放置 **Translation Stage**，在右侧 **Properties → CAD → Model** 选择左右手型号。再把元件放到 Layout 台面。
3. 在 Layout 选中平移台。**Base X/Y** 和 **Yaw** 设定底座位置及朝向，**Stage position (mm)** 设定滑台相对行程中心的偏移，范围为 −12.5 至 +12.5 mm。滑台沿自身的 +X 轴移动，2D、3D 和导出采用同一位置。行程可撤销并随项目保存。
4. 在 **Mounted components** 下选择元件并点 **Attach**，可逐件安装多个元件。已装元件仍可单独拖动并按台面孔阵吸附。移动底座、转动平移台或调整行程时，所有已装元件及对应的光束端点和尺寸随之更新。
5. 在列表中选中一个已装元件并点 **Detach**，它会留在当前台面位置。把平移台移回待放置区时，它会带上仍然安装的元件。装卸可撤销并随项目保存。Layout 将平移台画在光束和其他元件下方，3D 以滑台顶面作为已装元件的支撑面。

### 台面尺寸与图纸

1. 在 Layout 选择 **Layout → Dimensions…**，或从顶部 **Display** 打开同名工具。点击 **New Dimension**，为每次选点选择 **Hole Center**、**Mount Anchor** 或 **Optical Point**。孔心直接点孔，安装基准与光学点通过点击对应元件选取。两次选点可用不同类型。
2. 尺寸线显示平面直线距离，ΔX 和 ΔY 按第二点减第一点计算。实心端表示起点。位置和角度变化时尺寸随之更新。可用 **Locate** 找到标注，**Remove** 删除。新增和删除均可撤销，标注随项目保存。
3. 在 Layout 从 **Project → Export Layout SVG…** 或 **Export Layout PNG…** 导出整个台面。图纸包含实际孔位、已摆放件、元件编号及可用尺寸。SVG 带毫米页面单位，PNG 带像素密度。以 100% 比例打印后，可用底部 100 mm 标尺校验输出。

### CAD 模型

**WHFGroup** DLC 定义了 **Cuvette** 和 **CVBG Module** 两种元件类型。安装并启用后，可在草图栏放置相应元件。两件均带原始 STEP、对齐俯视图和 3D 预览网格。目录和来源见 [assets/README.md](assets/README.md)。

CAD 和元件美术素材保存在 DLC 中。在独立的 **DLC Editor** 选中型号，点击 **Import / Align CAD…** 导入 STEP/STP、STL 或 PLY，设置文件轴、安装点和光学点。编辑器生成网格和俯视图，可用 **Choose Top View…** 替换俯视图，并用 **Choose Thumbnail…** 添加缩略图。导出后从 **Settings → Manage DLCs → Install DLC…** 安装。

### Maintenance

1. 在只读台面上点选元件，或在左侧 **Components** 中按名称、品牌或料号搜索。右侧 **Details** 显示型号、摆位、测量趋势和笔记。用工具栏上的 **Components** 和 **Details** 临时收起或展开对应侧栏。
2. **Record Measurement** 为当前元件的具名测点记录平均功率或单脉冲能量。首条读数使用可编辑的 **Default** 测点，后续自动带入该元件上次的测点名、测量类型和单位。右侧趋势图可按测点与物理量切换，同一系列的功率统一显示为 mW，单脉冲能量统一显示为 µJ。
3. **Add Note** 可单独记录观察或调节事项。带读数的笔记也出现在右侧。**History** 查看全项目的记录，包含已删除元件的记录。读数和笔记随项目保存。
4. 选中台面上的元件后，点左栏下方 **Locate on Table** 显示定位红圈。再次点击按钮或点台面空白处即可清除。

### 元件库与 DLC

打开 **Settings → Component Library**。左侧搜索并浏览已启用 DLC 的型号，右侧查看 **Details**、**2D**、**3D**、**Interfaces** 和包内提供的 **Artwork**。旧版项目可继续读取已有的型号绑定和采购记录。

镜片、透镜等默认归在 **Beam Optics**，镜架和其他机械件归在 **Optomechanics**。在编辑器用 **DLC Categories…** 定义库分类，用 **DLC Component Types…** 定义能出现在草图栏的新类型，并为类型指定基础符号和装配角色。尚未归入绘图类型的模型仍可分类和预览。

在 **Settings → Manage DLCs** 点击 **Install DLC…**，可安装 `dlc/WHFGroup.opticraft-dlc` 和 `dlc/ThorlabsModels.opticraft-dlc`。包格式、版本兼容性及本地验证工具见 [元件库设计](docs/component-library.md)。

在 **Settings → Manage DLCs…** 可启用、停用或移除外部 DLC。每个包提供一套当前模型，导入相同包 ID 的文件会更新这套内容。不同 DLC 有同名模型时，库和选型列表用 `模型名称 (DLC 名称)` 区分。

内置默认包为 `opticraftstudio.defaults`，启动时从 [dlc/builtin](dlc/builtin/README.md) 加载。可用 **Install / Replace Built-in…** 替换内置包。内置包在程序中受到删除保护。

### DLC 编辑器

双击 `start_dlc_editor.cmd` 启动独立的 **OpticraftStudio DLC Editor**。可新建包、打开已有包或草稿目录、增删型号、编辑分类和装配基准、导入几何及美术素材。用 **Validate** 校验后，再用 **Save As…** 导出。制作流程和文件格式见 [DLC 开发与打包](docs/dlc-authoring.md)。

让 agent 从原始 CAD 生成 DLC 时，可使用项目自带的 [DLC 制作技能](skills/README.md)。

### 采购型号与光学装配

1. 外形相同的高反镜、金镜和银镜可以共用同一个圆片 CAD。分别填写采购料号和参数即可在清单中区分。切换 CAD 时，用户填写的采购信息仍随元件保存。
2. **Mirror**、**Lens**、**Half-Wave Plate** 和 **Quarter-Wave Plate** 可在 **Mount** 中设置支架的品牌、料号、参数和 CAD。透镜使用 **Lens Mount**，波片使用 **Rotation Mount**。可在通用 **Parameters** 字段填写焦距、设计波长、镀膜等说明。
3. 放入新元件时，程序按外径、厚度和装配基准选择可用的内置镜架。内置反射镜默认配 **MirrorMount1inch**，两种波片配 **1-inch Rotation Mount**，内置透镜默认配 **1-inch Fixed Lens Mount**。可在 **Mount → CAD Model** 换用其他兼容镜架或选 **No mount**。保存的项目继续使用自己的镜架选择。

### 项目与 DLC 绑定

新选型保存 DLC ID 和包内型号 ID，并读取该 DLC 当前的 CAD 与装配基准。旧项目保留已有的型号绑定，在本机已有历史几何时可继续读取。型号缺失时，**Project DLC Requirements** 会列出需要安装或启用的 DLC，布局会显示占位或仍可读取的装配子件。

通过 Project → Save 保存 .opticraft 文件，草图、光路、台面与测量记录随项目一同保存。旧版 .opticraft 文件可直接打开。若检测到旧版曾保存到元件库中的清单，可从 Project → Recover Legacy Parts List as a New Schematic 恢复。

## 开发参考

开发、评审和验收使用 [docs 开发参考](docs/README.md)。台面和三维的实施顺序、取舍与测试记录见 [Layout 与 3D 开发方案](docs/layout-3d-plan.md)。

## 目录

主程序需要 `start.cmd`、`app/`、`assets/` 和 `dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc`。随附 `start_dlc_editor.cmd` 可启动 DLC 编辑器，`dlc/` 下的可选包可按需安装。程序在 Windows 本地应用数据目录创建 `catalog.sqlite3`，保存型号、CAD 原文件、网格和对齐数据。用户在自选位置保存 `.opticraft` 项目。

| 路径 | 内容 |
| --- | --- |
| app/main.py | 应用菜单、项目操作与工作区入口 |
| app/schematic_ui.py、app/schematic_overview.py、app/beam_ui.py | 草图画布、交互缩略图和光路 |
| app/schematic_palette.py、app/schematic_drag.py、app/schematic_symbols.py | 分类符号栏、拖拽、共享图形和符号光学点 |
| app/schematic_properties.py、app/purchase_ui.py | 右侧属性面板和项目采购字段 |
| app/schematic_history.py、app/schematic_export.py | 草图撤销重做和图像导出 |
| app/board_view.py、app/layout_ui.py、app/layout_arrange.py、app/maintenance_ui.py | 共用台面画布、摆位、草图初排和维护工作区 |
| app/beam_paths.py、app/beam_path_ui.py | 具名光路编辑和台面几何长度比较 |
| app/cad_assignment_ui.py、app/cad_assets.py、app/cad_import_ui.py、app/scene3d.py | 型号绑定、CAD 导入、对齐和三维台面 |
| app/stage_motion.py | 平移台行程与固定、活动网格的校验 |
| app/appearance.py | 固定浅色界面样式 |
| app/parts_list.py | 独立项目清单窗口 |
| app/catalog.py、app/catalog_ui.py、app/library_ui.py | 双栏元件库、分类和型号筛选 |
| app/library_types.py、app/component_pack.py | 元件类型与 DLC 校验 |
| start_dlc_editor.cmd、app/dlc_editor.py、app/dlc_draft.py | 独立 DLC 编辑器、草稿读取和导出 |
| skills/ | OpticraftStudio 的 agent 技能与辅助脚本 |
| app/mirror_assembly.py、app/component_geometry.py | 镜片与镜架选型、座面基准和装配坐标 |
| app/project.py | 项目文件、元件实例、光路、台面和测量记录 |
| assets/catalog.json | 旧版型号的兼容索引 |
| dlc/WHFGroup.opticraft-dlc | WHFGroup 课题组的可选元件库 |
| dlc/ThorlabsModels.opticraft-dlc | Thorlabs XR25P/M 左右手平移台 |
| dlc/builtin/ | 内置默认模型包的启动加载位置 |
| assets/schematic/ | 可供多个型号共用的草图符号 |
| assets/reference/inventory.json | 迁入资产的来源、目标路径与 SHA-256 |
| asset_archive/ | 开发归档中的备选 CAD、网格和 2D 示意图 |

## 致谢

感谢 Jiahao Lyu 开源的 OpticalDesigner（Optical Layout Designer）。该项目为 OpticraftStudio 早期的光路布局、三维预览及部分绘图素材提供了参考。沿用素材的 MIT 许可随 `assets/reference/LICENSE` 保留。XR25P/M 厂商 CAD 归属 Thorlabs。 [Optical Layout Designer](https://github.com/FrankLyu/Optical-Layout-Designer)
