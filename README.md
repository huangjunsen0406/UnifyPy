# UnifyPy 2.0

> 专业的跨平台Python应用打包解决方案

## 🚀 项目简介

UnifyPy 2.0 是一个企业级跨平台Python应用打包工具，支持将Python项目打包为Windows、macOS、Linux平台的原生安装包。

### ✨ 核心特性

- **🔄 多平台支持（64位）**: Windows (`exe` / `msi`)、macOS (`dmg` + 公证)、Linux (`deb` / `rpm` / `appimage`)
- **⚡ 并行构建**: 支持多格式并行生成，显著提升构建效率
- **🛡️ 企业级功能**: 自动回滚、会话管理、智能错误处理
- **🎨 现代终端体验**: 本机交互终端支持 5 行实时滚动尾窗（阶段完成自动折叠），GitHub Actions 原生支持 `::group::` 自动折叠流
- **🔧 完整配置**: 支持 30+ PyInstaller 参数与可选 JSON Schema 校验
- **📦 自动化工具**: 第三方打包工具单次探测缓存与 SHA256 校验下载
- **🍎 macOS 权限与签名**: 基于标准库 `plistlib` 生成 `entitlements.plist`、注入隐私描述、代码签名与 `notarytool` 公证
- **🖼️ 跨平台图标转换**: 自动支持 `PNG → ICO`（Windows）与 `PNG → ICNS`（macOS）
- **🧩 插件化架构**: 基于事件总线与引擎的插件系统，支持外部插件扩展

## 📦 安装

### 系统要求
- Python 3.8+
- Windows 10+ / macOS 10.14+ / Linux (Ubuntu 18.04+)

### 安装 UnifyPy

> 💡 **注意**：UnifyPy 调用当前 Python 环境中的 `PyInstaller` 分析项目依赖，请将其安装在**待打包目标项目的虚拟环境**中。

```bash
# pip 安装（推荐带上 schema 可选依赖以启用配置文件结构校验）
pip install "unifypy[schema]"

# uv 管理的项目（推荐作为开发依赖加入项目 .venv）
uv add --dev "unifypy[schema]"
uv run unifypy . --config build.json
```

### 平台特定工具

- **Windows**: Inno Setup（自动检测）
- **macOS**: create-dmg（内置）、Xcode Command Line Tools
- **Linux**: dpkg-dev、rpm-build、fakeroot（按需自动安装指导）

## 🚀 快速开始

### 方式一：交互式向导（推荐新手）

使用交互式向导快速生成配置文件：

```bash
# 启动交互式配置向导
unifypy . --init

# 或指定项目目录
unifypy /path/to/project --init
```

向导会引导你完成以下配置：
1. 基础信息（名称、版本、入口文件等）
2. 目标平台选择（macOS/Windows/Linux）
3. PyInstaller 打包配置
4. 平台特定配置（权限、图标、安装选项等）
5. 生成 `build.json` 配置文件
6. 可选择立即开始构建

> 💡 **提示**：向导完成后会生成标准的 `build.json` 文件，你可以随时手动编辑添加高级配置。详见 [交互式向导详解](#-交互式向导详解)。

### 方式二：命令行快速打包

```bash
# 使用配置文件打包
unifypy . --config build.json

# 命令行快速打包
unifypy . --name myapp --app-version 1.0.0 --entry main.py --onefile

# 多格式并行构建
unifypy . --config build_comprehensive.json --parallel --max-workers 4

# 详细输出模式
unifypy . --config build.json --verbose

# 清理重新构建
unifypy . --config build.json --clean --verbose

# 只生成可执行文件，跳过安装包
unifypy . --config build.json --skip-installer

# 指定特定格式
unifypy . --config build.json --format dmg --parallel

# macOS开发模式（自动权限配置）
unifypy . --config build.json --development --verbose

# 仅预检（不构建）
unifypy . --config build.json --dry-run
```

### 配置文件示例（顶层公共配置 + 系统子配置按需覆盖）

创建 `build.json` 配置文件——**通用参数集中在顶层只写一次，三大系统子块（`windows` / `macos` / `linux`）默认自动继承顶层，仅在该系统需要差异化定制时覆盖对应字段**（同时完全兼容旧版 `platforms.<os>` 嵌套写法）：

```json
{
  "name": "MyApp",
  "display_name": "我的应用程序",
  "version": "1.0.0",
  "publisher": "我的公司 <dev@example.com>",
  "description": "我的跨平台 Python 应用程序",
  "url": "https://example.com/myapp",
  "entry": "main.py",
  "icon": "assets/icon.png",
  "license": "LICENSE",

  "pyinstaller": {
    "onefile": false,
    "windowed": true,
    "add_data": ["assets:assets", "config:config"],
    "hidden_import": ["requests"]
  },

  "windows": {
    "pyinstaller": {
      "contents_directory": "."
    },
    "inno_setup": {
      "create_desktop_icon": true,
      "create_start_menu_icon": true,
      "run_after_install": true,
      "languages": ["english", "chinesesimplified"]
    }
  },

  "macos": {
    "bundle_identifier": "com.mycompany.myapp",
    "microphone_usage_description": "需要麦克风权限进行语音功能",
    "camera_usage_description": "需要摄像头权限进行视频功能",
    "dmg": {
      "window_size": [600, 400],
      "icon_size": 100
    }
  },

  "linux": {
    "deb": {
      "depends": ["python3 (>= 3.8)", "libgtk-3-0"]
    },
    "rpm": {
      "license": "MIT"
    }
  },

  "plugins": [
    "my_package.my_plugin:MyPlugin"
  ]
}
```

## 🔧 命令行参数

### 基本语法
```bash
unifypy <project_dir> [选项]
```

### 基本信息参数
| 参数 | 说明 | 示例 |
|------|------|------|
| `project_dir` | Python项目根目录路径（必需） | `. 或 /path/to/project` |
| `--config CONFIG` | 配置文件路径 (JSON格式) | `--config build.json` |
| `--name NAME` | 应用程序名称 | `--name MyApp` |
| `--display-name DISPLAY_NAME` | 应用程序显示名称 | `--display-name "我的应用"` |
| `--entry ENTRY` | 入口Python文件 | `--entry main.py` |
| `--app-version VERSION` | 应用程序版本 | `--app-version 1.0.0` |
| `--version` | 显示 UnifyPy 工具版本并退出 | `--version` |
| `--publisher PUBLISHER` | 发布者名称 | `--publisher "我的公司"` |

### 文件和资源参数
| 参数 | 说明 | 示例 |
|------|------|------|
| `--icon ICON` | 图标文件路径 | `--icon assets/app.png` |
| `--license LICENSE` | 许可证文件路径 | `--license LICENSE.txt` |
| `--readme README` | 自述文件路径 | `--readme README.md` |
| `--hooks HOOKS` | 运行时钩子目录 | `--hooks hooks/` |

### PyInstaller选项
| 参数 | 说明 | 示例 |
|------|------|------|
| `--onefile` | 生成单文件模式的可执行文件 | `--onefile` |
| `--onedir`, `--no-onefile` | 生成目录模式（可反向覆盖配置文件中的 `onefile: true`） | `--onedir` |
| `--windowed` | 窗口模式（不显示控制台） | `--windowed` |
| `--console` | 控制台模式（可反向覆盖配置文件中的 `windowed: true`） | `--console` |

### 构建控制选项
| 参数 | 说明 | 示例 |
|------|------|------|
| `--skip-exe` | 跳过可执行文件构建 | `--skip-exe` |
| `--skip-installer` | 跳过安装程序构建 | `--skip-installer` |
| `--clean` | 清理之前的构建文件 | `--clean` |
| `--init` | 启动行内交互式配置向导生成 `build.json` | `--init` |
| `--dry-run` | 仅执行配置校验、环境检查与目录预检，不实际构建 | `--dry-run` |
| `--format FORMAT` | 指定输出格式 (`exe`,`msi`,`dmg`,`deb`,`rpm`,`appimage`) | `--format dmg` |
| `--notarize` | macOS 构建完成后执行 `notarytool` 公证并 staple | `--notarize` |
| `--allow-auto-install` | 自动安装缺失工具（**默认开启**；sudo / 下载 appimagetool；Inno 仍需手动） | `--allow-auto-install` |
| `--no-allow-auto-install` | 禁用自动安装，仅打印安装指引 | `--no-allow-auto-install` |

### 工具路径选项
| 参数 | 说明 | 示例 |
|------|------|------|
| `--inno-setup-path INNO_SETUP_PATH` | Inno Setup可执行文件路径 | `--inno-setup-path /path/to/ISCC.exe` |

### 输出控制选项
| 参数 | 说明 | 示例 |
|------|------|------|
| `--verbose, -v` | 显示详细输出 | `--verbose` 或 `-v` |
| `--quiet, -q` | 静默模式 | `--quiet` 或 `-q` |

### 性能优化选项
| 参数 | 说明 | 示例 |
|------|------|------|
| `--parallel` | 启用并行构建 | `--parallel` |
| `--max-workers MAX_WORKERS` | 最大并行工作线程数 | `--max-workers 4` |

### 回滚系统选项
| 参数 | 说明 | 示例 |
|------|------|------|
| `--no-rollback` | 禁用自动回滚 | `--no-rollback` |
| `--rollback SESSION_ID` | 执行指定会话的回滚 | `--rollback abc123` |
| `--list-rollback` | 列出可用的回滚会话 | `--list-rollback` |

### macOS开发选项
| 参数 | 说明 | 示例 |
|------|------|------|
| `--development` | 启用开发版 entitlements（调试权限；**默认 production**） | `--development` |
| `--production` | 生产版本（默认行为，禁用调试权限） | `--production` |

### 帮助选项
| 参数 | 说明 | 示例 |
|------|------|------|
| `-h, --help` | 显示帮助信息并退出 | `--help` |

## ⚠️ 行为变更说明（安全默认）

自 2.0.17 起，默认行为更偏安全（Approach C）；后续为 CI 友好调整了自动安装默认值：

1. **自动安装默认开启（CI 友好）**：缺失 `dpkg`/`rpmbuild`/`appimagetool` 时会尝试自动安装（`sudo` 装包或下载工具）。共享/敏感环境请用 `--no-allow-auto-install` 关闭，仅打印安装指引。
2. **Inno Setup 永不静默安装**：即使自动安装开启，也只提示手动安装链接，不自动下载执行安装包。
3. **下载校验 SHA256**：自动下载的 appimagetool 等必须匹配内置 hash；校验失败会删除文件并报错。Zip 解压拒绝路径逃逸（Zip Slip）。
4. **macOS entitlements 默认 production**：不再默认带开发调试权限；需要调试时显式加 `--development`。
5. **`--config` 相对路径**相对 **project_dir** 解析（而非当前工作目录）。
6. **`shell=False` 默认**：命令执行默认不走 shell。
7. **`--version` 打印工具版本**；应用版本请用 `--app-version`。

## 🧙 交互式向导详解

交互式向导提供了一个友好的交互界面，通过问答方式引导你完成配置文件的创建。

### 启动向导

```bash
# 在当前项目目录启动
unifypy . --init

# 指定项目目录
unifypy /path/to/project --init
```

### 交互流程

#### 1️⃣ 基础配置

| 配置项 | 说明 | 默认值 | 作用 |
|--------|------|--------|------|
| **Entry file** | Python 入口文件 | `main.py` | 指定程序的主入口，PyInstaller 会从这个文件开始分析依赖 |
| **Project name** | 项目名称 | 从入口文件推断 | 用于生成可执行文件名，会自动转换为合法的文件名格式 |
| **Display name** | 显示名称 | 与项目名称相同 | 在安装程序、应用菜单中显示的名称，支持中文和空格 |
| **Version** | 版本号 | `1.0.0` | 应用程序版本，建议使用语义化版本（如 1.0.0, 2.1.3） |
| **Publisher** | 发布者 | 可选 | 发布者或公司名称，用于安装程序和应用信息 |
| **Description** | 应用描述 | 可选 | 应用程序的简短描述，用于包管理器和安装程序 |
| **Icon path** | 图标路径 | `assets/icon.png` | 应用程序图标，支持 PNG/ICO/ICNS 格式，UnifyPy 会自动转换 |

**操作方式**：
- 输入文本后按 `Enter` 确认
- 直接按 `Enter` 使用默认值
- 输入 `?` 查看详细帮助

#### 2️⃣ 目标平台选择

| 平台 | 支持格式 | 说明 |
|------|---------|------|
| **macOS** | DMG 磁盘映像 | 标准的 macOS 安装包格式，拖放安装 |
| **Windows** | EXE 安装程序 | 基于 Inno Setup 的标准 Windows 安装程序 |
| **Linux** | DEB, RPM, AppImage | DEB (Debian/Ubuntu), RPM (RedHat/CentOS), AppImage (通用便携) |

**操作方式**：
- 使用 `↑` `↓` 箭头键移动光标
- 按 `Space` 空格键选择/取消选择
- 按 `Enter` 确认选择
- 默认选中当前运行平台

#### 3️⃣ PyInstaller 配置

| 配置项 | 选项 | 说明 | 推荐场景 |
|--------|------|------|---------|
| **Single file mode** | Yes / No | `onefile: true/false` | **Yes**: 单个可执行文件，便于分发但启动稍慢<br>**No**: 目录模式，包含依赖库，启动快但文件多 |
| **Windowed mode** | Yes / No | `windowed: true/false` | **Yes**: 窗口应用，隐藏控制台窗口（GUI 应用）<br>**No**: 控制台应用，显示命令行窗口（CLI 工具） |
| **Data directories** | 多选 | 要打包的资源目录 | 自动扫描项目目录，推荐常见目录（assets, models, src 等）<br>选中的目录会被打包到应用中 |

**操作方式**：
- **Single file mode / Windowed mode**: 使用 `←` `→` 左右箭头键切换，`Enter` 确认
- **Data directories**: 使用 `↑` `↓` 上下键移动，`Space` 空格键选择，`Enter` 确认

**数据目录说明**：
- ✅ 自动推荐：`assets`, `resources`, `data`, `models`, `src`, `config` 等
- 🚫 自动排除：`__pycache__`, `.git`, `venv`, `build`, `dist` 等
- 📊 显示信息：文件数量和目录大小

#### 4️⃣ macOS 平台配置（如果选择了 macOS）

| 配置项 | 说明 | 示例 | 作用 |
|--------|------|------|------|
| **Bundle Identifier** | macOS 应用唯一标识 | `com.company.appname` | 用于识别应用，格式：反向域名 + 应用名 |
| **Minimum macOS version** | 最低支持的系统版本 | `10.13` | 指定应用支持的最低 macOS 版本 |
| **App category** | 应用分类 | Productivity | 在 App Store 和启动台中的分类 |
| **Permissions** | 系统权限选择 | 多选 | 选择应用需要的系统权限（麦克风、摄像头等） |
| **Copyright** | 版权声明 | `© 2024 Company` | 显示在应用信息中的版权文本 |

**可选权限列表**：

| 权限 | 用途 | 对应的 Info.plist Key |
|------|------|----------------------|
| Microphone (麦克风) | 录音、语音识别 | `NSMicrophoneUsageDescription` |
| Camera (摄像头) | 拍照、视频通话 | `NSCameraUsageDescription` |
| Speech Recognition (语音识别) | 语音转文字 | `NSSpeechRecognitionUsageDescription` |
| Local Network (本地网络) | 局域网访问 | `NSLocalNetworkUsageDescription` |
| Audio (音频) | 音频播放 | `NSAppleMusicUsageDescription` |
| Accessibility (辅助功能) | 全局快捷键、自动化 | `NSAccessibilityUsageDescription` |
| Documents Folder (文档文件夹) | 读写文档 | `NSDocumentsFolderUsageDescription` |
| Downloads Folder (下载文件夹) | 管理下载 | `NSDownloadsFolderUsageDescription` |
| Apple Events (自动化) | AppleScript、应用间通信 | `NSAppleEventsUsageDescription` |
| Calendar (日历) | 读写日历事件 | `NSCalendarsUsageDescription` |
| Contacts (通讯录) | 读写联系人 | `NSContactsUsageDescription` |
| Location (位置) | 获取地理位置 | `NSLocationUsageDescription` |
| Photos (照片) | 访问相册 | `NSPhotoLibraryUsageDescription` |

**操作方式**：
- 使用 `↑` `↓` 箭头键移动
- 按 `Space` 空格键选择/取消
- 按 `Enter` 确认选择

> 💡 **提示**：权限描述使用通用文本，你可以在生成的 `build.json` 中自定义描述文字。

#### 5️⃣ Windows 平台配置（如果选择了 Windows）

| 配置项 | 选项 | 说明 |
|--------|------|------|
| **Desktop icon** | Yes / No | 是否在桌面创建快捷方式 |
| **Start menu shortcut** | Yes / No | 是否在开始菜单创建快捷方式 |
| **Allow run after install** | Yes / No | 安装完成后是否询问用户立即运行应用 |
| **Languages** | 多选 | 安装程序支持的语言（中文、英文、日文等） |

**可选语言**：
- 简体中文 (chinesesimplified)
- 繁體中文 (chinesetraditional)
- English (english)
- 日本語 (japanese)
- 한국어 (korean)
- Français (french)
- Deutsch (german)
- Español (spanish)

**操作方式**：
- **图标和快捷方式**: 使用 `←` `→` 箭头键，`Enter` 确认
- **Languages**: 使用 `↑` `↓` 上下键，`Space` 空格键选择，`Enter` 确认

#### 6️⃣ Linux 平台配置（如果选择了 Linux）

| 配置项 | 选项 | 说明 |
|--------|------|------|
| **Package formats** | DEB / RPM / AppImage | 选择要生成的包格式（可多选） |
| **Package name** | 文本 | 包名称（小写字母、数字、连字符） |
| **Desktop categories** | 多选 | 桌面环境中的应用分类 |

**包格式说明**：
- **DEB**: Debian、Ubuntu、Linux Mint 等系统使用
- **RPM**: RedHat、CentOS、Fedora 等系统使用
- **AppImage**: 通用便携格式，无需安装，双击即可运行

**桌面分类**：
- AudioVideo (音视频)
- Development (开发)
- Education (教育)
- Game (游戏)
- Graphics (图形)
- Network (网络)
- Office (办公)
- Utility (实用工具)
- System (系统)

#### 7️⃣ 配置摘要与保存

向导会显示完整的配置摘要，包括：
- 📋 项目信息（名称、版本、发布者等）
- 📦 打包配置（模式、控制台、数据目录）
- 🌍 目标平台及各平台的详细配置

确认后：
1. 保存为 `build.json` 文件
2. 提示高级配置选项（可手动编辑）
3. 询问是否立即开始构建

**立即构建选项**：
- **Yes**: 执行 `unifypy . --config build.json --clean` 开始打包
- **No**: 仅保存配置，稍后手动运行

### 向导完成后

向导完成后会显示提示信息，说明如何手动编辑 `build.json` 添加高级配置：

```
💡 你可以手动编辑 build.json 来添加高级配置:

  📘 PyInstaller 高级选项:
     • hidden_import: 动态导入的模块
     • exclude_module: 排除不需要的模块以减小体积
     • runtime_hook: 运行时钩子脚本
     • splash: 启动画面
     → 参考: https://pyinstaller.org/en/stable/usage.html

  🪟 Windows 高级选项:
     • compression: 压缩算法
     • license_file: 许可证文件
     → 参考: https://jrsoftware.org/ishelp/

  🍎 macOS 高级选项:
     • target_architecture: 架构选择
     • codesign_identity: 代码签名证书
     → 参考: https://developer.apple.com/documentation/

  🐧 Linux 高级选项:
     • depends: 依赖包列表
     • postinst_script: 安装后脚本
     → 参考文档见下方"高级配置参考"章节

  📚 完整配置示例:
     • 查看 build_comprehensive.json
```

## 📋 支持的打包格式

### Windows
- **EXE** (Inno Setup) - 标准向导安装程序
- **MSI** (WiX Toolset) - Windows Installer 安装包（实验性）

### macOS  
- **DMG** - 磁盘映像安装包（内置 `create-dmg`，支持 `--notarize` 公证）

### Linux
- **DEB** - Debian/Ubuntu 安装包
- **RPM** - RHEL/CentOS/Fedora 安装包
- **AppImage** - 免安装单文件便携包

## ⚙️ 配置文件详解

### 全局配置
```json
{
  "name": "应用名称",
  "display_name": "显示名称", 
  "version": "版本号",
  "publisher": "发布者",
  "entry": "入口文件",
  "icon": "图标文件",
  "license": "许可证文件",
  "readme": "说明文件"
}
```

### PyInstaller配置
```json
{
  "pyinstaller": {
    "onefile": false,
    "windowed": true,
    "clean": true,
    "noconfirm": true,
    "optimize": 2,
    "strip": true,
    "add_data": ["源路径:目标路径"],
    "hidden_import": ["模块名"],
    "exclude_module": ["排除的模块"]
  }
}
```

### macOS特定配置
```json
{
  "platforms": {
    "macos": {
      "bundle_identifier": "com.company.app",
      "minimum_system_version": "10.14.0",
      "category": "public.app-category.productivity",

      "microphone_usage_description": "需要麦克风权限进行语音功能",
      "camera_usage_description": "需要摄像头权限进行视频功能",

      "dmg": {
        "volname": "安装器名称",
        "window_size": [600, 400],
        "icon_size": 100
      }
    }
  }
}
```

## 📚 高级配置参考

UnifyPy 支持所有底层工具的原生配置项。配置项直接映射到对应工具的参数，因此你可以参考各工具的官方文档来使用高级功能。

详细的高级配置选项请参考：

📖 **[高级配置参考文档](docs/advanced-configuration.md)**

包括：
- **PyInstaller 高级配置**: hidden_import、exclude_module、runtime_hook、splash 等 30+ 配置项
- **Windows 高级配置**: Inno Setup 脚本配置、压缩算法、安装向导样式等
- **macOS 高级配置**: Info.plist 配置、DMG 定制、代码签名、架构选择等
- **Linux 高级配置**: DEB/RPM 包配置、依赖管理、安装脚本等

### 📝 配置示例文件

项目中提供了多个完整的配置示例供参考：

| 文件 | 说明 |
|------|------|
| `build.json` | 标准起步配置示例 |
| `build_comprehensive.json` | **全功能参考配置**（合法的纯 JSON，涵盖全部受支持字段） |

**查看完整配置**：

```bash
# 查看完整配置示例（包含所有高级选项）
cat build_comprehensive.json

# 复制为自己的配置
cp build_comprehensive.json my_build.json
```

## 🔄 并行构建

UnifyPy 2.0 支持多格式并行构建，显著提升构建效率：

```bash
# 启用并行构建
unifypy . --config build_comprehensive.json --parallel

# 指定工作线程数
unifypy . --parallel --max-workers 4

# 查看并行构建效果
unifypy . --config build_comprehensive.json --parallel --verbose
```

## 🛡️ 回滚系统

自动跟踪构建操作，支持一键回滚：

```bash
# 列出可用的回滚会话
unifypy . --list-rollback

# 执行回滚
unifypy . --rollback SESSION_ID

# 禁用自动回滚
unifypy . --config build.json --no-rollback
```

## 🍎 macOS 特殊功能

### 自动权限管理
UnifyPy 2.0 为 macOS 应用提供了完整的权限管理方案：

```bash
# 开发模式 - 自动生成权限文件，适合开发和测试
unifypy . --config build.json --development

# 生产模式 - 用于已签名应用
unifypy . --config build.json --production
```

### 权限配置示例
```json
{
  "platforms": {
    "macos": {
      "bundle_identifier": "com.company.myapp",
      "microphone_usage_description": "需要麦克风权限进行语音功能",
      "camera_usage_description": "需要摄像头权限进行视频功能", 
      "location_usage_description": "需要位置权限提供基于位置的服务"
    }
  }
}
```

### 自动化功能
- ✅ 自动生成 entitlements.plist
- ✅ 自动更新 Info.plist 权限描述  
- ✅ 自动 ad-hoc 代码签名
- ✅ 自动图标格式转换（PNG → ICNS）

## 🔄 智能路径处理

UnifyPy 2.0 解决了跨目录打包时的路径问题：

### 问题场景
```bash
# 从 UnifyPy 目录打包其他项目
cd /path/to/UnifyPy
unifypy ../my-project --config ../my-project/build.json
```

### 智能解决方案
配置文件中的相对路径会自动解析为相对于**目标项目目录**：
- ✅ `"icon": "assets/icon.png"` → `/path/to/my-project/assets/icon.png`  
- ✅ `"add_data": ["data:data"]` → `/path/to/my-project/data:data`
- ✅ 支持嵌套配置和平台特定路径

### 支持的路径字段
- 单文件：`icon`, `license`, `readme`, `entry`, `setup_icon`, `version_file`
- 数组字段：`add_data`, `add_binary`, `datas`, `binaries`
- 格式：支持 `source:dest` 和 `source;dest` 两种分隔符

## 🏗️ 架构设计

UnifyPy 2.0 采用基于事件驱动的插件化架构设计：

### 核心架构组件

**引擎（Engine）+ 事件总线（EventBus）**

UnifyPy 2.0 的核心采用引擎驱动的插件化架构，通过事件总线协调各个插件的生命周期：

```python
# 构建生命周期事件
ON_START → HANDLE_ROLLBACK_COMMANDS → LOAD_CONFIG →
ENVIRONMENT_CHECK → PREPARE → BUILD_EXECUTABLE →
GENERATE_INSTALLERS → ON_SUCCESS → ON_EXIT
```

**插件系统（Plugin System）**

所有功能均以插件形式实现，支持优先级控制和外部插件扩展：

```python
class MyPlugin(BasePlugin):
    name = "my_plugin"
    priority = 50  # 数值越小优先级越高

    def register(self, bus: EventBus):
        bus.subscribe(ON_START, self.on_start, priority=self.priority)
        bus.subscribe(BUILD_EXECUTABLE, self.on_build, priority=self.priority)
```

**外部插件支持**

在配置文件中声明外部插件：

```json
{
  "plugins": [
    "my_package.my_plugin:MyPlugin",
    "company.custom_plugin:CustomPlugin"
  ]
}
```

### 核心设计模式

**注册表模式 (Registry Pattern)**
```python
# 动态注册和查找打包器
packager_registry = PackagerRegistry()
packager_class = packager_registry.get_packager("macos", "dmg")
```

**策略模式 (Strategy Pattern)**
```python
# 每个打包器实现特定格式的打包策略
class DMGPackager(BasePackager):
    def package(self, format_type, source_path, output_path):
        # DMG特定的打包逻辑
```

**事件驱动模式 (Event-Driven Pattern)**
```python
# 插件通过订阅事件来响应构建流程的不同阶段
bus.subscribe(PREPARE, self.prepare_build, priority=10)
bus.subscribe(BUILD_EXECUTABLE, self.build, priority=50)
```

### 核心组件交互

```mermaid
flowchart TD
    CLI["CLI 入口 & 交互向导 (__main__.py / cli/)"] --> Engine["Engine 生命周期引擎"]
    Engine --> Bus["EventBus 事件总线 (优先级排序 + Fail-Fast)"]
    Engine --> Ctx["BuildContext 共享构建上下文"]

    Bus --> PCfg["ConfigPlugin / EnvironmentPlugin / DryRunPlugin"]
    Bus --> PExe["PyInstallerPlugin 可执行文件构建"]
    Bus --> PPkg["PackagingPlugin / ParallelBuilder / MacOSNotarizePlugin"]
    Bus --> PRb["AutoRollbackPlugin / SummaryPlugin / CleanupPlugin"]

    PCfg --> CfgMgr["ConfigManager (Schema 校验 + 三层合并 + 路径归一化)"]
    PCfg --> ToolMgr["ToolManager (单次探测记忆化 + SHA256 校验下载)"]

    PExe --> SpecBuilder["PyInstallerConfigBuilder + spec_renderer.py"]
    PExe --> IconConv["IconConverter (PNG -> ICNS / ICO)"]
    PExe --> MacPost["MacOSPostProcessor (plistlib + codesign)"]

    PPkg --> Reg["PackagerRegistry + BasePackager"]
    Reg --> WinPkg["Windows: InnoSetupPackager (iss_builder) & MSIPackager"]
    Reg --> MacPkg["macOS: DMGPackager (create-dmg)"]
    Reg --> LinPkg["Linux: common.py + DEB / RPM / AppImage"]

    PExe --> Runner["SilentRunner 实时行流式执行 (默认 shell=False)"]
    Reg --> Runner
    Runner --> Prog["ProgressManager (TTY 5行滚动窗 / GitHub ::group::)"]
```

### 构建流程

1. **初始化阶段 (`ON_START`)**
   - 启动自适应 `ProgressManager`（TTY 动态尾窗 / CI `::group::`）
   - 创建 `BuildContext` 并挂载外部插件

2. **配置加载阶段 (`LOAD_CONFIG`)**
   - JSON Schema 结构校验（安装 `[schema]` 时启用）
   - 全局 → 平台 → CLI 参数三层配置合并（支持 `--onedir` / `--console` 反向覆盖）
   - 相对目标项目目录的智能路径归一化

3. **环境检查阶段 (`ENVIRONMENT_CHECK`)**
   - `ToolManager` 单次探测并记忆化各平台打包工具路径
   - 按需执行 SHA256 强校验下载或系统包安装指引（支持 `--dry-run` 预检退出）

4. **准备阶段 (`PREPARE`)**
   - 创建临时与输出目录，按 `--clean` 清理历史产物
   - 初始化 `RollbackManager` 构建快照

5. **可执行文件构建 (`BUILD_EXECUTABLE`)**
   - 自动转换跨平台图标（`PNG → ICNS / ICO`）并由纯函数 `spec_renderer.py` 渲染 `.spec`
   - `SilentRunner` 双线程实时流式运行 `pyinstaller -y`
   - macOS 使用 `plistlib` 更新 `Info.plist` / `entitlements.plist` 并完成代码签名

6. **安装包生成 (`GENERATE_INSTALLERS`)**
   - 由 `PackagerRegistry` 分派对应平台打包器（支持 `ParallelBuilder` 多格式并行构建）
   - macOS 可选执行 `notarytool` 公证与 `stapler` 装订

7. **成功完成与退出清理 (`ON_SUCCESS` / `ON_EXIT`)**
   - 输出无边框自适应宽度的构建产物清单（路径不截断，可直接复制）
   - 清理临时目录、落盘 `.unifypy/` 缓存元数据并关闭进度视图

## 📁 项目结构

```
UnifyPy/
├── pyproject.toml              # 包元数据、依赖与 Ruff/Pytest 配置
├── build.json                  # 极简起步配置示例
├── build_comprehensive.json    # 全功能配置参考（通过 Schema 校验）
├── docs/                       # 中英文高级配置参考文档
├── tests/                      # 单元测试套件 (pytest)
└── unifypy/                    # 核心源码包
    ├── __main__.py             # CLI 统一入口
    ├── cli/                    # 参数解析与 interactive/ 行内交互向导
    ├── core/                   # Engine、EventBus、BuildContext、ConfigManager、FormatResolver
    ├── plugins/                # 按优先级订阅生命周期事件的内置阶段插件
    ├── pyinstaller/            # 参数表、PyInstallerConfigBuilder 与纯函数 spec_renderer.py
    ├── platforms/              # BasePackager、PackagerRegistry 与各系统打包器
    │   ├── windows/            # Inno Setup (.exe / iss_builder.py) 与 WiX (.msi)
    │   ├── macos/              # DMGPackager 与 MacOSPostProcessor
    │   └── linux/              # 共享底座 common.py + DEB / RPM / AppImage
    ├── schemas/                # build.schema.json (Draft-07)
    ├── templates/              # Inno Setup 等打包模板
    ├── tools/                  # 内置 create-dmg 脚本与工具清单
    └── utils/                  # paths.py、ProgressManager、SilentRunner、ToolManager、IconConverter 等
```

## 🔍 故障排除

### 常见问题

**Q: PyInstaller打包失败？**
```bash
# 检查依赖
pip install pyinstaller>=5.0

# 清理重试
unifypy . --config build.json --clean --verbose
```

**Q: macOS权限配置问题？**
```bash
# 查看自动生成的权限文件（默认生成到 build/entitlements.plist；若项目根目录自带 entitlements.plist 或显式配置 osx_entitlements_file 则优先复用，显式路径缺失时自动重建）
cat build/entitlements.plist

# 仅在需要调试器附加（get-task-allow）等开发权限时附加 --development
unifypy . --config build.json --development --verbose
```
- 检查配置文件中的权限描述；无证书（ad-hoc）签名默认不开启 Hardened Runtime，无需 `--development` 即可正常启动
- 确保 Bundle ID 格式正确（`com.company.appname`），且 macOS 打包 DMG 时使用 `onefile: false`（`onefile: true` 仅适用于 `--skip-installer`）
- 权限字段与签名策略参考 [PERMISSIONS.md](PERMISSIONS.md) 与 [高级配置参考](docs/advanced-configuration.md)

**Q: Linux依赖缺失？**
```bash
# Ubuntu/Debian
sudo apt-get install dpkg-dev fakeroot

# CentOS/RHEL  
sudo yum install rpm-build
```

**Q: 并行构建失败？**
```bash
# 减少工作线程数
unifypy . --parallel --max-workers 2

# 或禁用并行构建
unifypy . --config build.json
```

**Q: 配置文件中的路径找不到？**
```bash
# 确保相对路径是相对于项目目录的
# ✅ 正确：项目在 /path/to/myapp，图标在 /path/to/myapp/assets/icon.png
"icon": "assets/icon.png"

# ❌ 错误：使用相对于UnifyPy目录的路径
"icon": "../myapp/assets/icon.png" 

# 检查路径解析
unifypy . --config build.json --verbose
```

### 调试技巧

1. **启用详细输出**: `--verbose`
2. **检查日志**: 查看构建过程详细信息
3. **单步构建**: 使用 `--skip-exe` 或 `--skip-installer`
4. **回滚测试**: 使用 `--list-rollback` 查看历史
5. **路径问题**: 检查配置文件中的相对路径是否正确
6. **权限问题**: macOS使用 `--development` 模式进行调试

## 📝 最佳实践

### 配置文件管理
- 使用不同环境的配置文件（开发、测试、生产）
- 版本控制中包含配置文件模板
- 敏感信息使用环境变量

### 构建优化
- 启用并行构建提升效率
- 合理配置 `exclude_module` 减小包体积
- 使用 `clean` 确保构建环境干净

### 跨平台兼容
- 路径分隔符使用 `/` 或自动处理
- 图标格式让工具自动转换（PNG→ICNS/ICO）
- 测试不同平台的依赖兼容性
- **重要**: 配置文件中的相对路径会自动解析为相对于项目目录的绝对路径



## 高级功能笔记

### JSON Schema 配置校验（可选）

安装可选依赖后，加载 `build.json` 时会按 draft-07 schema 校验类型与结构：

```bash
pip install "unifypy[schema]"
# 或开发依赖
pip install -e ".[dev]"
```

未安装 `jsonschema` 时会跳过 schema 校验并仅警告一次。类型错误（例如 `name` 为数字）会在加载阶段以 `ValueError` 失败。

### macOS 公证（`--notarize`）

构建安装包后可请求 Apple 公证（需 macOS + Xcode CLT 的 `notarytool`）：

```bash
# 开发者证书签名（推荐通过环境变量传入，也可配在 macos.codesign_identity）
export UNIFYPY_CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"

# Apple 公证凭据（环境变量或钥匙串 profile 二选一）
export UNIFYPY_APPLE_ID="you@example.com"
export UNIFYPY_TEAM_ID="TEAMID"
export UNIFYPY_APPLE_PASSWORD="app-specific-password"
# 或使用钥匙串 profile：
# export UNIFYPY_NOTARY_PROFILE="AC_PASSWORD"

unifypy . --config build.json --clean --notarize
```

也可在配置中写：

```json
{
  "platforms": {
    "macos": {
      "notarize": {
        "apple_id": "you@example.com",
        "team_id": "TEAMID",
        "password_env": "UNIFYPY_APPLE_PASSWORD",
        "profile": "AC_PASSWORD"
      }
    }
  }
}
```

**注意**：
- ad-hoc 签名（未配置证书或显式 `"-"`）不启用 `--options runtime` 且无法公证；正式公证需配置有效的 Developer ID 证书（自动开启 `--options runtime --timestamp` 并执行 `codesign --verify --deep --strict` 校验）。
- 传入 `--notarize` 时会精确公证本轮生成的 `.dmg`（而非按目录扫描旧包），并强校验 `notarytool` 返回 `status == "Accepted"` 后再执行 `stapler`。缺少工具或凭据时构建直接失败。

### Windows MSI（实验性）

注册格式 `msi`，使用 WiX Toolset（`candle` / `light` 需在 PATH）：

```bash
# 安装 WiX 后
unifypy . --config build.json --format msi
```

默认 Windows 格式仍为 `exe`（Inno Setup）；`msi` 需显式请求。当前 MVP 仅打包主可执行文件，不含完整 UI/升级策略定制。


## 📄 许可证

MIT License - 详见 [LICENSE](LICENSE) 文件

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

---

UnifyPy 2.0 - 让Python应用打包变得简单高效 🚀
