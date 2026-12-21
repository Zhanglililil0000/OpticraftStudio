# OpticraftStudio 桌面发行版

一个构建包含主程序、DLC Editor、默认元件库、三个入门工程、参考池草稿与成品、可选的 BeamPropagation 包，外部 MCP 客户端脚本、接入说明以及快速入门和许可文件。默认测试版本号为 0.2.0。编辑器和主程序使用不同的启动图标。

[主程序启动预览](../docs/startup-studio.png) · [编辑器启动预览](../docs/startup-editor.png)。矢量源文件在 `assets/brand/`，`packaging/generate_icon.py` 生成对应平台图标。

## Windows x64

使用 64 位 Python 3.13 和 Inno Setup 6。建议使用独立虚拟环境。项目根目录运行以下命令。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app/requirements.txt "pyinstaller>=6.15,<7"
powershell -ExecutionPolicy Bypass -File packaging/build_windows.ps1 -Version 0.2.0
```

可以使用 `-Python` 指定解释器。脚本先生成多分辨率 ICO，再用 PyInstaller 生成两个共用依赖的图形程序。两者均通过 `--check-bundle` 后生成便携 ZIP，并由 ISCC 编译用户级安装程序。用 `-SkipInstaller` 仅生成便携版。脚本会替换同名构建输出。

- 安装版位于 `release/OpticraftStudio-Setup-0.2.0.exe`，默认安装到当前用户的 Programs 目录，创建开始菜单入口并注册 .opticraft 文件关联。
- 便携版位于 `release/OpticraftStudio-win64-portable-0.2.0.zip`。解压后保留两个 exe、_internal 及资料目录。项目和元件库仍按应用的正常路径保存。
- Inno Setup 可放在 PATH、默认安装位置或 `build/tools/inno/`。不要将 Python 的 DLL 从其他应用目录混入发行版。

如需在开发机隔离检查安装包，可向安装程序传入 `/EXTRACTONLY=1 /VERYSILENT /NOICONS /DIR="新建的测试目录绝对路径"`。此模式仅解包，不注册卸载项、文件关联和快捷方式。分别运行解包目录内两个 exe 的 `--check-bundle` 进行离屏自检，仍须在干净系统中进行常规安装与卸载验收。

### 验证与整理

在 Windows 上用 Python 3.13 运行 `python packaging/verify_windows.py <隔离解包目录> 0.2.0`。脚本核对 SHA-256 清单，逐个比较 ZIP 与安装程序解出的文件，并核对内置 DLC、MCP 和光束传播资源。直接读取 ZIP，无需再展开一份便携包。先完成比较再启动解包后的程序，以免生成的本地文件干扰核对。

发行包通过验证后，保留 `release/` 中相同版本的安装包、便携包和 SHA256SUMS.txt。确认没有另存的工程或用户数据后，可将本次隔离解包目录、`build/OpticraftStudio/` 和 `dist/OpticraftStudio/` 移入回收站。不要整目录删除 build，其中的 mcp-env、packenv 和 tools 可能是当前使用的解释器和打包工具。发给用户时只需选择一种发行形式，并附上校验清单。

## macOS 原生构建

在目标架构的 Mac 上使用原生 Python 3.13 和 Xcode 命令行工具。仓库提供手动触发的 [macOS 构建任务](../.github/workflows/macos.yml)，也可在 Mac 终端运行。

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r app/requirements.txt 'pyinstaller>=6.15,<7'
bash packaging/build_macos.sh 0.2.0
```

脚本生成 ICNS、两个独立 .app，运行自检和签名完整性检查，使用 hdiutil 创建并校验 `release/OpticraftStudio-0.2.0-<架构>.dmg`。将两个应用拖至 Applications，把资料目录复制到自己的文稿目录。生成的是当前架构的测试镜像。Apple Silicon 与 Intel 分开构建和实测。本仓库未提供发行证书和公证凭据。

## 交付前验收

1. 先运行 `python -B -m unittest discover -s regression`。两个应用的 `--check-bundle` 检查 Qt、CAD 和三维依赖加载，主程序使用临时库加载内置包和 Test 工程，编辑器解析内置包。检查失败时查看工作目录中的 bundle-check-error.txt。
2. 在未安装 Python 的目标系统检查安装、快捷方式、首次启动进度、语言切换、重启和卸载。用中文目录打开 TestSetup、另存再打开，检查 Layout 和交互式 3D 渲染。
3. 用 DLC Editor 打开 examples/ReferenceCell，修改包 ID 后验证、另存，在主程序安装并搜索。再用自有 STEP 做一次导入，检查模型方向与端口。另测可选功能包的安装和停用。
4. 面向公众发布前复核第三方软件和原始 CAD 的分发许可，内置模型来源见 [重建说明](../docs/builtin-cad.md)。可选 WHFGroup 包单独管理，不随安装包分发。准备 Windows 代码签名，macOS 使用 Developer ID 签名、提交公证并附加票据。测试构建不等同于已签名的公开发行版。
