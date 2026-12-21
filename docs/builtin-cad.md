# 内置 CAD 来源与重建

OpticraftStudio Defaults 2.0.0 提供 38 个通用布局模型，包括 23 个 STEP 和 15 个 STL。模型表达安装位置、光路接口、外形和行程。螺纹、紧固件、调节结构和光学表面经过简化。请按实物资料核对采购、加工及精密碰撞间隙。

## 来源记录

项目延续已有的名义尺寸、坐标及装配约定。早期参数可能参考过公开规格，历史记录不足以追溯每个数值。此次对缺少完整建模记录的 16 个早期型号和两款厂商位移台重新设计实体。其他 20 款由项目已有的几何算法重建，低平台的截面与孔位整理到新脚本中。生成过程无需旧包、厂商文件、图纸、截图或网络资源。

| 源码目录 tools 下的文件 | 数量 | 建模内容 |
| --- | ---: | --- |
| default_solids.py | 19 | 反射镜、四种镜架、光阑、两种波片、两种分光立方体、光源、入射标记、晶体、挡光板、探测头、1 英寸平凸透镜、低平台、两款平移台 |
| extend_default_optics.py | 12 | 滤光片、窗口、凸面镜、凹面镜、抛物面镜、棱镜、两个方向的柱面镜、掩模、斩波器、快门、屋脊镜 |
| upgrade_optics_14.py | 3 | 光栅、2 英寸平凸透镜和镜架 |
| upgrade_platform_15.py | 1 | 17 mm 高平台 |
| upgrade_mounts_16.py 和 upgrade_mounts_17.py | 3 | 左右开放式镜架和紧凑镜架 |

在 DLC Editor 打开内置包，或用 ZIP 工具查看包内 `parts.json`。每个型号的 `provenance` 记录生成入口、几何脚本、参数表、版本、单位和许可。按 `part_id` 在 `tools/default_parts.json` 查找接口和装配参数。形状尺寸由对应脚本定义。每个型号的 `assets` 列出源几何、VTP 网格、SVG 俯视图及 PNG 缩略图的相对路径和 SHA-256。完整清单见同目录 `builtin-cad.csv`。

项目将本版生成资产按包内 LICENSE.txt 的 MIT 条款提供。此记录限于本版内置资产，不涵盖历史档案、外部 DLC、用户采购资料、第三方软件或商标。仅凭 AI 修改记录或文件可公开下载，不能确认来源授权。来源不明的文件不进入内置构建。

## 位移台升级

OCS-TS25-L 和 OCS-TS25-R 采用侧置丝杆和双导轨。底座中心为零点，+X 沿行程，+Z 向上，台面高 23 mm。滑台从 −12.5 mm 到 +12.5 mm。网格单元属性 StageMoving 的 0 表示底座，1 表示滑台。左右手分别在 −Y、+Y 一侧布置驱动。

未锁定修订的旧 XR25P/M 引用按左右手迁移。项目保留行程、负载和采购字段。外形有变化，请复查与邻近器件的间距。锁定旧修订的工程仍需原有历史模型，在新电脑上可手动改选当前型号。程序不会清空用户的历史库。

## 维护者重建步骤

在具备项目 CAD 依赖的源码环境中运行以下命令。输出文件和预览数据库需使用新路径。

```powershell
python tools/build_default_pack.py build/Defaults-check.opticraft-dlc --drawings build/plan-check
python tools/preview_component_pack.py build/Defaults-check.opticraft-dlc --db build/Defaults-check.db
python -m unittest discover -s regression -p "test_builtin_cad.py"
```

测试检查仓库随附包及其清单。另可运行 `python tools/audit_default_pack.py build/Defaults-check.opticraft-dlc` 比对重建版本。比较解压后的内容，ZIP 时间戳可变。建模内核或网格库版本变化也可能改变输出，差异需人工检查。

发布变更时更新包版本及受影响的型号修订。复核装配、端口、移动方向和俯视图后，用新包替换 `dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc`。用 `--drawings assets/layout` 生成配套分组视图，保留其他元件的静态视图。复核来源后运行 `python tools/audit_default_pack.py --write` 更新清单，提交代码、参数、清单、视图和内置包。
