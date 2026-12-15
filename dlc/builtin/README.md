# OpticraftStudio 默认模型包

程序启动时在此目录读取 `OpticraftStudio-Defaults.opticraft-dlc`。默认包的 `pack_id` 为 `opticraftstudio.defaults`。更新已有型号时保留其 `part_id`、品牌和料号。

1.1.0 包含 16 个模型。新增 1 英寸通用平凸透镜，补充固定与 XY 透镜架的装配规格，并校准分光立方体、光源、挡光板、探测头和 10 mm 晶体的通光口。 [模型标定记录](../../docs/layout-workflow.md#dlc-标定记录)

1.2.0 补录 1 英寸固定与 XY 透镜架的 5 mm CAD 座深，两款透镜架的型号修订升至 3。新放入的镜片、波片和透镜会按外径、厚度及已标定的座面选用内置镜架。

1.3.0 保留 1.2.0 的 16 个型号，新增 [13 种通用元件](../../docs/user-guide.md#常用光学元件)，共 29 个型号。新增型号初始修订为 1。尺寸用于示意，未标定厂商装配接口。可用 [extend_default_optics.py](../../tools/extend_default_optics.py) 从 1.2.0 或 1.3.0 包生成 1.3.1，依次传入原包路径和新包路径。

1.3.1 将 Hollow Roof Mirror 与 Right-Angle Prism Reflector 升至修订 2，其他 27 个型号不变。通用模型横向宽 50.8 mm、高 25.4 mm，入口和出口在局部坐标 (0, +12.7, 0) 与 (0, −12.7, 0) mm，光学基准设为入口。屋脊两面交线位于 X = 12.7 mm，实体棱镜的直角棱位于 X = 25.4 mm。尺寸为示意设计。

1.4.0 包含 32 个型号。凸面镜、凹面镜、光栅、竖直柱轴柱透镜更新至修订 2。新增水平柱轴柱透镜、两英寸平凸透镜及两英寸透镜架（修订 1）。通用两英寸镜片直径 50.8 mm、中心厚度 10 mm、曲率半径 90 mm。使用 [upgrade_optics_14.py](../../tools/upgrade_optics_14.py) 从 1.3.1 包生成 1.4.0，依次传入原包和新包路径。

1.5.0 共 33 个型号。新增 [OCS-PLT-486.step](../defultDLCdevelop/OpticalPlatform486/OCS-PLT-486.step)（修订 1），平台宽深各 48.6 mm。BS、PBS、光学晶体和两种回射器升至修订 3，棱镜和滤镜升至修订 2。用 [upgrade_platform_15.py](../../tools/upgrade_platform_15.py) 从 1.4.0 包构建，依次传入原包和新包路径。参见[装配说明](../../docs/user-guide.md#方形光学底座与滤镜架)。

素材准备、坐标和打包方式见 [DLC 开发与打包说明](../../docs/dlc-authoring.md)。可用 [项目技能](../../skills/README.md) 从 CAD 生成网格和俯视图。也可在 **Settings → Manage DLCs → Install / Replace Built-in…** 安装通过校验的包。
