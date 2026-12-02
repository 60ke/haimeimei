import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch
from backup_tools import Backups, SECTIONS
from plugins_ui import PluginCatalog
from records import RecordStore

def main():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);cfg=root/"config";data=root/"data";cfg.mkdir()
        manager=Backups(cfg,data)
        (cfg/"settings.json").write_text(json.dumps({"auto_copy":True,"voice_api_key":"excluded-credential","service_password":"excluded-secret"}))
        (cfg/"glossary.tsv").write_text("One\t一\n")
        records=RecordStore(data);records.add("Hello","你好");records.add("cat","猫",vocabulary=True)
        records.set_enabled({"ocr":False},25)
        bundle=root/"test.mplugin"
        with zipfile.ZipFile(bundle,"w") as z:
            z.writestr("manggo.plugin.json",json.dumps({"manifestVersion":1,"id":"example","name":"Test","version":"1.0",
                "runtime":{"api":"manggo.plugin.v1","kind":"bun","main":"index.js"},
                "services":[{"id":"t","kind":"translation","entry":"translate"}]}))
            z.writestr("index.js","export const translate = ()=>'ok'")
        catalog=PluginCatalog(data);catalog.install(bundle)
        from services_ui import ServiceStore
        services=ServiceStore(cfg)
        service=dict(id="mock",kind="openai",name="mock",endpoint="https://example.com/v1",model="test",token="excluded-key")
        services.put(service)
        first=manager.snapshot(SECTIONS)
        with zipfile.ZipFile(first) as z:assert all(b"excluded" not in z.read(name) for name in z.namelist())
        records.remove(False);records.remove(True);records.set_enabled({"ocr":True},50)
        catalog.remove("example");(cfg/"glossary.tsv").write_text("Two\t二\n")
        (cfg/"settings.json").write_text(json.dumps({"auto_copy":False,"voice_api_key":"local-only"}))
        manager.restore(first,["history","plugins"])
        assert records.rows()[0][2:4]==("Hello","你好") and records.rows(True)[0][2:4]==("cat","猫")
        assert not records.enabled()["screenshot-recognition"] and records.max_entries()==25
        assert catalog.list()[0]["id"]=="example"
        assert (cfg/"glossary.tsv").read_text()=="Two\t二\n"
        assert json.loads((cfg/"settings.json").read_text())["auto_copy"] is False
        records.add("keep","保留")
        from backup_tools import atomic_write
        def disk_error(path,body):
            if path.name=="glossary.tsv":raise OSError("disk simulation")
            atomic_write(path,body)
        try:
            with patch("backup_tools.atomic_write",side_effect=disk_error):manager.restore(first,SECTIONS)
        except OSError:pass
        else:raise AssertionError("no simulated error")
        assert records.rows()[0][2]=="keep" and json.loads((cfg/"settings.json").read_text())["auto_copy"] is False
        manager.restore(first,SECTIONS)
        assert json.loads((cfg/"settings.json").read_text())=={"voice_api_key":"local-only","auto_copy":True}
        assert (cfg/"glossary.tsv").read_text()=="One\t一\n" and len(records.rows())==1
        assert services.load("mock")["token"]=="excluded-key"
        services.put(dict(service,endpoint="https://example.org/v1",token="other-endpoint-key"))
        manager.restore(first,["services"])
        assert services.load("mock")["endpoint"]=="https://example.com/v1" and services.load("mock")["token"]==""
        assert not first.stat().st_mode & 0o077
    print("PASS per-section snapshot, credential exclusion, records/options/vocabulary and plugin restore; rollback on disk failure")
if __name__=="__main__":main()
