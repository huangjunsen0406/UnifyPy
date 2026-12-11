# UnifyPy 2.0

> Professional Cross-Platform Python Application Packaging Solution

## 🚀 Project Overview

UnifyPy 2.0 is an enterprise-grade cross-platform Python application packaging tool that supports packaging Python projects into native installers for Windows, macOS, and Linux platforms.

### ✨ Core Features

- **🔄 Multi-Platform Support (64-bit)**: Windows (`exe` / `msi`), macOS (`dmg` + notarization), Linux (`deb` / `rpm` / `appimage`)
- **⚡ Parallel Building**: Multi-format parallel generation to significantly speed up multi-target releases
- **🛡️ Enterprise Features**: Automatic rollback, session management, actionable error diagnostics
- **🎨 Dual-Native Terminal Output**: Live 5-line rolling log window on interactive TTYs (auto-collapses on stage completion) and native collapsible `::group::` blocks on GitHub Actions
- **🔧 Validated Configuration**: 30+ PyInstaller parameters with optional JSON Schema validation
- **📦 Automated Tooling**: Single-probe memoized tool detection and SHA256-verified tool downloads
- **🍎 macOS Permissions & Signing**: Standard-library `plistlib` generation for `entitlements.plist` and `Info.plist`, ad-hoc / Developer ID signing, and `notarytool` notarization
- **🖼️ Cross-Platform Icon Conversion**: Automatic `PNG → ICO` (Windows) and `PNG → ICNS` (macOS) conversion
- **🧩 Plugin Architecture**: Fail-fast event-driven lifecycle engine supporting external plugins

## 📦 Installation

### System Requirements

- Python 3.8+
- Windows 10+ / macOS 10.14+ / Linux (Ubuntu 18.04+)

### Install UnifyPy

> 💡 **Note**: UnifyPy invokes `PyInstaller` inside the active Python environment to analyze imports—install it into the **target project's virtual environment**.

```bash
# pip (recommended with [schema] extra for build.json validation)
pip install "unifypy[schema]"

# uv-managed projects (recommended as a dev dependency inside .venv)
uv add --dev "unifypy[schema]"
uv run unifypy . --config build.json
```

### Platform-Specific Tools

- **Windows**: Inno Setup (auto-detected)
- **macOS**: create-dmg (bundled), Xcode Command Line Tools
- **Linux**: dpkg-dev, rpm-build, fakeroot (auto-install guidance as needed)

## 🚀 Quick Start

### Option 1: Interactive Wizard (Recommended for Beginners)

Use the interactive wizard to quickly generate configuration files:

```bash
# Launch interactive configuration wizard
unifypy . --init

# Or specify project directory
unifypy /path/to/project --init
```

The wizard will guide you through:
1. Basic information (name, version, entry file, etc.)
2. Target platform selection (macOS/Windows/Linux)
3. PyInstaller packaging configuration
4. Platform-specific configuration (permissions, icons, install options, etc.)
5. Generate `build.json` configuration file
6. Optionally start building immediately

> 💡 **Tip**: After the wizard completes, it generates a standard `build.json` file that you can manually edit to add advanced configurations. See [Interactive Wizard Guide](#-interactive-wizard-guide) for details.

### Option 2: Command Line Quick Packaging

```bash
# Package using configuration file
unifypy . --config build.json

# Quick packaging via command line
unifypy . --name myapp --app-version 1.0.0 --entry main.py --onefile

# Multi-format parallel build
unifypy . --config build_comprehensive.json --parallel --max-workers 4

# Verbose output mode
unifypy . --config build.json --verbose

# Clean rebuild
unifypy . --config build.json --clean --verbose

# Generate executable only, skip installer
unifypy . --config build.json --skip-installer

# Specify specific format
unifypy . --config build.json --format dmg --parallel

# macOS development mode (automatic permission configuration)
unifypy . --config build.json --development --verbose

# Dry run (env check + prepare only)
unifypy . --config build.json --dry-run
```

## 🧩 Plugin System & External Plugins

- Lifecycle events:
  `on_start → handle_rollback_commands → load_config → environment_check → prepare → build_executable → generate_installers → on_success → on_exit`
- Extend by subscribing to events with your plugin class.
- External plugins (top-level in build.json):
```json
{
  "plugins": [
    "my_package.my_plugin:MyPlugin"
  ]
}
```

### Configuration File Example (Top-Level Shared + Per-OS Overrides)

Create `build.json` — **define shared metadata and `pyinstaller` options once at the top level; per-OS sections (`windows` / `macos` / `linux`) inherit top-level values automatically unless explicitly overridden** (legacy `platforms.<os>` nesting remains 100% supported):

```json
{
  "name": "MyApp",
  "display_name": "My Application",
  "version": "1.0.0",
  "publisher": "My Company <dev@example.com>",
  "description": "My Cross-Platform Python Application",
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
    "microphone_usage_description": "Microphone access required for voice features",
    "camera_usage_description": "Camera access required for video features",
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

## 🔧 Command Line Arguments

### Basic Syntax
```bash
unifypy <project_dir> [options]
```

### Basic Information Parameters
| Parameter | Description | Example |
|-----------|-------------|---------|
| `project_dir` | Python project root directory path (defaults to `.`) | `. or /path/to/project` |
| `--config CONFIG` | Configuration file path (JSON format) | `--config build.json` |
| `--name NAME` | Application name | `--name MyApp` |
| `--display-name DISPLAY_NAME` | Application display name | `--display-name "My Application"` |
| `--entry ENTRY` | Entry Python file | `--entry main.py` |
| `--app-version VERSION` | Application version | `--app-version 1.0.0` |
| `--version` | Print UnifyPy tool version and exit | `--version` |
| `--publisher PUBLISHER` | Publisher name | `--publisher "My Company"` |

### File and Resource Parameters
| Parameter | Description | Example |
|-----------|-------------|---------|
| `--icon ICON` | Icon file path | `--icon assets/app.png` |
| `--license LICENSE` | License file path | `--license LICENSE.txt` |
| `--readme README` | README file path | `--readme README.md` |
| `--hooks HOOKS` | Runtime hooks directory | `--hooks hooks/` |

### PyInstaller Options
| Parameter | Description | Example |
|-----------|-------------|---------|
| `--onefile` | Generate single-file executable | `--onefile` |
| `--onedir`, `--no-onefile` | Generate directory bundle (overrides `onefile: true` in config) | `--onedir` |
| `--windowed` | Windowed mode (no console) | `--windowed` |
| `--console` | Console mode (overrides `windowed: true` in config) | `--console` |

### Build Control Options
| Parameter | Description | Example |
|-----------|-------------|---------|
| `--skip-exe` | Skip executable build | `--skip-exe` |
| `--skip-installer` | Skip installer build | `--skip-installer` |
| `--clean` | Clean previous build files | `--clean` |
| `--init` | Launch inline interactive wizard to generate `build.json` | `--init` |
| `--dry-run` | Run config validation, tool check, and staging check without building | `--dry-run` |
| `--format FORMAT` | Specify output format (`exe`,`msi`,`dmg`,`deb`,`rpm`,`appimage`) | `--format dmg` |
| `--notarize` | Submit macOS artifact to Apple `notarytool` and staple ticket | `--notarize` |
| `--allow-auto-install` | Auto-install missing tools (**enabled by default**; Inno Setup remains manual) | `--allow-auto-install` |
| `--no-allow-auto-install` | Disable auto-install and print setup instructions only | `--no-allow-auto-install` |

### Tool Path Options
| Parameter | Description | Example |
|-----------|-------------|---------|
| `--inno-setup-path INNO_SETUP_PATH` | Inno Setup executable path | `--inno-setup-path /path/to/ISCC.exe` |

### Output Control Options
| Parameter | Description | Example |
|-----------|-------------|---------|
| `--verbose, -v` | Show verbose output | `--verbose` or `-v` |
| `--quiet, -q` | Silent mode | `--quiet` or `-q` |

### Performance Optimization Options
| Parameter | Description | Example |
|-----------|-------------|---------|
| `--parallel` | Enable parallel building | `--parallel` |
| `--max-workers MAX_WORKERS` | Maximum parallel worker threads | `--max-workers 4` |

### Rollback System Options
| Parameter | Description | Example |
|-----------|-------------|---------|
| `--no-rollback` | Disable automatic rollback | `--no-rollback` |
| `--rollback SESSION_ID` | Execute rollback for specified session | `--rollback abc123` |
| `--list-rollback` | List available rollback sessions | `--list-rollback` |

### macOS Development Options
| Parameter | Description | Example |
|-----------|-------------|---------|
| `--development` | Force development version (enable debug permissions) | `--development` |
| `--production` | Production version (disable debug permissions, for signed apps only) | `--production` |

### Help Options
| Parameter | Description | Example |
|-----------|-------------|---------|
| `-h, --help` | Show help information and exit | `--help` |

## 🧙 Interactive Wizard Guide

The interactive wizard provides a friendly interface that guides you through configuration file creation via Q&A.

### Launch Wizard

```bash
# Launch in current project directory
unifypy . --init

# Specify project directory
unifypy /path/to/project --init
```

### Interaction Flow

#### 1️⃣ Basic Configuration

| Configuration | Description | Default | Purpose |
|--------------|-------------|---------|---------|
| **Entry file** | Python entry file | `main.py` | Specifies the main program entry point, PyInstaller analyzes dependencies from this file |
| **Project name** | Project name | Inferred from entry file | Used for executable file name, automatically converted to legal file name format |
| **Display name** | Display name | Same as project name | Name displayed in installer and application menu, supports Chinese and spaces |
| **Version** | Version number | `1.0.0` | Application version, recommended to use semantic versioning (e.g. 1.0.0, 2.1.3) |
| **Publisher** | Publisher | Optional | Publisher or company name, used for installer and application info |
| **Description** | Application description | Optional | Brief application description, used for package managers and installers |
| **Icon path** | Icon path | `assets/icon.png` | Application icon, supports PNG/ICO/ICNS formats, UnifyPy auto-converts |

**Operation**:
- Enter text and press `Enter` to confirm
- Press `Enter` directly to use default value
- Enter `?` to view detailed help

#### 2️⃣ Target Platform Selection

| Platform | Supported Formats | Description |
|----------|------------------|-------------|
| **macOS** | DMG disk image | Standard macOS installer format, drag-and-drop installation |
| **Windows** | EXE installer | Standard Windows installer based on Inno Setup |
| **Linux** | DEB, RPM, AppImage | DEB (Debian/Ubuntu), RPM (RedHat/CentOS), AppImage (universal portable) |

**Operation**:
- Use `↑` `↓` arrow keys to move cursor
- Press `Space` to select/deselect
- Press `Enter` to confirm selection
- Current platform is selected by default

#### 3️⃣ PyInstaller Configuration

| Configuration | Options | Description | Recommended Scenarios |
|--------------|---------|-------------|----------------------|
| **Single file mode** | Yes / No | `onefile: true/false` | **Yes**: Single executable file, easy to distribute but slower startup<br>**No**: Directory mode, includes dependencies, fast startup but more files |
| **Windowed mode** | Yes / No | `windowed: true/false` | **Yes**: Window application, hides console window (GUI apps)<br>**No**: Console application, shows command-line window (CLI tools) |
| **Data directories** | Multi-select | Resource directories to package | Auto-scans project directories, recommends common directories (assets, models, src, etc.)<br>Selected directories will be packaged into the application |

**Operation**:
- **Single file mode / Windowed mode**: Use `←` `→` left/right arrow keys to switch, `Enter` to confirm
- **Data directories**: Use `↑` `↓` up/down keys to move, `Space` to select, `Enter` to confirm

**Data Directory Notes**:
- ✅ Auto-recommended: `assets`, `resources`, `data`, `models`, `src`, `config`, etc.
- 🚫 Auto-excluded: `__pycache__`, `.git`, `venv`, `build`, `dist`, etc.
- 📊 Display info: File count and directory size

#### 4️⃣ macOS Platform Configuration (if macOS selected)

| Configuration | Description | Example | Purpose |
|--------------|-------------|---------|---------|
| **Bundle Identifier** | macOS app unique identifier | `com.company.appname` | Used to identify the application, format: reverse domain + app name |
| **Minimum macOS version** | Minimum supported system version | `10.13` | Specifies the minimum macOS version the app supports |
| **App category** | Application category | Productivity | Category in App Store and Launchpad |
| **Permissions** | System permissions selection | Multi-select | Select system permissions the app needs (microphone, camera, etc.) |
| **Copyright** | Copyright notice | `© 2024 Company` | Copyright text displayed in application info |

**Available Permissions List**:

| Permission | Use Case | Corresponding Info.plist Key |
|-----------|----------|------------------------------|
| Microphone (麦克风) | Recording, speech recognition | `NSMicrophoneUsageDescription` |
| Camera (摄像头) | Photography, video calls | `NSCameraUsageDescription` |
| Speech Recognition (语音识别) | Speech-to-text | `NSSpeechRecognitionUsageDescription` |
| Local Network (本地网络) | LAN access | `NSLocalNetworkUsageDescription` |
| Audio (音频) | Audio playback | `NSAppleMusicUsageDescription` |
| Accessibility (辅助功能) | Global shortcuts, automation | `NSAccessibilityUsageDescription` |
| Documents Folder (文档文件夹) | Read/write documents | `NSDocumentsFolderUsageDescription` |
| Downloads Folder (下载文件夹) | Manage downloads | `NSDownloadsFolderUsageDescription` |
| Apple Events (自动化) | AppleScript, inter-app communication | `NSAppleEventsUsageDescription` |
| Calendar (日历) | Read/write calendar events | `NSCalendarsUsageDescription` |
| Contacts (通讯录) | Read/write contacts | `NSContactsUsageDescription` |
| Location (位置) | Get geographic location | `NSLocationUsageDescription` |
| Photos (照片) | Access photo library | `NSPhotoLibraryUsageDescription` |

**Operation**:
- Use `↑` `↓` arrow keys to move
- Press `Space` to select/deselect
- Press `Enter` to confirm selection

> 💡 **Tip**: Permission descriptions use generic text, you can customize description text in the generated `build.json`.

#### 5️⃣ Windows Platform Configuration (if Windows selected)

| Configuration | Options | Description |
|--------------|---------|-------------|
| **Desktop icon** | Yes / No | Whether to create desktop shortcut |
| **Start menu shortcut** | Yes / No | Whether to create start menu shortcut |
| **Allow run after install** | Yes / No | Whether to ask user to run app immediately after installation |
| **Languages** | Multi-select | Installer supported languages (Chinese, English, Japanese, etc.) |

**Available Languages**:
- Simplified Chinese (chinesesimplified)
- Traditional Chinese (chinesetraditional)
- English (english)
- Japanese (japanese)
- Korean (korean)
- French (french)
- German (german)
- Spanish (spanish)

**Operation**:
- **Icons and shortcuts**: Use `←` `→` arrow keys, `Enter` to confirm
- **Languages**: Use `↑` `↓` up/down keys, `Space` to select, `Enter` to confirm

#### 6️⃣ Linux Platform Configuration (if Linux selected)

| Configuration | Options | Description |
|--------------|---------|-------------|
| **Package formats** | DEB / RPM / AppImage | Select package formats to generate (multi-select) |
| **Package name** | Text | Package name (lowercase letters, numbers, hyphens) |
| **Desktop categories** | Multi-select | Application categories in desktop environment |

**Package Format Description**:
- **DEB**: Used by Debian, Ubuntu, Linux Mint, etc.
- **RPM**: Used by RedHat, CentOS, Fedora, etc.
- **AppImage**: Universal portable format, no installation required, double-click to run

**Desktop Categories**:
- AudioVideo (audio/video)
- Development (development)
- Education (education)
- Game (games)
- Graphics (graphics)
- Network (network)
- Office (office)
- Utility (utility)
- System (system)

#### 7️⃣ Configuration Summary and Save

The wizard displays a complete configuration summary, including:
- 📋 Project info (name, version, publisher, etc.)
- 📦 Packaging configuration (mode, console, data directories)
- 🌍 Target platforms and detailed configurations for each platform

After confirmation:
1. Save as `build.json` file
2. Show advanced configuration options (can be manually edited)
3. Ask whether to start building immediately

**Immediate Build Option**:
- **Yes**: Execute `unifypy . --config build.json --clean` to start packaging
- **No**: Only save configuration, manually run later

### After Wizard Completion

After the wizard completes, it displays a prompt explaining how to manually edit `build.json` to add advanced configurations:

```
💡 You can manually edit build.json to add advanced configurations:

  📘 PyInstaller Advanced Options:
     • hidden_import: Dynamically imported modules
     • exclude_module: Exclude unnecessary modules to reduce size
     • runtime_hook: Runtime hook scripts
     • splash: Splash screen
     → Reference: https://pyinstaller.org/en/stable/usage.html

  🪟 Windows Advanced Options:
     • compression: Compression algorithm
     • license_file: License file
     → Reference: https://jrsoftware.org/ishelp/

  🍎 macOS Advanced Options:
     • target_architecture: Architecture selection
     • codesign_identity: Code signing certificate
     → Reference: https://developer.apple.com/documentation/

  🐧 Linux Advanced Options:
     • depends: Dependency package list
     • postinst_script: Post-installation script
     → See documentation in "Advanced Configuration Reference" section below

  📚 Complete Configuration Examples:
     • View build_comprehensive.json
```

## 📋 Supported Packaging Formats

### Windows
- **EXE** (Inno Setup) - Standard wizard installer
- **MSI** (WiX Toolset) - Windows Installer package (experimental)

### macOS
- **DMG** - Disk image installer (bundled `create-dmg`, supports `--notarize`)

### Linux
- **DEB** - Debian/Ubuntu package
- **RPM** - RHEL/CentOS/Fedora package
- **AppImage** - Portable single-file bundle

## ⚙️ Configuration File Details

### Global Configuration
```json
{
  "name": "Application Name",
  "display_name": "Display Name", 
  "version": "Version Number",
  "publisher": "Publisher",
  "entry": "Entry File",
  "icon": "Icon File",
  "license": "License File",
  "readme": "README File"
}
```

### PyInstaller Configuration
```json
{
  "pyinstaller": {
    "onefile": false,
    "windowed": true,
    "clean": true,
    "noconfirm": true,
    "optimize": 2,
    "strip": true,
    "add_data": ["source_path:target_path"],
    "hidden_import": ["module_name"],
    "exclude_module": ["excluded_module"]
  }
}
```

### macOS Specific Configuration
```json
{
  "platforms": {
    "macos": {
      "bundle_identifier": "com.company.app",
      "minimum_system_version": "10.14.0",
      "category": "public.app-category.productivity",

      "microphone_usage_description": "Microphone access required for voice features",
      "camera_usage_description": "Camera access required for video features",

      "dmg": {
        "volname": "Installer Name",
        "window_size": [600, 400],
        "icon_size": 100
      }
    }
  }
}
```

## 📚 Advanced Configuration Reference

UnifyPy supports all native configuration items of underlying tools. Configuration items are directly mapped to corresponding tool parameters, so you can refer to official documentation of each tool to use advanced features.

For detailed advanced configuration options, see:

📖 **[Advanced Configuration Documentation](docs/advanced-configuration-en.md)**

Including:
- **PyInstaller Advanced Configuration**: hidden_import, exclude_module, runtime_hook, splash and 30+ configuration items
- **Windows Advanced Configuration**: Inno Setup script configuration, compression algorithms, installer wizard styles, etc.
- **macOS Advanced Configuration**: Info.plist configuration, DMG customization, code signing, architecture selection, etc.
- **Linux Advanced Configuration**: DEB/RPM package configuration, dependency management, installation scripts, etc.

### 📝 Configuration Example Files

The project provides strictly validated configuration examples for reference:

| File | Description |
|------|-------------|
| `build.json` | Minimal quick-start configuration |
| `build_comprehensive.json` | **Complete Feature Reference**, covering Windows/macOS/Linux multi-format and permission options |

**View Complete Configuration**:

```bash
# View complete configuration example (including all advanced options)
cat build_comprehensive.json

# Copy as your own configuration
cp build_comprehensive.json my_build.json
```

## 🔄 Parallel Building

UnifyPy 2.0 supports multi-format parallel building to significantly improve build efficiency:

```bash
# Enable parallel building
unifypy . --config build_comprehensive.json --parallel

# Specify number of worker threads
unifypy . --parallel --max-workers 4

# View parallel building effects
unifypy . --config build_comprehensive.json --parallel --verbose
```

## 🛡️ Rollback System

Automatically track build operations with one-click rollback support:

```bash
# List available rollback sessions
unifypy . --list-rollback

# Execute rollback
unifypy . --rollback SESSION_ID

# Disable automatic rollback
unifypy . --config build.json --no-rollback
```

## 🍎 macOS Special Features

### Automatic Permission Management
UnifyPy 2.0 provides a complete permission management solution for macOS applications:

```bash
# Development mode - auto-generate permission files, suitable for development and testing
unifypy . --config build.json --development

# Production mode - for signed applications
unifypy . --config build.json --production
```

### Permission Configuration Example
```json
{
  "platforms": {
    "macos": {
      "bundle_identifier": "com.company.myapp",
      "microphone_usage_description": "Microphone access required for voice features",
      "camera_usage_description": "Camera access required for video features", 
      "location_usage_description": "Location access required for location-based services"
    }
  }
}
```

### Automated Features
- ✅ Auto-generate entitlements.plist
- ✅ Auto-update Info.plist permission descriptions  
- ✅ Auto ad-hoc code signing
- ✅ Auto icon format conversion (PNG → ICNS)

## 🔄 Smart Path Handling

UnifyPy 2.0 solves path issues when packaging across directories:

### Problem Scenario
```bash
# Packaging other projects from UnifyPy directory
cd /path/to/UnifyPy
unifypy ../my-project --config ../my-project/build.json
```

### Smart Solution
Relative paths in configuration files are automatically resolved relative to the **target project directory**:
- ✅ `"icon": "assets/icon.png"` → `/path/to/my-project/assets/icon.png`  
- ✅ `"add_data": ["data:data"]` → `/path/to/my-project/data:data`
- ✅ Support nested configurations and platform-specific paths

### Supported Path Fields
- Single files: `icon`, `license`, `readme`, `entry`, `setup_icon`, `version_file`
- Array fields: `add_data`, `add_binary`, `datas`, `binaries`
- Formats: Support both `source:dest` and `source;dest` separators

## 🏗️ Architecture Design

UnifyPy 2.0 adopts an event-driven plugin-based architecture:

### Core Architecture Components

**Engine + EventBus**

UnifyPy 2.0's core uses an engine-driven plugin architecture that coordinates plugin lifecycle through an event bus:

```python
# Build lifecycle events
ON_START → HANDLE_ROLLBACK_COMMANDS → LOAD_CONFIG →
ENVIRONMENT_CHECK → PREPARE → BUILD_EXECUTABLE →
GENERATE_INSTALLERS → ON_SUCCESS → ON_EXIT
```

**Plugin System**

All features are implemented as plugins, supporting priority control and external plugin extensions:

```python
class MyPlugin(BasePlugin):
    name = "my_plugin"
    priority = 50  # Lower number = higher priority

    def register(self, bus: EventBus):
        bus.subscribe(ON_START, self.on_start, priority=self.priority)
        bus.subscribe(BUILD_EXECUTABLE, self.on_build, priority=self.priority)
```

**External Plugin Support**

Declare external plugins in configuration file:

```json
{
  "plugins": [
    "my_package.my_plugin:MyPlugin",
    "company.custom_plugin:CustomPlugin"
  ]
}
```

### Core Design Patterns

**Registry Pattern**
```python
# Dynamically register and lookup packagers
packager_registry = PackagerRegistry()
packager_class = packager_registry.get_packager("macos", "dmg")
```

**Strategy Pattern**
```python
# Each packager implements specific format packaging strategy
class DMGPackager(BasePackager):
    def package(self, format_type, source_path, output_path):
        # DMG-specific packaging logic
```

**Event-Driven Pattern**
```python
# Plugins respond to different build phases by subscribing to events
bus.subscribe(PREPARE, self.prepare_build, priority=10)
bus.subscribe(BUILD_EXECUTABLE, self.build, priority=50)
```

### Core Component Interactions

```mermaid
flowchart TD
    CLI["CLI Entry & Wizard (__main__.py / cli/)"] --> Engine["Engine"]
    Engine --> Bus["EventBus (Priority Ordered + Fail-Fast)"]
    Engine --> Ctx["BuildContext"]

    Bus --> PCfg["ConfigPlugin / EnvironmentPlugin / DryRunPlugin"]
    Bus --> PExe["PyInstallerPlugin"]
    Bus --> PPkg["PackagingPlugin / ParallelBuilder / MacOSNotarizePlugin"]
    Bus --> PRb["AutoRollbackPlugin / SummaryPlugin / CleanupPlugin"]

    PCfg --> CfgMgr["ConfigManager (Schema + 3-Layer Merge + Path Resolution)"]
    PCfg --> ToolMgr["ToolManager (Memoized Probe + SHA256 Downloads)"]

    PExe --> SpecBuilder["PyInstallerConfigBuilder + spec_renderer.py"]
    PExe --> IconConv["IconConverter (PNG -> ICNS / ICO)"]
    PExe --> MacPost["MacOSPostProcessor (plistlib + codesign)"]

    PPkg --> Reg["PackagerRegistry + BasePackager"]
    Reg --> WinPkg["Windows: InnoSetupPackager (iss_builder) & MSIPackager"]
    Reg --> MacPkg["macOS: DMGPackager (create-dmg)"]
    Reg --> LinPkg["Linux: common.py + DEB / RPM / AppImage"]

    PExe --> Runner["SilentRunner Live Line Streaming (shell=False default)"]
    Reg --> Runner
    Runner --> Prog["ProgressManager (TTY 5-Line Tail / GitHub ::group::)"]
```

### Build Process

1. **Initialization Phase (`ON_START`)**
   - Start adaptive `ProgressManager` (TTY live rolling tail / GitHub Actions `::group::`)
   - Initialize `BuildContext` and load external plugins

2. **Config Loading Phase (`LOAD_CONFIG`)**
   - Validate against Draft-07 JSON Schema (when `[schema]` is installed)
   - Merge Global → Platform → CLI arguments (supporting `--onedir` / `--console` overrides)
   - Resolve relative asset paths against the target project directory

3. **Environment Check Phase (`ENVIRONMENT_CHECK`)**
   - Probe and memoize packaging tool paths once per run via `ToolManager`
   - Perform SHA256-verified tool downloads or print setup instructions (supports `--dry-run`)

4. **Preparation Phase (`PREPARE`)**
   - Prepare staging/output directories and clean previous artifacts on `--clean`
   - Initialize `RollbackManager` session snapshot

5. **Executable Building (`BUILD_EXECUTABLE`)**
   - Convert icons (`PNG → ICNS / ICO`) and render `.spec` via pure `spec_renderer.py`
   - Stream `pyinstaller -y` output line-by-line via `SilentRunner`
   - Update macOS `Info.plist` / `entitlements.plist` via `plistlib` and run `codesign`

6. **Installer Generation (`GENERATE_INSTALLERS`)**
   - Dispatch OS packagers via `PackagerRegistry` (serial or `ParallelBuilder`)
   - Optionally submit macOS artifacts to `notarytool` and `stapler`

7. **Completion & Cleanup (`ON_SUCCESS` / `ON_EXIT`)**
   - Render borderless, copy-friendly artifact table without path truncation
   - Clean temporary staging directories and persist `.unifypy/` cache metadata

## 📁 Project Structure

```
UnifyPy/
├── pyproject.toml              # Package metadata, dependencies, Ruff & Pytest config
├── build.json                  # Minimal quick-start configuration example
├── build_comprehensive.json    # Complete schema-validated configuration reference
├── docs/                       # Bilingual advanced configuration guides
├── tests/                      # Unit test suite (pytest)
└── unifypy/                    # Source package
    ├── __main__.py             # Unified CLI entry point
    ├── cli/                    # Argument parser & interactive/ inline wizard
    ├── core/                   # Engine, EventBus, BuildContext, ConfigManager, FormatResolver
    ├── plugins/                # Priority-ordered lifecycle stage plugins
    ├── pyinstaller/            # Option tables, PyInstallerConfigBuilder & pure spec_renderer.py
    ├── platforms/              # BasePackager, PackagerRegistry & OS packagers
    │   ├── windows/            # Inno Setup (.exe / iss_builder.py) & WiX (.msi)
    │   ├── macos/              # DMGPackager & MacOSPostProcessor
    │   └── linux/              # Shared common.py + DEB / RPM / AppImage
    ├── schemas/                # build.schema.json (Draft-07)
    ├── templates/              # Inno Setup & packaging templates
    ├── tools/                  # Bundled create-dmg script & tool manifests
    └── utils/                  # paths.py, ProgressManager, SilentRunner, ToolManager, IconConverter
```

## 🔍 Troubleshooting

### Common Issues

**Q: PyInstaller packaging failed?**
```bash
# Check dependencies
pip install pyinstaller>=5.0

# Clean and retry
unifypy . --config build.json --clean --verbose
```

**Q: macOS permission configuration issues?**
```bash
# Inspect auto-generated entitlements (written to build/entitlements.plist by default;
# explicit osx_entitlements_file or project-root entitlements.plist takes precedence,
# and missing explicit paths are automatically regenerated)
cat build/entitlements.plist

# Only pass --development when debugger attachment (get-task-allow) or debug permissions are needed
unifypy . --config build.json --development --verbose
```
- Check permission descriptions in your config; ad-hoc signing (`identity="-"`) does not force Hardened Runtime, so unsigned/ad-hoc apps launch without `--development`
- Ensure Bundle ID format is valid (`com.company.appname`), and keep `onefile: false` when building macOS DMGs (`onefile: true` is only allowed with `--skip-installer`)
- Refer to [PERMISSIONS_EN.md](PERMISSIONS_EN.md) and [Advanced Configuration](docs/advanced-configuration-en.md)

**Q: Linux dependencies missing?**
```bash
# Ubuntu/Debian
sudo apt-get install dpkg-dev fakeroot

# CentOS/RHEL
sudo yum install rpm-build
```

**Q: Parallel build failed?**
```bash
# Reduce number of worker threads
unifypy . --parallel --max-workers 2

# Or disable parallel building
unifypy . --config build.json
```

**Q: Configuration file paths not found?**
```bash
# Ensure relative paths are relative to project directory
# ✅ Correct: Project at /path/to/myapp, icon at /path/to/myapp/assets/icon.png
"icon": "assets/icon.png"

# ❌ Wrong: Using paths relative to UnifyPy directory
"icon": "../myapp/assets/icon.png"

# Check path resolution
unifypy . --config build.json --verbose
```

### Debugging Tips

1. **Enable verbose output**: `--verbose`
2. **Check logs**: View detailed build process information
3. **Step-by-step build**: Use `--skip-exe` or `--skip-installer`
4. **Rollback testing**: Use `--list-rollback` to view history
5. **Path issues**: Check if relative paths in config file are correct
6. **Permission issues**: Use `--development` mode on macOS for debugging

## 📝 Best Practices

### Configuration File Management
- Use different configuration files for different environments (development, testing, production)
- Include configuration file templates in version control
- Use environment variables for sensitive information

### Build Optimization
- Enable parallel building to improve efficiency
- Configure `exclude_module` appropriately to reduce package size
- Use `clean` to ensure clean build environment

### Cross-Platform Compatibility
- Use `/` for path separators or let tools handle automatically
- Let tools automatically convert icon formats (PNG→ICNS/ICO)
- Test dependency compatibility across different platforms
- **Important**: Relative paths in config files are automatically resolved to absolute paths relative to project directory

## Advanced Notes

### JSON Schema Validation (Optional)

When `jsonschema` is installed, `build.json` is validated against `unifypy/schemas/build.schema.json` (Draft-07) at load time:

```bash
pip install "unifypy[schema]"
```

### macOS Notarization (`--notarize`)

Submit built `.app` / `.dmg` artifacts to Apple notarization via `notarytool` + `stapler` (requires Xcode Command Line Tools and a valid Developer ID signing certificate):

```bash
# Developer ID certificate (recommended via env var; also supported in macos.codesign_identity)
export UNIFYPY_CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"

# Apple notarization credentials (env vars or keychain profile)
export UNIFYPY_APPLE_ID="you@example.com"
export UNIFYPY_TEAM_ID="TEAMID"
export UNIFYPY_APPLE_PASSWORD="app-specific-password"
# Or use a stored keychain profile:
# export UNIFYPY_NOTARY_PROFILE="AC_PASSWORD"

unifypy . --config build.json --clean --notarize
```

**Notes**:
- Ad-hoc signing (no certificate or explicit `"-"`) omits `--options runtime` and cannot be notarized; notarization requires a valid Developer ID identity (automatically enables `--options runtime --timestamp` and enforces `codesign --verify --deep --strict`).
- `--notarize` submits the exact artifact built in the current run and verifies `notarytool` returns `status == "Accepted"` before stapling. Missing tools, credentials, or signing failures abort the build.

### Windows MSI (Experimental)

Build `.msi` installers via WiX Toolset (`candle` and `light` in `PATH`):

```bash
unifypy . --config build.json --format msi
```

## 📄 License

MIT License - See [LICENSE](LICENSE) file for details

## 🤝 Contributing

Issues and Pull Requests are welcome!

---

UnifyPy 2.0 - Making Python Application Packaging Simple and Efficient 🚀
