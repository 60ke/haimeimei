"""Local English/Chinese translation. SPDX-License-Identifier: GPL-3.0-or-later"""
import json
import sys
from pathlib import Path
import re
import ctranslate2
import sentencepiece

def local_translate(text, source, target):
    folder=Path.home()/'.local/share/manggo-replica/offline/models'/f'translate-{source}_{target}-1_9'
    tokenizer=sentencepiece.SentencePieceProcessor(model_file=str(folder/'sentencepiece.model'))
    translator=ctranslate2.Translator(str(folder/'model'),device='cpu',compute_type='int8',intra_threads=4)
    parts=re.split(r'(\n+)',text)
    for i,part in enumerate(parts):
        if not part.strip():continue
        sentences=re.split(r'(?<=[。！？])|(?<=[.!?])\s+',part)
        batches=[]
        for sentence in sentences:
            words=tokenizer.encode(sentence,out_type=str)
            batches.extend(words[j:j+160] for j in range(0,len(words),160))
        outputs=translator.translate_batch(batches,beam_size=4,max_decoding_length=300)
        parts[i]=(' ' if target=='en' else '').join(''.join(x.hypotheses[0]).replace('▁',' ').strip() for x in outputs)
    return ''.join(parts)

if __name__=='__main__':
    print(local_translate(sys.stdin.read(),*sys.argv[1:]),end='')
