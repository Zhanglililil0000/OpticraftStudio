# OpticraftStudio

[下载 Windows x64 版](https://github.com/Zhanglililil0000/OpticraftStudio/releases/latest) · [使用指南](docs/user-guide.md) · [MCP 接入](docs/mcp.md)

OpticraftStudio 是一款面向光学实验室的 Windows 桌面应用。你可以先画出激光经过哪些元件，再按实际尺寸把元件摆到光学平台上。搭建完成后，打开同一个项目就能查看元件型号、测点读数和维护记录。

| 工作区 | 可以做什么 | 可以得到什么 |
| --- | --- | --- |
| **Schematic** 草图 | 放置元件、连接光束、标注波长和料号、添加文本与虚线框 | PNG / SVG 光路图、CSV 元件清单 |
| **Layout** 台面 | 设置孔距和光高、调整摆位、比较路径长度 | 实尺布局、台面检查结果、3D 预览图 |
| **Maintenance** 维护 | 按元件记录功率、单脉冲能量和调节笔记 | 测点趋势和项目历史 |

光路长度按台面几何位置计算。检查结果可辅助规划安装空间，实际装配时仍需核对机械间隙和光学对准。

![内置光学元件与镜架的 3D 预览](docs/optics-3d.png)

[查看 48.6 mm 方形光学底座和滤镜架的装配示例](docs/user-guide.md#方形光学底座与滤镜架)

## 可选的光束模拟

[BeamPropagation.opticraft-dlc](dlc/BeamPropagation.opticraft-dlc) 是可单独复制的功能包。需要模拟时，在 **Settings → Manage DLCs → Install / Update Feature…** 选择文件，再选中 **Beam Propagation → Enable**。普通绘图、布局、手动调距、3D 和维护无须安装。详见[安装和停用](docs/user-guide.md#光束模拟功能包)及[开发说明](extensions/BeamPropagation/README.md)。

## 外部 AI 接入（0.2.0 起）

在 **设置 → 允许本机 MCP 访问** 开启当前工程的连接。外部客户端可比较几何路径、复核光学端口、求解位移台位置、调用已启用的 BeamPropagation，并提交修改预览。图像共享需另行开启。应用前由你在主程序确认，整批可一次撤销。默认关闭，切换工程后自动断开。详见 [MCP 接入与测试](docs/mcp.md)。

## 安装版与 DLC Editor

Windows 测试版提供安装程序和便携包。安装后从开始菜单启动 Opticraft Studio 或 OpticraftStudio DLC Editor。便携包需先完整解压，两个程序共用 `_internal`。如需自行构建 Windows 安装程序或 macOS 测试镜像，见[桌面打包与验收](packaging/README.md)。

无需改动主程序即可添加型号、类别、基于现有角色的自定义元件类型和装配接口。先用[参考池示例包](examples/ReferenceCell.opticraft-dlc)完成[第一份 DLC](docs/dlc-quickstart.md)。自定义计算算法需要主程序集成。

## 在 Windows 上从源码启动

准备 **64 位 Python 3.13**，下载并解压完整仓库。在包含 `start.cmd` 的目录打开 PowerShell，首次运行以下命令。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app\requirements.txt
.\start.cmd
```

以后直接双击 **start.cmd**。首次启动会准备本地元件库和内置模型。界面使用英文，下面的粗体名称与界面对应。

已有 Python 环境时，可在当前 PowerShell 窗口用 `$env:OPTICRAFT_PYTHON = 'D:\Anaconda\envs\py313\python.exe'` 指定解释器，按实际路径修改，并用同一个解释器安装依赖。两个启动脚本依次使用显式指定的解释器、项目内的 `.venv`、原开发环境 `D:\Anaconda\envs\py313\python.exe`。

草图符号栏支持中英文搜索。查看[光学元件图标与分类](docs/user-guide.md#常用光学元件)，了解两种回射器的区别。

## 先打开一个示例

1. 选择 **Project → Open**，打开 [TestSetup.opticraft](Test/TestSetup.opticraft)。它只使用内置模型，包含 10 个元件和 9 段光束。
2. 在 **Schematic** 按 **F** 查看全图。选中元件查看 **Properties**，再点光束查看传播方向和波长。
3. 切换到 **Layout**，用 **Display → Fit Optics** 查看元件分布，打开 **3D Preview** 查看装配。
4. 想修改示例时，先用 **Project → Save As** 另存一份。

## 从零画一条折转光路

1. **放置元件**　从 **Project → New** 开始。在 **Schematic Symbols** 中拖入光束入口、反射镜和探测器。让入口与镜子水平排列，探测器放在镜子上方。
2. **连接光束**　在 **New Beam** 输入 `532 nm`，按 **B**，依次点击入口、反射镜和探测器，按 **Esc** 结束。应看到两段有方向的光束，镜子随光路自动转向。
3. **生成台面布局**　进入 **Layout → Table Settings** 设置台面尺寸、孔距和光高，再点 **Sync from Schematic**。草图上的 100 mm 会对应台面上的 100 mm，已有摆位保持不变。选中元件，在 **Selection** 中调整 **Optical X/Y** 和 **Yaw**。
4. **检查并导出**　用 **Table Check** 定位重叠、越界或未摆放的元件。回到 **Schematic**，从 **Project** 菜单导出 PNG 或 SVG。用 **Parts List → Export CSV** 导出清单。
5. **保存与维护**　用 **Ctrl+S** 保存为 `.opticraft`。搭建后进入 **Maintenance**，选中探测器，点击 **Record Measurement** 记录读数。后续使用相同测点名和物理量即可对比趋势，录入后再次保存。

## 项目文件和模型库

- **换电脑或分享项目**　`.opticraft` 保存草图、台面、记录和模型引用。CAD 资源保存在本机元件库 `catalog.sqlite3` 中。用到可选模型时，请一并提供对应版本的 `.opticraft-dlc` 包。
- **找不到符号或模型**　在 **Settings → Manage DLCs** 检查包是否启用。平移台随内置包提供。用 **Install DLC…** 安装 `dlc/WHFGroup.opticraft-dlc` 中的比色皿和 CVBG 模块。
- **启动时报缺少模块**　确认安装依赖和启动使用同一个解释器。若提示找不到 `py`，可将第一条命令中的 `py -3.13` 换成已安装的 Python 3.13 解释器路径，在引号前加 `&`。

## 示例与开发测试

`Test/` 只放可供用户打开的内置库工程。除基本操作示例外，还有[透镜聚焦](Test/BeamFocus_P1.opticraft)和[分束支路](Test/BeamBranches_P2.opticraft)。查看模拟结果时需安装上文的可选光束模拟包。自动化测试位于 `regression/`，复杂工程和参考图位于 `regression/fixtures/`。

## 继续阅读

- [完整操作指南](docs/user-guide.md)涵盖快捷键、平移台、光路长度、工程图、采购信息和维护记录。
- [DLC 制作指南](docs/dlc-authoring.md)介绍如何用 `start_dlc_editor.cmd` 制作模型包。
- [开发文档](docs/README.md)和[代码目录](docs/user-guide.md#目录)介绍模块分工、设计与验收标准。
- [后续开发计划](docs/roadmap.md)与[基础版文件清理清单](docs/baseline-cleanup.md)供维护者查阅。

在项目根目录运行回归测试。调试新元件库时，可用第二条命令指定一个新的数据库文件并跳过内置包安装。`--empty` 不会清空已有数据库。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s regression
.\start.cmd --empty --db .\test.sqlite3
```

## 致谢

感谢 Jiahao Lyu 开源的 OpticalDesigner（Optical Layout Designer）。该项目为 OpticraftStudio 早期的光路布局、三维预览及部分绘图素材提供了参考。沿用素材的 MIT 许可随 `assets/reference/LICENSE` 保留。内置几何由项目脚本生成，详见[模型来源与重建](docs/builtin-cad.md)。 [Optical Layout Designer](https://github.com/FrankLyu/Optical-Layout-Designer)
