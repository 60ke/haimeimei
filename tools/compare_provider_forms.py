"""Capture the Qt provider editor and pair it with isolated reference-window screenshots."""
import argparse
import json,os,shutil,sys,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from services_ui import ServicesDialog,ServiceStore
IDS={
    8:'manggo deepl deeplx google bing caiyun lingva baidu youdao niutrans transmart alibaba tencent volcengine openai anthropic gemini aihubmix siliconflow qwen qwen-mt deepseek zhipu kimi mimo'.split(),
    9:'paddle tesseract volcengine-ocr tencent-ocr baidu-ocr zhipu-ocr glm-ocr deepseek-ocr simpletex openai anthropic gemini aihubmix siliconflow qwen deepseek zhipu kimi mimo'.split(),
    10:'system-tts openai-tts compatible-tts anthropic-tts mimo-tts qwen-tts tencent-tts youdao-tts iflytek-tts baidu-tts volcengine-tts aliyun-sambert doubao-tts'.split()
}
SPECIAL={'manggo','paddle','tesseract','system-tts'}
def difference(kind,purpose):
    if kind in SPECIAL:
        return {'manggo':'已有原版托管项，点击后仍停在选择页。独立版缺少授权连接。',
                'paddle':'原版已有 Paddle 服务，点击后仍停在选择页。独立版使用本地模型设置。',
                'tesseract':'原版直接新增并回到配置列表。独立版系统识别由 Tesseract 提供。',
                'system-tts':'原版默认项点击后仍在选择页。独立版系统音色另有编辑和试听。'}[kind]
    if purpose=='speech':
        return '音色和语速在厂商卡中，输出设备的选择及试听另有入口。' if kind!='aliyun-sambert' else '模型可编辑；原版将语速显示在模型下方。'
    if kind in {'openai','anthropic','gemini','aihubmix','siliconflow','qwen','kimi','mimo','deepseek','zhipu'}:
        return '角色和消息内容均在当前页编辑；消息表格和帮助文字的样式仍有差异。'
    if kind=='qwen-mt':return '可配置区域、业务空间及模型，原版直接列出区域选择。'
    if kind=='deepl':return '支持从下拉框选择免费或 Pro 地址，也可填写自定义端点；帮助文案有差异。'
    if kind in {'baidu','tencent','transmart','youdao','volcengine','alibaba','niutrans'}:
        return '账号、认证和业务参数均可修改；厂商参数的排列顺序及帮助文案不同。'
    if purpose=='ocr':
        return '专用服务在厂商卡中配置；原版帮助、参数排序及随认证模式变化的显示仍不同。'
    return '原版固定已选厂商，独立版可在通用区切换；输入框类型或帮助文案有差异。'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('reference_directory',type=Path);args=parser.parse_args()
    dst=ROOT/'evidence/provider-editors';dst.mkdir(exist_ok=True)
    document=['# 原版与独立版厂商编辑页','',
              '每行链接到原尺寸截图。原版 1.3.11 在隔离的空账号会话中通过 AT-SPI 实际点击厂商按钮，并抓取 900 × 650 的设置窗口。独立版在临时配置和同一套 Qt 控件上打开每个可配置的云服务并抓取 620 × 586 的编辑窗口。原版截图包含外层设置窗，联系表裁去它以比较编辑区。','',
              '两侧均展示首屏。完整的原版控件树包含滚动区之外的控件，跨语言文本和布局仍有区别。列表中四个原版项在本次添加流程没有出现相应的云服务编辑器。','']
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(XDG_CONFIG_HOME=tmp+'/cfg',XDG_DATA_HOME=tmp+'/data')
        app=QApplication([]);store=ServiceStore()
        for n,purpose in [(8,'translation'),(9,'ocr'),(10,'speech')]:
            folder=dst/purpose;folder.mkdir(exist_ok=True)
            source=json.loads((ROOT/f'evidence/provider-forms-{n}.json').read_text())
            assert len(IDS[n])==len(source)
            dialog=ServicesDialog(store,lambda:None,purpose=purpose);dialog.show()
            rows=[]
            for i,(key,ref) in enumerate(zip(IDS[n],source)):
                orig=folder/(key+'-original.png')
                shutil.copyfile(args.reference_directory/f'{n}-{i}.png',orig)
                replica=None
                if key not in SPECIAL:
                    idx=dialog.kind.findData(key);assert idx>=0,key
                    dialog.kind.setCurrentIndex(idx);dialog.scroll.verticalScrollBar().setValue(0);QTest.qWait(40)
                    replica=folder/(key+'-replica.png');assert dialog.grab().save(str(replica))
                rows.append((key,ref['name'],orig,replica))
            dialog.close()
            title={'translation':'翻译','ocr':'识别','speech':'朗读'}[purpose]
            document.extend([f'## {title}','',f'[原版控件树](../provider-forms-{n}.json)',''])
            contact=[]
            for start in range(0,len(rows),5):
                batch=rows[start:start+5]
                canvas=Image.new('RGB',(800,len(batch)*390),'#f6f6f7');draw=ImageDraw.Draw(canvas)
                for index,(key,name,orig,replica) in enumerate(batch):
                    y=index*390
                    draw.text((6,y+4),name+'  /  '+key,fill='#242424')
                    for x,file in [(0,orig),(400,replica)]:
                        if file:
                            with Image.open(file) as im:
                                if x==0 and key not in SPECIAL:im=im.crop((139,33,761,619))
                                im.thumbnail((390,348));canvas.paste(im,(x+(400-im.width)//2,y+22))
                        draw.text((x+8,y+369),'Manggo 1.3.11' if x==0 else ('Independent editor' if file else 'No corresponding cloud editor'),fill='#555')
                path=folder/f'comparison-{start//5+1}.jpg';canvas.save(path,quality=85)
                contact.append(f'[第 {start+1}–{start+len(batch)} 项]({purpose}/{path.name})')
            document.extend([' · '.join(contact),'','| 服务 | 原版 | 独立版 | 尚可观察到的区别 |','|---|---|---|---|'])
            for key,name,orig,replica in rows:
                a=f'[截图]({purpose}/{orig.name})';b=f'[截图]({purpose}/{replica.name})' if replica else '见说明'
                document.append(f'| {name}（{key}） | {a} | {b} | {difference(key,purpose)} |')
            document.append('')
    (dst/'comparison.md').write_text('\n'.join(document)+'\n')
if __name__=='__main__':main()
