"""Versioned local backups with verified records and original .mplugin bundles."""
import hashlib
import json
import os
import sqlite3
import tempfile
import uuid
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from plugins_ui import PluginCatalog, inspect_package
from records import KINDS, RecordStore

SECTIONS = {"base": "基础配置", "services":"服务配置（不含密钥）", "glossary": "术语库", "history": "历史记录与生词", "plugins": "安装的插件"}
MAX_BYTES = 512 * 1024**2
# Only explicitly public base options can travel in ordinary snapshots.
# Provider accounts and network endpoints are configured locally.
PUBLIC = {
    "translation_hidden_services","wordbook_plugins","wordbook_disabled","notify_auto_copy","ui_language","ui_accent","enabled_languages","usage_region","screenshotToolbar","ui_font","ui_font_size","ui_theme","tray_action","open_settings_on_start","engine","target","auto_copy","save_captures","voice_output","voice_language",
    "render_markdown","close_on_blur","split_lower_camel","split_upper_camel","hide_languages","online_detection","ocr_merge_paragraphs","ocr_close_on_blur","ocr_auto_copy","ocr_panel","ocr_join_lines","voice_target","disable_fullscreen_shortcuts","translation_hidden_services",
    "asr_model","voice_trigger","input_position","selection_position","auto_window_size","copy_result_mode",
    "selection_double","selection_display","selection_dx","selection_dy","selection_filter","selection_apps",
    "language_pairs","secondary_target","glossary_enabled","hide_source","hide_language","remember_source",
    "voice_translate","ocr_language","selection_vertical","join_lines","split_underscore",
    "split_hyphen","split_camel","show_preprocessed","pinned","screenshot","screenshotEffects","annotationStyle","imageExport"
}
STRUCTURED = {
    "screenshot":{"crosshair","magnifier","sizeHint","resizeHandles","windowDetection","showHints","showEffectControls","colorFormat"},
    "screenshotEffects":{"roundedCorners","cornerRadius","shadow","shadowSize"},
    "imageExport":{"directory","quickSave","format","filenameTemplate","asFile","closeAfter"},
    "annotationStyle":{"strokeWidth","fontSize","mosaicBlockSize","annotationColor","fillEnabled","fillColor"}
}

def public_options(value):
    if not isinstance(value,dict):raise ValueError("基础配置格式无效")
    clean={}
    for name,item in value.items():
        if name not in PUBLIC:continue
        if name=="screenshotToolbar":
            from toolbar_preferences import normalize
            clean[name]=normalize(item)
        elif name in ("selection_apps","translation_hidden_services","wordbook_plugins","wordbook_disabled"):
            if not isinstance(item,list) or not all(isinstance(s,str) and len(s)<=1024 for s in item):
                raise ValueError("无效配置 "+name)
            clean[name]=list(dict.fromkeys(item))
        elif name=="language_pairs":
            from language_hotkeys import bindings
            valid=bindings({name:item}) if isinstance(item,list) and all(isinstance(pair,list) and all(isinstance(code,str) for code in pair) for pair in item) else {}
            if not isinstance(item,list) or len(valid)!=len(item):raise ValueError("无效配置 "+name)
            clean[name]=item
        elif name=="enabled_languages":
            from languages import CODES
            if not isinstance(item,list) or any(not isinstance(code,str) or code not in CODES for code in item):
                raise ValueError("无效配置 "+name)
            clean[name]=list(dict.fromkeys(item))
        elif name in STRUCTURED:
            if not isinstance(item,dict):raise ValueError("无效配置 "+name)
            clean[name]={k:v for k,v in item.items() if k in STRUCTURED[name] and type(v) in (bool,int,str)}
        elif type(item) in (bool,int,str):clean[name]=item
        else:raise ValueError("无效配置 "+name)
    return clean

def service_account(kind):
    from vendor_services import ACCOUNT_LABELS
    from vendor_speech import ACCOUNT_LABELS as SPEECH_ACCOUNTS
    return kind in SPEECH_ACCOUNTS or kind in ACCOUNT_LABELS and kind not in {"glm-ocr", "bing"}

def public_speech_settings(value):
    keys = ("service", "model", "voice")
    if not isinstance(value, dict) or any(type(value.get(k, "")) is not str for k in keys):
        raise ValueError("朗读服务设置无效")
    return {key: value[key] for key in keys if key in value}

def atomic_write(path,data):
    path=Path(path)
    path.parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as dest:
        try:
            dest.write(data);dest.flush();os.fsync(dest.fileno());os.replace(dest.name,path)
        finally:Path(dest.name).unlink(missing_ok=True)

class Backups:
    def __init__(self,config,data):
        self.config=Path(config)
        self.data=Path(data)
        self.directory=self.data/"backups"

    def create(self,dest,sections):
        sections=sorted(set(sections))
        if not sections or not set(sections)<=SECTIONS.keys():raise ValueError("请选择备份内容")
        dest=Path(dest)
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as fp:
            try:
                with zipfile.ZipFile(fp,"w",compression=zipfile.ZIP_DEFLATED) as archive:
                    info={"format":"manggo-replica","version":1,"sections":sections}
                    archive.writestr("manifest.json", json.dumps(info))
                    if "base" in sections:
                        path=self.config/"settings.json"
                        cfg=json.loads(path.read_text()) if path.exists() else {}
                        archive.writestr("settings.json",json.dumps(public_options(cfg),ensure_ascii=False))
                    if "services" in sections:
                        from services_ui import ServiceStore
                        store = ServiceStore(self.config)
                        with store.db() as providers:
                            providers.execute("BEGIN")
                            rows = [dict(row) for row in providers.execute("SELECT * FROM services ORDER BY name,id")]
                            options = {row[0]:json.loads(row[1]) for row in providers.execute("SELECT id,payload FROM service_options")}
                            sequence=[list(row) for row in providers.execute("SELECT purpose,service,ordinal,enabled FROM provider_order ORDER BY purpose,ordinal")]
                            purposes=dict(providers.execute('SELECT id,purpose FROM service_purposes'))
                        archive.writestr('service-purposes.json',json.dumps(purposes))
                        archive.writestr("service-order.json",json.dumps(sequence))
                        voice_profiles=self.config/"speech-services.sqlite3"
                        if voice_profiles.is_file():
                            from speech_service import SpeechStore
                            archive.writestr("system-voices.json",json.dumps(SpeechStore(self.config).list()))
                        archive.writestr("service-options.json",json.dumps(options,ensure_ascii=False))
                        accounts = {}
                        for row in rows:
                            if service_account(row["kind"]) and row["model"]:
                                accounts[row["id"]] = hashlib.sha256(row["model"].encode()).hexdigest()
                                row["model"] = ""
                        archive.writestr("services.json",json.dumps(rows,ensure_ascii=False))
                        archive.writestr("service-accounts.json",json.dumps(accounts))
                        voice = self.config/"speech-output.json"
                        if voice.is_file():
                            archive.writestr("speech-output.json",json.dumps(public_speech_settings(json.loads(voice.read_text()))))
                    if "glossary" in sections:
                        path=self.config/"glossary.tsv"
                        archive.writestr("glossary.tsv",path.read_bytes() if path.exists() else b"")
                    if "history" in sections:
                        store=RecordStore(self.data)
                        with store.connection() as db:
                            db.execute("BEGIN")
                            records=db.execute("SELECT id,vocabulary,kind,source,result,time FROM entries ORDER BY id").fetchall()
                            rows=[r[1:] for r in records]
                            images={}
                            original_meta={}
                            for idx,record in enumerate(records):
                                meta=db.execute("SELECT original_id,source_language,target_language,metadata,created_at FROM original_history_meta WHERE entry_id=?",(record[0],)).fetchone()
                                if meta:original_meta[idx]=meta
                                row=db.execute("SELECT png FROM images WHERE entry_id=?",(record[0],)).fetchone()
                                if row:
                                    name=f'history-images/{idx}.png'
                                    archive.writestr(name,row[0]);images[str(idx)]=name
                            retention=db.execute("SELECT maximum FROM retention WHERE id=1").fetchone()
                            options=db.execute("SELECT kind,enabled FROM options").fetchall()
                        archive.writestr("history.json",json.dumps({"rows":rows,"images":images,"originalMeta":original_meta,"options":options,"retention":retention[0] if retention else None},ensure_ascii=False))
                    if "plugins" in sections:
                        catalog=PluginCatalog(self.data);items=[]
                        with closing(sqlite3.connect(catalog.path)) as db:
                            for bundle,descriptor in db.execute("SELECT bundle,manifest FROM packages ORDER BY id"):
                                dialect=json.loads(descriptor).get('_packageDialect')
                                extension={'bob':'.bobplugin','pot':'.potext'}.get(dialect,'.mplugin')
                                name="plugins/"+hashlib.sha256(bundle).hexdigest()+extension
                                archive.writestr(name,bundle);items.append(name)
                        archive.writestr("plugins.json",json.dumps(items))
                fp.flush();os.fsync(fp.fileno())
                os.replace(fp.name,dest)
            finally:Path(fp.name).unlink(missing_ok=True)

    def snapshot(self,sections):
        self.directory.mkdir(parents=True,exist_ok=True,mode=0o700)
        path=self.directory/(datetime.now().strftime("%Y-%m-%d_%H-%M-%S")+"_"+uuid.uuid4().hex[:8]+".mgbak")
        self.create(path,sections)
        return path

    def snapshots(self):
        return sorted(self.directory.glob("*.mgbak"),reverse=True)

    def read(self,path,requested):
        package={}
        with zipfile.ZipFile(path) as archive:
            names=archive.namelist()
            if (len(names)>8192 or len(names)!=len(set(names))
                    or sum(e.file_size for e in archive.infolist())>MAX_BYTES):
                raise ValueError("备份大小或目录无效")
            def load(name):return json.loads(archive.read(name))
            info=load("manifest.json")
            if isinstance(info,dict) and info.get('application')=='Manggo':
                from original_backup import read
                return read(archive,info,requested)
            if not isinstance(info,dict) or info.get("format")!="manggo-replica" or info.get("version")!=1:
                raise ValueError("不支持的备份格式")
            sections=set(requested)&set(info["sections"])
            if not sections or not sections<=SECTIONS.keys():raise ValueError("备份中没有勾选的内容")
            if "base" in sections:package["base"]=public_options(load("settings.json"))
            if "services" in sections:
                from services_ui import validate
                service_rows=[]
                ids=set()
                accounts = load("service-accounts.json") if "service-accounts.json" in names else {}
                if not isinstance(accounts,dict) or not all(type(x) is str and len(x)==64 and all(c in "0123456789abcdef" for c in x) for x in accounts.values()):
                    raise ValueError("服务账号索引无效")
                for item in load("services.json"):
                    if not isinstance(item,dict) or set(item)!={"id","name","kind","endpoint","model"} or not all(type(v) is str for v in item.values()):
                        raise ValueError("服务配置无效")
                    if not item["id"] or item["id"] in ids:raise ValueError("重复或无效的服务 ID")
                    candidate=dict(item,token="validation-only")
                    if service_account(item["kind"]) and not item["model"]:
                        candidate["model"]="account-required-on-device"
                    validate(candidate)
                    service_rows.append(item);ids.add(item["id"])
                from service_options import clean
                opt = load("service-options.json") if "service-options.json" in names else {}
                if not isinstance(opt,dict) or set(opt)-ids:raise ValueError("服务高级设置索引无效")
                package["serviceOptions"]={item["id"]:clean(item["kind"],opt[item["id"]]) for item in service_rows if item["id"] in opt}
                if "service-order.json" in names:
                    from service_order import PURPOSES
                    sequence=load("service-order.json")
                    if not isinstance(sequence,list) or len(sequence)>4096 or not all(
                        isinstance(row,list) and len(row)==4 and type(row[0]) is str and row[0] in PURPOSES and type(row[1]) is str
                        and row[1]!="ordered" and type(row[2]) is int and row[2]>=0 and type(row[3]) is int and row[3] in (0,1)
                        for row in sequence):raise ValueError("服务顺序无效")
                    if len({(row[0],row[1]) for row in sequence})!=len(sequence):raise ValueError("服务顺序存在重复")
                    package["serviceOrder"]=sequence
                if "system-voices.json" in names:
                    profiles=load("system-voices.json")
                    if not isinstance(profiles,list) or not all(isinstance(row,dict) and set(row)=={"id","name","voice","speed","enabled"} and
                        type(row["id"]) is int and row["id"]>0 and type(row["name"]) is str and type(row["voice"]) is str and
                        type(row["speed"]) is int and 80<=row["speed"]<=450 and row["enabled"] in (0,1) for row in profiles):
                        raise ValueError("系统语音配置无效")
                    package["systemVoices"]=profiles
                purposes=load("service-purposes.json") if "service-purposes.json" in names else {}
                if not isinstance(purposes,dict) or set(purposes)-ids or any(v not in ("speech","translation","ocr") for v in purposes.values()):
                    raise ValueError("服务分类无效")
                package["servicePurposes"]=purposes
                package["services"]=service_rows
                package["serviceAccounts"]=accounts
                if "speech-output.json" in names:
                    package["speechOutput"]=public_speech_settings(load("speech-output.json"))
            if "glossary" in sections:
                text=archive.read("glossary.tsv").decode()
                from glossary_terms import read_rows
                read_rows(line.split('\t') for line in text.splitlines())
                package["glossary"]=text.encode()
            if "history" in sections:
                data=load("history.json")
                limit=data.get("retention")
                if limit is not None and (type(limit) is not int or not 1<=limit<=2**63-1):raise ValueError("无效的记录条数")
                for row in data["rows"]:
                    saved,kind,source,result,when=row
                    if saved not in (0,1) or kind not in KINDS or not all(isinstance(s,str) for s in (source,result,when)):
                        raise ValueError("无效的记录")
                for kind,enabled in data["options"]:
                    if kind not in KINDS or enabled not in (0,1):raise ValueError("无效的记录设置")
                images={}
                for index,name in data.get("images",{}).items():
                    if not index.isdecimal() or int(index)>=len(data["rows"]) or name!=f"history-images/{int(index)}.png":
                        raise ValueError("历史图像索引无效")
                    png=archive.read(name)
                    if not png.startswith(b"\x89PNG\r\n\x1a\n"):raise ValueError("历史图像无效")
                    images[int(index)]=png
                meta={}
                for index,value in data.get("originalMeta",{}).items():
                    if (not index.isdecimal() or int(index)>=len(data["rows"]) or not isinstance(value,list)
                            or len(value)!=5 or any(type(v) is not str for v in value[:4]) or type(value[4]) is not int):
                        raise ValueError("原版历史元数据无效")
                    meta[int(index)]=value
                data["originalMeta"]=meta
                data["images"]=images
                package["history"]=data
            if "plugins" in sections:
                ids=set()
                package["plugins"]=[]
                for name in load("plugins.json"):
                    body=archive.read(name)
                    digest=hashlib.sha256(body).hexdigest()
                    ext=Path(name).suffix
                    if ext not in ('.mplugin','.bobplugin','.potext') or name!="plugins/"+digest+ext:raise ValueError("插件校验失败")
                    manifest=inspect_package(body,ext);ident=manifest["id"]
                    if ident in ids:raise ValueError("重复插件")
                    package["plugins"].append((ident,json.dumps(manifest),digest,body));ids.add(ident)
        return package

    def restore(self,path,sections):
        package=self.read(path,sections)
        files={}
        if "glossaryEnabled" in package:
            package.setdefault("base",{})["glossary_enabled"]=package["glossaryEnabled"]
        if "base" in package:
            dest=self.config/"settings.json"
            old=json.loads(dest.read_text()) if dest.exists() else {}
            # Replace exported keys but retain locally configured service credentials.
            merged={k:v for k,v in old.items() if k not in PUBLIC}|package["base"]
            if package.get("compatibleSubset"):
                merged=dict(old)
                for key,value in package["base"].items():
                    merged[key]=old.get(key,{})|value if isinstance(old.get(key),dict) and isinstance(value,dict) else value
            files[dest]=json.dumps(merged,ensure_ascii=False,indent=2).encode()
        if "glossary" in package:files[self.config/"glossary.tsv"]=package["glossary"]
        if "speechOutput" in package:
            files[self.config/"speech-output.json"]=json.dumps(package["speechOutput"],ensure_ascii=False).encode()
        previous={p:p.read_bytes() if p.exists() else None for p in files}
        written=[]
        db_path=RecordStore(self.data).path if "history" in package else ":memory:"
        try:
            with closing(sqlite3.connect(db_path,timeout=8)) as db,db:
                if "plugins" in package:
                    catalog=PluginCatalog(self.data)
                    db.execute("ATTACH DATABASE ? AS catalog",(str(catalog.path),))
                if "services" in package:
                    from services_ui import ServiceStore
                    service_store=ServiceStore(self.config)
                    db.execute("ATTACH DATABASE ? AS providers",(str(service_store.file),))
                    db.execute("ATTACH DATABASE ? AS vault",(str(service_store.secrets),))
                if "systemVoices" in package:
                    from speech_service import SpeechStore
                    db.execute("ATTACH DATABASE ? AS system_tts",(str(SpeechStore(self.config).path),))
                db.execute("BEGIN IMMEDIATE")
                if "systemVoices" in package:
                    db.execute("DELETE FROM system_tts.voices")
                    db.executemany("INSERT INTO system_tts.voices VALUES(:id,:name,:voice,:speed,:enabled)",package["systemVoices"])
                if "serviceOrder" in package:
                    incoming=package["serviceOrder"]
                    if package.get("mergeServices"):
                        for purpose in {row[0] for row in incoming}:
                            subset=[(row[1],row[3]) for row in incoming if row[0]==purpose]
                            keys={key for key,_ in subset}
                            subset.extend((key,on) for key,on in db.execute("SELECT service,enabled FROM providers.provider_order WHERE purpose=? ORDER BY ordinal",(purpose,)) if key not in keys)
                            db.execute("DELETE FROM providers.provider_order WHERE purpose=?",(purpose,))
                            db.executemany("INSERT INTO providers.provider_order VALUES(?,?,?,?)",((purpose,k,i,on) for i,(k,on) in enumerate(subset)))
                    else:
                        db.execute("DELETE FROM providers.provider_order")
                        db.executemany("INSERT INTO providers.provider_order VALUES(?,?,?,?)",incoming)
                if "services" in package:
                    old_services={row[:3]:row[3:] for row in db.execute(
                        "SELECT s.id,s.kind,s.endpoint,s.model,c.token FROM providers.services s JOIN vault.credentials c ON s.id=c.id")}
                    previous_options={ident:json.loads(payload) for ident,payload in db.execute("SELECT id,payload FROM providers.service_options")}
                    balances={row[:3]:row[3] for row in db.execute(
                        "SELECT s.id,s.kind,s.endpoint,b.token FROM providers.services s JOIN vault.balance b ON b.id=s.id")}
                    if package.get("mergeServices"):
                        for service in package["services"]:
                            ident=service["id"]
                            if (ident,service["kind"],service["endpoint"]) in old_services:
                                represented=package.get("serviceOptionPresent",{}).get(ident,[])
                                local={k:v for k,v in previous_options.get(ident,{}).items() if k not in represented}
                                package["serviceOptions"][ident]=local|package["serviceOptions"].get(ident,{})
                    affected=[(row["id"],) for row in package["services"]]
                    for table in ("vault.balance","vault.credentials","providers.services","providers.service_options","providers.service_purposes"):
                        if package.get("mergeServices"):
                            db.executemany("DELETE FROM "+table+" WHERE id=?",affected)
                        else:db.execute("DELETE FROM "+table)
                    db.executemany("INSERT INTO providers.service_purposes VALUES(?,?)",package.get("servicePurposes",{}).items())
                    db.executemany("INSERT INTO providers.service_options VALUES(?,?)",((ident,json.dumps(opt)) for ident,opt in package["serviceOptions"].items() if opt))
                    for service in package["services"]:
                        # Never apply an old credential to an imported, changed endpoint.
                        account,token=old_services.get((service["id"],service["kind"],service["endpoint"]),("",""))
                        if service_account(service["kind"]):
                            fingerprint=package["serviceAccounts"].get(service["id"])
                            if fingerprint and hashlib.sha256(account.encode()).hexdigest()==fingerprint:
                                service=dict(service,model=account)
                            elif service["model"]!=account or fingerprint:
                                token=""
                        before=previous_options.get(service["id"],{})
                        after=package["serviceOptions"].get(service["id"],{})
                        if any(before.get(key)!=after.get(key) for key in ("workspaceId","qwenRegion","authMode")):
                            token=""
                        db.execute("INSERT INTO providers.services VALUES(:id,:name,:kind,:endpoint,:model)",service)
                        db.execute("INSERT INTO vault.credentials VALUES(?,?)",(service["id"],token))
                        balance=balances.get((service["id"],service["kind"],service["endpoint"]))
                        if balance and service["kind"]=="aihubmix":db.execute("INSERT INTO vault.balance VALUES(?,?)",(service["id"],balance))
                if "history" in package:
                    if not package["history"].get("portable"):db.execute("DELETE FROM retention")
                    if package["history"].get("retention") is not None:db.execute("INSERT INTO retention VALUES(1,?)",(package["history"]["retention"],))
                    if package["history"].get("portable"):
                        db.execute("DELETE FROM entries WHERE vocabulary=0")
                    else:
                        db.execute("DELETE FROM entries");db.execute("DELETE FROM options")
                    for i,row in enumerate(package["history"]["rows"]):
                        record=db.execute("INSERT INTO entries(vocabulary,kind,source,result,time) VALUES(?,?,?,?,?)",row)
                        if i in package["history"].get("originalMeta",{}):
                            db.execute('INSERT INTO original_history_meta VALUES(?,?,?,?,?,?)',(record.lastrowid,*package["history"]["originalMeta"][i]))
                        if i in package["history"]["images"]:
                            db.execute("INSERT INTO images VALUES(?,?)",(record.lastrowid,package["history"]["images"][i]))
                    db.executemany("INSERT INTO options(kind,enabled) VALUES(?,?)",package["history"]["options"])
                if "plugins" in package:
                    db.execute("DELETE FROM catalog.packages")
                    db.executemany("INSERT INTO catalog.packages(id,manifest,digest,bundle) VALUES(?,?,?,?)",package["plugins"])
                for dest,body in files.items():
                    atomic_write(dest,body);written.append(dest)
        except Exception:
            for dest in reversed(written):
                if previous[dest] is None:dest.unlink(missing_ok=True)
                else:atomic_write(dest,previous[dest])
            raise
        self.notices=package.get("serviceNotices",[])
        return [key for key in package if key in SECTIONS]
