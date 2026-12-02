"""Back up and restore an account-bound speech provider and its public output choices."""
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from PyQt6.QtWidgets import QApplication
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backup_tools import Backups
from services_ui import ServiceStore, ServicesDialog

def main():
    app=QApplication([])
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        storage=ServiceStore(root/'cfg')
        project=Backups(storage.dir,root/'data')
        original=dict(id='one',name='讯飞',kind='iflytek-tts',endpoint='https://tts-api.xfyun.cn',
                      model='fixture-app-id',token=json.dumps(['fixture-key','fixture-secret']))
        storage.put(original)
        preferences=dict(service='one',voice='xiaoyan',model='')
        (storage.dir/'speech-output.json').write_text(json.dumps({**preferences,'apiKey':'fixture-extra'}))
        archive=project.snapshot(['services'])
        with zipfile.ZipFile(archive) as z:
            for entry in z.namelist():
                assert b'fixture-' not in z.read(entry),entry
        assert project.restore(archive,['services'])==['services']
        assert storage.load('one')==original
        assert json.loads((storage.dir/'speech-output.json').read_text())==preferences
        storage.put(dict(original,model='another-account'))
        project.restore(archive,['services'])
        assert storage.load('one')['model']==storage.load('one')['token']==''
        dialog=ServicesDialog(storage,lambda:None,purpose='speech')
        dialog.selector.setCurrentIndex(dialog.selector.findData('one'))
        assert dialog.token.text()==dialog.second_secret.text()==dialog.model.text()==''
        dialog.close()
    print('PASS account-bound backup, clean restore, local credential retention, stale account removal, empty credential editor')
if __name__=='__main__':main()
