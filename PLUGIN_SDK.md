# 韩梅梅插件开发

本机开发工具为 `./plugin_dev.py`（在仓库根目录运行）。Agent 通过 stdio MCP 或 JSON 命令行调用。插件管理页面读取同一份已安装目录。安装后点击「重新加载」，即可查看或配置新服务。

## 接入 Agent

在客户端添加一个 stdio MCP 服务，命令为本仓库 plugin_dev.py 的绝对路径，参数为 `--mcp`。工具名和调用参数可通过 `tools/list` 查询。命令行使用同名子命令，输入和输出均为 JSON。

1. 调用 `sdk({})` 获取指南和当前宿主能力。
2. 调用 `template({"kind":"translation","id":"local.my-dictionary","name":"我的词典"})` 获取 files、service 和样例 payload。
3. 编辑 files 中的 JavaScript 与清单。调用 `build({"files":...})` 生成可分享的 .mplugin 文件，返回 path 和 SHA-256 digest。图片和其他二进制文件可以通过可选的 resources 提供，键为包内路径，值为 base64。
4. 调用 `test({"digest":"…","service":"main","payload":...})`。用多个输入验证预期结果。多服务插件应逐个测试。修改源码后重新 build，并使用新摘要。可选的 shared_config 和 service_config 只对本次测试生效。
5. 调用 `install({"digest":"…"})` 安装已验证的构建。更新同 ID 插件时加 replace=true。调用 `installed({})` 查看结果。进入韩梅梅的对应功能或服务设置选用插件。

## 服务入口

| kind | ES 模块导出函数的参数 | 返回或效果 |
| --- | --- | --- |
| translation | text, from, to, options | 译文字符串，或通过 options.setResult 分段输出 |
| ocr | base64, language, options | 含 text 的对象，可附 textRegions。options.image 提供像素宽高 |
| speech | text, language, options | 音频对象，含 base64 和 format |
| wordbook | request, options | 保存词条后返回含 success 的对象。request 包含 sourceText、translatedText、sourceLanguage、targetLanguage 和 translationResult |
| action | text, options | 调用 options.manggo.copyToClipboard 或 replaceSelectedText 等方法；测试返回拟执行的动作列表 |

每个服务在 manggo.plugin.json 的 services 中声明唯一 id、kind、entry，entry 对应脚本导出名称。一份包可含多个服务与相对路径模块。脚手架中 OCR 返回图片尺寸、语音返回短静音 WAV，用于验证输入输出；开发时替换为自己的识别或合成实现。

插件运行于应用已有的隔离 JS 运行时。options.config 为合并后的插件和服务配置，options.sharedConfig 为共享配置。可在清单或服务的 config 数组中声明 key 和 default，密钥通过密码类型设置输入。用 Bun.file 读取包内资源或私有数据，用 Bun.write 写入 /data。需要联网时，在清单或服务的 permissions 中声明 network，通过 options.utils.fetch 发起请求。桌面动作的 openURI、openPath 和 revealFile 分别需要 desktop.openURI、desktop.openPath 和 desktop.reveal。

试运行使用临时插件库、配置和私有数据目录，结束后清理。划词动作仅返回结果供检查。已声明的联网能力在测试中仍可访问服务，调试时请使用测试账号或本地端点。插件日志随测试结果返回。

## 命令行示例

```sh
echo '{"kind":"action","id":"local.trim","name":"复制并去除首尾空白"}' | ./plugin_dev.py template > draft.json
jq '{files}' draft.json | ./plugin_dev.py build > build.json
jq -s '{digest:.[1].digest,service:.[0].service,payload:.[0].payload}' draft.json build.json | ./plugin_dev.py test
jq '{digest}' build.json | ./plugin_dev.py install
```

模板的源码保存在 draft.json 中，也可从项目中的实际文件读取源码并组装 files。要调试翻译插件的配置、OCR 坐标或操作返回值，可直接查看 test 输出的 result 和 logs。
