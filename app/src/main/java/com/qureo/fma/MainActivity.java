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
