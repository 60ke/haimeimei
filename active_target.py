"""Ask the current KDE compositor for the active window at action time."""
import os
import tempfile
import uuid
from gi.repository import Gio, GLib

def query_workspace(expression):
    name="manggo_focus_"+uuid.uuid4().hex
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    loop=GLib.MainLoop()
    result=[]
    # QJSEngine scripts call D-Bus methods, so export just one string receiver.
    info=Gio.DBusNodeInfo.new_for_xml('<node><interface name="org.local.ManggoTarget"><method name="Report"><arg type="s" direction="in"/></method></interface></node>')
    path="/org/local/"+name
    def report(connection,sender,obj,iface,method,params,invocation):
        result.append(params.unpack()[0])
        invocation.return_value(None)
        loop.quit()
    reg=bus.register_object(path,info.interfaces[0],report,None,None)
    def call(method,args):
        return bus.call_sync("org.kde.KWin","/Scripting","org.kde.kwin.Scripting",method,args,None,Gio.DBusCallFlags.NONE,1500,None)
    with tempfile.NamedTemporaryFile(mode="w",dir=os.environ["XDG_RUNTIME_DIR"],suffix=".js") as f:
        import json
        f.write("callDBus("+",".join(json.dumps(v) for v in [bus.get_unique_name(),path,"org.local.ManggoTarget","Report"])+","+expression+");")
        f.flush()
        timer=0
        try:
            call("loadScript",GLib.Variant("(ss)",(f.name,name)))
            call("start",None)
            timer=GLib.timeout_add(1500,lambda:(loop.quit(),True)[1])
            loop.run()
        finally:
            if timer:GLib.source_remove(timer)
            try:call("unloadScript",GLib.Variant("(s)",(name,)))
            finally:
                bus.unregister_object(reg)
    if not result or not result[0]:raise ValueError("未能确定当前输入窗口")
    return result[0]

def fullscreen():
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    try:
        info = bus.call_sync("org.kde.KWin", "/KWin", "org.kde.KWin", "getWindowInfo",
                             GLib.Variant("(s)", (active_window(),)), None,
                             Gio.DBusCallFlags.NONE, 1500, None).unpack()[0]
        return bool(info.get("fullscreen", False))
    except (GLib.Error, ValueError):
        return False


def active_window():
    return query_workspace("workspace.activeWindow ? String(workspace.activeWindow.internalId) : ''")

def active_application():
    return query_workspace("workspace.activeWindow ? String(workspace.activeWindow.resourceClass) : ''")

def running_applications():
    import json
    values=json.loads(query_workspace("JSON.stringify(workspace.windowList().filter(w=>w.normalWindow).map(w=>String(w.resourceClass)))"))
    return sorted(set(filter(None,values)))
