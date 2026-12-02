"""Run in a temporary D-Bus session so opened URIs do not affect the user's desktop."""
import json,os,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
if '--private-session' not in sys.argv:
    with tempfile.TemporaryDirectory() as session:
        conf=Path(session)/'dbus.conf'
        conf.write_text('<busconfig><type>session</type><listen>unix:tmpdir='+session+'</listen><policy context="default"><allow send_destination="*"/><allow own="*"/><allow receive_sender="*"/></policy></busconfig>')
        sys.exit(subprocess.call(['dbus-run-session','--config-file='+str(conf),'--',sys.executable,__file__,'--private-session']))
with tempfile.TemporaryDirectory() as d:
    os.environ.update(XDG_DATA_HOME=d+'/data',XDG_CONFIG_HOME=d+'/config',XDG_DATA_DIRS=d+'/empty',XDG_CONFIG_DIRS=d+'/empty')
    from plugin_choice import engine_id
    from plugins_ui import PluginCatalog
    from selection_plugins import execute
    t=Path(d);apps=t/'data/applications';apps.mkdir(parents=True);cfg=t/'config';cfg.mkdir()
    output=t/'opened'
    capture=t/'receive.py';capture.write_text('import sys\nfrom pathlib import Path\nwith Path('+repr(str(output))+').open("a") as f:f.write(sys.argv[-1]+"\\n")')
    (apps/'test.desktop').write_text('[Desktop Entry]\nType=Application\nName=Receiver\nExec=/usr/bin/python3 '+str(capture)+' %u\nMimeType=x-scheme-handler/manggo-check;text/plain;inode/directory;\n')
    (cfg/'mimeapps.list').write_text('[Default Applications]\nx-scheme-handler/manggo-check=test.desktop;\ntext/plain=test.desktop;\ninode/directory=test.desktop;\n')
    subprocess.run(['update-desktop-database',str(apps)],check=True)
    sample=t/'sample.txt';sample.write_text('data')
    def install(ident,perms):
        zp=t/'actions.mplugin'
        with zipfile.ZipFile(zp,'w') as z:
            z.writestr('manggo.plugin.json',json.dumps({'manifestVersion':1,'id':ident,'name':ident,'version':'1','permissions':perms,
                     'runtime':{'kind':'moejs','api':'manggo.plugin.v1','main':'main.js'},
                     'services':[{'kind':'action','entry':'action','id':'a'}]}))
            z.writestr('main.js',"export function action(text,{manggo}){manggo.openURI('manggo-check://term');manggo.openPath(text);manggo.revealFile(text)}")
        PluginCatalog().install(zp)
        return engine_id(ident,'a')
    allowed=install('granted',['desktop.openURI','desktop.openPath','desktop.reveal'])
    denied=install('ungranted',[])
    try: execute(denied,str(sample),'')
    except RuntimeError:pass
    else:raise AssertionError('undeclared desktop call was available')
    assert not output.exists()
    assert execute(allowed,str(sample),'')
    for i in range(50):
        if output.exists() and len(output.read_text().splitlines())==3:break
        time.sleep(.05)
    results=output.read_text().splitlines()
    assert 'manggo-check://term' in results and str(sample) in results and str(sample.parent) in results,results
    print('PASS real private session: registered URI, local file default application and reveal fallback, no launch on undeclared permissions')
