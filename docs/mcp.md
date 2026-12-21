# 使用外部 AI 操作 OpticraftStudio

从 0.2.0 起，桌面版和源码版均支持本机 MCP。主程序不需模型密钥。AI 客户端通过标准输入输出启动独立的 [MCP Server](../integrations/mcp/server.py)，由它连接当前电脑的 OpticraftStudio。程序默认关闭连接，没有 HTTP 服务。

## 第一次连接

1. 启动 Opticraft Studio 0.2.0 或使用源码目录的 `start.cmd`，打开要处理的工程或新建空工程。
2. 在含有 `integrations/mcp` 的程序目录、随附资料目录或项目根目录运行下方命令。请使用可写目录。若本地已有 `build/mcp-env` 并已装好依赖，只需最后一行。主程序与 MCP 使用各自的 Python 环境。
3. 将输出合并进客户端配置，保留原有服务器。重新加载客户端。使用图形设置界面时选择 stdio，命令填 `command`，参数填 `args` 中的脚本绝对路径。脚本由客户端启动，无需单独双击运行。
4. 在 OpticraftStudio 勾选 **设置 → 允许本机 MCP 访问**（Settings → Allow local MCP access），阅读提示并确认。一次只对一个窗口开放。切换、新建或关闭工程会断开访问，再次点击菜单也可以断开。

Windows PowerShell，Python 3.13

```powershell
py -3.13 -m venv build/mcp-env
& ./build/mcp-env/Scripts/python.exe -m pip install -r integrations/mcp/requirements.txt
& ./build/mcp-env/Scripts/python.exe integrations/mcp/config.py --toml
```

macOS 源码开发环境（待实机验证）

```sh
python3.13 -m venv build/mcp-env
build/mcp-env/bin/python -m pip install -r integrations/mcp/requirements.txt
build/mcp-env/bin/python integrations/mcp/config.py --toml
```

`--toml` 输出 [Codex 配置](https://developers.openai.com/codex/mcp/)。去掉该参数可生成使用 `mcpServers` 的 JSON 示例。配置生成器只打印内容。移动仓库、清理 build 目录或换电脑后，请重建环境并检查路径。

## 第一次试用

先在空工程里向外部客户端提出以下请求。

> 读取当前工程和可用型号。用光源、PBS、两个探测器画一个 532 nm 的分光光路。将透射端接 D1，反射端接 D2。给四个元件安排台面坐标，提交一批修改供我检查。

程序会弹出预览，列出元件、朝向、连线、坐标和需要检查的项目。原理图坐标向右、向下为正，Layout 坐标向右、向上为正。核对单位和反射、透射方向后，点击 **应用** 或 **取消**。应用整批只生成一条撤销记录。切换到 Layout 检查实际位置，需要持久保存时由你保存工程。

## 让 AI 分析光路

更新源码后请重新启动主程序并让客户端重新加载 MCP 服务。首版的五个工具保留，新增五个只读工具。分析不修改工程，调节建议通过已有的预览对话框确认。

| 工具 | 使用方法 |
| --- | --- |
| compare_paths | 传入 visits 和可选的 reference，均为沿光束传播顺序排列的元件 ID 列表。返回每段的端口、坐标、长度和总长。差值为 visits 减 reference，单位 mm |
| check_alignment | 根据已有连接求解镜面反射角和透镜、波片、分光器等的台面朝向。返回当前角、目标角、修正角和无法求解的原因 |
| solve_stage | 传入机械位移台 ID、经过所载光学元件的 visits 和有正负号的 delta_mm。返回建议的绝对滑台位置、移动量和调节前后几何长度 |
| simulate_beam | 使用已安装启用的 BeamPropagation 和当前光束参数，返回传播路线、各段波长、折射率、起止直径、段内束腰和插件诊断。无需打开动态显示 |
| get_diagram | view 取 schematic 或 layout。先在设置中单独勾选“通过 MCP 共享图像和标注”。返回当前工程的 PNG，最长边 1800 像素 |

### 示例一　比较迈克尔逊两臂

> 先读取工程和已保存的路径，列出两条往返路线。对相同的输入和探测端比较两臂几何长度。检查 PBS 的反射与透射端口。如果有不明确的连线，先列出来。

get_project 返回 paths 和 reference_path。没有保存路径时也可以直接指定 visits。每次经过同一元件都要重复写入 ID，例如输入 → PBS → M1 → PBS → 探测器。程序按有向光束逐段核对，回程按原出射端口入射。缺少有向连线、未摆位、仅有安装锚点或分支不明确时不提供可信总长。比较要求两条路线首尾元件一致，请同时核对实际使用的端口。

距离按台面二维投影计算，仅累加元件间的端口距离。结果未计入器件内部传播、介质折射率和群速度，不能直接当作相位差或群延迟。对准检查基于当前邻居和已经标定的几何，无法验证三维光束遮挡或偏振消光比。

### 示例二　调节延迟线

> 在 AI_NOPA 工程中找到 RR 和承载它的位移台。让经过 RR 的两段几何路径总长增加 10 mm。先给出位移量、方向和台面检查结果，再提交预览。

在仓库的 AI_NOPA 初始布局里，几何长度从 289.88 mm 变为 299.88 mm，滑台沿局部 X 移动 −5 mm。计算使用当前台面方向和所有关联负载的位移，求解行程内最靠近当前位置的可验证解。直通晶体沿光轴平移可能让前后距离变化相互抵消。若其他自动对准动作改变了几何，求解器会复核实际结果，不能验证时不提供移动建议。

把求解结果的 place 对象放入 propose_changes 的 place 数组并使用同一 revision。一次先调一个位置或方向。应用后重新运行检查，特别是共用位移台的其他光路。check_project 会列出已标定端口相对相邻光束超过 1° 的方向偏差，正角表示由端口方向逆时针转向相邻点。只有 check_alignment 的无冲突建议才给出可提交的 place。建议不保证整条光路同时对准。

### 示例三　检查聚焦

> 打开 BeamFocus_P1 后，计算 800 nm 光束沿途的光斑直径和透镜后的束腰，分别给出切向和弧矢方向。标明位置从哪里量起。

传播结果中每段通过 beam 和 visit 标明光束及访问次数，直径数组依次为切向、弧矢向，单位 mm。from_span_start_mm 从该段起点量起，仅在束腰落入当前段内时报告。多段传播或回程请同时核对 offset_mm 和 return_from。未启用功能包时会给出提示，不会自动安装或修改设置。

## 工具及边界

| 工具 | 输入与结果 |
| --- | --- |
| get_project | 当前工程状态和 revision，包含尺寸、光高、元件、位置锁、位移台关联及有向光束 |
| list_models | 当前库中可以直接绘制的型号及本机 model_id。镜架按主程序规则配套 |
| check_project | 复用台面检查，报告未摆位、超出台面、投影重叠、缺少几何等，同时提示孤立元件和需复核的分光出口 |
| propose_changes | 提交 revision 与 add、connect、place 中至少一组操作，返回预览、检查结果和 proposal_id |
| proposal_status | 查询 pending、applied、rejected、stale 或 unknown。应用代表用户曾接受，可随后撤销。断开即清除状态 |

一次最多 64 项操作，桌面请求限 64 KiB。同一批中按添加、连线、摆位依次计算。新增元件可用本批唯一标签引用，已有元件用 ID。原理图位置使用 x、y，台面位置使用 x_mm、y_mm、yaw_deg。首次摆位必须给出两个坐标，后续可只调整单项。位移台使用 stage_position_mm，关联的负载一起移动。坐标锁、行程和工程版本不符时整批拒绝。仅有一个待确认预览，确认前请勿循环发起新提案。

检查结果限于当前几何和连接信息。投影重叠不一定是三维碰撞，未报告问题也不代表光路一定能工作。暂不提供删除、打开或保存文件、任意脚本执行、安装 DLC 或远程确认操作。

## 数据和排错

开启后，同一系统账号下能连接本机端点的程序可以读取上述信息。仅在可信环境中按需开启。外部客户端可能将数据交给其 AI 服务商，请先确认工程允许共享。接口不主动读取工程路径、采购详情、维护笔记或原始 CAD。共享图像会包含图中可见的文本和标注，可能包含自行填写的敏感信息。关闭连接会同时关闭图片共享。名称、标签和坐标本身也可能包含敏感信息。

工具存在但连接失败时，请确认启动的是源码版，并已在目标工程开启访问。显示工程已变化时重新读取工程再生成提案。若客户端超时，先检查桌面是否仍有待确认窗口，以免重复提交。

## 开发回归（仅适用于源码仓库）

使用项目主环境运行下列测试，环境变量指向独立 MCP 环境。测试创建临时库和独立本机端点，由官方 Python SDK 启动 stdio 子进程。未设置变量时跳过独立客户端用例。

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:OPTICRAFT_MCP_PYTHON = (Resolve-Path build/mcp-env/Scripts/python.exe).Path
python -m unittest regression.test_mcp_bridge
```

实现分为[工程操作](../app/project_api.py)、[桌面确认与本机通信](../app/mcp_bridge.py)和[协议适配](../integrations/mcp/server.py)。协议参考 [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) 和 [MCP 传输规范](https://modelcontextprotocol.io/specification/latest/basic/transports)。
