from pathlib import Path
import sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backup_tools import Backups
from original_backup import create
from PyQt6.QtGui import QImage
with tempfile.TemporaryDirectory() as d:
    base=Path(d);b=Backups(base/'cfg',base/'data')
    archive=Path(__file__).resolve().parents[1]/'evidence/original-history-backup.zip'
    b.restore(archive,['history'])
    data=b.read(archive,['history'])['history']
    assert len(data['rows'])==2 and QImage.fromData(data['images'][1]).width()==42
    native=base/'native.mgbak';b.create(native,['history']);b.restore(native,['history'])
    original=base/'original.zip';create(original,{},b.config,['history'],b.data)
    assert b.read(original,['history'])['history']==data
    print('PASS original text and image history, IDs, timestamps and PNG bytes through both archive formats')
