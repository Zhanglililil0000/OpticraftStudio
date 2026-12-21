# Beam Propagation P8–P11 开发计划

2026-12-18 · 独立功能包 0.14.0 待用户验收。下文各阶段版本为历史记录，[安装说明](user-guide.md#光束模拟功能包)以当前发行版为准。P8–P11 已实现，复查旧示例请使用与当前主程序匹配的最新功能包。[已有功能与验收](beam-propagation-plan.md) · [进度记录](../DEVELOPMENT.md)

## 目标与阶段边界

以 [AI_NOPA.opticraft](../regression/fixtures/AI_NOPA.opticraft) 的白光种子臂和 800 nm 泵浦臂为贯穿案例。先表示光谱，再追踪光谱通过元件后的变化，最后处理参量转换与色散。各阶段独立交付，完成后记录版本、测试结果、已知限制和验收截图，交由用户检查再进入下一阶段。

| 阶段 | 用户可以完成的操作 | 前置条件 | 验收重点 |
| --- | --- | --- | --- |
| P8 | 定义宽带光源和 YAG 白光，查看参考波长的光斑 | P7 | 旧项目兼容，白光与单色光可区分 |
| P9 | 设置滤光片，在不同波长查看包络与探针 | P8 | 截止、阻断、分支独立和参考波长切换 |
| P10 | 指定 BBO 的泵浦与种子，分配三路输出 | P9 | 能量关系、角色明确、异常定位 |
| P11 | 比较色散导致的束腰、焦移和准直差异 | P9 的分波长计算，联调 P10 | 材料有效范围、固定焦距回退与多波长验证 |

## 共用约定

- 主程序管理工程读写和视图入口，模拟参数面板与计算由独立的 Beam Propagation 功能包提供。Beam Simulation 仍仅控制显示。禁用、卸载或更新功能包不应丢失工程输入。
- 波长统一使用真空 nm，光程坐标及束腰直径用 mm，显示直径沿用 1/e² 定义。光谱范围描述存在的波长，不自动假设功率、平坦谱或转换效率。
- 以元件和有向连线的稳定 ID 绑定输入、输出与探针。旧的单波长字段继续可读。建议用带版本的扩展字段保存光谱和端口角色，不向现有只允许数值的元件参数字典写入数组。保存用户输入，运行时推导各段的光谱与 q 参数。
- 一条几何连线承载多个光谱采样点。追迹时区分分支、入射方向和波长，不能让首个波长的访问记录阻止其余波长通过。分束后的筛选只影响本支路，回射器和共用透镜保留现有几何行为。
- 参考波长用于默认展示和单波长准直。手动设置的参考波长被截掉时提示改选，不能用被阻断的波长继续计算。所有近似值、缺失参数和停止原因应标注到具体元件或光段。

## P8 · 宽带数据与 White Light Generation

**入口**　Light Source 和 Beam Entry 增加 Monochromatic、Broadband、White Light。晶体 Properties → Process 追加 WLG，保持既有过程编号不变。

**输入与计算**

1. 定义波长上下限、参考波长和等效源参数。校验波长为正、下限小于上限、参考波长在范围内。
2. YAG 入射仍由上游光源决定。指定晶体厚度、等效生成深度、折射率和等效束腰。生成深度必须落在晶体内。默认在生成面建立新束腰，沿剩余介质厚度传播，不直接复制泵浦 q。
3. 理想高斯模式下，由束腰直径和波长计算发散角。若允许输入实测发散角，需明确半角、所在介质与换算模式，避免把相互矛盾的束腰和发散角同时作为独立约束。
4. 首阶段只传播参考波长。Schematic、Layout、3D 统一标识宽带光束，白光使用渐变及范围标签，红外段保留明确数值。渐变只表示光谱类别。Beam Profile 和 Probe 标明当前参考波长。

**验收**　新建独立测试副本。800 nm 进入 3 mm YAG，示例设置 450–1600 nm、参考 1200 nm、生成深度 1.5 mm。验证输入仍为 800 nm，输出标识宽带，参考波长可用于 L2 准直。验证超界报错、保存重开、停用再启用，以及 P1–P7 回归。示例范围和深度不代表该项目的实测光谱。

**限制**　WLG 是等效源，不从脉冲能量、材料或聚焦条件预测超连续谱、时域啁啾或损伤阈值。

### P8 实测与复查

1. 重启新版主程序，在 Settings → Manage DLCs 安装或更新 [BeamPropagation.opticraft-dlc](../dlc/BeamPropagation.opticraft-dlc) 至 0.10.0 并启用。示例位移台由内置包 1.9.0 起提供。
2. 打开 [WhiteLight_P8.opticraft](../regression/fixtures/WhiteLight_P8.opticraft)。[原理图](wlg-schematic.png) 中检查 YAG 前的 800 nm 和后续六段渐变光路。[Layout](wlg-layout.png) 开启 Beam Simulation，在 [3D](wlg-3d.png) 中检查光谱与参考波长。LP 1000 仅透传，两臂停在 BBO 入口。
3. 在 Maintenance → Beam Probe 选择 WLG 路径。[生成至出口段](wlg-probe.png) 的起点直径为 40 µm，出口约 51.01 µm。算例取输入折射率 1.82、输出折射率 1.81。参考波长 1200 nm 在介质内的理想远场半角约 10.6 mrad。选 L2 点击 Collimate，检查出射波前，Ctrl+Z 撤销。
4. 将参考波长改成 1700 nm，检查超出范围的提示。恢复后保存重开，停用再启用功能包，检查光谱仍在。原工程 AI_NOPA 保持原样。

P8 沿用数值型 beam_parameters。光源以 spectrum 取值 0、1、2 表示单色、宽带、白光，缺省为单色。WLG 为 process 6。范围使用 min_nm、max_nm，参考波长在光源使用 nm，在晶体使用 generated_nm，等效束腰直径使用 gen_diameter。只保存输入，运行时重新推导光段标识。

## P9 · 滤光与分波长传播

**入口**　Filter 增加 Transparent、Long Pass、Short Pass、Band Pass，旧滤镜默认 Transparent。Profile、Probe 和 Collimate 共享通过光谱的波长选择器，显示当前波长和范围。

**计算**

1. 首版采用含边界的理想通带，输出为入射光谱与通带的交集。空交集停止该支路，单点交集仅保留该波长。单色光使用相同规则。不得根据元件名称猜测截止值。
2. 默认采样通带两端、参考波长和用户关注点，去重后逐波长计算 T/S 两轴。先使用固定焦距与用户指定的折射率，明确标注未计入材料色散。切换波长只改变查看对象，点击 Collimate 才移动元件。
3. 支持多曲线对比，探针保存光段、位置及波长。移动元件或更改光谱后，失效的观察点保留并说明原因。显示倍率不影响读数。设置采样上限，拖动时优先更新当前波长。

**验收**　输入 450–1600 nm，经 LP 1000 后为 1000–1600 nm，保留 1200 nm，阻断 800 nm。再经 SP 1300 后为 1000–1300 nm。验证不相交通带、边界值、被截掉的参考波长，以及 PBS 另一支路不受影响。验证相同参数下单点计算与原单色传播一致。

### P9 实测与复查

1. 重启主程序，在 Settings → Manage DLCs → Install / Update Feature… 选取 [BeamPropagation.opticraft-dlc](../dlc/BeamPropagation.opticraft-dlc)，启用 0.11.0。
2. 打开 [Filters_P9.opticraft](../regression/fixtures/Filters_P9.opticraft)，在 [Schematic](filter-schematic.png) 选择 LP 1000。Properties 应显示 Long Pass，下截止 1000 nm。先前示例 WhiteLight_P8 的同名滤镜仍透明。
3. 在 [Layout](filter-layout.png) 打开 Beam Simulation，进入 [Beam Profile](filter-profile.png) 选择 YAG 至 BBO 的路径。滤前为 450–1600 nm，滤后为 1000–1600 nm。初始显示 1200 nm 和两端点的曲线。输入 1350 nm 即可再对比一条曲线。当前波长、端点、范围内的参考值和同源探针按此优先级去重，最多七条波长曲线。拖动期间只计算当前选择。
4. 在 Maintenance → [Beam Probe](filter-probe.png) 选 L3 至 BBO 段终点。未移动元件时，1200 nm 和 1350 nm 的光斑直径分别约为 109.70 和 112.03 µm。保存 1350 nm 探针，将 LP 改到 1400 nm，探针保留并提示不可用。恢复 1000 nm 后可重新查看。
5. 在 Layout 选滤镜前的 L2，切到 800 nm。此时白光的 800 nm 分量停在 LP，另一支路的 800 nm 泵浦仍可到达 BBO。在 Profile 选择通过的波长可恢复下游包络。切换波长不修改元件位置和源参数，只有点击 Collimate 才按当前选择调节。检查 [3D](filter-3d.png) 中的当前波长。
6. 串联 SP 1300、单点通带、截止边界、空交集及 PBS 分支隔离由自动化测试覆盖。示例台面只放置 LP 1000。P9 采用固定焦距、固定折射率和理想硬截止，不计算功率、实际透过率曲线或材料色散，传播终点为 BBO 入射面。

### 0.13.2 串联滤镜复查

打开 [FilterCascade.opticraft](../regression/fixtures/FilterCascade.opticraft)，在 Layout 开启 Beam Simulation。[画布](filter-cascade.png) 不再叠加模拟信息。点击[底栏 Beam details](beam-status.png) 可查看倍率、光谱、观察点和诊断。

示例在 L3 后增加长通 FL1。LP 1000 与 FL1 的交集为 1300–1600 nm。初始参考 1200 nm 不通过，程序从上游重新追迹 1300 nm，保持 YAG 的参考值和另一支路不变。通过上游选择器手动指定 1200 nm 时，FL1 应阻断该波长。使用 Beam Profile → Reference wavelengths 可恢复自动显示。空交集和受阻单色光不会自动换波长。

## P10 · OPA / NOPA

**入口**　晶体新增 OPA / NOPA。用户明确绑定 Pump、Seed 两个输入和 Signal、Idler、Residual Pump 输出，按连线 ID 保存，不依赖绘图顺序、元件名称或波长排序。非共线方向沿绘制中心线。

**计算**

1. 首版泵浦只取一个波长。对每个通过滤镜的种子采样点，令信号波长等于种子波长，按 `1/λᵢ = 1/λₚ − 1/λₛ` 计算闲频。要求差值为正，保留信号与闲频的逐点对应关系。简并点依靠端口角色区分。
2. Signal 可近似继承生成面 Seed 的光斑和曲率。Idler 由用户指定等效生成束参数，未定义时仍可显示波长关系并标记光斑未计算。剩余泵浦按原波长线性传播。输出仅表示候选谱段，不推断增益带宽。
3. 报告缺少父束、重复角色、输入失配、非法频率组合及输出标注明显冲突。保留已有 SHG、Crossed SHG、SFG、DFG 的行为。

**验收**　800 nm 泵浦和 1200 nm 种子对应 1200 nm Signal、2400 nm Idler、800 nm 剩余泵浦。交换输入创建顺序，结果应一致。再验证 1600 nm 简并、无有效种子和手动输出冲突。用 AI_NOPA 副本贯通白光、滤光、延迟臂、BBO 及三个输出。

**限制**　不自动求解非共线相位匹配角、增益、能量分配、空间走离、群延迟或脉冲重叠。波长关系成立不能证明实际可以放大。

### P10 实测与复查

1. 使用更新后的主程序，在 Settings → Manage DLCs → Install / Update Feature… 选择 [BeamPropagation.opticraft-dlc](../dlc/BeamPropagation.opticraft-dlc)，启用 0.12.0。
2. 打开 [NOPA_P10.opticraft](../regression/fixtures/NOPA_P10.opticraft)。在 [Schematic](opa-schematic.png) 选择 BBO，检查 Process 为 OPA / NOPA。Pump 来自 L4，Seed 来自 L3。Signal 通往 L5，Idler 通往 Idler stop，Residual pump 通往 Pump stop。下拉项附有连线 ID 前六位，工程保存完整 ID。
3. 在 [Layout](opa-layout.png) 打开 Beam Simulation，对照 [3D](opa-3d.png) 检查三路出射。YAG 的白光经 LP 1000 后保留 1000–1600 nm。BBO 上方为 Idler，中间为剩余泵浦，下方为 Signal。
4. 在 [Beam Profile](opa-profile.png) 选择 Idler。输入下表的闲频波长，在 Signal 路径核对配对值。三种情况下剩余泵浦都保持 800 nm，切换波长不移动元件。

| Seed / Signal (nm) | Idler (nm) | 验收点 |
| ---: | ---: | --- |
| 1000 | 4000 | LP 截止点 |
| 1200 | 2400 | 默认参考值 |
| 1600 | 1600 | 简并时仍有两条独立光路 |

5. 在 Maintenance 的 [Beam Probe](opa-probe.png) 选择 Idler stop 上游光段的终点，设为 2100 nm。示例读数约 4.449 mm，选择已保存的探针可回到该波长。
6. 在 BBO 清空 Idler Ø，检查 Profile 提示对应的闲频波长和缺失的光斑输入，Signal 与泵浦仍有读数。撤销后在滤镜上游选 800 nm 种子，确认滤镜阻断种子，剩余泵浦独立传播。重复分配端口、删除连线或给闲频出口标错波长时，检查 Profile 的定位提示。

示例以 1 mm BBO 内 0.5 mm 为生成位置。泵浦、种子、信号折射率均取 1.65，闲频取 1.64。默认 Seed 在生成面的直径约为 108 µm，Signal 继承该值。Idler 直径示例取 120 µm，波前为平面。这些固定值仅供软件验收。图中 1600–4000 nm 是按能量关系得到的候选范围，未校核材料透过范围或相位匹配。级联使用闲频作下一块晶体的种子时，需用新的 Beam Entry 定义输入。

## P11 · 材料色散与多波长准直

**入口**　透镜可选择固定焦距、实测 f(λ) 表或材料模型。晶体可选常数折射率或带温度、偏振和有效范围说明的 n(λ) 数据。旧工程保持固定参数。

**计算与显示**

1. 优先支持实测表和明确的插值区间，超出范围停止该波长并给出提示。材料模型记录来源、公式版本、单位及适用条件。只有材料名而无几何或参考焦距时不得推断镜片焦距。
2. 每个波长独立计算焦距、介质传播、束腰位置、直径、瑞利长度及出射曲率，保留 T/S 轴。Profile 增加焦点位置随波长变化的对比，Probe 可读同一截面的多波长结果。
3. 沿用 P7 单一参考波长准直。另行提供可选的多波长折中位置，先展示权重、各波长残余曲率和位移，再由用户应用。移动仍须检查台面边界、方向、相邻元件和机械干涉，支持单次撤销。

**验收**　固定 f 和固定 n 时复现 P9。用已知焦距表核对节点值、插值、越界提示和焦点移动方向。用单个波长验证与 P7 一致。折中位置应报告各波长的剩余误差，不能将其显示为全谱完全准直。

### P11 实测与复查

1. 重启更新后的主程序，在 Settings → Manage DLCs → Install / Update Feature… 选择 [BeamPropagation.opticraft-dlc](../dlc/BeamPropagation.opticraft-dlc)，启用 0.13.2。打开 [Dispersion_P11.opticraft](../regression/fixtures/Dispersion_P11.opticraft)。
2. 在 Schematic 选 L2 → Properties → [Dispersion…](dispersion-data.png)。示例在 L2、L3 和 YAG 输出使用合成测试表，只验收软件行为。L2 在 1000 和 1200 nm 处的焦距分别为 99 和 100 mm，输入 1100 nm 时线性插值得到 99.5 mm。旧工程未设色散的元件保持固定值。
3. 打开 Layout → Beam Simulation，在 [Beam Profile](dispersion-profile.png) 选择 Signal 路径和 L3。下表是未移动时从 L3 出射面起算的自由传播束腰位置。正值朝下游。若后续经过晶体或其他光学元件，实际束腰需继续沿光路追迹。
4. 在 Maintenance → Beam Probe 选择 L3 → BBO 段终点，点击 [Compare λ…](dispersion-probe.png)。这里是 BBO 入射面。T / S 分列显示在同一单元格，Ø 为 1/e² 直径，Δz 是从探针截面到自由传播束腰的有符号距离。

| 波长 (nm) | L3 焦距 (mm) | 从 L3 起算的束腰位置 (mm) | BBO 入口直径 (µm) |
| ---: | ---: | ---: | ---: |
| 1000 | 247 | +248.0350 | 129.25 |
| 1200 | 250 | +257.3309 | 109.70 |
| 1600 | 255 | +275.2023 | 425.67 |

5. Layout 选 L2 → [Multi-wavelength…](dispersion-balance.png)。L2 位于 LP 1000 前，默认采样 450、1200、1600 nm。三个权重均为 1 时，位移约 +0.76813 mm，剩余曲率依次为 −0.275329、+0.039367、+0.235467 m⁻¹。若只关心滤镜后的通带，可手动改为 1000、1200、1600 nm。更改输入后必须先 Preview，再 Apply move，Ctrl+Z 一次撤销。单独保留 1200 nm 时应和 Collimate 一致，位移约 +1.16030 mm。
6. 将 L3 表格的下限改为 1050 nm，1000 nm 的传播应在 L3 停止并显示范围错误。其余有效波长和泵浦支路可继续。Profile 中的 Reference wavelengths 用于恢复参考波长。检查后撤销或重开示例。

#### 模型边界

- 实测表按真空波长线性插值，覆盖端点，不外推。每个输入和输出可独立给定 n(λ)。温度、偏振和数据来源是适用条件记录，不自动修正温度或求解双折射。
- 预置熔融石英采用 [Malitson 1965](https://doi.org/10.1364/JOSA.55.001205) 的三项 Sellmeier 公式，内部版本 silica-malitson-1965-v1，20 °C，各向同性，210–3710 nm，公式波长单位 µm。[系数记录](https://github.com/polyanskiy/refractiveindex.info-database/blob/main/database/data/main/SiO2/nk/Malitson.yml)。材料模式下薄透镜在空气中的焦距按 f(λ) = f₀ [n(λ₀) − 1] / [n(λ) − 1] 估算。复合或消色差透镜宜输入直接测得的焦距表。
- 折中位置以各波长单独准直的大束腰解为搜索区间，数值最小化所选主轴出射曲率的加权平方和。可指定 1–7 个不同波长和正权重。要求各点有单独解且满足入射方向和光路约束。应用前检查目标位置的台面范围、二维投影重叠、相邻元件、锁定及位移台绑定。未计算连续移动路径的三维碰撞。

## AI_NOPA 的迁移检查清单

规划时的旧样例曾将种子光段显式标注为 400 nm。各阶段仅在独立验收副本中进行下列调整，原工程的当前设置以实际文件为准。

- P8 将 YAG 改为 WLG，核对实际厚度和等效束腰，清除种子臂旧的 400 nm 强制标注，保留泵浦臂 800 nm。
- P9 将 LP 1000 配置为长通，确认 BBO 前的参考波长仍在通过范围内。
- P10 明确分配 BBO 两入三出，核对生成波长。P11 有材料或实测数据后再评价色差。
- 每个阶段保留一份可复现示例、自动测试和用户验收说明。用户原始工程不随升级自动改写。
