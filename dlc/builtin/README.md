# OpticraftStudio 默认模型包

程序启动时在此目录读取 `OpticraftStudio-Defaults.opticraft-dlc`。默认包的 `pack_id` 为 `opticraftstudio.defaults`。更新已有型号时保留其 `part_id`、品牌和料号。

2.0.0 的 38 个型号全部由项目脚本生成，包括 OCS-TS25-L/R 左右手平移台。未锁定修订的旧平移台自动迁移，锁定修订的工程仍需对应历史几何。详见 docs/builtin-cad.md。

1.8.0 新增低矮固定平台 OCS-PLT-486-LP（修订 1，48.6 × 48.6 × 12 mm），保留原方形平台，移除 Right-Angle Prism Reflector 及其资产。共 36 个型号。

1.1.0 包含 16 个模型。新增 1 英寸通用平凸透镜，补充固定与 XY 透镜架的装配规格，并校准分光立方体、光源、挡光板、探测头和 10 mm 晶体的通光口。 [模型标定记录](../../docs/layout-workflow.md#dlc-标定记录)

1.2.0 补录 1 英寸固定与 XY 透镜架的 5 mm CAD 座深，两款透镜架的型号修订升至 3。新放入的镜片、波片和透镜会按外径、厚度及已标定的座面选用内置镜架。

1.3.0 保留 1.2.0 的 16 个型号，新增 [13 种通用元件](../../docs/user-guide.md#常用光学元件)，共 29 个型号。新增型号初始修订为 1。尺寸用于示意，未标定厂商装配接口。可用 [extend_default_optics.py](../../tools/extend_default_optics.py) 从 1.2.0 或 1.3.0 包生成 1.3.1，依次传入原包路径和新包路径。

1.3.1 将 Hollow Roof Mirror 与 Right-Angle Prism Reflector 升至修订 2，其他 27 个型号不变。通用模型横向宽 50.8 mm、高 25.4 mm，入口和出口在局部坐标 (0, +12.7, 0) 与 (0, −12.7, 0) mm，光学基准设为入口。屋脊两面交线位于 X = 12.7 mm，实体棱镜的直角棱位于 X = 25.4 mm。尺寸为示意设计。

1.4.0 包含 32 个型号。凸面镜、凹面镜、光栅、竖直柱轴柱透镜更新至修订 2。新增水平柱轴柱透镜、两英寸平凸透镜及两英寸透镜架（修订 1）。通用两英寸镜片直径 50.8 mm、中心厚度 10 mm、曲率半径 90 mm。使用 [upgrade_optics_14.py](../../tools/upgrade_optics_14.py) 从 1.3.1 包生成 1.4.0，依次传入原包和新包路径。

1.5.0 共 33 个型号。新增 [OCS-PLT-486.step](../defultDLCdevelop/OpticalPlatform486/OCS-PLT-486.step)（修订 1），平台宽深各 48.6 mm。BS、PBS、光学晶体和两种回射器升至修订 3，棱镜和滤镜升至修订 2。用 [upgrade_platform_15.py](../../tools/upgrade_platform_15.py) 从 1.4.0 包构建，依次传入原包和新包路径。参见[装配说明](../../docs/user-guide.md#方形光学底座与滤镜架)。

素材准备、坐标和打包方式见 [DLC 开发与打包说明](../../docs/dlc-authoring.md)。可用 [项目技能](../../skills/README.md) 从 CAD 生成网格和俯视图。也可在 **Settings → Manage DLCs → Install / Replace Built-in…** 安装通过校验的包。

### 1.6.0 一寸镜架

共 35 个型号。选中一寸反射镜后，在 Mount 中选择 Edge-Free 或 Compact。原配镜架仍为 MirrorMount1inch。

![左为无边缘款，右为紧凑款，均装配 5 mm 镜片](../../docs/mirror-mounts-16.png)

- OCS-MM1-E（修订 1）为 49 × 49 mm 开放式镜架，轴高 25.4 mm，镜厚上限 6.6 mm。内置凹面镜边厚约 6.71 mm，建议选择紧凑款。
- OCS-MM1-C（修订 1）的后座宽 25.4 mm、高 28.58 mm，轴高 15.88 mm。选型将浅、深两种镜座的厚度范围合并为 2.5–10 mm，几何固定展示 5 mm 设置，实际选购需区分两种镜座。

两款均为示意模型。用 [upgrade_mounts_16.py](../../tools/upgrade_mounts_16.py) 重建，参数依次为 1.5.0 包和新的输出路径。

### 1.7.0 镜架俯视图与左右手

共 36 个型号。正对反射面、接杆向下时，按竖臂所在侧选择 Left 或 Right。原 OCS-MM1-E 对应 Left（修订 2），新增 OCS-MM1-E-R 对应 Right（修订 1）。两者共用同一安装基准。Compact 升至修订 2。

![从左至右为左手、右手及紧凑款，深色肩部表示竖臂](../../docs/mirror-plans-17.png)

用 [upgrade_mounts_17.py](../../tools/upgrade_mounts_17.py) 从 1.6.0 包生成新版。俯视 SVG 用名为 `opticraft-filled-plan` 的组声明已绘制实体填色，Layout 仍按凸包计算碰撞与选中范围。
