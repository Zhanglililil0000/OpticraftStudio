---
name: design-opticraft-path
description: 在 OpticraftStudio 中使用已有模型创建、修改和验证 .opticraft 光路原理图及台面布局。适用于多臂干涉、延迟线、非线性频率转换与一般光学系统设计。
---

# 使用现有元件设计光路

以仓库根目录为工作目录。若用户限定手动操作，只走界面。允许非可视化设计时，使用 app 下的原生模型和保存 API。不要直接拼 JSON、写用户目录数据库或为补足模型而修改程序。已有项目先用 Project.load 读取，保留未要求修改的标注、测量和装配。

## 从实验目标到连接图

1. 区分激光器输出、晶体实际泵浦、种子和目标输出。记录未指定的波长、偏振和选型假设。参量过程校验真空波长倒数关系，分别考虑交角、折射与相位匹配。注明宽带光用哪一波长代表。
2. 按 Test/test_default_optics.py 初始化离屏 QApplication、临时 Catalog、install_builtin_file 和 ComponentPalette。仅用现有型号。用 palette.snapshot() 和 MainWindow.add_component，或用 Project.make_component 配合 preferred_builtin_mount，再按 id 注册。给实例写简短 label 和具体 notes，区分 CAD 包络和目标规格。
3. 每段用 Project.store_beam 存 Beam。分束器明确 reflected 和 transmitted，波长变化从转换元件出射端开始。画出剩余泵浦和闲频去向。添加 SchematicMark 标注支路，避开光束。用 store_beam_path 保存有序 BeamPath，设 beam_path_reference。比较两臂时用相同起止元件。

## 从原理图到台面

1. 原理图 y 向下，台面 y 向上。用 resize_board 和 place 设置尺寸及 Placement。光轴优先时选 optical 基准，孔位优先时用 mount 并重新计算端口。不要为消除检查提示而盲目吸附。
2. BoardView(catalog=cat) 先 refresh_footprints(project)，再 render_project(project, None)。用 layout_orientation.mirror_placement 解镜面角度，align_placement 对准透镜和分束器并检查返回消息。移动相邻元件后重新求解。多光束晶体需单独复核各射线与实际端面的交点。
3. 延迟镜对沿共同方向平移时，确认两段光程变化同号，并检查移动区内元件。compare_paths 累加相邻端口间的几何距离，需另算元件内部传播和群延迟。不能据此宣称时间重合、相位匹配或增益已验证。

## 保存与复核

使用 main.py 的 write_project 流程，由 catalog.dlc_requirements(assembly_models(project.components.values()), project.dlc_requirements) 生成依赖，传入 Project.save。再用 Project.load、MainWindow.set_project 检查依赖和原理图，必要时调用 schematic_export.export_schematic。检查标签重叠、出射方向、光束穿挡及台面问题。

## 紧凑布局与调节空间

- Schematic 和 Layout 分开排版、分别导出检查。原理图按光束传播顺序布置，区分泵浦、种子、信号和闲频。将联动负载与位移台放在同一虚线框内，框线避开型号和标注。改变焦距后同步更新元件名、规格和备注。检查应用实际渲染结果，元件图标中心与标注原点可能不同。
- 紧凑化时检查各光束端口之间的通道，按预计光斑和调节余量加宽，排查与无关镜架的交叠。对各行程组合记录最窄的独立装配间隙。只有元件互不重叠仍不能证明光束通畅。沿用用户指定的项目文件，未请求时不额外保留版本副本。

- 优先缩短无功能的空程。折叠前后比较台面面积，并保留焦距、交角、时间零点调整范围。检查折返点的入射面、出射端口和回程净空。原理图调用 orient_schematic_edit，屋脊镜的出射位置有横向偏移。
- 先确认用户安装的 DLC。在临时 Catalog 中按需加载已有包。位移台用 stage_payloads 关联实际负载，调用 validate_stage_payloads。核对台面高度、移动面、螺孔、旋钮朝向和手指空间。用 carry_stage_payloads 从同一初始位置计算端点和中点。分别检查光束通道和机械外形。记录偏孔、所需夹具与未模拟的安装件。
- 用 optic_purchase 的 PurchasePart.specifications 填写可检索参数，镜架另填 mount_purchase，notes 解释调节方法和假设。不要虚构采购型号。光源注明脉宽、频率、能量和光斑定义，未知值明确待测。透镜写焦距与设计波长，反射镜写入射角和镀膜，晶体写材料、尺寸、切角约定、偏振和通光波段。核对 CAD 厚度与实物差异。
- 时间匹配应另列玻璃群延迟和回射器内部路程。用实测零延迟校准扫描中心。缺少能量、脉宽或光斑数据时不能确认损伤裕量和增益。

使用运行本程序的 Python 环境进行只读检查。默认库项目省略 --dlc，外部包可重复传入。--strict-specs 仅检查参数是否为空。四轴以内组合抽查端点与中点，更多轴逐一检查。断链、未放置、越界、重叠等返回非零，孔位偏差单列为警告。抽查不能代替连续运动和实物装配验证。

```powershell
python -B skills/design-opticraft-path/scripts/check_layout.py Test/AI_NOPA.opticraft --dlc dlc/ThorlabsModels.opticraft-dlc --strict-specs
```
