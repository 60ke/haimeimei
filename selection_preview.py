"""Live selection assistant preview, driven by the same controls as the real toolbar."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame,QLabel,QBoxLayout,QToolButton

class Preview(QFrame):
    def __init__(self,bar):
        super().__init__()
        self.bar=bar
        self.setObjectName("preferenceCard")
        self.setFixedHeight(156)
        self.word=QLabel('Hello 韩梅梅',self)
        self.word.setStyleSheet('background:palette(highlight);color:palette(highlighted-text);padding:2px')
        self.word.adjustSize()
        self.tools=QFrame(self);self.tools.setObjectName('selectionDemoTools')
        self.tools.setStyleSheet('QFrame#selectionDemoTools {background:palette(base);border:1px solid palette(mid);border-radius:8px;} QToolButton {border:none;padding:3px;}')
        self.buttons=QBoxLayout(QBoxLayout.Direction.LeftToRight,self.tools)
        self.buttons.setContentsMargins(4,3,4,3);self.buttons.setSpacing(1)
        self.cfg={}
    def update_options(self,cfg):
        self.cfg=cfg
        while self.buttons.count():
            button=self.buttons.takeAt(0).widget();button.hide();button.deleteLater()
        styles={'text':Qt.ToolButtonStyle.ToolButtonTextOnly,'both':Qt.ToolButtonStyle.ToolButtonTextBesideIcon}
        for title,real in self.bar.buttons.items():
            if title=='关闭' or not cfg.get('selection_actions',{}).get(title,title in ('翻译','复制','粘贴')):continue
            tool=QToolButton();tool.setIcon(real.icon());tool.setIconSize(real.iconSize());tool.setMinimumSize(30,30);tool.setText(title);tool.setToolTip(title)
            tool.setToolButtonStyle(styles.get(cfg.get('selection_display'),Qt.ToolButtonStyle.ToolButtonIconOnly))
            self.buttons.addWidget(tool);tool.show()
        self.buttons.setDirection(QBoxLayout.Direction.TopToBottom if cfg.get('selection_vertical') else QBoxLayout.Direction.LeftToRight)
        self.buttons.invalidate();self.buttons.activate()
        self.tools.resize(self.buttons.sizeHint());self.position()
    def position(self):
        x=max(0,self.width()*36//100-self.word.width()//2);y=max(0,self.height()//2-35)
        self.word.move(x,y)
        self.tools.move(max(0,min(self.width()-self.tools.width(),x+self.word.width()+self.cfg.get('selection_dx',12))),
                        max(0,min(self.height()-self.tools.height(),y+self.word.height()+self.cfg.get('selection_dy',12))))
    def resizeEvent(self,event):
        super().resizeEvent(event);self.position()
