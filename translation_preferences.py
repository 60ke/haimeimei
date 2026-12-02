"""Translation options shared by the desktop form and CLI."""
import re
from PyQt6.QtWidgets import QLineEdit

def preprocess(text, settings):
    if settings.get("split_underscore"):
        text = re.sub(r'(?<=\w)_(?=\w)', ' ', text)
    if settings.get("split_hyphen"):
        text = re.sub(r'(?<=[A-Za-z])-(?=[A-Za-z])', ' ', text)
    if settings.get("split_lower_camel", settings.get("split_camel", False)):
        text = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', text)
    if settings.get("split_upper_camel", settings.get("split_camel", False)):
        text = re.sub(r'(?<=[A-Z])(?=[A-Z][a-z])', ' ', text)
    if settings.get("join_lines"):
        text = re.sub(r'(?<!\n)\n(?!\n)', ' ', text)
    return text

def populate(settings):
    def layout_for(group, name):
        item = settings.pages[group, name]
        from PyQt6.QtCore import Qt
        return settings.stack.widget(item.data(0, Qt.ItemDataRole.UserRole)).content_layout
    ocr=settings.page("服务设置", "识别")
    cfg=settings.preferences()
    engine=settings.combo(ocr,"识别服务","ocr_engine",[("PaddleOCR 本地模型","paddle"),("Tesseract","tesseract")],cfg)
    from services_ui import ServiceStore, ServicesDialog, IMAGE_SERVICES
    from PyQt6.QtCore import QSignalBlocker
    from PyQt6.QtWidgets import QPushButton
    store=ServiceStore(settings.directory)
    def refresh_ocr():
        with QSignalBlocker(engine):
            while engine.count()>2:engine.removeItem(2)
            engine.addItem("按启用顺序调用","ordered")
            for service in store.list():
                if service["kind"] in IMAGE_SERVICES:
                    engine.addItem(service["name"],"service:"+service["id"])
            current=settings.preferences().get("ocr_engine","paddle")
            from plugin_choice import populate_service_choices
            populate_service_choices(engine,"ocr",current)
            if engine.findData(current)<0:engine.addItem("已删除的识别服务",current)
            engine.setCurrentIndex(engine.findData(current))
        if hasattr(settings,"ocr_services_panel"):settings.ocr_services_panel.render()
    def configure(ident=None):
        dialog=ServicesDialog(store,refresh_ocr,settings,purpose="ocr")
        if isinstance(ident,str):dialog.reload(ident)
        dialog.setWindowTitle("配置识别模型服务")
        dialog.exec()
        refresh_ocr()
    refresh_ocr()
    settings.tree.currentItemChanged.connect(lambda *_:refresh_ocr())
    edit=QPushButton("添加识别服务")
    edit.clicked.connect(configure)
    ocr.insertWidget(ocr.count()-1,edit)
    order=QPushButton("服务顺序");ocr.insertWidget(ocr.count()-1,order)
    settings.combo(ocr,"PaddleOCR 字符集","paddle_language",[("自动（中英等）","auto"),("韩语","ko"),("西里尔字母","ru")],cfg)
    from service_panel import attach
    settings.ocr_services_panel=attach(settings,ocr,"ocr",engine,configure,refresh_ocr,edit,order)
    from settings_style import Card
    recognition=Card(layout_for("功能设置","识别"),"行为")
    settings.check(recognition,"自动智能删除换行","ocr_join_lines",cfg)
    settings.check(recognition,"自动复制识别结果","ocr_auto_copy",cfg)
    settings.check(recognition,"原图翻译自动检测段落合并翻译","ocr_merge_paragraphs",{"ocr_merge_paragraphs":True,**cfg})
    settings.check(recognition,"失去焦点自动关闭","ocr_close_on_blur",cfg)
    settings.check(recognition,"显示结果面板","ocr_panel",{"ocr_panel":True, **cfg})
    layout = layout_for("功能设置", "翻译")
    cfg = settings.preferences()
    from languages import LANGUAGES
    settings.combo(settings.language_options,"备用目标语言","secondary_target",LANGUAGES,cfg)
    from language_detection import configure as configure_detection
    configure_detection(settings,settings.language_options,cfg)
    behavior=Card(layout,"翻译选项")
    for name, key in [("渲染翻译结果中的 Markdown","render_markdown"),("保留上次原文","remember_source"),
                      ("隐藏输入框","hide_source"),("隐藏语言栏","hide_languages"),
                      ("失去焦点时关闭输入翻译窗口","close_on_blur"),("自动智能删除换行","join_lines"),("拆分下划线命名","split_underscore"),
                      ("拆分小驼峰命名","split_lower_camel"),("拆分大驼峰命名","split_upper_camel"),("拆分连字符命名","split_hyphen"),
                      ("在原文区显示预处理结果","show_preprocessed"),("默认固定翻译窗口","pinned")]:
        settings.check(behavior, name, key, cfg)
    layout = settings.page("更多设置", "网络")
    proxy=Card(layout,"代理")
    settings.combo(proxy,"代理类型","proxy_mode",[("系统代理","system"),("直接连接","direct"),("手动代理","manual")],cfg)
    auth=Card(layout,"认证")
    settings.check(auth,"代理认证","proxy_auth",cfg)
    settings.text_setting(auth,"代理用户名","proxy_user",cfg)
    settings.text_setting(auth,"代理密码","proxy_password",cfg,secret=True)
    url = QLineEdit(cfg.get("proxy_url",""))
    url.setPlaceholderText("http://127.0.0.1:7890")
    url.setAccessibleName("代理地址")
    url.editingFinished.connect(lambda:settings.setting("proxy_url",url.text().strip()))
    proxy.add(url,"代理地址")
