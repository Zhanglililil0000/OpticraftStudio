# OpticraftStudio 基础版文件清理清单

评审日期 2026-12-15 · 主仓库快照 `bb9c3da` · 内置 DLC 1.5.0（33 个型号） · [后续开发计划](roadmap.md)

**建议先把发布内容与开发素材分开。** 主程序、运行素材和内置包合计约 6.19 MiB，不含 Python 环境。归档和建模草稿可从发布包排除约 395.32 MiB。这个数字是本机展开后文件大小，未计各级 Git 数据、依赖和压缩效果，不代表 GitHub 下载体积。

## 2026-12-18 功能包整理

- `extensions/BeamPropagation/` 包含源码、构建脚本和功能回归测试。运行主程序无需这个目录。
- `dlc/BeamPropagation.opticraft-dlc` 可作为独立附件分发，主程序通过 `app/trusted_features.py` 核对文件摘要。发布基础版本时可以省略该包。开发环境的完整回归需要这个包。
- 已安装的副本位于本地元件库数据库同级的 `features/`。保留用户的数据库、设置、工程和安装副本。移除功能包使用 Manage DLCs。
- 以下体积和文件数量来自原评审快照。

## 本次处理与后续决策

| 路径 | 核对结果 | 建议 |
| --- | --- | --- |
| `app/__pycache__`、`Test/__pycache__`、`tools/__pycache__` | 91 个未跟踪的 Python 缓存，约 1.31 MiB | 已清理。后续运行会重新生成，已有忽略规则 |
| `asset_archive/catalog-sources/` | 207 个跟踪文件，196.80 MiB。87 个文件与旧项目存在 SHA-256 完全相同的副本，共 180.59 MiB | 从发布包排除。先保留一份可恢复的完整素材档，再考虑从主分支移出。重复量已经包含在目录大小内 |
| `asset_archive/retired-projects/` | 182.61 MiB，含旧迁移脚本与独立 Git 仓库 | 连同历史脚本单独归档。**当前不能直接删**，见下文 |
| `dlc/defultDLCdevelop/` | 60 个文件，15.91 MiB。15 个 STEP、14 个 VTP、14 个 SVG、12 个 PNG 与当时的旧内置包条目逐字节相同，2.0.0 起[独立重建](builtin-cad.md)。另有 5 张未收录到包内的 WebP 参考图 | 先备份原始目录及来源记录，发布时整目录排除。若将来精简源码树，可先移出 40 个网格、俯视图和预览图。保留可编辑 STEP 或其可验证的归档 |
| `dlc/builtin/OpticraftStudio-Defaults.opticraft-dlc` | 2.0.0 起包含两款 OCS-TS25 平移台 | 随程序发布 |
| `dlc/WHFGroup.opticraft-dlc` | 3.21 MiB，提供比色皿与 CVBG | 可选下载。分享使用这些型号的项目时同时提供 |
| `OpticraftStudio-design-notes.md`、`DEVELOPMENT.md` | 早期产品讨论和历史验证，部分描述早于现有实现 | 保留为历史记录，当前架构和优先级以开发计划为准。历史记录不必随运行版分发 |
| `app/layout_import.py` | 旧 optolayout v1 JSON 导入器，未找到当前 UI 或项目测试对它的直接调用 | 唯一建议单独评审的历史导入模块。先确认外部脚本依赖和旧数据迁移需求，再决定移入工具目录。不要与原生项目读取混淆 |

## 归档前的检查

1. 主仓库把 `asset_archive/retired-projects/optical-layout-reference` 记录为 gitlink，指向 `29d6961`，本机实际检出 `ac06c2f`，比其远端跟踪分支领先 1 个提交。根目录没有 `.gitmodules`。复制主仓库或创建主仓库标签无法保证找回该提交。先单独保存旧仓库所有引用和工作区，验证能恢复两个提交，再处理 gitlink。此次未移动、重置或提交它。
2. 为后续 DLC 优先保留 `catalog-sources/components/` 下的 `lens-mounts/cp33`、`lightflow-mounts/lf-cagemount`、`olego-mounts/olego-cp33` 和 `fiber-couplers/paf2-a4a-hca3`，以及 `layout/reference/fiber_cage.svg`。保留原始出处和授权记录。作为尺寸和装配参考使用，未确认授权的厂商素材不并入默认包。
3. 归档时记录路径、字节数、SHA-256、来源和许可。换一个目录恢复并验算，再更新 `assets/README.md`、历史素材索引路径、DLC 说明和涉及 STEP 的文档链接。保留必要的历史映射。删除工作树文件也不会清除 Git 历史中的大对象。
4. 不要将用户的 `catalog.sqlite3`、外部项目、原始测量数据视为缓存。项目文件只记录模型绑定，不能替代本机库和原始 DLC。

## 发布与开发边界

**基础运行版**保留 `start.cmd`、完整 `app/`（含 `launch.cmd`、依赖清单）、`assets/`、`dlc/builtin/`、根许可证和用户说明。附带 `start_dlc_editor.cmd` 即可使用独立编辑器。建议带上 `Test/TestSetup.opticraft`、`docs/user-guide.md` 和配图。若只发布部分文档，检查 README 相对链接。

**不要按目录名清理以下文件。**

- `assets/reference/LICENSE` 和 `inventory.json` 保存授权、来源及校验信息。`archived_models.json` 中的 40 个历史条目仍由 `asset_library.py` 读取。空的 `catalog.json` 是兼容索引。
- `assets/schematic/reference/` 仍由 `schematic_symbols.py` 解析。`assets/layout/plan_views.json` 和配套 SVG 仍由 `board_plan.py` 使用。整个 `assets/` 约 0.19 MiB，建议整体保留。
- `tools/build_asset_views.py` 的 `top_view` 被 DLC 构建工具复用。保留 `skills/`、`tools/`、`AGENTS.md`、`Test/` 和技术文档在开发仓库。历史升级脚本依赖指定版本输入包，归档时应一起保存输入版本及校验值。

## 隔离验证

从上述提交导出 `app/`、`assets/`、`dlc/builtin/`、平移台可选包、`Test/` 和两个启动脚本。未包含两个归档目录、建模草稿、WHFGroup 包、开发工具和开发文档。Windows Python 3.13、Qt 离屏、独立临时数据库下，53 项测试通过，两个启动脚本分别打开 MainWindow 和 DlcEditor。验证使用本机已安装的依赖，不包含全新环境安装、交互式 3D 验收或全部旧项目迁移。
