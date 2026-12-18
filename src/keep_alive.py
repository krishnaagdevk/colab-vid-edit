"""Colab Keep-Alive utilities: Python background thread + JS toolbar clicker / bookmarklet."""
import threading
import time

JS_KEEP_ALIVE = r"""(function() {
    'use strict';
    if (window.__colabKeepAliveActive) return;
    window.__colabKeepAliveActive = true;
    setInterval(() => {
        const connectBtn = document.querySelector("#top-toolbar > colab-connect-button")
            ?.shadowRoot?.querySelector("#connect");
        if (connectBtn) {
            console.log("Colab Keep-Alive: Clicking connect button");
            connectBtn.click();
        }
    }, 60000); // Runs every 60 seconds
    console.log("Colab Keep-Alive: Started (60s interval)");
})();"""

BOOKMARKLET = "javascript:" + " ".join(line.strip() for line in JS_KEEP_ALIVE.splitlines())

_stop_event = threading.Event()
_thread = None


def start_python_keep_alive(interval: int = 60):
    """Start a daemon thread that keeps the Colab Python kernel active during long renders."""
    global _thread
    if _thread is not None and _thread.is_alive():
        return _thread
    _stop_event.clear()

    def _loop():
        tick = 0
        while not _stop_event.wait(interval):
            tick += 1
            # Lightweight kernel heartbeat (stdout flush + memory/time touch)
            _ = time.time()
            if tick % 5 == 0:
                print(f"[Keep-Alive] Python runtime active ({tick * interval // 60}m elapsed)", flush=True)

    _thread = threading.Thread(target=_loop, daemon=True, name="colab-keep-alive")
    _thread.start()
    return _thread


def stop_python_keep_alive():
    """Stop the Python keep-alive thread."""
    _stop_event.set()


def inject_colab_js():
    """Inject the JS keep-alive snippet into the current Colab notebook output (when IPython is present)."""
    try:
        from IPython.display import Javascript, display
        display(Javascript(JS_KEEP_ALIVE))
        return True
    except Exception:
        return False
