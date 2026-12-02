"""Pair the captured pages side-by-side, six pages per contact sheet."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from compare_settings import PAGES,ROOT
import subprocess

folder=ROOT/'evidence/settings-pages'
font_name=subprocess.check_output(['fc-match','-f','%{file}','sans:lang=zh'],text=True)
font=ImageFont.truetype(font_name,17)
for first in range(0,len(PAGES),6):
    board=Image.new('RGB',(1092,6*405),(241,243,245))
    labels=ImageDraw.Draw(board)
    for y,(group,title) in enumerate(PAGES[first:first+6]):
        index=first+y+1
        for col,name in enumerate(('reference','replica')):
            shot=Image.open(folder/f'{index:02d}-{name}.png').convert('RGB')
            shot.thumbnail((534,366))
            x=6+col*545
            labels.text((x,y*405+3),f'{index:02d}  {group}  {title}   ·   '+('Manggo 1.3.11' if col==0 else '独立版'),font=font,fill='#1f2937')
            board.paste(shot,(x,y*405+29))
    board.save(folder/f'comparison-{first//6+1}.jpg',quality=90)
