"""Local PP-OCR ONNX detector and recognizer. Independent CPU implementation.

Model identities are pinned in ocr/paddle-assets.json. Supply
MANGGO_REPLICA_OCR_MODELS to use the same public assets from a separate tree.
Run recognition in the replica's .ocr-env. A system-Python caller can import
recognize(path, tsv=False, language='auto') without loading numerical modules.
"""
import argparse
import csv
import io
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
MODEL_ROOT=Path(os.environ.get('MANGGO_REPLICA_OCR_MODELS',str(Path.home()/'.local/share/manggo-replica/ocr/paddle-1')))
DETECTOR=MODEL_ROOT/'pp-ocrv6-small/PP-OCRv6_small_det.onnx'
DEFAULT=('pp-ocrv6-small','PP-OCRv6_small_rec.onnx','ppocrv6_dict.txt')
RECOGNIZERS={
    'ko':('pp-ocrv5-korean-mobile','korean_PP-OCRv5_mobile_rec.onnx','ppocrv5_korean_dict.txt'),
    'ru':('pp-ocrv5-cyrillic-mobile','cyrillic_PP-OCRv5_mobile_rec.onnx','ppocrv5_cyrillic_dict.txt'),
}
HEADERS='level page_num block_num par_num line_num word_num left top width height conf text'.split()

def recognize(path,tsv=False,language='auto'):
    """Public compatibility entry point. TSV boxes are line (not glyph) boxes."""
    command=[str(ROOT/'.ocr-env/bin/python'),str(Path(__file__).resolve()),str(path),'--language',language]
    if tsv:command.append('--tsv')
    reply=subprocess.run(command,capture_output=True,text=True,timeout=120)
    if reply.returncode:raise RuntimeError(reply.stderr.strip() or 'PaddleOCR 识别失败')
    return reply.stdout.rstrip('\n')

def session(path):
    import onnxruntime
    options=onnxruntime.SessionOptions()
    options.intra_op_num_threads=4
    options.inter_op_num_threads=1
    return onnxruntime.InferenceSession(str(path),options,providers=['CPUExecutionProvider'])

def order_corners(points):
    import numpy as np
    # The points supplied by minAreaRect form a convex rectangle. Sort left
    # and right pairs before y ordering; sum/difference fails on diamonds.
    points=points[np.argsort(points[:,0],kind='stable')]
    left=points[:2][np.argsort(points[:2,1])]
    right=points[2:][np.argsort(points[2:,1])]
    return np.asarray([left[0],right[0],right[1],left[1]],dtype=np.float32)

def detect(image,engine):
    import cv2
    import numpy as np
    h,w=image.shape[:2]
    scale=min(1.,1536/max(w,h))
    width=max(32,round(w*scale/32)*32)
    height=max(32,round(h*scale/32)*32)
    resized=cv2.resize(image,(width,height))
    tensor=resized.astype('float32')/255.
    tensor-=np.asarray([.485,.456,.406],dtype='float32')
    tensor/=np.asarray([.229,.224,.225],dtype='float32')
    probability=engine.run(None,{'x':tensor.transpose(2,0,1)[None]})[0][0,0]
    contours,_=cv2.findContours((probability>.2).astype('uint8'),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    boxes=[]
    for contour in sorted(contours,key=cv2.contourArea,reverse=True)[:3000]:
        center,(bw,bh),angle=cv2.minAreaRect(contour)
        if min(bw,bh)<3:continue
        x,y,rw,rh=cv2.boundingRect(contour)
        mask=np.zeros((rh,rw),dtype='uint8')
        cv2.fillPoly(mask,[contour-np.array([[[x,y]]],dtype='int32')],1)
        if cv2.mean(probability[y:y+rh,x:x+rw],mask=mask)[0]<.45:continue
        # Expand the quadrilateral using the detector's unclip scale (1.4).
        distance=bw*bh*1.4/(2*(bw+bh))
        box=order_corners(cv2.boxPoints((center,(bw+2*distance,bh+2*distance),angle)))
        box[:,0]=np.clip(box[:,0]*w/probability.shape[1],0,w-1)
        box[:,1]=np.clip(box[:,1]*h/probability.shape[0],0,h-1)
        boxes.append(box)
    boxes.sort(key=lambda box:(box[0,1],box[0,0]))
    # Neighboring columns within one baseline are read left to right.
    for i in range(1,len(boxes)):
        j=i
        while j and abs(boxes[j-1][0,1]-boxes[j][0,1])<10 and boxes[j][0,0]<boxes[j-1][0,0]:
            boxes[j-1],boxes[j]=boxes[j],boxes[j-1]
            j-=1
    return boxes

def rectify(image,box):
    import cv2
    import numpy as np
    width=max(2,round(max(np.linalg.norm(box[1]-box[0]),np.linalg.norm(box[2]-box[3]))))
    height=max(2,round(max(np.linalg.norm(box[3]-box[0]),np.linalg.norm(box[2]-box[1]))))
    dest=np.asarray([[0,0],[width-1,0],[width-1,height-1],[0,height-1]],dtype='float32')
    transform=cv2.getPerspectiveTransform(box,dest)
    line=cv2.warpPerspective(image,transform,(width,height),borderMode=cv2.BORDER_REPLICATE)
    return np.rot90(line) if height>width*1.5 else line

def read_line(line,engine,characters):
    import cv2
    import numpy as np
    natural_width=max(1,min(3200,math.ceil(48*line.shape[1]/line.shape[0])))
    width=max(320,natural_width)
    resized=cv2.resize(line,(natural_width,48)).astype('float32')/127.5-1.
    tensor=np.zeros((1,3,48,width),dtype='float32')
    tensor[0,:,:,:natural_width]=resized.transpose(2,0,1)
    scores=engine.run(None,{'x':tensor})[0][0]
    if len(characters)!=scores.shape[1]:
        raise ValueError(f'字典与模型不匹配 ({len(characters)}/{scores.shape[1]})')
    indices=scores.argmax(axis=1)
    letters=[];confidence=[];previous=None
    for t,index in enumerate(indices):
        if index and index!=previous:
            letters.append(characters[index])
            confidence.append(float(scores[t,index]))
        previous=index
    return ''.join(letters).strip(),sum(confidence)/max(1,len(confidence))

def read_image(path,language):
    import cv2
    cv2.setNumThreads(2)
    image=cv2.imread(str(path),cv2.IMREAD_COLOR)
    if image is None:raise ValueError('图像无法读取')
    if image.shape[0]*image.shape[1]>100_000_000:raise ValueError('图像超过一亿像素')
    boxes=detect(image,session(DETECTOR))
    folder,weights,dictionary=RECOGNIZERS.get(language,DEFAULT)
    base=MODEL_ROOT/folder
    chars=['']+(base/dictionary).read_text().splitlines()+[' ']
    engine=session(base/weights)
    results=[]
    for box in boxes:
        text,score=read_line(rectify(image,box),engine,chars)
        if text and score>=.45:
            x,y,width,height=cv2.boundingRect(box)
            results.append((x,y,width,height,score,text))
    return results

def format_results(rows,tsv):
    if not tsv:return '\n'.join(r[-1] for r in rows)
    out=io.StringIO()
    writer=csv.writer(out,delimiter='\t',lineterminator='\n')
    writer.writerow(HEADERS)
    for index,(x,y,w,h,score,text) in enumerate(rows,1):
        writer.writerow([5,1,1,1,index,1,x,y,w,h,round(score*100,2),text])
    return out.getvalue().rstrip('\n')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('image',type=Path)
    parser.add_argument('--tsv',action='store_true')
    parser.add_argument('--language',default='auto')
    args=parser.parse_args()
    try:print(format_results(read_image(args.image,args.language),args.tsv))
    except Exception as error:
        print(str(error),file=sys.stderr)
        sys.exit(1)
