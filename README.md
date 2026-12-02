# 韩梅梅 · Hanmeimei

**简体中文** · [English](README.en.md) · [下载 Linux 版](https://github.com/60ke/hanmeimei/releases/latest)

韩梅梅是一款面向 Linux 桌面的翻译与划词工具。你可以选中一段文字直接翻译，在截图上识别文字并生成译图，或把查过的词加入可跨设备同步的生词本。应用也将截图处理和插件开发开放成命令行与 MCP 工具，供 AI Agent 调用。

当前版本使用 **Python、PyQt6 和 KDE Plasma / Wayland**。以下启动和验证步骤面向 Kubuntu。桌面快捷键、选区截图和插件隔离依赖 Linux 组件。macOS、Windows 和 Flutter 版本尚未发布。

## 主要功能

| 场景 | 可以做什么 |
| --- | --- |
| 输入与划词翻译 | 输入文字、通过全局快捷键或划词工具栏发起翻译，复制译文或替换选区。可以配置语言、术语库、翻译服务顺序及快捷键。 |
| 翻译与查词 | 使用本地中英模型、传统翻译服务，或 OpenAI、Anthropic、Gemini 等兼容模型服务。ECDICT 词库按需下载，可显示音标和释义。 |
| 截图与识别 | 区域与滚动截图、裁剪、标注、贴图、二维码识别、带坐标的 OCR 和原图翻译。选中截图区域后可向视觉模型提问。 |
| 语音 | 语音输入、朗读和语音服务配置。离线识别需要相应模型。 |
| 历史与生词 | 搜索翻译历史、收藏生词、备份与恢复。生词库可合并其他设备的词条、同步删除并恢复历史版本。 |
| 在线同步 | 支持私密 GitHub Gist、Google Drive、OneDrive、WebDAV 和 S3 兼容存储。Gist 使用 gh，其他四种使用 rclone。 |

## 安装

在 [Releases](https://github.com/60ke/hanmeimei/releases/latest) 下载 `hanmeimei-linux-amd64.deb`，执行 `sudo apt install ./hanmeimei-linux-amd64.deb`，然后从 KDE 应用菜单打开「韩梅梅」。单文件版 `hanmeimei-x86_64.AppImage` 可用 `chmod +x` 添加执行权限后启动，依赖下节列出的系统 Python 和 Qt 运行库。

## 从源码运行

在 KDE Plasma / Wayland 会话中执行。以下命令安装 GUI 和本地 Wayland 辅助程序的基础依赖。

```sh
git clone https://github.com/60ke/hanmeimei.git
cd hanmeimei
sudo apt install python3-pyqt6 python3-gi python3-pil python3-packaging python3-evdev python3-websockets gir1.2-atspi-2.0 build-essential libwayland-dev libwayland-bin
sh native/build.sh
/usr/bin/python3 app.py
```

首次使用可在「设置 → 服务设置 → 翻译」添加服务。截图使用 KDE Spectacle，图片复制使用 wl-clipboard。离线翻译、OCR、语音模型和云服务凭据需按所选功能另外配置。现有用户的数据仍使用 `manggo-replica` 目录名，以便读取之前的设置和生词库。[本地 PaddleOCR 配置](ocr/README.md)

## 开发插件

韩梅梅的原生插件包为 `.mplugin`，包含清单、JavaScript ES 模块和可选资源。可扩展五类服务：**翻译、OCR、语音合成、生词本、划词动作**。插件运行需要 Node.js（本机验证为 24.x）、bubblewrap 和允许创建用户命名空间的 Linux 环境。

人和 Agent 可以走同一条开发流程：用 `template` 生成源码和样例输入，编辑实现，用 `build` 生成带 SHA-256 摘要的包，调用 `test` 在临时插件库中执行，再用 `install` 安装指定构建。已安装的插件可在「设置 → 插件管理」查看和配置。[插件 SDK 与调用示例](PLUGIN_SDK.md)

## AI 与 Agent 集成

两个工具都支持 JSON 命令行和 **MCP stdio**，也可单独启用。将下列配置中的路径改为实际的仓库绝对路径。

```json
{
  "mcpServers": {
    "hanmeimei-capture": {
      "command": "/absolute/path/to/hanmeimei/capture_api.py",
      "args": ["--mcp"]
    },
    "hanmeimei-plugin-dev": {
      "command": "/absolute/path/to/hanmeimei/plugin_dev.py",
      "args": ["--mcp"]
    }
  }
}
```

- **让 Agent 看图**：调用 `capture` 获取截图路径，接着用 `view` 把图片交给 Agent 自身的视觉能力，或用 `ocr` 获取文字和坐标。调用 `analyze` 会把图片和问题发送给明确选定的模型服务。交互截图需要桌面会话。[截图 API](CAPTURE_API.md)
- **让 Agent 开发插件**：例如要求它“编写一个划词动作，合并多行文本后复制，用含中文和空行的输入测试，通过后安装”。开发服务提供 SDK、脚手架、打包、试运行、安装和已安装列表。

```sh
./capture_api.py --list
./plugin_dev.py --list
echo '{"kind":"action","id":"local.join-lines","name":"合并多行"}' | ./plugin_dev.py template
```

## 验证与许可

运行 `/usr/bin/python3 tests/plugin_development.py` 可验证五类插件的创建和执行，以及安装、升级与应用翻译入口。截图、同步等集成测试需要相应的桌面工具或模型；部分兼容性测试还需要本地参考导出文件。仓库沿用项目的 GPL 许可，第三方组件保留各自许可。[项目许可](LICENSE) · [CryptoJS](vendor/crypto-js/LICENSE) · [PaddleOCR](ocr/PaddleOCR-LICENSE)
