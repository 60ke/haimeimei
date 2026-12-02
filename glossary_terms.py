"""A term may be scoped to a language direction. Two-column files apply to all directions."""
import csv
from pathlib import Path
from languages import CODES
from PyQt6.QtCore import Qt, QSignalBlocker
from PyQt6.QtWidgets import (QCheckBox,QComboBox,QDialog,QDialogButtonBox,QFileDialog,QFormLayout,
                             QLineEdit,QMessageBox,QTableWidgetItem)
from languages import LANGUAGES

HEADER=['原词','译词','源语言','目标语言','启用']

def read_rows(rows):
    entries={}
    for number,row in enumerate(rows,1):
        if number==1 and row in (HEADER,HEADER[:2]):continue
        if len(row)==2:row=[*row,'*','*','1']
        if len(row)!=5:raise ValueError(f'第 {number} 行字段数量有误')
        word,value,src,dst,flag=row
        if not word.strip() or not value.strip() or any(ch in word+value for ch in '\t\n\r'):
            raise ValueError(f'第 {number} 行术语无效')
        if src not in CODES|{'*'} or dst not in CODES|{'*'} or flag not in ('0','1'):
            raise ValueError(f'第 {number} 行语言或启用状态无效')
        entries[(word,src,dst)]=(value,flag=='1')
    return entries

def serialize(entries):
    for (word,src,dst),(value,on) in entries.items():
        yield [word,value,src,dst,str(int(on))]

def load(folder):
    path=Path(folder)/'glossary.tsv'
    return read_rows(line.split('\t') for line in path.read_text().splitlines()) if path.is_file() else {}

def matching(folder,source,target):
    entries=load(folder)
    result={}
    for src,dst in [('*','*'),('*',target),(source,'*'),(source,target)]:
        for (word,src_tag,dst_tag),(value,enabled) in entries.items():
            if enabled and (src_tag,dst_tag)==(src,dst):result[word]=value
    return result

class GlossaryEditor:
    def load_terms(self):
        self.glossary=load(self.directory)
        self.refresh_table()

    def refresh_table(self):
        with QSignalBlocker(self.terms):
            filtered=self.term_search.text().casefold().strip()
            rows=[entry for entry in serialize(self.glossary) if not filtered or any(filtered in v.casefold() for v in entry[:4])]
            self.term_page=max(0,min(self.term_page,max(0,(len(rows)-1)//50)))
            visible=rows[self.term_page*50:(self.term_page+1)*50]
            self.term_pager.setVisible(len(rows)>50)
            self.terms.setRowCount(len(visible))
            for row,fields in enumerate(visible):
                for col,value in enumerate(fields):
                    item=QTableWidgetItem(value if col<4 else '')
                    item.setData(Qt.ItemDataRole.UserRole,(fields[0],fields[2],fields[3]))
                    if col==4:item.setCheckState(Qt.CheckState.Checked if value=='1' else Qt.CheckState.Unchecked)
                    self.terms.setItem(row,col,item)
                from PyQt6.QtWidgets import QToolButton
                edit=QToolButton();edit.setText('✎');edit.setAccessibleName('编辑术语 '+fields[0])
                edit.clicked.connect(lambda _,r=row:self.edit_term(r))
                self.terms.setCellWidget(row,5,edit)

    def store_terms(self,values):
        if len(values)>5000:raise ValueError("术语库最多可保存 5000 条术语")
        rows=list(serialize(values));read_rows(rows)
        self.save_file("glossary.tsv",''.join('\t'.join(row)+'\n' for row in rows))
        self.glossary=values
        self.refresh_table()

    def toggle_term(self,item):
        if item.column()==4:
            key=tuple(item.data(Qt.ItemDataRole.UserRole))
            values=self.glossary.copy()
            values[key]=(values[key][0],item.checkState()==Qt.CheckState.Checked)
            self.store_terms(values)

    def edit_current(self):
        row=self.terms.currentRow()
        if row>=0:self.edit_term(row)

    def edit_term(self,row):
        old=tuple(self.terms.item(row,0).data(Qt.ItemDataRole.UserRole)) if row>=0 else None
        dialog=QDialog(self);dialog.setWindowTitle("编辑术语" if old else "添加术语")
        form=QFormLayout(dialog);source=QLineEdit(old[0] if old else "");target=QLineEdit(self.glossary[old][0] if old else "")
        form.addRow("原词",source);form.addRow("译词",target)
        def language(label,selected):
            combo=QComboBox()
            for name,tag in [('所有语言','*'),*LANGUAGES[1:]]:combo.addItem(name,tag)
            combo.setCurrentIndex(combo.findData(selected));form.addRow(label,combo)
            return combo
        left=language('源语言',old[1] if old else '*')
        right=language('目标语言',old[2] if old else '*')
        enabled=QCheckBox('启用');enabled.setChecked(self.glossary[old][1] if old else True);form.addRow(enabled)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        form.addRow(buttons);buttons.rejected.connect(dialog.reject)
        def commit():
            key=(source.text().strip(),left.currentData(),right.currentData());values=self.glossary.copy()
            if old:del values[old]
            if key in values:
                QMessageBox.warning(dialog,"术语库","此方向已有同名术语。");return
            values[key]=(target.text().strip(),enabled.isChecked())
            try:self.store_terms(values)
            except (ValueError,OSError) as exc:
                QMessageBox.warning(dialog,"保存失败",str(exc));return
            dialog.accept()
        buttons.accepted.connect(commit);dialog.exec()

    def delete_current(self):
        keys={tuple(cell.data(Qt.ItemDataRole.UserRole)) for cell in self.terms.selectedItems()}
        if keys and QMessageBox.question(self,'删除术语',f'删除所选的 {len(keys)} 条术语？')==QMessageBox.StandardButton.Yes:
            self.store_terms({k:v for k,v in self.glossary.items() if k not in keys})

    def import_csv(self):
        path,_=QFileDialog.getOpenFileName(self,'导入 CSV','','CSV (*.csv)')
        if path:
            try:
                with open(path,encoding='utf-8-sig',newline='') as f:self.store_terms(read_rows(csv.reader(f)) | self.glossary)
            except (ValueError,OSError,csv.Error) as exc:QMessageBox.warning(self,'导入失败',str(exc))

    def export_csv(self):
        path,_=QFileDialog.getSaveFileName(self,'导出 CSV','术语.csv','CSV (*.csv)')
        if path:
            with open(path,'w',encoding='utf-8-sig',newline='') as f:
                writer=csv.writer(f);writer.writerow(HEADER);writer.writerows(serialize(self.glossary))
