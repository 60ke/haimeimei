"""The glossary controls share a searchable, paginated table."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView,QHBoxLayout,QHeaderView,QLabel,QLineEdit,QPushButton,
                             QTableWidget,QToolButton,QWidget)
from glossary_terms import HEADER
from settings_style import Card

def populate(settings,layout,cfg):
    card=Card(layout,'术语库')
    settings.check(card,'使用术语库','glossary_enabled',{'glossary_enabled':True,**cfg})
    toolbar=QHBoxLayout()
    search=QLineEdit();search.setPlaceholderText('搜索术语');search.setAccessibleName('搜索术语')
    toolbar.addWidget(search,1)
    for label,fn in [('导入 CSV',settings.import_csv),('导出 CSV',settings.export_csv),('添加术语',lambda:settings.edit_term(-1))]:
        button=QPushButton(label);button.clicked.connect(fn);toolbar.addWidget(button)
    layout.insertSpacing(layout.count()-1,12);layout.insertLayout(layout.count()-1,toolbar)
    settings.terms=QTableWidget(0,6)
    table=settings.terms
    table.setHorizontalHeaderLabels(HEADER+['操作'])
    table.verticalHeader().hide()
    table.setShowGrid(False);table.setAlternatingRowColors(True)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.setMinimumHeight(150)
    table.itemChanged.connect(settings.toggle_term)
    table.doubleClicked.connect(lambda _:settings.edit_current())
    layout.insertWidget(layout.count()-1,table)
    actions=QHBoxLayout();layout.insertLayout(layout.count()-1,actions)
    for label,fn in [('全选当前页术语',table.selectAll),('编辑',settings.edit_current),('删除',settings.delete_current)]:
        b=QPushButton(label);b.clicked.connect(fn);actions.addWidget(b)
    actions.addStretch(1)
    settings.term_page=0;settings.term_search=search
    holder=QWidget();row=QHBoxLayout(holder);row.setContentsMargins(0,0,0,0)
    def turn(delta):
        settings.term_page+=delta;settings.refresh_table()
    for label,delta in [('‹',-1),('›',1)]:
        b=QToolButton();b.setText(label);b.setAccessibleName('上一页' if delta<0 else '下一页')
        b.clicked.connect(lambda _,d=delta:turn(d));row.addWidget(b)
    settings.term_pager=holder;actions.addWidget(holder)
    def update():
        settings.term_page=0;settings.refresh_table()
    search.textChanged.connect(update)
