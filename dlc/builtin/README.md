# OpticraftStudio 默认模型包

程序启动时在此目录读取 `OpticraftStudio-Defaults.opticraft-dlc`。默认包的 `pack_id` 为 `opticraftstudio.defaults`。更新已有型号时保留其 `part_id`、品牌和料号。

1.1.0 包含 16 个模型。新增 1 英寸通用平凸透镜，补充固定与 XY 透镜架的装配规格，并校准分光立方体、光源、挡光板、探测头和 10 mm 晶体的通光口。 [模型标定记录](../../docs/layout-workflow.md#dlc-标定记录)

1.2.0 补录 1 英寸固定与 XY 透镜架的 5 mm CAD 座深，两款透镜架的型号修订升至 3。新放入的镜片、波片和透镜会按外径、厚度及已标定的座面选用内置镜架。

素材准备、坐标和打包方式见 [DLC 开发与打包说明](../../docs/dlc-authoring.md)。可用 [项目技能](../../skills/README.md) 从 CAD 生成网格和俯视图。也可在 **Settings → Manage DLCs → Install / Replace Built-in…** 安装通过校验的包。
