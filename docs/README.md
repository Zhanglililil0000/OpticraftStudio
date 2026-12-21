# OpticraftStudio 开发参考

| 需要确定的问题 | 文档 |
| --- | --- |
| 无需修改主程序可以扩展什么，如何从示例开始 | [DLC 入门与能力边界](dlc-quickstart.md) |
| 如何生成主程序和 DLC Editor 安装包 | [桌面打包](../packaging/README.md) |
| 基础版清理、归档与发布边界 | [文件清理清单](baseline-cleanup.md) |
| 笼式、光纤、立体光路与光束模拟 | [后续开发计划](roadmap.md) |
| 可选光束模拟、Maintenance 观察点及 Settings 设置面板 | [Beam Propagation 开发方案](beam-propagation-plan.md) |
| Layout 与 3D 的实现顺序和验收条件 | [Layout 与 3D 开发方案](layout-3d-plan.md) |
| 台面功能标准与基础 DLC 的几何标定 | [台面工作流与模型标定](layout-workflow.md) |
| 草图、台面和三维视图各自负责什么，修改如何同步 | [程序设计规则](program-design.md) |
| 台面怎样绘制，元件、光束和标注怎样在全台视图中保持清楚 | [绘图与美术规则](visual-design.md) |
| CAD、预览网格、俯视图怎样制作、绑定、维护和校验 | [模型与素材规则](model-assets.md) |
| 元件库如何组织类别、型号、采购字段和装配 | [元件库设计](component-library.md) |
| DLC 字段、目录结构、校验值、安装与替换流程 | [DLC 开发与打包](dlc-authoring.md) |

日常操作见[项目说明](../README.md)。变更记录和历次验证见[开发记录](../DEVELOPMENT.md)。

Layout 改造以 [TestSetup.opticraft](../Test/TestSetup.opticraft) 为起始样板。先用同一项目核对台面绘图、装配姿态和光束端点，再在较密集的板图上比较标签避让和交互性能。制作或替换元件素材时，从 [DLC 制作流程](dlc-authoring.md#用编辑器制作-dlc) 进入。

开发验收从独立元件库和本项目样板开始。新 CAD 经 [DLC 制作流程](dlc-authoring.md) 校准、验证后，再通过主程序检查实际选型、台面摆位和三维预览。
