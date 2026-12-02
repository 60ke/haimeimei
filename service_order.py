"""Ordering, explicit enablement and failure handling for service chains."""
import subprocess
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView,QDialog,QDialogButtonBox,QHBoxLayout,QLabel,
                             QListWidget,QListWidgetItem,QPushButton,QVBoxLayout)
ORDERED='ordered'
PURPOSES={'translation','ocr','speech'}

def choices(directory,purpose):
    from services_ui import ServiceStore,IMAGE_SERVICES
    import vendor_services,vendor_speech
    from plugin_choice import plugin_services
    base={'translation':[('本地中英模型','local'),('MyMemory（在线）','online'),('英文词典 ECDICT','ecdict')],
          'ocr':[('PaddleOCR','paddle'),('Tesseract','tesseract')],'speech':[('系统 TTS','')]}
    out=list(base[purpose])
    for row in ServiceStore(directory).list():
        k=row['kind']
        eligible={'translation':k not in vendor_services.OCR and k not in vendor_speech.TTS,
                  'ocr':k in IMAGE_SERVICES,'speech':k in vendor_speech.TTS or k=='openai'}[purpose]
        if eligible:out.append((row['name'],('' if purpose=='speech' else 'service:')+row['id']))
    return out+plugin_services(purpose)

def records(directory,purpose):
    from services_ui import ServiceStore
    with ServiceStore(directory).db() as db:
        return [(row[0],bool(row[1])) for row in db.execute('SELECT service,enabled FROM provider_order WHERE purpose=? ORDER BY ordinal',(purpose,))]

def save_order(directory,purpose,rows):
    from services_ui import ServiceStore
    with ServiceStore(directory).db() as db:
        db.execute("DELETE FROM provider_order WHERE purpose=?",(purpose,))
        db.executemany("INSERT INTO provider_order VALUES(?,?,?,?)",[(purpose,key,idx,int(checked)) for idx,(key,checked) in enumerate(rows)])

def enabled(directory,purpose):
    return [ident for ident,checked in records(directory,purpose) if checked]

def run(directory,purpose,call):
    rows=enabled(directory,purpose)
    if not rows:raise ValueError('请先在服务顺序中启用至少一个服务')
    failures=[]
    for ident in rows:
        try:
            value=call(ident)
            if isinstance(value,str) and not value.strip():raise ValueError('服务未返回结果')
            return value
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,KeyError) as error:
            failures.append(str(error))
    raise ValueError('已启用的服务均未成功：'+'；'.join(failures))

class OrderDialog(QDialog):
    def __init__(self,directory,purpose,current,parent=None):
        super().__init__(parent)
        self.setWindowTitle('服务顺序');self.directory=directory;self.purpose=purpose
        self.resize(420,340)
        layout=QVBoxLayout(self);layout.addWidget(QLabel('勾选启用的服务。靠前的服务优先，失败后尝试下一项。'))
        self.list=QListWidget();self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove);layout.addWidget(self.list)
        available={key:title for title,key in choices(directory,purpose)}
        old=records(directory,purpose)
        fallback={'translation':'local','ocr':'paddle','speech':''}[purpose]
        if not old:
            suggested=current if current in available else fallback
            old=[(suggested,True)]
        listed={key for key,_ in old}
        for ident,checked in old+[(key,False) for key in available if key not in listed]:
            if ident not in available:continue
            item=QListWidgetItem(available[ident]);item.setData(Qt.ItemDataRole.UserRole,ident)
            item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked);self.list.addItem(item)
        self.list.setCurrentRow(0)
        row=QHBoxLayout();layout.addLayout(row)
        for title,delta in [('上移',-1),('下移',1)]:
            button=QPushButton(title);button.clicked.connect(lambda _,d=delta:self.move(d));row.addWidget(button)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def move(self,delta):
        index=self.list.currentRow();target=index+delta
        if index>=0 and 0<=target<self.list.count():
            item=self.list.takeItem(index);self.list.insertItem(target,item);self.list.setCurrentRow(target)

    def save(self):
        from services_ui import ServiceStore
        rows=[]
        for index in range(self.list.count()):
            item=self.list.item(index)
            rows.append((item.data(Qt.ItemDataRole.UserRole),item.checkState()==Qt.CheckState.Checked))
        save_order(self.directory,self.purpose,rows)
        self.accept()
