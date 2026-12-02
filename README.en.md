# Hanmeimei · 韩梅梅

[简体中文](README.md) · **English** · [Download for Linux](https://github.com/60ke/hanmeimei/releases/latest)

Hanmeimei is a Linux desktop translator for selected text, screenshots, and vocabulary study. Translate a selection in place, read or translate text in an image, and keep a wordbook in sync across devices. Agents can use the same screenshot tools and build plugins through a CLI or MCP.

The current application uses **Python, PyQt6, and KDE Plasma on Wayland**. The instructions below target Kubuntu. Global shortcuts, interactive capture, and plugin isolation use Linux-specific components. There are no macOS, Windows, or Flutter releases yet.

## Features

| Workflow | What you can do |
| --- | --- |
| Text and selection | Translate typed or selected text, copy the result, or replace the selection. Customize global shortcuts, language choices, glossary terms, and service ordering. |
| Translation and dictionary | Use a local Chinese–English model, traditional machine translation, or compatible OpenAI, Anthropic, and Gemini services. Download ECDICT on demand for phonetic transcriptions and definitions. |
| Screenshots and OCR | Capture regions or scrolling content, crop, annotate, pin images, decode QR codes, extract text with coordinates, and render translations over the source image. Ask a vision model about a selected region. |
| Speech | Dictate text, read translations aloud, and configure speech services. Offline recognition requires the corresponding models. |
| History and vocabulary | Search translation history, save words, back up and restore data, merge vocabulary across devices, propagate deletions, and restore older revisions. |
| Vocabulary sync | Use a secret GitHub Gist, Google Drive, OneDrive, WebDAV, or S3-compatible storage. Gist uses gh. The other four use rclone. |

## Install

Download `hanmeimei-linux-amd64.deb` from [Releases](https://github.com/60ke/hanmeimei/releases/latest), run `sudo apt install ./hanmeimei-linux-amd64.deb`, then open Hanmeimei from the KDE application menu. Alternatively, make `hanmeimei-x86_64.AppImage` executable with `chmod +x` and launch it. The AppImage uses the system Python and Qt runtime dependencies listed below.

## Run from source

In a KDE Plasma Wayland session, install the base GUI dependencies and build the native Wayland helper.

```sh
git clone https://github.com/60ke/hanmeimei.git
cd hanmeimei
sudo apt install python3-pyqt6 python3-gi python3-pil python3-packaging python3-evdev python3-websockets gir1.2-atspi-2.0 build-essential libwayland-dev libwayland-bin
sh native/build.sh
/usr/bin/python3 app.py
```

Configure a translation provider under **Settings → Service settings → Translation**. Desktop capture uses KDE Spectacle and copying images uses wl-clipboard. Set up offline translation, OCR or speech models and cloud credentials according to the features you need. The application retains the historical `manggo-replica` data directory for compatibility with existing settings and vocabulary. [Local PaddleOCR setup](ocr/README.md)

## Develop plugins

A native `.mplugin` contains a manifest, JavaScript ES modules, and optional assets. Plugins can implement **translation, OCR, speech synthesis, wordbooks, and selection actions**. The runtime requires Node.js (tested with 24.x), bubblewrap, and a Linux environment that permits user namespaces.

Call `template` to generate editable sources and sample input. Edit the implementation, call `build` for a package and SHA-256 digest, run `test` against a temporary catalog, and call `install` with the tested digest. Open **Settings → Plugin management** to inspect and configure installed services. [Plugin SDK and examples (Chinese)](PLUGIN_SDK.md)

## AI and agent integration

Both executables provide a JSON CLI and an **MCP stdio** server. Enable either or both. Replace the paths below with the absolute path to your checkout.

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

- **Work with screenshots.** Call `capture` to obtain an image path. Use `view` to pass the image to the agent's own vision capability, or `ocr` to obtain text and coordinates. Calling `analyze` sends the image and question to the explicitly selected model service. Interactive capture requires a desktop session. [Capture API (Chinese)](CAPTURE_API.md)
- **Ask an agent to build a plugin.** For example, “Build a selection action that joins lines and copies the result. Test it with Chinese text and blank lines, then install it.” The development server exposes the SDK, templates, build, test, install, and installed-plugin listing.

```sh
./capture_api.py --list
./plugin_dev.py --list
echo '{"kind":"action","id":"local.join-lines","name":"Join lines"}' | ./plugin_dev.py template
```

## Verification and license

Run `/usr/bin/python3 tests/plugin_development.py` to exercise all five plugin types and the install, upgrade, and application translation paths. Capture and sync integration tests require their respective desktop tools or models. Some compatibility tests require local reference exports. Hanmeimei carries the project's GPL license. Third-party components retain their own licenses. [Project license](LICENSE) · [CryptoJS](vendor/crypto-js/LICENSE) · [PaddleOCR](ocr/PaddleOCR-LICENSE)
