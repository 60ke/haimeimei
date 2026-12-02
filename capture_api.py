#!/usr/bin/python3
"""Han Meimei capture tools. JSON CLI and MCP over stdio share the same dispatcher."""
import base64
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkstemp

from PIL import Image, ImageDraw


def vision_services():
    from services_ui import MODEL_SERVICES, ServiceStore
    return [{k:s[k] for k in ('id','name','model')} for s in ServiceStore().list()
            if s['kind'] in MODEL_SERVICES-{'qwen-mt'}]


def analyze(path, question, service_id):
    from services_ui import ServiceStore, request_translation
    if not question.strip() or service_id not in {s['id'] for s in vision_services()}:
        raise ValueError('请选择已配置的视觉模型并填写问题')
    with Image.open(path) as image:
        buf=io.BytesIO()
        image.convert('RGB').save(buf,'PNG')
    return request_translation(ServiceStore().load(service_id),'','auto','auto',
                               image=buf.getvalue(),vision_question=question)


string={'type':'string','minLength':1}
integer={'type':'integer','minimum':0}
box={'type':'array','items':integer,'minItems':4,'maxItems':4}
path_arg={'path':string}
def choice(*items):
    return {'type':'string','enum':list(items)}

# All declared parameters are required.
catalog={
    'capture':('Capture the KDE desktop, active window, or interactively selected region.',{'mode':choice('desktop','window','region','scroll')}),
    'view':('Preview the image as MCP image content (CLI returns PNG base64).',path_arg),
    'ocr':('Recognize text and pixel bounds with the configured OCR service.',path_arg),
    'barcode':('Read QR codes and barcodes.',path_arg),
    'translate':('Recognize and translate image text to a target language code.',{**path_arg,'target':string}),
    'overlay':('Render a translated PNG using application language settings.',path_arg),
    'crop':('Crop to pixel bounds [left,top,right,bottom], exclusive right and bottom.',{**path_arg,'box':box}),
    'mark':('Outline or redact a rectangular region in a new PNG.',{**path_arg,'box':box,'style':choice('outline','redact')}),
    'color':('Sample an RGB pixel.',{**path_arg,'x':integer,'y':integer}),
    'stitch':('Join overlapping equal-sized scrolling frames.',{'paths':{'type':'array','items':string,'minItems':2,'maxItems':100}}),
    'clipboard':('Copy the image to the Wayland clipboard.',path_arg),
    'edit':('Open the interactive annotation editor.',path_arg),
    'pin':('Pin the image on the desktop.',path_arg),
    'vision_services':('List configured model IDs for image questions.',{}),
    'analyze':('Send the image and question to the explicitly selected model.',{**path_arg,'service_id':string,'question':string})}


def validate(value,spec):
    typ=spec['type']
    if typ=='array':
        if not isinstance(value,list) or not spec['minItems']<=len(value)<=spec['maxItems']:
            raise ValueError('Invalid array length')
        for item in value:validate(item,spec['items'])
    elif typ=='string':
        if not isinstance(value,str) or not value.strip() or ('enum' in spec and value not in spec['enum']):
            raise ValueError('Invalid string parameter')
    elif type(value) is not int or value<0:
        raise ValueError('Expected a nonnegative integer')


def output_path():
    folder=Path(os.environ.get('XDG_CACHE_HOME',Path.home()/'.cache'))/'hanmeimei-captures'
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,path=mkstemp(dir=folder,suffix='.png')
    os.close(fd)
    return Path(path)


def generate(writer):
    out=output_path()
    try:
        writer(out)
        with Image.open(out) as im:
            return dict(path=str(out),width=im.width,height=im.height)
    except BaseException:
        out.unlink(missing_ok=True)
        raise


def dispatch(name,args):
    if name not in catalog:raise ValueError('Unknown capture tool')
    spec=catalog[name][1]
    if not isinstance(args,dict) or set(args)!=set(spec):raise ValueError('Expected parameters: '+', '.join(spec))
    for key,item in spec.items():validate(args[key],item)
    if name=='vision_services':return dict(services=vision_services())
    if name=='capture':
        def grab(out):
            if args['mode']=='scroll':
                from capture_tools import continuous_capture
                if not continuous_capture(destination=out):raise ValueError('Scrolling capture cancelled')
            elif args['mode']=='region':
                from capture_tools import select_capture
                out.unlink()
                if not select_capture(out):raise ValueError('Selection cancelled')
            else:
                mode='-f' if args['mode']=='desktop' else '-a'
                subprocess.run(['spectacle','-b','-n',mode,'-o',str(out)],check=True,timeout=40,stdout=subprocess.DEVNULL)
        return generate(grab)
    if name=='stitch':
        from capture_tools import ScrollMosaic
        with Image.open(args['paths'][0]) as im:mosaic=ScrollMosaic(im)
        for path in args['paths'][1:]:
            with Image.open(path) as im:mosaic.add(im)
        return generate(mosaic.image.save)
    path=Path(args['path']).expanduser().resolve(strict=True)
    with Image.open(path) as im:
        if name in ('crop','mark'):
            l,t,r,b=args['box']
            if not (l<r<=im.width and t<b<=im.height):raise ValueError('Invalid image bounds')
            if name=='crop':return generate(im.crop((l,t,r,b)).save)
            img=im.convert('RGB')
            fill=args['style']=='redact'
            ImageDraw.Draw(img).rectangle((l,t,r-1,b-1),fill='black' if fill else None,outline='black' if fill else 'red',width=3)
            return generate(img.save)
        if name=='color':
            rgb=im.convert('RGB').getpixel((args['x'],args['y']))
            return dict(color='#%02x%02x%02x'%rgb)
        if name in ('view','clipboard'):
            if name=='view':im.thumbnail((1280,1280))
            buf=io.BytesIO()
            im.save(buf,'PNG')
            if name=='view':return dict(type='image',mimeType='image/png',data=base64.b64encode(buf.getvalue()).decode())
            from translate import run
            run(['wl-copy','--type','image/png'],input=buf.getvalue(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
            return dict(copied=True)
    if name in ('edit','pin'):
        process=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--gui',name,str(path)],
                                 stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
        return dict(pid=process.pid)
    if name=='analyze':return dict(text=analyze(path,args['question'],args['service_id']))
    from translate import overlay,run,translate
    if name=='overlay':return generate(lambda dest:overlay(path,dest))
    if name=='barcode':return dict(text=run(['ZXingReader','-bytes',path],capture_output=True).stdout.decode(errors='replace'))
    from service_regions import recognize_pair
    text,positions=recognize_pair(path)
    if name=='translate':
        from languages import CODES
        if args['target'] not in CODES:raise ValueError('Unsupported target language code')
        return dict(source=text,text=translate(text,target_override=args['target']))
    words=[{**{k:int(row[k]) for k in ('left','top','width','height')},'text':row['text']}
           for row in csv.DictReader(io.StringIO(positions),delimiter='\t') if row['level']=='5' and row['text'].strip()]
    return dict(text=text,words=words)


def tools_list():
    return [dict(name=n,description=d,inputSchema=dict(type='object',properties=p,required=list(p),additionalProperties=False))
            for n,(d,p) in catalog.items()]


from agent_stdio import serve


if __name__=='__main__':
    try:
        if sys.argv[1:]==['--mcp']:serve('hanmeimei-capture',tools_list,dispatch)
        elif sys.argv[1:]==['--list']:print(json.dumps(tools_list(),ensure_ascii=False))
        elif sys.argv[1:2]==['--gui']:
            from capture_tools import edit_capture,pin_capture
            {'edit':edit_capture,'pin':pin_capture}[sys.argv[2]](Path(sys.argv[3]))
        else:print(json.dumps(dispatch(sys.argv[1],json.load(sys.stdin)),ensure_ascii=False))
    except Exception as err:
        print(str(err),file=sys.stderr)
        sys.exit(1)
