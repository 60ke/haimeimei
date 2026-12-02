// A Wayland client cannot place a top-level tool window at the global pointer.
workspace.windowAdded.connect(function (win) {
    if (String(win.caption) !== "Manggo Replica · 划词助手" ||
        String(win.resourceClass) !== "manggo-replica") return;
    function place() {
        var p=workspace.cursorPos;
        var output=workspace.activeScreen;
        for (const candidate of workspace.screens) {
            const r=candidate.geometry;
            if (p.x>=r.x && p.x<r.x+r.width && p.y>=r.y && p.y<r.y+r.height) {
                output=candidate;
                break;
            }
        }
        var area=workspace.clientArea(KWin.MaximizeArea,output,workspace.currentDesktop);
        var g=win.frameGeometry;
        if (!g.width || !g.height) return;
        const left=Math.max(area.x,Math.min(p.x+(OFFSET_X),area.x+area.width-g.width));
        const top=Math.max(area.y,Math.min(p.y+(OFFSET_Y),area.y+area.height-g.height));
        win.frameGeometry={x:left,y:top,width:g.width,height:g.height};
    }
    place();
});
