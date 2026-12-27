"""Loaded into Komikku by session.sh (as sitecustomize), for sites it can only read through a hidden browser page, like MangaFire.
Komikku 51.8 loads the whole site again for every chapter, and waits for a page title that the site itself may overwrite. Then
nothing opens or downloads any more until Komikku is restarted. This asks the page for its answer directly, keeps the page
for the next chapter, tries again when it fails, and gives slow pictures more time. It also makes Komikku open faster."""
import gc, importlib.util, os, sys, threading, time, types

TRY, KEEP = 60, 180  # seconds: for one try, and how long an unused page stays in memory
one_at_a_time = threading.Lock()
kept = dict(uri=None, used=0)


def patch_webview(module):
    from gi.repository import Gio, GLib, WebKit
    import requests

    def once(code, uri, resolved):
        """One try. A thread calls it; everything with the page happens in the main loop."""
        page = Gio.Application.get_default().window.webview
        view, done, now = page.webkit_webview, threading.Event(), dict(step="wait", busy=False, answer=None, error="too slow", at=0)
        end = time.monotonic() + TRY

        def loaded(_view, event):
            if view.get_uri() == uri and event in (WebKit.LoadEvent.COMMITTED, WebKit.LoadEvent.FINISHED):
                now["step"] = "ask" if event == WebKit.LoadEvent.FINISHED or resolved and now["step"] == "load" else now["step"]

        def failed(_view, _event, _uri, error):
            now.update(step="end", error=error.message)

        def run(script, then):
            def finished(_view, result):
                now["busy"] = False
                try:
                    value = view.evaluate_javascript_finish(result)
                    then(value.to_string() if value.is_string() else None)
                except GLib.Error:
                    then(None)
            now["busy"] = True
            view.evaluate_javascript(script, -1, None, None, None, finished)

        def asked(value):
            if value == "yes":
                now.update(step="answer", at=time.monotonic())

        def answered(value):
            if value is None:
                if resolved and time.monotonic() - now["at"] > 20:
                    now["step"] = "ask"
                return
            if resolved and '"results"' not in value[:20]:  # the site's own scripts weren't there yet
                now.update(step="ask", error=value[:200])
                return
            now.update(step="end", answer=value)

        def tick():
            if now["step"] == "end" or time.monotonic() > end:
                page.disconnect_all_signals()
                kept.update(uri=uri if now["answer"] is not None else None, used=time.monotonic())
                if now["step"] != "wait":  # it was ours
                    page.exited, page.lock = True, False
                    page.pop_challenger()
                done.set()
                return False
            if now["step"] == "wait" and not page.lock and page.exited:
                if kept["uri"] == uri and view.get_uri() == uri and not view.is_loading():
                    page.lock, page.exited, page.exited_auto, page.challenger = True, False, False, None
                    now["step"] = "ask"
                else:
                    kept["uri"] = None
                    page.load_page(uri=uri, auto_load_images=False)
                    page.connect_webview_signal("load-changed", loaded)
                    page.connect_webview_signal("load-failed", failed)
                    now["step"] = "load"
            elif now["step"] == "ask" and not now["busy"]:
                if resolved:
                    run("(() => { if (document.readyState === 'loading') return 'no'; window.result = undefined; %s; return 'yes'; })()" % code.strip().rstrip(";"), asked)
                else:
                    run(code, answered)
            elif now["step"] == "answer" and not now["busy"]:
                run("window.result", answered)
            return True

        def forget():
            """Frees the memory of a page nobody uses any more."""
            if kept["uri"] and time.monotonic() - kept["used"] > KEEP - 1 and not page.lock:
                kept["uri"] = None
                view.load_uri("about:blank")
            return False

        GLib.timeout_add(250, tick)
        done.wait()
        GLib.timeout_add_seconds(KEEP, forget)
        return now["answer"], now["error"]

    def eval_js(code, uri=None, wait_ready=False, wait_resolved=False):
        with one_at_a_time:
            for _ in range(2):
                answer, error = once(code, uri or "about:blank", wait_resolved)
                if answer is not None:
                    return answer
                print("komikku-fix:", uri, error, file=sys.stderr, flush=True)
        raise requests.exceptions.RequestException()

    module.eval_js = eval_js


def patch_consts(module):
    module.REQUESTS_TIMEOUT = 20


PATCHES = {"komikku.webview": patch_webview, "komikku.consts": patch_consts}


class After:
    """Runs a patch right after its module was loaded. If Komikku changes too much, it simply goes without."""

    @staticmethod
    def find_spec(name, path=None, target=None):
        if name not in PATCHES:
            return None
        patch = PATCHES.pop(name)
        spec = importlib.util.find_spec(name)
        run = spec.loader.exec_module

        def exec_module(module):
            run(module)
            try:
                patch(module)
            except Exception as err:
                print("komikku-fix:", name, err, file=sys.stderr, flush=True)
        spec.loader.exec_module = exec_module
        return spec


def start_faster():
    """Leaves out work that takes a second of every start."""
    gc.set_threshold(50_000)  # nothing that is loaded at the start is garbage
    os.environ.setdefault("PYTHON_KEYRING_BACKEND", "keyring.backends.SecretService.Keyring")  # else it tries all of them first
    # natsort loads all of setuptools for this one class, to look at the version of something that isn't installed
    fake = types.ModuleType("distutils"), types.ModuleType("distutils.version")
    fake[1].StrictVersion = type("StrictVersion", (tuple,), {"__new__": lambda cls, text: tuple.__new__(cls, map(int, text.split(".")))})
    fake[0].version = fake[1]
    sys.modules.update({m.__name__: m for m in fake})


sys.meta_path.insert(0, After)
if sys.version_info >= (3, 12):  # older ones have a real distutils
    start_faster()
