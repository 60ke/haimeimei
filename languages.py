"""Language tags shared by translation controls and service calls."""
import re
import json
from pathlib import Path

CATALOG=json.loads(Path(__file__).with_name("language_catalog.json").read_text())
def short_code(tag):
    return {"zh-Hans":"zh-CN","zh-Hant":"zh-TW","pt-PT":"pt-PT"}.get(tag,tag.split("-")[0])

REFERENCE_TAGS={short_code(tag):tag for tag,_,_ in CATALOG}
DEFAULT_CODES=tuple(short_code(tag) for tag in ("zh-Hans","zh-Hant","en-US","ja-JP","ko-KR","de-DE","fr-FR","es-ES",
                                               "it-IT","pt-BR","pt-PT","ru-RU","uk-UA","vi-VN"))
LANGUAGES=[("自动","auto")]+[(zh,short_code(tag)) for tag,zh,_ in CATALOG]
CODES=set(REFERENCE_TAGS)
ENGLISH={short_code(tag):name for tag,_,name in CATALOG}

def infer(text, fallback="en", enabled=None):
    for pattern, language in [(r"[ぁ-ヿ]","ja"),(r"[가-힣]","ko"),(r"[\u3400-\u9fff]","zh-CN"),
                              (r"[їєґі]","uk"),(r"[А-Яа-яЁё]","ru"),(r"[\u0600-\u06ff]","ar"),
                              (r"[\u0e00-\u0e7f]","th")]:
        if (enabled is None or language in enabled) and re.search(pattern,text):
            return language
    if enabled and fallback not in enabled:return enabled[0]
    return fallback
