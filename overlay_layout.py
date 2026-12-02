"""Conservative reading-order and wrapping for translated OCR paragraphs."""
import re
from PIL import ImageFont

def paragraphs(lines,enabled):
    blocks=[]
    for rows in sorted(lines,key=lambda words:(min(int(w['top']) for w in words),min(int(w['left']) for w in words))):
        x=min(int(w['left']) for w in rows);y=min(int(w['top']) for w in rows)
        right=max(int(w['left'])+int(w['width']) for w in rows)
        bottom=max(int(w['top'])+int(w['height']) for w in rows)
        text=' '.join(w['text'] for w in rows)
        height=max(1,bottom-y)
        previous=None
        if enabled:
            for candidate in reversed(blocks):
                lx,ly,lr,lb=candidate['last']
                if not (-height*.15<=y-lb<=height*.85):continue
                if abs(lx-x)>1.5*height or min(right,lr)-max(x,lx)<.6*min(right-x,lr-lx):continue
                if not .6<=height/max(1,lb-ly)<=1.65:continue
                previous=candidate;break
        if previous is None:
            previous={'lines':[],'box':(x,y,right,bottom),'height':height}
            blocks.append(previous)
        left,top,r,b=previous['box']
        previous['box']=(min(left,x),top,max(r,right),max(b,bottom))
        previous['last']=(x,y,right,bottom)
        previous['lines'].append(text)
    return blocks

def fit(text,fontfile,maxsize,width,height):
    for size in range(max(6,min(160,maxsize)),5,-1):
        font=ImageFont.truetype(fontfile,size)
        tokens=re.findall(r'[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*|\s+|.',text)
        lines=[];line=''
        for token in tokens:
            if line and font.getlength(line+token)>width:
                lines.append(line.rstrip());line=''
            line+=token if line else token.lstrip()
        if line:lines.append(line.rstrip())
        if len(lines)*size<=height and all(font.getlength(s)<=width for s in lines):break
    return font,lines,size
