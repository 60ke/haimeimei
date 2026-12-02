"""Verify original SQLite service settings in both directions and isolate vault credentials."""
import json,sqlite3,sys,tempfile,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services_ui import ServiceStore
from backup_tools import Backups
from original_backup import create
from original_service_backup import SCHEMA
def original_fixture(path):
    db=sqlite3.connect(':memory:');db.executescript(SCHEMA)
    def row(i,p,k,priority,cfg):return (i,p,k,'builtin',k,1,1,priority,12300,1,json.dumps(cfg),'2026-12-01','2026-12-01')
    db.executemany('insert into provider_configs values(?,?,?,?,?,?,?,?,?,?,?,?,?)',[
      row('local-keep-key','translation','openai-compatible',4,{'baseUrl':'https://api.example.test/v1','apiKey':'do-not-import','model':'small','temperature':.5}),
      row('changed','translation','deepl',3,{'baseUrl':'https://other.example.test','apiKey':'do-not-import','context':'demo','unknownOption':123}),
      row('read-img','ocr','tencent',5,{'baseUrl':'https://ocr.tencentcloudapi.com','secretId':'remote-account','secretKey':'do-not-import','action':'GeneralAccurateOCR'}),
      row('tts','speech','openai',7,{'apiKey':'do-not-import','voice':'nova','model':'gpt-4o-mini-tts'}),
      row('manggo','translation','manggo',1,{'enableDictionary':True})])
    db.commit()
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('manifest.json',json.dumps(dict(formatVersion=1,application='Manggo',contents={'serviceConfigurations':True})))
        z.writestr('provider-config.sqlite3',db.serialize())
    db.close()
def main():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);store=ServiceStore(root/'cfg');back=Backups(store.dir,root/'data')
        common=dict(name='service',kind='openai',endpoint='https://api.example.test/v1',model='old',token='private-local')
        store.put(dict(common,id='unrelated'));store.put(dict(common,id='local-keep-key'))
        store.put(dict(common,id='changed',kind='deepl'))
        native=root/'ref.zip';original_fixture(native)
        back.restore(native,['services'])
        assert any('manggo' in n for n in back.notices) and any('unknownOption' in n for n in back.notices)
        assert store.load('unrelated')['token']=='private-local'
        assert store.load('local-keep-key')['token']=='private-local'
        assert store.load('changed')['token']==store.load('read-img')['token']==''
        assert store.load('read-img')['model']==''
        assert store.load('tts')['options']=={'voice':'nova','timeoutMs':12300}
        from service_order import enabled
        assert enabled(store.dir,'translation')[:2]==['service:local-keep-key','service:changed']
        written=root/'portable.zip';notices=create(written,{},store.dir,['services'],root/'data')
        assert notices
        with zipfile.ZipFile(written) as z:
            assert json.loads(z.read('manifest.json'))['contents']['serviceConfigurations']
            data=z.read('provider-config.sqlite3');assert b'do-not-import' not in data and b'private-local' not in data and b'remote-account' not in data
            d=sqlite3.connect(':memory:');d.deserialize(data)
            assert d.execute("select service_type,provider_id from provider_configs where instance_id='read-img'").fetchone()==('ocr','tencent')
            assert json.loads(d.execute("select config_json from provider_configs where instance_id='tts'").fetchone()[0])['voice']=='nova'
        second=Backups(root/'new-cfg',root/'new-data');second.restore(written,['services'])
        assert ServiceStore(second.config).load('tts')['options']['voice']=='nova'
        from original_service_backup import MAP,ACCOUNT
        from services_ui import PROVIDERS
        from vendor_services import DEFAULT_MODELS
        from vendor_speech import TTS
        matrix=ServiceStore(root/'all-cfg')
        for (purpose,native),kind in MAP.items():
            model=DEFAULT_MODELS.get(kind,{}).get(purpose,'')
            if kind in TTS:model=TTS[kind][2]
            if kind in ACCOUNT:model='account-id-test'
            if kind=='glm-ocr':model='glm-ocr'
            base=PROVIDERS[kind][1] or 'https://example.test'
            matrix.put(dict(id=purpose+'-'+kind,name=kind,kind=kind,purpose=purpose,endpoint=base,model=model,token='fixture'))
        matrix_file=root/'matrix.zip'
        create(matrix_file,{},matrix.dir,['services'],root/'data')
        final=Backups(root/'all-new-cfg',root/'all-new-data')
        content=final.read(matrix_file,['services'])
        assert len(content['services'])==len(MAP)==53
        assert {(content['servicePurposes'][r['id']],r['kind']) for r in content['services']}=={(p,k) for (p,_),k in MAP.items()}
        final.restore(matrix_file,['services'])
        assert len(ServiceStore(final.config).list())==53
        if len(sys.argv)>1:
            for name in sys.argv[1:]:
                package=second.read(name,['services']);second.restore(name,['services'])
                assert isinstance(package['services'],list)
                print('reference export',Path(name).name,[(r['kind'],r['name']) for r in package['services']],second.notices)
        print('PASS original ZIP services merge, native priorities and purposes, distinct endpoint isolation, skipped field notices, both directions and credential exclusion')
if __name__=='__main__':main()
