# 韩梅梅截图 API

本机命令为 `/absolute/path/to/hanmeimei/capture_api.py`。使用同一个 Linux 图形会话运行 Agent，即可截图、贴图或打开编辑器。处理已有图片可直接传文件路径。

## MCP 客户端

支持 stdio 的客户端可使用以下服务器配置。命令参数为 `--mcp`，无需端口或令牌。

```json
{
  "mcpServers": {
    "hanmeimei-capture": {
      "command": "/absolute/path/to/hanmeimei/capture_api.py",
      "args": ["--mcp"]
    }
  }
}
```

调用 `tools/list` 可取得每个工具的 JSON Schema。建议先用 `capture` 生成图片，取结果中的 `path`，再传给 `view` 或 `ocr`。`view` 返回 MCP 图片内容，Agent 可以直接看图。`analyze` 使用应用已配置的服务，先调用 `vision_services` 取得服务 ID，再传入 `path`、`question` 和 `service_id`。所选模型需要具备视觉能力。

| 工具 | 用途 |
| --- | --- |
| capture | 全桌面 desktop、活动窗口 window、交互选区 region、交互滚动截图 scroll |
| view、color | 查看最长边 1280 像素的预览，或读取原图像素颜色 |
| ocr、barcode | 读取文字与可用的像素边界、识别二维码或条码 |
| translate、overlay | OCR 后翻译为指定语言，或按应用设置生成原图译图 |
| crop、mark | 裁剪、框选、实色遮挡，输出新 PNG |
| stitch | 按顺序拼接有重叠的同尺寸滚动截图帧 |
| clipboard、edit、pin | 复制图片，打开完整批注编辑器，贴到桌面 |
| vision_services、analyze | 列出模型，向指定服务发送图片并提问 |

像素坐标相对于原图左上角，框的右边和下边为开区间。生成的 PNG 存在 `$XDG_CACHE_HOME/hanmeimei-captures`（默认 `~/.cache/hanmeimei-captures`），可按需复制或删除。截图本身存储在本机。OCR 和翻译遵循应用的服务配置，选用在线服务时会向其发送识别或翻译所需内容。

## 命令行

```sh
./capture_api.py --list
echo '{"mode":"window"}' | ./capture_api.py capture
echo '{"path":"/tmp/example.png"}' | ./capture_api.py ocr
echo '{"path":"/tmp/example.png","box":[0,0,200,100]}' | ./capture_api.py crop
echo '{}' | ./capture_api.py vision_services
```

在截图编辑器中也可点击「AI 看图」、选择模型并提问。如果已选中截图的一部分，发送的图片就是该选区。

## 生词库在线同步

打开「本地生词 → 在线同步」，或「设置 → 服务设置 → 生词本 → 在线同步」。连接后点「同步」。在另一台设备连接同一个私密 Gist，或连接同一存储目录，然后点「同步」即可。Gist 使用 gh 账号，要求 gist 权限。Google Drive、OneDrive、WebDAV、S3 使用 rclone 的对应类型连接，S3 路径应包含桶名。每种服务可独立连接。

同步内容为生词的原文和释义；相同词条和释义自动合并。删除会在下次同步传播。「历史版本」可将所选时间点的词库恢复为当前版本；其他设备下次同步后会看到变化。断开仅移除本机的连接设置。云端版本以 JSON 保存，请选择仅自己或授权设备能够访问的目录。
