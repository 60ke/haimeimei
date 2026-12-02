"""Dispatch actions from an explicitly chosen selection plugin to the desktop."""
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit
import translate
from active_target import active_window

def open_desktop_action(method,value):
    from gi.repository import Gio,GLib
    if method=='openURI':
        uri=urlsplit(value)
        if (not uri.scheme or uri.scheme in {'file','data','javascript','vbscript','shell'} or
                not Gio.AppInfo.get_default_for_uri_scheme(uri.scheme)):
            raise ValueError('应用协议未注册或地址无效')
        Gio.AppInfo.launch_default_for_uri(value,None)
        return
    location=Path(value)
    if not location.is_absolute() or not location.exists():raise ValueError('请选择存在的绝对路径')
    if method=='revealFile':
        try:
            bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
            bus.call_sync('org.freedesktop.FileManager1','/org/freedesktop/FileManager1','org.freedesktop.FileManager1',
                          'ShowItems',GLib.Variant('(ass)',([location.as_uri()],'')),None,Gio.DBusCallFlags.NONE,2500,None)
            return
        except GLib.Error:
            location=location.parent
    Gio.AppInfo.launch_default_for_uri(location.as_uri(),None)

def execute(identifier,text,window_id):
    from plugin_choice import run_selection_action
    if not run_selection_action(identifier,text,precheck=True):return False
    actions=run_selection_action(identifier,text)
    for event in actions:
        action,value=event['action'],event['value']
        if not isinstance(value,str):raise ValueError('无效的划词插件参数')
        if action=='openWithDefaultBrowser':
            url=urlsplit(value)
            if url.scheme not in ('http','https') or not url.hostname:raise ValueError('网页地址无效')
            subprocess.Popen(['xdg-open',value])
        elif action in ('openURI','openPath','revealFile'):
            open_desktop_action(action,value)
        elif action=='copyToClipboard':
            translate.copy(value)
        elif action=='replaceSelectedText':
            if active_window()!=window_id or translate.selected()!=text:raise ValueError('目标选区已改变')
            translate.copy(value)
            if active_window()!=window_id:raise ValueError('焦点已改变')
            translate.run([translate.HOME/'.config/toshy/.venv/bin/python',Path(__file__).with_name('editor_key.py'),'paste'])
        else:raise ValueError('不支持的划词动作')
    return True

if __name__=='__main__':
    try:execute(sys.argv[1],sys.stdin.read(),sys.argv[2])
    except Exception as error:
        subprocess.run(['kdialog','--error',str(error)[:400]]);sys.exit(1)
