"""User-configured AnkiConnect wordbook. Export is an explicit per-entry action."""
import html
import json
import sys
import urllib.request
from pathlib import Path
from PyQt6.QtCore import QProcess
from PyQt6.QtWidgets import QDialog,QDialogButtonBox,QFormLayout,QLabel,QLineEdit,QPushButton
from network import opener
from services_ui import NoRedirect
from backup_tools import atomic_write

DEFAULTS={'endpoint':'http://127.0.0.1:8765','deck':'Default','model':'Basic','front':'Front','back':'Back','key':''}

def config_path(kind="anki"):
    from translate import CONFIG
    return CONFIG/('eudic.json' if kind=='eudic' else 'anki.json')

def request(config,action,params):
    from urllib.parse import urlsplit
    url=urlsplit(config['endpoint'])
    if url.username or url.password or not url.hostname or not (url.scheme=='https' or
            (url.scheme=='http' and url.hostname in ('localhost','127.0.0.1','::1'))):
        raise ValueError('请使用本机 HTTP 地址或 HTTPS 地址')
    payload={'version':6,'action':action,'params':params}
    if config.get('key'):payload['key']=config['key']
    req=urllib.request.Request(config['endpoint'], json.dumps(payload).encode(),{'Content-Type':'application/json'})
    with opener(NoRedirect()).open(req,timeout=10) as res:
        reply=json.loads(res.read(1024*1024))
    if reply['error']:raise ValueError(str(reply['error']))
    return reply['result']

def add(config,source,result):
    if not source.strip():raise ValueError('原文为空')
    fields={config['front']:html.escape(source).replace('\n','<br>'),
            config['back']:html.escape(result).replace('\n','<br>')}
    if len(fields)!=2:raise ValueError('正面与背面需要不同的字段名')
    note={'deckName':config['deck'],'modelName':config['model'],'fields':fields,'tags':[]}
    return request(config,'addNote',{'note':note})

EUDIC_URL='https://api.frdic.com/api/open/v1/studylist/words'

def add_eudic(config,source,endpoint=EUDIC_URL):
    if not source.strip():raise ValueError("原文为空")
    req=urllib.request.Request(endpoint,json.dumps({'id':config['category'],'language':config['language'],
                               'words':[source]}).encode(),{'Content-Type':'application/json','Authorization':config['token']})
    with opener(NoRedirect()).open(req,timeout=12) as response:
        result=json.loads(response.read(1048576))
        if response.status!=201:raise ValueError(result.get('message','未能写入生词本'))

def configure_eudic(parent):
    from PyQt6.QtWidgets import QComboBox
    path=config_path('eudic')
    cfg=json.loads(path.read_text()) if path.is_file() else {}
    dialog=QDialog(parent);dialog.setWindowTitle("欧路词典")
    form=QFormLayout(dialog);language=QComboBox()
    for lang in ['en','fr','de','es']:language.addItem(lang)
    language.setCurrentText(cfg.get('language','en'));form.addRow('语言',language)
    category=QLineEdit(cfg.get('category','0'));form.addRow('生词本 ID',category)
    token=QLineEdit(cfg.get('token',''));token.setEchoMode(QLineEdit.EchoMode.Password);form.addRow('授权令牌',token)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);form.addRow(buttons)
    def save():
        if category.text().strip() and token.text().strip():
            atomic_write(path,json.dumps(dict(category=category.text().strip(),language=language.currentText(),
                                             token=token.text().strip())).encode())
            dialog.accept()
    buttons.accepted.connect(save);buttons.rejected.connect(dialog.reject)
    return dialog.exec()

def configure(parent):
    path=config_path()
    values=json.loads(path.read_text()) if path.exists() else DEFAULTS
    win=QDialog(parent);win.setWindowTitle('添加生词本服务 · Anki')
    form=QFormLayout(win);fields={}
    for key,name in [('endpoint','AnkiConnect 地址'),('deck','牌组'),('model','笔记类型'),('front','原文字段'),('back','译文字段'),('key','API 密钥')]:
        edit=QLineEdit(values.get(key,DEFAULTS[key]))
        if key=='key':edit.setEchoMode(QLineEdit.EchoMode.Password)
        fields[key]=edit;form.addRow(name,edit)
    status=QLabel();form.addRow(status)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
    def save():
        cfg={k:w.text().strip() for k,w in fields.items()}
        if not all(v for k,v in cfg.items() if k!='key') or cfg['front']==cfg['back']:
            status.setText('请填写地址、牌组和两个不同的字段。');return
        atomic_write(path,json.dumps(cfg,ensure_ascii=False).encode());win.accept()
    buttons.accepted.connect(save);buttons.rejected.connect(win.reject);form.addRow(buttons)
    return win.exec()

def export_selected(page,kind="anki"):
    from translate import prefs
    if kind in prefs().get("wordbook_disabled",[]):
        page.wordbook_status.setText("此生词本服务已禁用。");return
    row=page.table.currentRow()
    if row<0:
        page.wordbook_status.setText('请先选择生词。');return
    if not kind.startswith("mplugin:"):
        setup=configure_eudic if kind=="eudic" else configure
        if not config_path(kind).is_file() and not setup(page):return
    if page.wordbook_job.state()!=QProcess.ProcessState.NotRunning:return
    page.wordbook_target=page.plugin_book.currentText() if kind.startswith('mplugin:') else '欧路词典' if kind=='eudic' else 'Anki'
    page.wordbook_status.setText('正在写入 '+page.wordbook_target+'…')
    page.wordbook_job.start(sys.executable,[str(Path(__file__).resolve()),'--add',kind])
    page.wordbook_job.write(json.dumps([page.table.item(row,i).text() for i in (1,2)]).encode())
    page.wordbook_job.closeWriteChannel()

def attach(page,layout):
    from PyQt6.QtWidgets import QHBoxLayout
    row=QHBoxLayout();layout.addLayout(row);row.addStretch()
    for label,fn in [('添加生词本服务',lambda:configure(page)),('写入 Anki',lambda:export_selected(page)),('配置欧路词典',lambda:configure_eudic(page)),('写入欧路词典',lambda:export_selected(page,'eudic'))]:
        button=QPushButton(label);button.clicked.connect(fn);row.addWidget(button)
    from PyQt6.QtWidgets import QComboBox
    plugin_row=QHBoxLayout();layout.addLayout(plugin_row)
    page.plugin_book=QComboBox();page.plugin_book.setAccessibleName('插件生词本服务')
    plugin_row.addWidget(page.plugin_book)
    send=QPushButton('写入插件生词本');plugin_row.addWidget(send)
    send.clicked.connect(lambda:export_selected(page,page.plugin_book.currentData()))
    def refresh():
        from plugin_choice import populate_service_choices
        populate_service_choices(page.plugin_book,'wordbook',page.plugin_book.currentData() or '')
        from translate import prefs
        cfg=prefs()
        for i in reversed(range(page.plugin_book.count())):
            key=page.plugin_book.itemData(i)
            if ("wordbook_plugins" in cfg and key not in cfg["wordbook_plugins"]) or key in cfg.get("wordbook_disabled",[]):
                page.plugin_book.removeItem(i)
        page.plugin_book.setVisible(bool(page.plugin_book.count()))
        send.setVisible(bool(page.plugin_book.count()))
    page.refresh_plugins=refresh
    page.wordbook_status=QLabel();layout.addWidget(page.wordbook_status)
    page.wordbook_job=QProcess(page)
    def finished(code,status):
        result=bytes(page.wordbook_job.readAllStandardError()).decode(errors='replace').strip()
        page.wordbook_status.setText(result if code else '已写入 '+page.wordbook_target)
    page.wordbook_job.finished.connect(finished)

if __name__=='__main__' and sys.argv[1:2]==['--add']:
    try:
        kind=sys.argv[2];source,translation=json.load(sys.stdin)
        if kind.startswith('mplugin:'):
            from plugin_choice import add_word_if_selected
            add_word_if_selected(kind,source,translation);sys.exit(0)
        if kind=='eudic':
            add_eudic(json.loads(config_path(kind).read_text()),source);sys.exit(0)
        result=add(json.loads(config_path().read_text()),source,translation)
        if not isinstance(result,int):raise ValueError('Anki 未返回笔记编号')
    except Exception as exc:
        print(str(exc),file=sys.stderr);sys.exit(1)
