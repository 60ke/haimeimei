"""Navigate original English 1.3.11 service dialogs on an isolated X11 reference session.
The reference Settings window must be open; selecting System OCR can add it to that test profile.
"""
import argparse,ctypes as C,json,re,subprocess,sys,time
from pathlib import Path
import gi
gi.require_version('Atspi','2.0')
from gi.repository import Atspi
from PyQt6.QtWidgets import QApplication
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('page',choices=(8,9,10),type=int)
parser.add_argument('destination',type=Path)
args=parser.parse_args()
args.destination.mkdir(parents=True,exist_ok=True)
app=QApplication([])
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.compare_settings import walk,PAGES,ROOT
original=next(a for a in Atspi.get_desktop(0) if a.get_name()=='com.pylogmon.Manggo')
frames=list(original)
print('Frames',[(x.get_role_name(),x.get_name()) for x in frames],flush=True)
frame=next(x for x in frames if '设置' in x.get_name() or 'Settings' in x.get_name())
nav=max((n for n in walk(frame) if n.get_role_name()=='landmark'),key=lambda n:sum(c.get_role_name()=='link' for c in walk(n)))
for node in list(walk(nav)):
    if node.get_role_name() in ('button','toggle button') and node.get_name() and node.get_name().lower() not in ('general','about'):
        print('navigation group',node.get_name(),flush=True)
        node.do_action(0)
        time.sleep(.12)
links=[c for c in walk(nav) if c.get_role_name()=='link']
print("links",[(n.get_name()) for n in links],flush=True)
assert len(links)==len(PAGES)
tree=subprocess.check_output(['xwininfo','-root','-tree'],text=True)
wid=int(re.search(r'(0x[0-9a-f]+) "(?:设置|Settings)[^"]*"[^\n]*com.pylogmon.Manggo',tree)[1],16)
lib=C.CDLL('libX11.so.6');lib.XOpenDisplay.restype=C.c_void_p
display=C.c_void_p(lib.XOpenDisplay(None))
lib.XRaiseWindow(display,wid);lib.XSync(display,False)
idx=args.page
links[idx].do_action(0);time.sleep(.45)
names={8:"Add Translation Service",9:"Add OCR Service",10:"Add Speech Service",11:"Add Wordbook Service"}
buttons=[n for n in walk(frame) if n.get_role_name()=="button"]
print("Page controls",idx,[n.get_name() for n in buttons],flush=True)
add=next(n for n in buttons if n.get_name()==names[idx])
assert add.do_action(0);time.sleep(.3)
items=[n.get_name() for n in walk(frame) if n.get_role_name() in ('button','option','list item') and n.get_name() not in ('Cancel','Minimize','Maximize','Close')]
out=[]
for i,title in enumerate(items):
    sel=next((n for n in walk(frame) if n.get_name()==title and n.get_role_name() in ('button','option','list item')),None)
    if sel is None:break
    sel.do_action(0)
    for _ in range(20):
        time.sleep(.08)
        current=list(walk(frame))
        if any(n.get_name() in ('Service name','Timeout (ms)','License required') for n in current):break
    controls=[(n.get_role_name(),n.get_name()) for n in walk(frame) if n.get_name() and n.get_role_name() in
              ('entry','text','label','button','heading','switch','check box','spin button','combo box','toggle button')]
    out.append(dict(name=title,controls=controls))
    print('FORM',i,title,controls[:12],flush=True)
    app.primaryScreen().grabWindow(wid).save(str(args.destination/f'{idx}-{i}.png'))
    if any(role=='label' and title=='Choose a service' for role,title in controls):continue
    cancel=next((n for n in walk(frame) if n.get_role_name()=='button' and n.get_name()=='Back'),None)
    if not cancel:cancel=next((n for n in walk(frame) if n.get_role_name()=='button' and n.get_name()=='Cancel'),None)
    if cancel:cancel.do_action(0);time.sleep(.20)
    add=next((n for n in walk(frame) if n.get_role_name()=='button' and n.get_name()==names[idx]),None)
    if add:add.do_action(0);time.sleep(.16)
(ROOT/'evidence'/f'provider-forms-{idx}.json').write_text(json.dumps(out,ensure_ascii=False,indent=1))
