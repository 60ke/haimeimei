"""Optional post-processing and focus-bound delivery of local transcripts."""
import json
from pathlib import Path
import re
import subprocess
import urllib.parse
import urllib.request
from network import opener

import translate


def polish(text, config):
    base = config.get("voice_endpoint", "").strip().rstrip("/")
    model = config.get("voice_model", "").strip()
    parsed = urllib.parse.urlsplit(base)
    if not model or not parsed.hostname:
        raise ValueError("请在语音输入设置中填写润色服务地址和模型名称。")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("localhost","::1","127.0.0.1")):
        raise ValueError("润色服务需要 HTTPS，本机服务可使用 HTTP。")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("请使用润色服务的基础地址。")
    payload = {"model":model,"messages":[
        {"role":"system","content":config.get("voice_instruction") or "整理以下语音转写的标点与口误，保留原意和语言，只返回整理后的文本。"},
        {"role":"user","content":text}
    ]}
    headers = {"Content-Type":"application/json"}
    if config.get("voice_api_key"):
        headers["Authorization"] = "Bearer " + config["voice_api_key"]
    request = urllib.request.Request(base+"/chat/completions", data=json.dumps(payload).encode(),headers=headers)
    class RejectRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            return None
    with opener(RejectRedirect()).open(request,timeout=15) as reply:
        try: result = json.load(reply)["choices"][0]["message"]["content"].strip()
        except (TypeError,KeyError,ValueError,IndexError,AttributeError) as exc:
            raise ValueError("润色服务返回了无法读取的结果。") from exc
    if not result:raise ValueError("润色结果为空。")
    return result


def process_text(text, config):
    text=text.strip()
    if not text or text=="[BLANK_AUDIO]":raise ValueError("没有识别到语音。")
    if config.get("voice_polish"):
        try:text=polish(text,config)
        except (OSError, ValueError):pass
    if config.get("voice_translate"):
        from service_order import records
        model='ordered' if records(translate.CONFIG,'translation') else None
        lang=config.get('voice_language','auto')
        text=translate.translate(text,'zh-CN' if lang=='zh' else lang,config.get('voice_target'),engine_override=model).strip()
        if not text:raise ValueError("语音译文为空。")
    return text


def capture_target(config):
    if config.get("voice_output") != "paste":return None
    try:
        from gi.repository import Gio, GLib
        import gi
        gi.require_version("Atspi","2.0")
        from gi.repository import Atspi
        window_id=translate.active_window()
        bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        info=bus.call_sync("org.kde.KWin","/KWin","org.kde.KWin","getWindowInfo",
                           GLib.Variant("(s)",(window_id,)),None,Gio.DBusCallFlags.NONE,1200,None).unpack()[0]
        Atspi.set_timeout(350,500)
        windows=[]
        pid=info.get("pid")
        for app in Atspi.get_desktop(0):
            if app is None:continue
            if pid and app.get_process_id()!=pid:continue
            for window in app:
                if window is None:continue
                if not window.get_state_set().contains(Atspi.StateType.ACTIVE):continue
                if not pid and window.get_name()!=info.get("caption"):continue
                windows.append(window)
        if len(windows)!=1:return None
        pending=windows.copy()
        while pending:
            node=pending.pop()
            if node is None:continue
            states=node.get_state_set()
            if states.contains(Atspi.StateType.FOCUSED):
                attrs=node.get_attributes()
                if node.get_role()==Atspi.Role.PASSWORD_TEXT or attrs.get("text-input-type")=="password":return None
                if states.contains(Atspi.StateType.EDITABLE) and "EditableText" in node.get_interfaces():
                    return window_id,node,node.get_caret_offset(),node.get_character_count()
            pending.extend(node)
    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError,GLib.Error):
        return None
    return None


def deliver(text,config,target):
    output=config.get("voice_output","preview")
    if output=="copy":
        translate.copy(text)
        return None
    if output=="paste":
        if target is not None and capture_target(config)==target:
            node=target[1]
            if not node.get_n_selections() and node.insert_text(target[2],text,len(text)):
                return None
        translate.copy(text)
        return "目标输入框或选区已变化。文字已复制。\n\n"+text
    return text
