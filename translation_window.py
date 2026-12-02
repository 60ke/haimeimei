"""Window placement on KDE Wayland in logical pixels across all outputs."""
import json
import os
from gi.repository import GLib
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication
from active_target import query_workspace

def policy(window,cfg):
    return (cfg.get('input_position','screen-center') if window.window_kind=='input-translation'
            else cfg.get('selection_position','cursor'))

def window_script(window,operation):
    title=json.dumps(window.windowTitle())
    return query_workspace("(()=>{const w=workspace.windowList().find(w=>Number(w.pid)==="+str(os.getpid())+
                           " && String(w.caption)==="+title+");if(!w)return 'absent';"+operation+"})()")

def geometry(window):
    try:
        raw=window_script(window,"const g=w.frameGeometry;return JSON.stringify([g.x,g.y,g.width,g.height]);")
        if raw!='absent':return json.loads(raw)
    except (ValueError,OSError,GLib.Error):pass
    return None

def position(window,cfg,attempt=0):
    if not window.isVisible():return
    mode=policy(window,cfg)
    saved=cfg.get('translation_last_xy',[])
    if mode=='remember-last' and len(saved)==2:
        point='({x:'+str(int(saved[0]))+',y:'+str(int(saved[1]))+'})'
    else:point='workspace.cursorPos'
    if mode=='cursor':
        x,y='p.x+12','p.y+12'
    elif mode=='remember-last' and len(saved)==2:
        x,y='p.x','p.y'
    else:x,y='area.x+(area.width-g.width)/2','area.y+(area.height-g.height)/2'
    program=("""
        const p=POINT;
        const out=workspace.screens.find(s=>{const r=s.geometry;return p.x>=r.x && p.y>=r.y &&
            p.x<r.x+r.width && p.y<r.y+r.height;})||workspace.activeScreen;
        const area=workspace.clientArea(KWin.MaximizeArea,out,workspace.currentDesktop);
        const g=w.frameGeometry;
        const left=Math.round(Math.max(area.x,Math.min(X,area.x+area.width-g.width)));
        const top=Math.round(Math.max(area.y,Math.min(Y,area.y+area.height-g.height)));
        w.frameGeometry={x:left,y:top,width:g.width,height:g.height};
        return 'placed';
    """).replace('POINT',point).replace('Math.min(X,','Math.min('+x+',').replace('Math.min(Y,','Math.min('+y+',')
    try:result=window_script(window,program)
    except (ValueError,OSError,GLib.Error):return
    if result=='absent' and attempt<3:
        QTimer.singleShot(75,lambda:position(window,cfg,attempt+1))

def configure(settings):
    from settings_style import Card
    from PyQt6.QtCore import Qt
    item=settings.pages["功能设置","翻译"]
    layout=settings.stack.widget(item.data(0,Qt.ItemDataRole.UserRole)).content_layout
    card=Card(layout,'翻译窗口')
    cfg=settings.preferences()
    center=('屏幕中央','screen-center');cursor=('鼠标附近','cursor');last=('记住上次位置','remember-last')
    settings.combo(card,'输入翻译窗口位置','input_position',[center,cursor,last],cfg)
    settings.combo(card,'划词/截图翻译窗口位置','selection_position',[cursor,center,last],cfg)
    settings.check(card,'自动调整翻译窗口大小','auto_window_size',cfg)
    settings.combo(card,'自动复制结果','copy_result_mode',
                   [('关闭','off'),('原文','original'),('译文','translated'),('原文和译文','both')],
                   {'copy_result_mode':'translated' if cfg.get('auto_copy') else 'off',**cfg})

def fit_result(window):
    if not window.disclosure.isChecked():return
    screen=window.screen() or QApplication.primaryScreen()
    doc=window.result.document().clone();doc.setTextWidth(max(80,window.result.viewport().width()-4))
    height=int(doc.size().height())+12
    base=window.height()-window.result.height()
    window.resize(window.width(),min(screen.availableGeometry().height(),base+max(64,height)))
