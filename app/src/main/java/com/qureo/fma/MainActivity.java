package com.qureo.fma;

import android.app.Activity;
import android.os.Bundle;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.net.InetSocketAddress;
import java.net.Socket;

public class MainActivity extends Activity {
    private static final int PORT = 5077;
    private static boolean started = false;
    private WebView web;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        web.setWebViewClient(new WebViewClient());
        web.setWebChromeClient(new WebChromeClient());

        if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
        if (!started) {
            started = true;
            final String dir = getFilesDir().getAbsolutePath();
            new Thread(() -> Python.getInstance().getModule("launcher").callAttr("start", dir)).start();
        }
        import os, runpy, traceback, sys, types

PORT = 5077

def start(data_dir):
    os.makedirs(data_dir, exist_ok=True)
    os.chdir(data_dir)

    # وحدة telegram وهمية عشان app.py ما يحاولش يعمل pip install
    fake = types.ModuleType("telegram")
    fake.Update = object
    fake.ext = types.ModuleType("telegram.ext")
    fake.ext.Application = object
    fake.ext.CommandHandler = object
    fake.ext.ContextTypes = object
    sys.modules["telegram"] = fake
    sys.modules["telegram.ext"] = fake.ext

    import flask
    _orig = flask.Flask.run

    def _run(self, *a, **kw):
        kw.pop("host", None)
        kw.pop("port", None)
        kw.update(host="127.0.0.1", port=PORT, debug=False,
                  use_reloader=False, threaded=True)
        return _or…
if _name_ == '_main_':
    threading.Thread(target=run_telegram_bot, daemon=True).start()
    app.run(host='0.0.0.0', port=8080, debug=False, use_reloader=False)
if _name_ == '_main_':
    app.run(host='127.0.0.1', port=5077, debug=False, use_reloader=False, threaded=True)
try:
    from telegram import Update
    from telegram.ext import Application, CommandHandler, ContextTypes
except ImportError:
    Update = object
    Application = object
    CommandHandler = object
    ContextTypes = object
new Thread(() -> {
    for (int i = 0; i < 120; i++) {
        try (Socket k = new Socket()) {
            k.connect(new InetSocketAddress("127.0.0.1", PORT), 300);
            runOnUiThread(() -> web.loadUrl("http://127.0.0.1:" + PORT + "/"));
            return;
        } catch (Exception e) {
            try { Thread.sleep(500); } catch (InterruptedException ignored) {}
        }
    }
    runOnUiThread(() -> web.loadData(
        "<html><body style='background:#111;color:#fff;font-family:sans-serif;padding:20px'>" +
        "<h2>السيرفر لم يبدأ</h2><p>افتح Logcat وشوف الأخطاء.</p></body></html>",
        "text/html", "UTF-8"));
}).start();
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }
}
