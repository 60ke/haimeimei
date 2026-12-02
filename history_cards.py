"""History cards use a Qt delegate so rendering and scrolling scale with the viewport."""
from PyQt6.QtCore import Qt,QRect,QSize
from PyQt6.QtGui import QColor,QFont,QIcon,QKeySequence,QPainter,QPen
from PyQt6.QtWidgets import (QAbstractItemView,QApplication,QHeaderView,QMenu,QStyledItemDelegate,
                             QTableWidget,QToolTip)
from settings_style import colors

ACTIONS=(('open','打开','document-open'),('copy','复制','edit-copy'),('delete','删除','edit-delete'),('expand','展开','arrow-down'))
def action_rect(rect,index):
    return QRect(rect.right()-146+index*33,rect.top()+12,30,30)

class CardDelegate(QStyledItemDelegate):
    def paint(self,painter,option,index):
        view=self.parent();row=index.row();cells=[view.item(row,i) for i in range(4)]
        if not all(cells):return
        kind,source,result,stamp=[cell.text() for cell in cells];rid=cells[0].data(Qt.ItemDataRole.UserRole)
        rect=option.rect.adjusted(1,3,-2,-5);c=colors();painter.save();painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(c['accent'] if view.currentRow()==row else c['line']),1));painter.setBrush(QColor(c['card']));painter.drawRoundedRect(rect,12,12)
        icon=QRect(rect.x()+11,rect.y()+14,32,32);painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(c['active']));painter.drawRoundedRect(icon,8,8)
        glyph={"输入翻译":"input-keyboard","划词翻译":"edit-select","截图翻译":"transform-move","截图":"camera-photo",
               "原图翻译":"image-x-generic","语音输入":"audio-input-microphone"}.get(kind,"view-history")
        QIcon.fromTheme(glyph).paint(painter,icon.adjusted(7,7,-7,-7))
        left=rect.x()+56;room=max(35,rect.width()-220);font=QFont(option.font);font.setBold(True);painter.setFont(font)
        painter.setPen(QColor(c['ink']));painter.drawText(QRect(left,rect.y()+7,room,23),Qt.AlignmentFlag.AlignVCenter,view.caption(kind))
        font.setBold(False);painter.setFont(font);painter.setPen(QColor('#888'));stamp=stamp[11:16] if stamp.startswith(view.today) else stamp[:16]
        meta=view.pairs.get(rid,'');painter.drawText(QRect(left,rect.y()+29,room,19),Qt.AlignmentFlag.AlignVCenter,painter.fontMetrics().elidedText(stamp+(' · '+meta if meta else ''),Qt.TextElideMode.ElideRight,room))
        for pos,(key,_,ico) in enumerate(ACTIONS):
            if key=='expand' and rid in view.expanded:ico='arrow-up'
            area=action_rect(option.rect,pos);image=QIcon.fromTheme(ico+'-symbolic')
            if image.isNull():image=QIcon.fromTheme(ico)
            if image.isNull():painter.drawText(area,Qt.AlignmentFlag.AlignCenter,('↗','▢','×','⌄')[pos])
            else:image.paint(painter,area.adjusted(7,7,-7,-7))
        width=max(40,rect.right()-left-12);expanded=rid in view.expanded
        y=rect.y()+57
        for text,col,title in ((source,'#888','原文'),(result,c['ink'],'译文')):
            if not text:continue
            painter.setPen(QColor(col))
            if expanded:
                painter.drawText(QRect(left,y,width,18),Qt.AlignmentFlag.AlignVCenter,view.caption(title));y+=20
                flags=Qt.TextFlag.TextWordWrap|Qt.AlignmentFlag.AlignTop
                size=painter.fontMetrics().boundingRect(QRect(0,0,width,100000),int(flags),text).height()
                painter.drawText(QRect(left,y,width,size+3),flags,text);y+=size+10
            else:
                painter.drawText(QRect(left,y,width,22),Qt.AlignmentFlag.AlignVCenter,painter.fontMetrics().elidedText(' '.join(text.splitlines()),Qt.TextElideMode.ElideRight,width));y+=25
        painter.restore()

class HistoryCards(QTableWidget):
    def __init__(self,page):
        super().__init__(0,4);self.page=page;self.expanded=set();self.pairs={}
        from datetime import date
        self.today=date.today().isoformat()
        self.setShowGrid(False);self.setFrameShape(self.Shape.NoFrame)
        self.setMouseTracking(True);self.horizontalHeader().hide();self.verticalHeader().hide()
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        for i in (0,2,3):self.setColumnHidden(i,True)
        self.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.verticalHeader().setDefaultSectionSize(125);self.setItemDelegateForColumn(1,CardDelegate(self))
    def caption(self,title):
        from ui_locale import render
        lang=getattr(getattr(QApplication.instance(),'manggo_chrome',None),'language','zh')
        return render(title,lang)
    def dispatch(self,key,row):
        if row<0:return
        self.selectRow(row)
        if key=='open':self.page.open_record(row)
        elif key=='copy':
            result=self.item(row,2).text() or self.item(row,1).text()
            if result:QApplication.clipboard().setText(result)
            elif image:=self.page.store.image(self.item(row,0).data(Qt.ItemDataRole.UserRole)):
                from PyQt6.QtGui import QImage
                QApplication.clipboard().setImage(QImage.fromData(image))
        elif key=='delete':self.page.delete()
        elif key=='expand':
            rid=self.item(row,0).data(Qt.ItemDataRole.UserRole)
            if rid in self.expanded:self.expanded.remove(rid)
            else:self.expanded.add(rid)
            self.measure(row)
    def measure(self,row):
        rid=self.item(row,0).data(Qt.ItemDataRole.UserRole);height=125
        if rid in self.expanded:
            width=max(50,self.viewport().width()-75)
            height=max(height,77+sum(self.fontMetrics().boundingRect(QRect(0,0,width,100000),int(Qt.TextFlag.TextWordWrap),self.item(row,i).text()).height()+30 for i in (1,2) if self.item(row,i).text()))
        self.setRowHeight(row,height);self.viewport().update()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,"expanded",None):
            for row in range(self.rowCount()):
                entry=self.item(row,0)
                if entry and entry.data(Qt.ItemDataRole.UserRole) in self.expanded:self.measure(row)
    def action_at(self,pos):
        index=self.indexAt(pos)
        if not index.isValid():return None,-1
        rect=self.visualRect(index)
        return next(((key,index.row()) for i,(key,_,_) in enumerate(ACTIONS) if action_rect(rect,i).contains(pos)),(None,index.row()))
    def mouseReleaseEvent(self,event):
        key,row=self.action_at(event.position().toPoint());super().mouseReleaseEvent(event)
        if key and event.button()==Qt.MouseButton.LeftButton:self.dispatch(key,row)
    def mouseDoubleClickEvent(self,event):
        key,row=self.action_at(event.position().toPoint())
        if not key and row>=0:self.dispatch('open',row)
        else:super().mouseDoubleClickEvent(event)
    def mouseMoveEvent(self,event):
        key,row=self.action_at(event.position().toPoint())
        if key:
            title=next(title for k,title,_ in ACTIONS if k==key)
            QToolTip.showText(event.globalPosition().toPoint(),self.caption(title),self)
        super().mouseMoveEvent(event)
    def keyPressEvent(self,event):
        action='copy' if event.matches(QKeySequence.StandardKey.Copy) else {Qt.Key.Key_Delete:'delete',Qt.Key.Key_Return:'open',Qt.Key.Key_Enter:'open',Qt.Key.Key_Space:'expand'}.get(event.key())
        if action and self.currentRow()>=0:self.dispatch(action,self.currentRow());event.accept();return
        super().keyPressEvent(event)
    def contextMenuEvent(self,event):
        row=self.indexAt(event.pos()).row()
        if row<0:row=self.currentRow()
        if row<0:return
        menu=QMenu(self)
        for key,title,_ in ACTIONS:menu.addAction(self.caption(title),lambda checked=False,k=key:self.dispatch(k,row))
        menu.exec(event.globalPos())
