# OpticraftStudio 操作指南

[返回快速入门](../README.md)

## 光束模拟功能包

1. 使用与主程序匹配的 [BeamPropagation.opticraft-dlc](../dlc/BeamPropagation.opticraft-dlc)。可以先复制到其他目录或改名。无需复制开发源码或解压。
2. 在 **Settings → Manage DLCs → Install / Update Feature…** 选择该文件。安装完成后列表中出现 **Beam Propagation**，类型为 **Feature**，默认停用。主程序使用已安装的本地副本，安装来源可以移走。
3. 点击 **Enable**，在 **Properties** 编辑光源、透镜、晶体等参数。在 **Settings → Preferences** 调整显示倍率。在 **Layout** 打开 **Beam Simulation** 后可使用 **Beam Profile** 和 **Maintenance → Beam Probe**。模拟开关只控制当前会话，关闭包络后仍能编辑参数和准直。
4. 如需收起所有模拟功能，在管理器中选 **Disable**。选 **Remove DLC…** 可删除已安装的副本。两种操作都保留工程中的模拟参数和探针。此时仍可编辑连线、手动设置距离、预览 3D、导出和保存。重新安装并启用即可再次使用原参数。

功能包包含可执行代码，主程序按 SHA-256 校验。旧版或损坏的已安装副本会显示 **Incompatible**。用与主程序匹配的版本更新后再启用。功能包缺失时无需处理。

## 界面和操作

程序使用固定浅色英文界面。**New / Open / Save** 在三个工作区共用，其余顶部工具按 Schematic、Layout 和 Maintenance 切换。

### Schematic

1. 左侧 **Schematic Symbols** 按已启用 DLC 中有 CAD 几何的型号显示符号。把符号拖入画布，或点击 **Place Symbol** 后点放，程序会关联选中的 DLC 型号。存在多个匹配型号时，程序优先选用匹配该元件类型的默认 DLC 型号。可在 **Properties** 换用其他已安装型号。
2. 单击符号，在 **Properties** 填写 **Brand**、**Part Number** 和 **Parameters**。草图始终显示元件标号。通过 **View → Schematic Labels** 可独立勾选 **Part Number**（默认开启）和 **Parameters**（默认关闭）。留空的字段不占行。标签会自动避让其他元件和标签，PNG / SVG 导出沿用当前显示设置。显示设置在本次运行期间生效。用 **Component Type** 给已有元件选择类型，同名类型会附上 DLC 名称。展开 **CAD** 可为当前类型切换绘图模型。支持支架的元件可在 **Mount** 独立填写采购资料和选择 CAD。属性自动应用，用 **Project → Save** 写入 `.opticraft` 文件。
3. 在工具栏 **New Beam** 填写波长，例如 `532 nm` 或 `3.4 µm`。把元件旁的 `+` 拖到目标符号可建立有向光路。也可点击 **Beam** 或按 `B` 后按传播顺序连续点选符号，按 `Esc` 结束。单击光束可编辑起止元件、名称、波长和 **Source Exit**。同一对元件之间的往返光束共用一条直线，点击相应的箭头即可选中该方向。多支路元件可分别指定 **Reflected** 或 **Transmitted**。草图和导出的图像标注手动填写的光束名称。
4. 每个元件的 **Auto Orient** 默认开启。打开项目或建立、拖动调整光路时，透镜和波片等符号沿光轴实时对齐，反射镜随入射和反射光路转向，PBS 的对角线随反射支路调整。回射器根据有效且一致的入射方向定向，出口和下游光束同步更新；入射方向缺失或不明确时保留原角度。拖动预览不修改已保存的角度，松开鼠标后一次性记录为可撤销的编辑。若打开旧项目时自动定向改变了原有角度，项目会标记为未保存，只有主动保存才会更新文件。在元件的 **Properties** 取消勾选即可手动设置 **Symbol rotation**。按 `R` 手动旋转也会关闭所选元件的自动转向。各元件的设置随项目保存。
5. 将新符号拖到高亮的光路上即可沿光路插入。按住 `Shift` 也可将画布中的一个元件拖入另一条光路。拆分沿用原名称、波长和传播方向，一次撤销可恢复原光路和符号角度。
6. 工具栏的 **Snap** 可选 **25.4 mm**、**12.7 mm** 或 **Free**。拖放和方向键按当前间距定位符号中心（屋脊镜以入口定位），按住 `Alt` 可临时自由移动。右下角显示所选符号的草图坐标。用 **Overview** 可定位到图中其他区域，按 `F` 或点 **Fit** 查看全图。
7. **Project → Export Schematic PNG / SVG** 导出完整草图。**Parts List** 分为 **Optical Components**、**Optomechanics** 和 **Other Components**，在各组内按类别、品牌和料号汇总。未填写料号的元件以 **Unspecified** 显示，并按参数区分。选中清单行可定位实例，**Export CSV** 同时导出 **Section**。

#### 常用光学元件

在 **Search symbols** 输入中文或英文名称即可筛选，例如“柱透镜”、 “光栅”或 “Chopper”。默认模型包 1.5.0 提供以下元件。

![13 种光学元件的草图符号](optics-symbols.png)

| 草图分类 | 元件 |
| --- | --- |
| Mirrors and Retroreflectors | 凸面镜、凹面镜、抛物面镜、中空屋脊反射镜 |
| Lenses, Filters and Windows | 柱透镜、滤镜、窗口片 |
| Prisms and Gratings | 普通棱镜、光栅 |
| Beam Control | 斩波器、快门、掩模（Mask） |

**Hollow Roof Mirror** 用两片互相垂直的反射面表示中空屋脊结构。以入口为定位和旋转基准。图标中的橙线标明传播方向。

**回射光路对齐**　使用内置包 1.3.1 及以上版本时，屋脊镜的入口和出口相距 **25.4 mm**。在草图中从左向右入射时，出口在入口下方一格（25.4 mm）或两格（12.7 mm）。将下游元件放到出口所在的网格线上。即使两条光束连接同一对元件，也会分别使用入口与出口。若另一端只有一个连接点，两条光束会在该点汇合。

在 Layout 中选用 **25.4 mm** 或 **12.7 mm** 吸附。自动初排使用台面孔距，需按英寸网格初排时先将 **Hole Pitch** 设为 **25.4 mm**。25 mm 孔距与 25.4 mm 的端口间距并不整除。零偏航时光沿 +X 入射，出口在入口的 −Y 方向。Layout 与 3D 的外部光束分别连接两个镜面反射点，3D 中心线连接两点。旧项目保留原有坐标，可能需要重新对齐相邻元件。

这些通用模型适合草图和空间预览。尺寸与安装基准为示意值，未绑定真实厂商料号。若曾手动替换内置包，程序会保留你的版本。需要切换时，先备份自定义包，再通过 **Settings → Manage DLCs → Install / Replace Built-in** 选择 [默认包](../dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc)。

#### 透镜、镜架与 3D 外观

- **Lens (1 inch)** 和 **Lens (2 inch)** 分别使用直径 25.4 mm 和 50.8 mm 的平凸透镜。新放置时自动匹配相应的内置镜架。在 **Properties → CAD** 切换尺寸时，程序会尝试替换不匹配的内置镜架。若已有支架采购记录或自定义镜架，请先选择 **No mount** 并核对采购信息。
- **Cylindrical Lens (V)** 的柱轴竖直，**Cylindrical Lens (H)** 的柱轴水平。切换 CAD 可绕光轴转动 90°，不改变光束传播方向。草图上的 V/H 表示柱轴方向。
- **Convex Mirror** 和 **Concave Mirror** 支持一英寸 **MirrorMount1inch**。自动对准使用镜面顶点的切平面，不计算曲面聚焦。
- 光栅的彩色渐变用于区分工作面，滤镜使用青绿色。透明度与颜色仅作显示，不代表衍射效率、透射谱或折射率。

![内置光学件和装配预览](optics-3d.png)

上排从左到右为棱镜、光栅、竖直柱轴柱透镜、水平柱轴柱透镜和滤镜。下排为窗口片、装配后的凹面镜与凸面镜、一英寸及两英寸平凸透镜。

#### 方形光学底座与滤镜架

内置模型包 1.5.0 在 **Optomechanics → Optical Platforms** 中提供 **Square Optical Platform 48.6 mm**（OCS-PLT-486）。它作为元件的支架进入 Layout、3D 和采购清单，草图中不额外增加符号。

位移台上的光学件可以在 Properties 的 Mount 中选 **Low-Profile Stage Platform 48.6 mm**（OCS-PLT-486-LP）。这款 12 mm 厚的平底固定板没有向下伸出的旋钮。图中 HRM1 通过 12.3 mm 的支撑段保持 60 mm 光轴高度。模型孔位与支撑段为示意，实际装配需核对接口。

![HRM1 在 ST2 上使用低矮平台](cvbg-stage-low.png)

- 新放置普通棱镜、BS、PBS、光学晶体及屋脊镜时默认配原方形底座。新放置的 **Filter** 默认配 **1-inch Fixed Lens Mount**。
- 旧项目保持原装配。选中元件，在 **Schematic → Properties → Mount** 展开支架 CAD 选择底座或镜架，选择 **No mount** 可拆下。核对 **Layout → Table Check** 中的占地和光高。
- 底座承托面为 48.6 × 48.6 mm，距支撑杆顶端 17 mm。两个回射器的宽度为 50.8 mm，居中放置时两侧各伸出 1.1 mm。光束仍连接原模型的入射与出射端口。旋钮、孔位和支撑结构均为示意，不能据此加工或判断实物固定强度。

#### 草图标记

- **Text**　单击画布放置文本框，输入多行说明。文本框随内容自动调整大小。拖动可移动，双击可重新编辑。
- **Dashed Box**　在画布上从一个角拖到对角画出虚线框。拖动边线可移动，拖动右下角可调整尺寸。框内仍可直接操作元件，移动框不会带动元件。
- 按 **Esc** 或单击右键取消绘制。选中标记后按 **Delete** 删除。使用 **Ctrl+Z** 撤销、**Ctrl+Y** 重做。
- 两类标记随项目保存，包含在草图 PNG / SVG 中。标记不参与光路计算，不进入台面、三维预览、维护记录或元件清单。

### Layout

**锁定位置**　在台面选中一个或多个已摆放元件，在右侧 Selection 勾选 **Lock position**。锁定后仍可选中和查看参数，坐标、旋转、自动对准、定距、准直和移回待摆放区暂停。多选框显示半选时，表示部分元件已锁定，整组暂时不能移动。单独选择未锁定的元件仍可移动。

锁定位移台会固定台座及行程。锁定台上的元件也会阻止位移台带动它移动，面板会提示需要解锁的元件。取消勾选即可恢复编辑，锁定状态随工程保存，支持撤销和重做。此锁仅约束 Layout，仍可在 Schematic 中编辑或删除元件。

1. 顶部 **Sync from Schematic** 按草图毫米坐标 1∶1 放置未摆放的元件。首次同步将整组平移至台面中央附近，优先让第一个元件的光学参考点对孔。后续同步保留现有摆位，以已放置元件相对草图的平均位移定位新增元件。台面外的元件保留在待摆放区。重叠时使用 **Table Check** 检查并手动调整。已有摆位需要重新同步时，在 Layout 选中并按 **Delete** 退回待摆放区，再同步。反射支路可在 Schematic 的 **Source Exit** 中指定。从台面下方的 **Unplaced components** 也可单独拖入元件。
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

### 台面辅助线

点击 Layout 顶部工具栏中 **吸附** 右侧的虚线段按钮，或选择 **Layout → Guides…（辅助线）**，打开辅助线面板。角度以台面 +X 轴为 0°，逆时针为正。

- 未选中元件时，添加固定辅助线后可编辑 X、Y 和角度。默认经过台面中心。
- 选中一个已摆放元件时，辅助线经过它的光学中心。修改角度可绕该点转动，移动元件时辅助线跟随。
- 按住 Ctrl 选择两个已摆放的元件，点击 **过两个元件添加辅助线**。辅助线经过两者的光学中心并延伸至台面边界。角度随两点位置变化。基准元件移回待放置区或两点重合时，辅助线暂时失效。

拖动元件靠近辅助线时，光学中心优先吸附到线上。按住 Alt 可临时跳过辅助线和网格吸附。也可在列表选中一条辅助线，多选元件后点击 **将选中元件对齐到辅助线**，沿垂直方向移动各元件，保留基准元件位置。对齐是一次移动，后续修改辅助线不会带动已对齐的元件。

在面板或 **Layout → Display → Show Guides（显示辅助线）** 可切换显示。隐藏后暂停辅助线吸附，网格设置保持不变。辅助线随工程保存，支持撤销、重做和删除，不出现在导出的台面图中。

### 平移台

1. 内置默认包从 2.0.0 起提供 **OCS-TS25-L** 和 **OCS-TS25-R** 两款模型。
2. 在 **Schematic Symbols → Samples and Stages** 放置 **Translation Stage**，在右侧 **Properties → CAD → Model** 选择左右手型号。再把元件放到 Layout 台面。
3. 在 Layout 选中平移台。**Base X/Y** 和 **Yaw** 设定底座位置及朝向，**Stage position (mm)** 设定滑台相对行程中心的偏移，范围为 −12.5 至 +12.5 mm。滑台沿自身的 +X 轴移动，2D、3D 和导出采用同一位置。行程可撤销并随项目保存。
4. 在 **Mounted components** 下选择元件并点 **Attach**，可逐件安装多个元件。已装元件仍可单独拖动并按台面孔阵吸附。移动底座、转动平移台或调整行程时，所有已装元件及对应的光束端点和尺寸随之更新。
5. 在列表中选中一个已装元件并点 **Detach**，它会留在当前台面位置。把平移台移回待放置区时，它会带上仍然安装的元件。装卸可撤销并随项目保存。Layout 将平移台画在光束和其他元件下方，3D 以滑台顶面作为已装元件的支撑面。

### 台面尺寸与图纸

1. 在 Layout 选择 **Layout → Dimensions…**，或从顶部 **Display** 打开同名工具。点击 **New Dimension**，为每次选点选择 **Hole Center**、**Mount Anchor** 或 **Optical Point**。孔心直接点孔，安装基准与光学点通过点击对应元件选取。两次选点可用不同类型。
2. 尺寸线显示平面直线距离，ΔX 和 ΔY 按第二点减第一点计算。实心端表示起点。位置和角度变化时尺寸随之更新。可用 **Locate** 找到标注，**Remove** 删除。新增和删除均可撤销，标注随项目保存。
3. 在 Layout 从 **Project → Export Layout SVG…** 或 **Export Layout PNG…** 导出整个台面。图纸包含实际孔位、已摆放件、元件编号及可用尺寸。SVG 带毫米页面单位，PNG 带像素密度。以 100% 比例打印后，可用底部 100 mm 标尺校验输出。

### CAD 模型

**WHFGroup** DLC 定义了 **Cuvette** 和 **CVBG Module** 两种元件类型。安装并启用后，可在草图栏放置相应元件。两件均带原始 STEP、对齐俯视图和 3D 预览网格。目录和来源见 [assets/README.md](../assets/README.md)。

CAD 和元件美术素材保存在 DLC 中。在独立的 **DLC Editor** 选中型号，点击 **Import / Align CAD…** 导入 STEP/STP、STL 或 PLY，设置文件轴、安装点和光学点。编辑器生成网格和俯视图，可用 **Choose Top View…** 替换俯视图，并用 **Choose Thumbnail…** 添加缩略图。导出后从 **Settings → Manage DLCs → Install DLC…** 安装。

### Maintenance

1. 在只读台面上点选元件，或在左侧 **Components** 中按名称、品牌或料号搜索。右侧 **Details** 显示型号、摆位、测量趋势和笔记。用工具栏上的 **Components** 和 **Details** 临时收起或展开对应侧栏。
2. **Record Measurement** 为当前元件的具名测点记录平均功率或单脉冲能量。首条读数使用可编辑的 **Default** 测点，后续自动带入该元件上次的测点名、测量类型和单位。右侧趋势图可按测点与物理量切换，同一系列的功率统一显示为 mW，单脉冲能量统一显示为 µJ。
3. **Add Note** 可单独记录观察或调节事项。带读数的笔记也出现在右侧。**History** 查看全项目的记录，包含已删除元件的记录。读数和笔记随项目保存。
4. 选中台面上的元件后，点左栏下方 **Locate on Table** 显示定位红圈。再次点击按钮或点台面空白处即可清除。

### 元件库与 DLC

打开 **Settings → Component Library**。左侧搜索并浏览已启用 DLC 的型号，右侧查看 **Details**、**2D**、**3D**、**Interfaces** 和包内提供的 **Artwork**。旧版项目可继续读取已有的型号绑定和采购记录。

镜片、透镜等默认归在 **Beam Optics**，镜架和其他机械件归在 **Optomechanics**。在编辑器用 **DLC Categories…** 定义库分类，用 **DLC Component Types…** 定义能出现在草图栏的新类型，并为类型指定基础符号和装配角色。尚未归入绘图类型的模型仍可分类和预览。

在 **Settings → Manage DLCs** 点击 **Install DLC…**，可安装 `dlc/WHFGroup.opticraft-dlc`。包格式、版本兼容性及本地验证工具见 [元件库设计](component-library.md)。

在 **Settings → Manage DLCs…** 可启用、停用或移除外部 DLC。每个包提供一套当前模型，导入相同包 ID 的文件会更新这套内容。不同 DLC 有同名模型时，库和选型列表用 `模型名称 (DLC 名称)` 区分。

内置默认包为 `opticraftstudio.defaults`，启动时从 [dlc/builtin](../dlc/builtin/README.md) 加载。可用 **Install / Replace Built-in…** 替换内置包。内置包在程序中受到删除保护。

### DLC 编辑器

双击 `start_dlc_editor.cmd` 启动独立的 **OpticraftStudio DLC Editor**。可新建包、打开已有包或草稿目录、增删型号、编辑分类和装配基准、导入几何及美术素材。用 **Validate** 校验后，再用 **Save As…** 导出。制作流程和文件格式见 [DLC 开发与打包](dlc-authoring.md)。

让 agent 从原始 CAD 生成 DLC 时，可使用项目自带的 [DLC 制作技能](../skills/README.md)。

### 采购型号与光学装配

1. 外形相同的高反镜、金镜和银镜可以共用同一个圆片 CAD。分别填写采购料号和参数即可在清单中区分。切换 CAD 时，用户填写的采购信息仍随元件保存。
2. **Mirror**、**Convex Mirror**、**Concave Mirror**、**Lens**、**Half-Wave Plate** 和 **Quarter-Wave Plate** 可在 **Mount** 中设置支架的品牌、料号、参数和 CAD。透镜使用 **Lens Mount**，波片使用 **Rotation Mount**。可在通用 **Parameters** 字段填写焦距、设计波长、镀膜等说明。
3. 放入新元件时，程序按外径、厚度和装配基准选择可用的内置镜架。内置反射镜默认配 **MirrorMount1inch**，两种波片配 **1-inch Rotation Mount**，内置透镜默认配 **1-inch Fixed Lens Mount**。可在 **Mount → CAD Model** 换用其他兼容镜架或选 **No mount**。保存的项目继续使用自己的镜架选择。

### 项目与 DLC 绑定

新选型保存 DLC ID 和包内型号 ID，并读取该 DLC 当前的 CAD 与装配基准。旧项目保留已有的型号绑定，在本机已有历史几何时可继续读取。型号缺失时，**Project DLC Requirements** 会列出需要安装或启用的 DLC，布局会显示占位或仍可读取的装配子件。

通过 Project → Save 保存 .opticraft 文件，草图、光路、台面与测量记录随项目一同保存。旧版 .opticraft 文件可直接打开。若检测到旧版曾保存到元件库中的清单，可从 Project → Recover Legacy Parts List as a New Schematic 恢复。

## 开发参考

开发、评审和验收使用 [docs 开发参考](README.md)。台面和三维的实施顺序、取舍与测试记录见 [Layout 与 3D 开发方案](layout-3d-plan.md)。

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
| dlc/builtin/ | 内置默认模型包的启动加载位置 |
| assets/schematic/ | 可供多个型号共用的草图符号 |
| assets/reference/inventory.json | 迁入资产的来源、目标路径与 SHA-256 |
| asset_archive/ | 开发归档中的备选 CAD、网格和 2D 示意图 |

### 聚焦元件定距与准直

在 Layout 单选透镜、柱透镜或曲面镜。右侧 **Beam path distance (mm)** 以选中元件为主语。选中 L2 时，**After X1** 表示 L2 在 X1 下游，**Before BD1** 表示 L2 在 BD1 上游。选择参考元件，输入目标几何距离后点击 **Set distance**。跨多个光段时按光路累加，跨过折转镜也一样。共用透镜可按不同入射臂选点。

安装 Beam Propagation 后 Layout 才会显示 **Beam Simulation**。启用功能包后，单入射聚焦元件可直接点击 **Collimate** 沿入射轴调节位置。T 和 S 分别对应台面内和垂直台面的主轴，柱透镜自动锁定有效轴。准直针对所选主轴的出射波前。遇到重叠提示请检查 Table Check，按 Ctrl+Z 可撤销。详见 [P7 验收说明](beam-propagation-plan.md)。

## 宽带光源与 YAG 白光

- 已知入射宽带光束时，在 Light Source 或 Beam Entry 的 Properties → Spectrum 选择 Broadband 或 White Light，填写波长上下限、参考波长和束腰参数。旧光源默认 Monochromatic。
- 模拟 YAG 产生白光时，在晶体 Properties → Process 选择 WLG · White Light。填写厚度、从入射面量起的生成深度、泵浦和白光折射率、波长范围、参考波长及等效束腰直径。40 µm 应输入 0.04 mm。输出和后续连线的波长留空即可继承。
- 渐变表示光谱类别。光斑、探针和准直默认按参考波长计算。P8 不预测白光光谱或功率，也不按滤镜名称截谱。参见 [NOPA 白光验收步骤](beam-propagation-p8-p11.md)。

## 光谱滤镜与波长选择

Filter → Properties → Spectral Filter 支持 Transparent、Long Pass、Short Pass、Band Pass。输入真空波长，单位 nm。长通填下限，短通填上限，带通填两者。截止点可以通过。未配置的旧滤镜保持透明，元件名称不参与计算。

在 Beam Profile、Maintenance → Beam Probe 或 Layout 聚焦元件的 Collimate 上方选择或输入波长。每个宽带源独立记住当前查看值，重开工程恢复源参考值。Probe 保存波长和位置。默认参考波长被滤镜截掉时，程序在该支路的有效通带内选择最近波长，从上游重新计算光斑。手动指定的波长仍严格按通带判定，点击 Beam Profile → Reference wavelengths 恢复自动选择。若通带为空，该支路停止。滤前的光谱可从上游光段的 Probe 查看。

[分波长验收示例](beam-propagation-p8-p11.md) 按固定焦距和固定折射率计算，实际材料色散会改变结果。

## OPA / NOPA 两入三出

1. 连接两条入射光线、三条出射光线。在晶体 Properties 选择 OPA / NOPA。将 Pump、Seed、Signal、Idler、Residual pump 分别绑定到相应连线。按实际中心线画出非共线方向。宽带输出的波长建议留空。
2. 输入厚度、从入射面量起的生成深度以及各路折射率。泵浦须为单色，种子波长须大于泵浦波长。Signal 继承生成面 Seed 的直径和曲率，剩余泵浦线性透过。要查看 Idler 光斑，请填写生成面 Idler Ø 和折射率，Idler R 留空或设为零表示平面波前。
3. 在 Beam Profile 选择输出路径。在 Idler 路径输入闲频波长，程序会同步反算对应的种子波长。在 Maintenance 的 Beam Probe 保存指定截面及波长。选中 1600 nm 简并点时，仍可按输出连线区分 Signal 与 Idler。
4. 参看 [NOPA 验收工程](../regression/fixtures/NOPA_P10.opticraft) 和 [复查步骤](beam-propagation-p8-p11.md)。程序只计算候选波长和等效光斑，实际带宽、增益和方向需另行核对。

## 色散、焦移和折中准直

- 在透镜、晶体或比色皿的 Properties → Dispersion… 配置模型。Fixed 使用原固定值。实测表可从电子表格粘贴两列，第一列为递增的真空波长 nm，第二列为焦距 mm 或折射率。填写来源、温度和偏振，未知项可写 unknown。表外停止传播。
- 选择材料折射率表或预置熔融石英时，透镜需提供参考波长和该处的焦距。此估算适合空气中的单片薄透镜。晶体不同输入和输出分别设置。
- Beam Profile 选路径及透镜，查看各波长从该透镜起算的自由传播束腰位置。Beam Probe 选择宽带光段，在 Compare λ… 比较同一截面的光斑、束腰距离、瑞利长度和曲率。
- 在 Layout 选择有单条入射宽带光束的聚焦元件。Collimate 仅针对当前波长。Multi-wavelength… 可输入每行一组波长与权重，先 Preview 检查位移和剩余曲率，再 Apply move。Ctrl+Z 撤销。完整示例见 [P11 验收说明](beam-propagation-p8-p11.md)。

## 3D 光束信息

3D Layout 底栏显示 Envelope 倍率。存在宽带光束时，点击底栏 Spectrum 查看波长范围及参考波长，点击外部即可收起。导出 PNG 只保留场景，不叠加这些说明文字。

## Layout 和 Maintenance 的光束信息

开启模拟后，点击底栏 Beam details 查看倍率、光谱、探针读数和问题列表。需要排查时，在弹窗中打开 Beam Profile。画布保留光束和探针标记。
