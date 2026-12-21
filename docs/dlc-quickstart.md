# 用 DLC 扩展 OpticraftStudio

如果你想把实验室自制的器件放上台面，可以在 DLC Editor 里完成建库、预览和打包。接收方只需安装一个 `.opticraft-dlc` 文件。主程序和编辑器分别启动，制作元件包不需要安装 Python。

## 先试一个能打开的例子

[ReferenceCell.opticraft-dlc](../examples/ReferenceCell.opticraft-dlc) 是一个教学用参考池。也可以直接打开[可编辑草稿](../examples/ReferenceCell/manifest.json)所在目录。尺寸是人为设定的包络，没有材料、内部流道或真实产品参数。

1. 在 DLC Editor 选择 **Open DLC…** 打开示例，或用 **Open Folder…** 选择 `examples/ReferenceCell`。在 **DLC Component Types…** 中查看 Reference Cell。它使用 `samples.cuvette` 的符号和装配规则。**DLC Categories…** 将型号归入 Samples and General 下的 Teaching Cells。
2. 点击 **Validate**。在主程序选择 **Settings → Manage DLCs → Install DLC…** 安装示例包，确认已启用。在 **Component Library** 中查找 Reference Cell 20 mm，查看俯视图和立体模型。
3. 在 Schematic 搜索 `Reference Cell`，放入一个参考池。添加 Beam Entry 和 Beam Dump，依次连接。进入 Layout 同步摆位，先把参考池偏航设为 0°。
4. 参考池外形为 20 × 12 × 32 mm，底面中心是安装点，光学中心高 16 mm。以光学中心定位在 (200, 150) mm 时，入射点和出射点应分别是 (190, 150) 和 (210, 150) mm。把偏航改成 90°，两点应变为 (200, 140) 和 (200, 160) mm。若方向相反，请检查正向轴和端口法向。
5. 试做自己的副本。将 **Pack ID** 改为 `mygroup.cells`，填写自己的发布者及名称，将 **Model ID** 改为 `mygroup.cell-20`，更改型号名。用 **Save As…** 保存为新文件，再安装。保留原包时，两个包可以同时存在。

## 不修改主程序，可以改变什么

| 想做的事 | 做法 | 主要限制 |
| --- | --- | --- |
| 把自制器件加入元件库 | 新建型号，导入 STEP、STP、STL 或 PLY，校准并生成 VTP 和 SVG | 核对单位和文件轴。网格不会自动给出真实光轴 |
| 让课题组按习惯检索 | 自定义包名、类别、型号和类型名称，按包组织多个型号 | 类别决定浏览位置。自定义类型须选已支持的基础角色 |
| 创建专用器件类型 | 例如把流通池和静态池分别定义为两种样品池，均继承 `samples.cuvette` | 复用现有符号、属性和行为。不能给每个包任意新增绘图工具、符号逻辑或属性面板 |
| 改善台面识别 | **Choose Top View…** 替换自包含 SVG，**Choose Thumbnail…** 设置图片 | 俯视图、缩略图、原理图符号用途不同。替换 SVG 不会改变三维几何或端口 |
| 给分束器标定光束连接位置 | 在 **Geometry / Interfaces…** 设置光学输入、输出、反射和透射端口 | 只读取程序认识的端口名。新增字段不能定义第五个独立光路分支 |
| 定义镜片和镜架装配 | 分开建模，填写背面、座面、反射面及已知配合尺寸 | 支持的装配组合由基础角色决定。缺少实测数据时保留待校准状态 |
| 制作可移动的位移台 | 使用 translation_stage 类型，在 VTP 中标记固定与活动面，填写行程 | 当前实现沿局部 X 轴移动。新运动机构、旋转关节或多轴控制需要程序支持 |
| 保存额外说明 | 在草稿中保留来源、参数与几何说明 | 自定义参数不会自动进入仿真公式或采购清单 |

**能否给用户直接发一个全新算法？** 当前普通元件包只承载数据和模型。可选的 Beam Propagation 使用单独的功能包入口。当前主程序仅加载已登记且文件摘要完全匹配的发行包，并检查功能 ID 与 API。自行改写功能包后，即使文件名、版本和扩展名相同也无法在原版主程序里运行。开发新求解器、导入器、面板或仪器驱动，需要维护者提供主程序集成和匹配的发行版。DLC Editor 只制作元件包。

## 从自己的 CAD 开始

1. **New DLC**，填写 DLC Name、Publisher 和 Pack ID。包 ID 使用稳定的小写命名，例如 `mygroup.optomechanics`。不要使用内置包 ID `opticraftstudio.defaults`。
2. **Add Model**，填写名称和唯一的 Model ID。优先选择匹配的 Component Type。如果只是想换分组，改 Category 即可。纯支架等没有独立原理图符号的型号在装配选型中使用。
3. **Import / Align CAD…**，选择原件，核对毫米比例。指定互相垂直的 forward 和 up，分别映射到局部 +X 和 +Z。设置安装点 anchor 与光学点 optical_point。用包围盒估算后仍要核对实物尺寸、孔位和光高。
4. **Geometry / Interfaces…** 填写已确认的数据。端口名包括 `optical_input`、`optical_output`、`reflected_output`、`transmitted_output`。位置按原始 CAD 的毫米坐标填写。面法向指向器件外侧。示例的[型号记录](../examples/ReferenceCell/parts.json)可直接对照。
5. **Validate → Save As…**，另存完整包。在主程序安装，复查 2D、3D、90° 转向、对应支架和光束端点。验证通过表示格式和资产可读，实际装配、净空和光学性能仍需单独检查。

## 发布和升级

- 同一产品更新时保留 Pack ID 与 Model ID。打开已发布包修改并另存时，编辑器会为发生变化的同修订型号递增修订。始终带齐该包仍要提供的型号，保留旧发行文件作回退。
- 新项目通常按包和型号读取当前启用的发行版。先在测试库安装旧包再升级，打开旧项目检查几何、标注和装配。仅有旧项目文件无法还原缺失的模型资产。
- 分享时附上所需包、版本说明、CAD 来源和允许分发的范围。元件包包含原始几何。发布前确认原件和图片可随包提供。
- 若找不到元件，依次检查包是否启用、类型是否有可用原理图角色，以及当前搜索词。同一基础角色的多个商品通常在型号选择中区分。校验值不符时用编辑器重新导入和导出。

需要批量生成、调节位移台行程或定义装配面时，继续阅读[字段和打包说明](dlc-authoring.md)。源码中的 `app/library_types.py` 列出全部基础类型，`app/component_pack.py`、`app/mirror_assembly.py`、`app/stage_motion.py` 实现校验，`app/feature_loader.py` 与 `app/beam_preferences.py` 定义当前功能包入口。
