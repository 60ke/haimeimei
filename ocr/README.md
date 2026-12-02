# 本地 PaddleOCR

默认检测与识别模型是 PP-OCRv6-small。指定韩语或俄语时，识别阶段换成对应的 PP-OCRv5 模型。CPU 运行时和预处理在 paddle_recognize.py 内独立实现。

本机通过 install_assets.py 校验全部 7 个公开资产，将其放在 ~/.local/share/manggo-replica/ocr。识别时从这里加载，无需启动 Manggo。来源、文件大小及 SHA-256 见 paddle-assets.json。模型来自 PaddlePaddle 官方 Hugging Face 仓库，字典来自 PaddleOCR 项目，模型的许可应以各自上游页面为准。

在项目根目录重建运行时：

    python3 -m venv .ocr-env
    .ocr-env/bin/python -m pip install -r ocr/requirements.txt
    python3 ocr/install_assets.py
    .ocr-env/bin/python paddle_recognize.py /path/to/image.png --tsv

坐标是原图像素，框包围整行文字。它不是单字定位。可用 --language ru 或 --language ko 选择额外模型。
