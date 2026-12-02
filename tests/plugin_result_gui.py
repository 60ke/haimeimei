"""Exercise structured results on the main translator, including playback and copy."""
import base64,io,json,os,sys,tempfile,wave,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PyQt6.QtCore import QProcess,Qt
from PyQt6.QtWidgets import QApplication,QPushButton
from PyQt6.QtTest import QTest
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(XDG_CONFIG_HOME=tmp+'/config',XDG_DATA_HOME=tmp+'/data')
    from app import Translator
    import translate
    from plugin_choice import PluginCatalog,engine_id
    body=io.BytesIO()
    with wave.open(body,'wb') as wav:
        wav.setparams((1,2,8000,0,'NONE',''));wav.writeframes(b'\x00\x00'*1200)
    audio=base64.b64encode(body.getvalue()).decode()
    dictionary={'kind':'dictionary','dictionary':{'word':'run','pronunciations':[{'label':'UK','phonetic':'rʌn','audio':{'base64':audio}}],
        'meanings':[{'partOfSpeech':'verb','translations':['跑'],'definitions':['move quickly'],'extendedDefinitions':['on foot'],
                     'examples':['Run now.'],'synonyms':['sprint'],'antonyms':['stay'],'tags':['verb']}],
        'tags':['common'],'forms':[{'type':'past','word':'ran'}],'properties':[{'key':'license','label':'来源','value':'fixture'}]}}
    script="""export async function translate(text,src,dst,{setResult}){
        if(text==='run') return """+json.dumps(dictionary)+""";
        setResult({kind:'translation',format:'markdown',text:'**first**',thinking:'处理中'});
        await new Promise(r=>setTimeout(r,600));
        return {kind:'translation',text:'**final**',thinking:''};
    }"""
    fixture=Path(tmp)/'structured.mplugin'
    with zipfile.ZipFile(fixture,'w') as z:
        z.writestr('manggo.plugin.json',json.dumps({'manifestVersion':1,'id':'test.structured','name':'Structured','version':'1',
            'runtime':{'kind':'moejs','api':'manggo.plugin.v1','main':'main.js'},
            'services':[{'id':'tr','kind':'translation','entry':'translate','resultType':'structured'}]}))
        z.writestr('main.js',script)
    PluginCatalog().install(fixture)
    translate.CONFIG.mkdir(parents=True,exist_ok=True)
    (translate.CONFIG/'settings.json').write_text(json.dumps({'engine':engine_id('test.structured','tr'),'render_markdown':True,'auto_copy':True}))
    app=QApplication([])
    def until(cond):
        for _ in range(320):
            QTest.qWait(25)
            if cond():return
        raise AssertionError('timed out')
    with patch('hotkeys.Hotkeys') as hk:
        hk.return_value.actions={}
        w=Translator();w.show()
        def start(text):
            w.source.setPlainText(text);QTest.mouseClick(w.submit,Qt.MouseButton.LeftButton)
        start('run');until(w.submit.isEnabled)
        text=w.result.toPlainText()
        for field in ['run','rʌn','verb','跑','move quickly','on foot','Run now.','sprint','stay','common','ran','fixture']:assert field in text,(field,text)
        assert app.clipboard().text()==text
        button=next(b for b in w.plugin_extras.findChildren(QPushButton) if b.accessibleName()=='播放读音 UK')
        QTest.mouseClick(button,Qt.MouseButton.LeftButton)
        until(lambda:w.plugin_extras.player.state()==QProcess.ProcessState.NotRunning)
        assert w.plugin_extras.player.exitCode()==0
        start('structured')
        until(lambda:w.plugin_extras.thinking.isVisible() and '处理中' in w.plugin_extras.thinking.text())
        assert w.result.toPlainText()=='first';until(w.submit.isEnabled)
        assert not w.plugin_extras.thinking.isVisible()
        assert w.result.toPlainText()==app.clipboard().text()=='final'
        print('PASS main translation window: full dictionary/inflections/source, click pronunciation playback, Markdown streamed thinking cleared, copy')
