"""Verify the full plugin query, scoped terminology and unprocessed dictionary lookup."""
import json,os,sys,tempfile,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

with tempfile.TemporaryDirectory() as d:
    os.environ.update(XDG_CONFIG_HOME=d+'/config',XDG_DATA_HOME=d+'/data')
    import translate
    from plugin_choice import PluginCatalog,engine_id
    path=Path(d)/'terms.mplugin'
    with zipfile.ZipFile(path,'w') as archive:
        manifest={'id':'example.terms','name':'Terms','version':'1','manifestVersion':1,'runtime':{'kind':'moejs','api':'manggo.plugin.v1','main':'main.js'},
            'services':[{'id':'aware','kind':'translation','entry':'probe','glossary':True},{'id':'plain','kind':'translation','entry':'probe'},
                        {'id':'dict','kind':'translation','resultType':'dictionary','entry':'probe'}]}
        archive.writestr('manggo.plugin.json',json.dumps(manifest))
        archive.writestr('main.js','export function probe(text,src,dst,o){return JSON.stringify([text,o.query.originalText,o.glossary.getTerms()])}')
    PluginCatalog().install(path)
    translate.CONFIG.mkdir(parents=True,exist_ok=True)
    (translate.CONFIG/'glossary.tsv').write_text('hello\t你好\ten\tzh-CN\t1\nbye\t再见\ten\tzh-CN\t0\nhello\tbonjour\ten\tfr\t1\n')
    def run(service,enabled):
        cfg={'engine':engine_id('example.terms',service),'glossary_enabled':enabled,'split_underscore':True}
        (translate.CONFIG/'settings.json').write_text(json.dumps(cfg))
        return json.loads(translate.translate('hello_world','en','zh-CN'))
    assert run('aware',True)==['hello world','hello_world',[{'source':'hello','target':'你好'}]]
    assert run('aware',False)==['hello world','hello_world',[]]
    assert run('plain',True)==['你好 world','hello_world',[]]
    assert run('dict',True)==['hello_world','hello_world',[]]
    print('PASS glossary-aware full query, language and enabled filters, native substitution, original dictionary query')
