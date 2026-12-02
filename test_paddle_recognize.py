"""Exercise PP-OCRv6 and both optional v5 recognition models without a network."""
import csv
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from PIL import Image,ImageDraw,ImageFont
from paddle_recognize import recognize

class LocalOCR(unittest.TestCase):
    def draw(self,items,path,lang):
        fontname=subprocess.check_output(['fc-match','-f','%{file}',{'zh':'Noto Sans CJK SC','ko':'Noto Sans CJK KR'}.get(lang,'DejaVu Sans')],text=True)
        font=ImageFont.truetype(fontname,38)
        image=Image.new('RGB',(900,90*len(items)+15),'white')
        draw=ImageDraw.Draw(image)
        for i,text in enumerate(items):draw.text((24,90*i+10),text,font=font,fill='black')
        image.save(path)

    def test_models(self):
        cases=[('auto','zh',['中文截图识别','Hello Manggo 123']),
               ('ko','ko',['안녕하세요']),
               ('ru','ru',['Привет мир'])]
        with tempfile.TemporaryDirectory() as tmp:
            for lang,font,expected in cases:
                with self.subTest(language=lang):
                    path=Path(tmp)/f'{lang}.png'
                    self.draw(expected,path,font)
                    rows=list(csv.DictReader(io.StringIO(recognize(path,True,lang)),delimiter='\t'))
                    self.assertEqual([r['text'] for r in rows],expected)
                    for i,row in enumerate(rows):
                        self.assertLess(abs(int(row['left'])-24),20)
                        self.assertLess(abs(int(row['top'])-(10+90*i)),24)
                        self.assertGreater(int(row['width']),70)
                        self.assertGreater(int(row['height']),20)
                        self.assertGreater(float(row['conf']),80)
if __name__=='__main__':unittest.main()
