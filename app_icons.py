"""Palette-aware monochrome navigation symbols and built-in service marks."""
from pathlib import Path
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QColor, QFont, QIcon, QIconEngine, QPainter, QPen, QPixmap
from settings_style import colors

NAV = {
    '常规设置':'preferences-system', '热键设置':'input-keyboard', '功能设置':'view-grid',
    '服务设置':'network-server', '更多设置':'preferences-other', '划词助手':'edit-select-all',
    '截图':'camera-photo', '翻译':'translate', '术语库':'x-office-address-book',
    '识别':'scanner', '语音输入':'audio-input-microphone', '历史记录':'document-open-recent',
    '插件管理':'application-x-addon', '网络':'preferences-system-network', '权限':'security-high',
    '导入导出':'document-send', '关于':'help-about', '语音':'audio-volume-high', '生词本':'user-bookmarks',
}
SYMBOLS = {p.stem.removesuffix('-symbolic'):str(p)
           for p in Path('/usr/share/icons/Adwaita/symbolic').glob('*/*-symbolic.svg')}
SYMBOLS["translate"]=str(Path(__file__).with_name("assets")/"actions/translate.svg")
MARKS = dict(zip(
    'local online ecdict deepl deeplx google bing caiyun lingva baidu youdao niutrans transmart alibaba tencent volcengine openai anthropic gemini aihubmix siliconflow qwen qwen-mt deepseek zhipu kimi mimo paddle tesseract'.split(),
    '中 M Aa D DX G b 彩 L 百 有 牛 TM 云 腾 火 O A ✦ AH S Q MT DS 智 K Mi P T'.split(),
))


class MonoIcon(QIconEngine):
    def __init__(self, mark, symbol=''):
        super().__init__()
        self.mark = mark
        self.symbol = symbol

    def clone(self):
        return MonoIcon(self.mark,self.symbol)

    def pixmap(self,size,mode,state):
        pix = QPixmap(size)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        self.paint(painter,pix.rect(),mode,state)
        painter.end()
        return pix

    def paint(self,painter,rect,mode,state):
        ink = QColor(colors()['ink'])
        if self.symbol in SYMBOLS:
            mask = QIcon(SYMBOLS[self.symbol]).pixmap(rect.size(),painter.device().devicePixelRatioF())
            tint = QPainter(mask)
            tint.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            tint.fillRect(mask.rect(),ink)
            tint.end()
            painter.drawPixmap(rect,mask)
            return
        painter.save()
        painter.translate(rect.x(),rect.y())
        painter.scale(rect.width()/24,rect.height()/24)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(ink,1.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(1.5,1.5,21,21),5,5)
        font=QFont(painter.font())
        font.setPixelSize(11 if len(self.mark)>1 else 14)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(1,1,22,22),Qt.AlignmentFlag.AlignCenter,self.mark)
        painter.restore()


def navigation_icon(name):
    return QIcon(MonoIcon(name[:1], NAV.get(name,'')))


def service_icon(kind):
    mark = MARKS.get(kind, kind.split('-')[0][:2].upper() or '♪')
    symbols={'local':'computer','online':'web-browser','ecdict':'accessories-dictionary',
             'tts':'audio-volume-high','paddle':'scanner','anki':'user-bookmarks'}
    return QIcon(MonoIcon(mark if not kind.startswith('mplugin:') else '+',symbols.get(kind,'')))
