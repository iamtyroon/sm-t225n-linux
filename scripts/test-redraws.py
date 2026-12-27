# Checks all-cores.c's correction for GTK: after random changes, the screen must equal a full redraw of the same thing.
# On the tablet, inside the session: LD_PRELOAD=/usr/lib/tablet-shell/all-cores.so python3 test-redraws.py 20 5 plain
# (how many, a number to start the dice with, and "plain" for text without shadows). Differences up to 24 of 255 are rounding.
import ctypes; ctypes.CDLL("libgtk4-layer-shell.so.0")
import gi,random,subprocess,hashlib,sys; gi.require_version("Gtk","4.0"); gi.require_version("Gtk4LayerShell","1.0")
from gi.repository import Gtk,GLib,Gdk,Gtk4LayerShell as L
R=random.Random(int(sys.argv[2])); bad=[0]; N=int(sys.argv[1])
def pic(): return subprocess.run(['grim','-t','ppm','-'],capture_output=True).stdout
def act(a):
    w=Gtk.ApplicationWindow(application=a); L.init_for_window(w); L.set_layer(w,L.Layer.OVERLAY); L.set_exclusive_zone(w,-1)
    for e in (L.Edge.TOP,L.Edge.LEFT,L.Edge.RIGHT,L.Edge.BOTTOM): L.set_anchor(w,e,True)
    p=Gtk.CssProvider(); p.load_from_string('window{background:linear-gradient(#222,#a84);} window.x{background:#123;} *{transition:none;animation:none;'+('text-shadow:0 1px 4px #000;' if len(sys.argv)<4 else 'font-family:\"Adwaita Sans\";font-weight:600;font-size:14px;')+'} .r{background:red;}.g{background:alpha(green,.5);}'); Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(),p,900)
    f=Gtk.Fixed(); w.set_child(f); ls=[Gtk.Label(label="0000",css_classes=['g']) for _ in range(40)]
    for l in ls: f.put(l,R.randrange(1200),R.randrange(700)+R.choice((0,.5)))
    w.present(); n=[0]
    def step():
        n[0]+=1
        if n[0]>N: print('wrong pictures:',bad[0],'of',N); a.quit(); return
        def change(k):
            for _ in range(R.randrange(1,4)):
                l=R.choice(ls); q=R.randrange(4)
                if q==0: f.move(l,R.randrange(1200),R.randrange(700))
                elif q==1: l.set_css_classes([R.choice("rg")])
                elif q==2: l.set_label(R.choice(('19:42   Sun Dec 27','19:43   Sun Dec 27','11:11   Sun Dec 27','20:00   Sat Dec 26','Search')))
                else: l.set_visible(not l.get_visible())
            if k: GLib.timeout_add(R.choice((5,20,60)),lambda:change(k-1) and False)
            else: GLib.timeout_add(110,check)
        change(R.randrange(4))
    def check():
        A=pic(); w.queue_draw(); w.add_css_class('x')
        def b():
            w.remove_css_class('x')
            def c():
                B=pic()
                if A!=B:  h=len(A)-1340*800*3; d=[i for i in range(h,len(A)) if A[i]!=B[i]]; px=[(i-h)//3 for i in d]; bad[0]+=max(abs(A[i]-B[i]) for i in d)>24; print('differs bytes',len(d),'by at most',max(abs(A[i]-B[i]) for i in d),'x',min(p%1340 for p in px),max(p%1340 for p in px),'y',min(px)//1340,max(px)//1340,GLib.DateTime.new_now_local().format('%H:%M:%S'),flush=True)
                step()
            GLib.timeout_add(90,lambda:c() and False)
        GLib.timeout_add(90,lambda:b() and False)
    GLib.timeout_add(800,lambda:step() and False)
a=Gtk.Application(application_id="t.rnd"); a.connect("activate",act); a.run([])
