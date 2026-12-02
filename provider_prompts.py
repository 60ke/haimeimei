"""Role-aware prompt editing and mapping to three public message APIs."""
import re
from PyQt6.QtWidgets import (QComboBox,QWidget,QHBoxLayout,QLabel,QPlainTextEdit,
    QPushButton,QTableWidget,QVBoxLayout)
ROLES=('system','user','assistant')

def validate(rows):
    if not isinstance(rows,list) or len(rows)>32:raise ValueError('提示消息最多 32 条')
    for row in rows:
        if (not isinstance(row,dict) or set(row)!={'role','content'} or row['role'] not in ROLES
                or type(row['content']) is not str or len(row['content'])>16384 or not row['content'].strip()):
            raise ValueError('每条提示消息需要有效角色和内容')
    return rows

class PromptEditor(QWidget):
    def __init__(self,rows,parent=None):
        super().__init__(parent)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.table=QTableWidget(0,2);self.table.setHorizontalHeaderLabels(['角色','消息内容'])
        self.table.horizontalHeader().setStretchLastSection(True);layout.addWidget(self.table)
        for row in rows:self.append(row)
        row=QHBoxLayout();layout.addLayout(row)
        for label,fn in [('添加消息',lambda:self.append({'role':'user','content':''})),('删除',self.remove),('上移',lambda:self.move(-1)),('下移',lambda:self.move(1))]:
            b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b)
        self.status=QLabel('支持 {text}、{source_language}、{target_language}、{recognition_language} 等变量。');layout.addWidget(self.status)
    def append(self,row):
        i=self.table.rowCount();self.table.insertRow(i)
        role=QComboBox();role.addItems(ROLES);role.setCurrentText(row['role'])
        content=QPlainTextEdit(row['content'])
        self.table.setCellWidget(i,0,role);self.table.setCellWidget(i,1,content);self.table.setRowHeight(i,70);self.table.setCurrentCell(i,0)
    def remove(self):
        index=self.table.currentRow()
        if index>=0:self.table.removeRow(index)
    def values(self):
        return [{'role':self.table.cellWidget(i,0).currentText(),'content':self.table.cellWidget(i,1).toPlainText()} for i in range(self.table.rowCount())]
    def move(self,delta):
        src=self.table.currentRow();dest=src+delta;rows=self.values()
        if src<0 or dest<0 or dest>=len(rows):return
        rows[src],rows[dest]=rows[dest],rows[src];self.table.setRowCount(0)
        for row in rows:self.append(row)
        self.table.setCurrentCell(dest,0)
def apply(kind,data,rows,variables,image=None):
    if not rows:return
    # Single-pass substitution leaves braces inside the input text untouched.
    pattern=re.compile(r'\{('+'|'.join(variables)+r')\}')
    messages=[{'role':m['role'],'content':pattern.sub(lambda v:variables[v[1]],m['content'])} for m in rows]
    if not any(m['role']=='user' for m in messages):messages.append({'role':'user','content':variables.get('text','')})
    user=max(i for i,m in enumerate(messages) if m['role']=='user')
    if kind=='openai':
        if image:
            txt=messages[user]['content']
            messages[user]['content']=[{'type':'text','text':txt},{'type':'image_url','image_url':{'url':'data:image/png;base64,'+image}}]
        data['messages']=messages
        return
    system='\n\n'.join(m['content'] for m in messages if m['role']=='system')
    if kind=='anthropic':
        if image:
            txt=messages[user]['content']
            messages[user]['content']=[{'type':'text','text':txt},{'type':'image','source':{'type':'base64','media_type':'image/png','data':image}}]
        data['system']=system
        data['messages']=[m for m in messages if m['role']!='system']
    elif kind=='gemini':
        data['systemInstruction']={'parts':[{'text':system}]}
        data['contents']=[]
        for i,m in enumerate(messages):
            if m['role']=='system':continue
            parts=[{'text':m['content']}]
            if image and i==user:parts.append({'inlineData':{'mimeType':'image/png','data':image}})
            data['contents'].append({'role':'model' if m['role']=='assistant' else 'user','parts':parts})
