"""Map vendor-supplied OCR geometry to the same pixel TSV consumed by local OCR."""
import csv
import io
import json
import math
import re
from PIL import Image

COLUMNS='level page_num block_num par_num line_num word_num left top width height conf text'.split()
SUPPORTED={'tencent-ocr','baidu-ocr','volcengine-ocr','zhipu-ocr','glm-ocr','deepseek-ocr'}

def rect(pos):
    return (pos['left'],pos['top'],pos['left']+pos['width'],pos['top']+pos['height'])

def polygon(points):
    items=[(p.get('X',p.get('x')),p.get('Y',p.get('y'))) if isinstance(p,dict) else p for p in points]
    x,y=zip(*items)
    return (min(x),min(y),max(x),max(y))

def observations(kind,result,w,h):
    if kind=='tencent-ocr':
        for line in result['Response'].get('TextDetections',[]):
            points=line.get('Polygon')
            box=line.get('ItemPolygon')
            if points:bounds=polygon(points)
            elif box:bounds=rect({'left':box['X'],'top':box['Y'],'width':box['Width'],'height':box['Height']})
            else:continue
            yield line['DetectedText'],bounds,line.get('Confidence',-1)
    elif kind in ('baidu-ocr','zhipu-ocr'):
        for line in result.get('data',result).get('words_result',[]):
            prob=line.get('probability',{}).get('average')
            if line.get('location'):yield line['words'],rect(line['location']),prob*100 if prob is not None else -1
    elif kind=='volcengine-ocr':
        data=result.get('data') or {}
        for info in data.get('ocr_infos',[]):
            if info.get('rect'):
                confidence=info.get('prob',-1)
                yield info['text'],polygon(info['rect']),confidence*100 if 0<=confidence<=1 else confidence
        polygons=data.get('polygons') or data.get('line_points') or []
        rects=data.get('line_rects') or []
        probabilities=data.get('line_probs') or []
        for i,text in enumerate(data.get('line_texts',[])):
            if i<len(polygons) and polygons[i]:
                corners=polygons[i]
                if len(corners)==8 and isinstance(corners[0],(int,float)):corners=list(zip(corners[::2],corners[1::2]))
                bounds=polygon(corners)
            elif i<len(rects):
                box=rects[i]
                x,y=box['x'],box['y']
                bounds=(x,y,x+box.get('width',box.get('w')),y+box.get('height',box.get('h')))
            else:continue
            yield text,bounds,100*probabilities[i] if i<len(probabilities) else -1
    elif kind=='glm-ocr':
        pages=result.get('layout_details') or []
        info=(result.get('data_info') or {}).get('pages') or [{}]
        sx=w/(info[0].get('width') or w);sy=h/(info[0].get('height') or h)
        for item in pages[0] if pages else []:
            if item.get('content') and item.get('bbox_2d'):
                a,b,c,d=item['bbox_2d']
                yield item['content'],(a*sx,b*sy,c*sx,d*sy),-1
    elif kind=='deepseek-ocr':
        # Markup and normalisation are specified by the upstream public OCR API.
        pattern=r'<[|｜]ref[|｜]>(.*?)<[|｜]/ref[|｜]>\s*<[|｜]box[|｜]>(\[.*?\])<[|｜]/box[|｜]>(.*?)(?=<[|｜]ref[|｜]>|$)'
        text=(result.get('pages') or [{}])[0].get('text','')
        for label,boxes,body in re.findall(pattern,text,re.S):
            for a,b,c,d in json.loads(boxes):
                yield body.strip() or label,(a*w/1000,b*h/1000,c*w/1000,d*h/1000),-1

def to_tsv(kind,result,w,h):
    stream=io.StringIO()
    writer=csv.writer(stream,delimiter='\t',lineterminator='\n');writer.writerow(COLUMNS)
    for row,(text,box,conf) in enumerate(observations(kind,result,w,h),1):
        if not text or len(box)!=4 or not all(math.isfinite(float(v)) for v in box):continue
        x,y,x2,y2=box
        left=max(0,math.floor(x));top=max(0,math.floor(y))
        right=min(w,math.ceil(x2));bottom=min(h,math.ceil(y2))
        if right<=left or bottom<=top:continue
        writer.writerow([5,1,1,1,row,1,left,top,right-left,bottom-top,round(float(conf)),str(text).replace('\t',' ').replace('\n',' ')])
    return stream.getvalue()

def recognize_file(directory,identifier,path,tsv=False,language='auto'):
    import vendor_services
    from services_ui import ServiceStore,request_translation,validate
    service=ServiceStore(directory).load(identifier)
    kind=service['kind']
    header='\t'.join(COLUMNS)+'\n'
    if tsv is True and kind not in SUPPORTED:return header
    with Image.open(path) as picture,io.BytesIO() as buffer:
        w,h=picture.size
        picture.save(buffer,'PNG');png=buffer.getvalue()
    if len(png)>16*1024*1024:raise ValueError('识别图片超过 16 MiB')
    if kind not in vendor_services.OCR:
        text=request_translation(service,'',language or 'auto',None,image=png)
        return (text,header) if tsv=='both' else text
    validate(service)
    try:
        text,result=vendor_services.recognize(service,png,details=True,language=language)
        if not text.strip():raise ValueError('识别服务没有返回文本')
        if tsv=='both':return text,to_tsv(kind,result,w,h)
        return to_tsv(kind,result,w,h) if tsv else text
    except (KeyError,IndexError,TypeError) as error:
        raise ValueError('识别服务返回了无法解析的结果') from error

def recognize_pair(path):
    from translate import CONFIG,prefs,recognize
    from service_order import run
    cfg=prefs()
    def lookup(ident):
        if ident.startswith('service:'):
            result=recognize_file(CONFIG,ident[8:],path,'both',cfg.get('ocr_api_language','auto'))
        elif ident.startswith('mplugin:'):
            from plugin_choice import recognize_if_selected
            result=recognize_if_selected(dict(cfg,ocr_engine=ident),path,tsv='both')
        else:
            result=(recognize(path,engine_override=ident),recognize(path,True,engine_override=ident))
        text,boxes=result
        if not text.strip():raise ValueError('未识别到文字')
        if cfg.get('ocr_join_lines'):
            from translation_preferences import preprocess
            text=preprocess(text,{'join_lines':True})
        return text,boxes
    selected=cfg.get('ocr_engine','paddle')
    return run(CONFIG,'ocr',lookup) if selected=='ordered' else lookup(selected)
