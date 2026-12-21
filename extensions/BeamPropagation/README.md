# Beam Propagation 0.14.0

Layout 与 Maintenance 的模拟信息收纳至底栏 Beam details。宽带参考波长被滤除时，默认在该支路通带内取最近波长重新追迹。手动选波长仍按指定值计算。[串联滤镜示例](../../regression/fixtures/FilterCascade.opticraft)。

3D 光谱参数收纳至底栏 Spectrum，Envelope 倍率只在底栏显示。[PNG 示例](../../docs/preview-clean.png)

P11 支持每个元件的焦距表、折射率表、熔融石英材料模型、焦移对比、同截面多波长探针及折中准直。主程序保留工程数据校验，插值由功能包处理。[验收示例](../../regression/fixtures/Dispersion_P11.opticraft) 中的数据仅供测试。

P10 通过晶体的 opa_ports 字段绑定五条连线，支持 OPA / NOPA 候选波长、成对切换种子和闲频、独立剩余泵浦与等效闲频光斑。需同步更新主程序。

P9 新增理想通带、分波长 T/S 传播、Profile 多曲线、带波长的 Probe 和准直。

P8 支持宽带源与 WLG 等效束腰，按参考波长传播。详见 [验收步骤](../../docs/beam-propagation-p8-p11.md)。

本目录是功能包的开发源。发布文件位于 [BeamPropagation.opticraft-dlc](../../dlc/BeamPropagation.opticraft-dlc)。模型包的 CAD 编辑器不处理功能包。

| 文件 | 职责 |
| --- | --- |
| manifest.json | 功能标识、API 与版本 |
| component_ui.py、preferences_ui.py、balance_ui.py | 元件参数、显示倍率和准直操作 |
| beam_spectrum.py、wavelength_ui.py | 光谱传播与波长选择 |
| dispersion.py、dispersion_ui.py | 色散计算与编辑 |
| gaussian_beam.py | 空气中圆高斯束、薄透镜、分支与观察点读数 |
| media.py | 平面介质传输、父束选择、交叉 SHG 场乘积、频率转换与生成面 q 参数重建 |
| network.py | 从元件参数和有向连线按 T/S 两轴计算曲面镜、共用透镜、双程 PBS、CVBG 原路返回和回射器内部段，返回局部问题 |
| beam_surface.py | 从 T/S 直径生成椭圆截面、三维网格及观察环 |
| beam_overlay.py | Layout 和 Maintenance 包络、标记、显示倍率及单入射准直求解 |
| beam_profile.py | 光斑直径曲线、焦点、观察点和透镜比较 |
| beam_simulation_ui.py | 分支分析、焦距试算及观察点编辑 |
| test_gaussian_beam.py | 安装包回归用例，由 regression/test_gaussian_beam.py 接入全量测试 |

从仓库根目录执行以下命令。测试使用构建后的包。

```powershell
& D:\Anaconda\envs\py313\python.exe extensions/BeamPropagation/build.py
$env:QT_QPA_PLATFORM = "offscreen"
& D:\Anaconda\envs\py313\python.exe -m unittest discover -s regression
```

build.py 对固定文件列表生成确定性 ZIP，同时将包的 SHA-256 写入 app/trusted_features.py。只对已审核的本地源运行构建。修改代码后重新构建，重启主程序，并通过 Manage DLCs → Install / Update Feature 安装、启用。发布时同步提供匹配的主程序校验记录。当前仅支持此功能包，无法在旧主程序上任意加载新版本代码。

安装将校验通过的归档复制至本机 catalog.sqlite3 同级的 features 目录。停用保留本地包，移除只删除已安装副本。运行时无需本开发目录。项目扩展数据随 .opticraft 保留。

[验收示例与限制](../../docs/beam-propagation-plan.md)
