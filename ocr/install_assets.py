"""Provision verified upstream PaddleOCR assets into the replica's own directory."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import urllib.request

def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def install(source=None,destination=None):
    dest=destination or Path.home()/'.local/share/manggo-replica/ocr'
    manifest=json.loads(Path(__file__).with_name('paddle-assets.json').read_text())
    for asset in manifest:
        path=dest/asset['path']
        if path.exists() and checksum(path)==asset['sha256']:continue
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as staged:
            temp=Path(staged.name)
        try:
            if source is None:
                with urllib.request.urlopen(asset['url'],timeout=90) as reply,temp.open('wb') as f:
                    shutil.copyfileobj(reply,f)
            else:shutil.copyfile(source/asset['path'],temp)
            if temp.stat().st_size!=asset['size'] or checksum(temp)!=asset['sha256']:
                raise ValueError('模型校验失败: '+asset['path'])
            temp.replace(path)
        finally:temp.unlink(missing_ok=True)
    print('Verified',len(manifest),'public assets in',dest)

if __name__=='__main__':
    cmd=argparse.ArgumentParser()
    cmd.add_argument('--source',type=Path,help='Local verified PaddleOCR asset tree instead of public URLs')
    cmd.add_argument('--destination',type=Path)
    args=cmd.parse_args()
    install(args.source,args.destination)
