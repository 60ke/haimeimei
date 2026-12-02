"""Navigate reference settings by AT-SPI and replica Qt settings by its tree.
Collect only known static UI captions from the reference inventory. Never read field values.
Requires original Manggo settings already open and an accessible KDE/Wayland desktop.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
PAGES=[('','常规设置'),('','热键设置'),('功能设置','划词助手'),('功能设置','截图'),
       ('功能设置','翻译'),('功能设置','术语库'),('功能设置','识别'),('功能设置','语音输入'),
       ('服务设置','翻译'),('服务设置','识别'),('服务设置','语音'),('服务设置','生词本'),
       ('','历史记录'),('','插件管理'),('更多设置','权限'),('更多设置','网络'),('更多设置','导入导出'),('','关于')]
inventory=json.loads((ROOT/'reference-settings.json').read_text())
def walk(node):
    yield node
    for child in node:yield from walk(child)

def original():
    import gi
    gi.require_version('Atspi','2.0')
    from gi.repository import Atspi
    Atspi.set_timeout(700,900)
    app=next(a for a in Atspi.get_desktop(0) if a.get_name()=='com.pylogmon.Manggo')
    frame=next(n for n in app if n.get_name()=='设置 — Manggo')
    def rect(obj):
        r=obj.get_extents(Atspi.CoordType.WINDOW)
        return [r.x,r.y,r.width,r.height]
    landmarks=[n for n in walk(frame) if n.get_role_name()=='landmark' and n.get_name()=='设置']
    nav,body=landmarks
    links=[n for n in walk(nav) if n.get_role_name()=='link']
    assert [n.get_name() for n in links]==[n for g,n in PAGES]
    current=next((n for n in links if any('current' in v and 'page' in v for v in n.get_attributes_as_array())),None)
    output={'window':rect(frame),'nav':rect(nav),'body':rect(body),'pages':[]}
    try:
        for i,link in enumerate(links):
            assert link.do_action(0)
            time.sleep(.18)
            names={name for role,name in inventory[i]['controls']}
            buttons={}
            for n in walk(body):
                if n.get_role_name() not in ('button','toggle button','check box','switch','combo box','heading','spin button'):continue
                name=n.get_name()
                if name in names: buttons.setdefault(name,rect(n))
            output['pages'].append({'page':PAGES[i],'navItem':rect(link),'controls':buttons})
    finally:
        if current:current.do_action(0)
    return output

def replica():
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QApplication,QPushButton,QWidget,QAbstractButton,QComboBox,QAbstractSpinBox
    from PyQt6.QtTest import QTest
    from unittest.mock import patch
    from app import Translator
    app=QApplication([])
    with patch('hotkeys.Hotkeys') as backend:
        import translate
        backend.return_value.actions=translate.ACTIONS
        backend.return_value.text=lambda k:''
        w=Translator()
        w.open_settings()
        frame=w.settings_window
        QTest.qWait(180)
        def rect(obj):
            p=obj.mapTo(frame,QPoint(0,0))
            return [p.x(),p.y(),obj.width(),obj.height()]
        output={'window':[0,0,frame.width(),frame.height()],'nav':rect(frame.tree),'body':rect(frame.stack),'pages':[]}
        for i,(group,name) in enumerate(PAGES):
            key=(group,name)
            if key not in frame.pages:
                output['pages'].append({'page':key,'missing':True,'controls':{}});continue
            frame.select_page(name,group)
            QTest.qWait(45)
            widget=frame.stack.currentWidget()
            item=frame.pages[key]
            r=frame.tree.visualItemRect(item)
            p=frame.tree.viewport().mapTo(frame,r.topLeft())
            names={v for _,v in inventory[i]['controls']}
            buttons={}
            for child in widget.findChildren(QWidget):
                if not child.isVisibleTo(frame):continue
                if isinstance(child,QAbstractButton):caption=child.accessibleName() or child.text()
                elif isinstance(child,(QComboBox,QAbstractSpinBox)):caption=child.accessibleName()
                else:continue
                if caption in names:buttons.setdefault(caption,rect(child))
            output['pages'].append({'page':key,'navItem':[p.x(),p.y(),r.width(),r.height()],'controls':buttons})
        frame.close();w.hide()
    return output

if __name__=='__main__':
    existing=ROOT/"evidence/settings-geometry.json"
    o=json.loads(existing.read_text())["original"] if "--reuse-reference" in sys.argv else original()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['XDG_CONFIG_HOME']=tmp+'/config';os.environ['XDG_DATA_HOME']=tmp+'/data'
        r=replica()
    out={'reference':'Manggo 1.3.11','measurement':'window-local logical pixels, reference AT-SPI and replica Qt; scroll positions may differ',
         'original':o,'replica':r}
    dest=ROOT/'evidence/settings-geometry.json'
    dest.write_text(json.dumps(out,ensure_ascii=False,indent=2))
    table=['|设置页面|原版控件标签数|匹配标签数|独立版入口|','|---|---:|---:|---|']
    for a,b in zip(o['pages'],r['pages']):
        common=set(a['controls'])&set(b['controls'])
        table.append('|'+(' / '.join(filter(None,a['page'])))+f"|{len(a['controls'])}|{len(common)}|"+('缺少' if b.get('missing') else '已打开')+'|')
    (ROOT/'evidence/settings-comparison.md').write_text('原版与独立版的定位分别使用 AT-SPI 和 Qt。仅计已保存的静态标签，匹配名称不能证明功能或像素等价。\n\n'+'\n'.join(table)+'\n')
    print(o['window'],o['nav'],o['body'],r['window'],r['nav'],r['body'])
    print('\n'.join(table))
