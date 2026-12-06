package com.k8trainer.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.net.http.SslError;
import android.provider.Settings;
import android.util.Log;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;

/**
 * K8 听说训练机：全屏 WebView，自带麦克风授权，开机自启。
 * 独立版：训练机自己内置服务器（TrainerServer，127.0.0.1:8766），题库/音频/识别全在本机，不依赖电脑。
 */
public class MainActivity extends Activity {
    static final String DEFAULT_URL = "http://127.0.0.1:" + TrainerServer.PORT + "/";
    static final String URL_FILE = "/sdcard/k8_trainer_url.txt";   // 调试用：写了别的地址就加载别的
    private static final int REQ_PERM = 1;

    private static TrainerServer server;   // 进程内唯一，Activity 重建也不重启

    private WebView web;
    private String homeUrl = DEFAULT_URL;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        homeUrl = resolveUrl();
        startServer();
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setLoadWithOverviewMode(true);
        web.setKeepScreenOn(true);
        web.setBackgroundColor(0xFFF2F4F8);

        // 页面要录音：直接放行（本机专用，页面是我们自己的）
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        try { request.grant(request.getResources()); } catch (Exception ignored) {}
                    }
                });
            }
        });
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                handler.proceed();   // 代理是自签证书
            }
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url == null) return false;
                String u = url.toLowerCase();
                if (!u.startsWith("http://") && !u.startsWith("https://")) return true;   // 唤起百度App 之类的链接：吞掉
                if (urlAllowed(url)) return false;        // 本机页面 + 查一查放行的站点：在本窗口打开
                blockExternal(view, false);
                return true;
            }
            @Override
            public void doUpdateVisitedHistory(WebView view, String url, boolean isReload) {
                // 百度站内的跳转链接（…/link?url=…）会 302 到别的网站，要到这一步才看得到真正要去的地方
                if (!urlAllowed(url)) blockExternal(view, true);
            }
            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) showOffline();
            }
            @SuppressWarnings("deprecation")
            @Override
            public void onReceivedError(WebView view, int code, String desc, String url) {
                showOffline();
            }
        });
        // 页面里可调用：K8.goHome() 重新加载；K8.openApp('ienglish') 打开 iEnglish 原系统；K8.getBrightness()/K8.setBrightness(n) 亮度
        web.addJavascriptInterface(new Object() {
            @android.webkit.JavascriptInterface
            public void goHome() {
                runOnUiThread(new Runnable() { @Override public void run() { web.loadUrl(homeUrl); } });
            }
            @android.webkit.JavascriptInterface
            public void openApp(String name) {
                try {
                    if (!"ienglish".equals(name)) return;
                    Intent i = new Intent().setClassName("com.ReadApp.client", "com.readapp.newreadappeng.AppActivity");
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                } catch (Exception ignored) {}
            }
            @android.webkit.JavascriptInterface
            public int getBrightness() {
                return Settings.System.getInt(getContentResolver(), Settings.System.SCREEN_BRIGHTNESS, 120);
            }
            /** 调系统亮度（10~255）。优先走系统设置接口（需要 WRITE_SETTINGS，装机后用 appops 放行），不行再借 root 权限写。 */
            @android.webkit.JavascriptInterface
            public String setBrightness(int v) {
                if (v < 10) v = 10;
                if (v > 255) v = 255;
                final int val = v;
                try { Settings.System.putInt(getContentResolver(), Settings.System.SCREEN_BRIGHTNESS_MODE, 0); } catch (Exception ignored) {}
                boolean ok = false;
                try { ok = Settings.System.putInt(getContentResolver(), Settings.System.SCREEN_BRIGHTNESS, val); } catch (Exception ignored) {}
                if (ok) return "ok";
                try {
                    Process p = Runtime.getRuntime().exec(new String[]{"/system/bin/su", "-c", "settings put system screen_brightness_mode 0; settings put system screen_brightness " + val});
                    if (p.waitFor() == 0) return "ok";
                } catch (Exception ignored) {}
                return "fail";
            }
        }, "K8");
        setContentView(web);
        WebView.setWebContentsDebuggingEnabled(true);   // 电脑上 chrome://inspect 可看页面 console（排查用）
        // 全屏窗口弹软键盘时系统不会缩窗口；WebView 自己扣输入法高度又扣得不准（输入框被键盘盖住）。
        // 这里不让它自己扣，改由 fitKeyboard 按真实可见高度把 WebView 缩到键盘上方。
        web.setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener() {
            @Override public android.view.WindowInsets onApplyWindowInsets(View v, android.view.WindowInsets insets) {
                lastInsetBottom = insets.getSystemWindowInsetBottom();
                if (lastInsetBottom > 150 || lastInsetBottom == 0) Log.e("K8", "insets bottom=" + lastInsetBottom);
                return insets.consumeSystemWindowInsets();
            }
        });
        immersive();
        ensureMicPermission();
        web.post(fitKeyboard);
        web.loadUrl(homeUrl);
    }

    private final android.graphics.Rect vf = new android.graphics.Rect();
    private volatile int lastInsetBottom = 0;
    private int lastFull = -1, navPolls = 0;
    private boolean wasIme = false;

    /** 每 300ms 看一眼：键盘弹出来就把 WebView 缩到键盘上方，收起就恢复全屏；
     *  导航栏露出来时（键盘收起后它常常赖着不走，会盖住页面底部 64px）也把 WebView 缩到它上方。 */
    private final Runnable fitKeyboard = new Runnable() { @Override public void run() {
        WebView w = web;
        if (w == null || isFinishing()) return;
        try {
            getWindow().getDecorView().getWindowVisibleDisplayFrame(vf);
            int visible = vf.height();
            int full = w.getRootView().getHeight();
            boolean ime = lastInsetBottom > 150 || (full - visible) > 150;
            int nav = full - visible;
            if (!ime && nav >= 40 && nav <= 120) navPolls++; else navPolls = 0;   // 导航栏连续两次露着才算，避免闪一下就跳
            int target = ime ? Math.min(visible, full - lastInsetBottom) : (navPolls >= 2 ? visible : full);
            if (target < 200) target = full;
            if ((lastFull != full || target != w.getHeight()) && target > 0) {
                lastFull = full;
                Log.e("K8", "keyboard fit: visible=" + visible + " insetBottom=" + lastInsetBottom + " full=" + full + " -> " + target);
                android.view.ViewGroup.LayoutParams lp = w.getLayoutParams();
                lp.height = target;
                w.setLayoutParams(lp);
            }
            if (!ime && (wasIme || navPolls == 2)) immersive();   // 键盘刚收起 / 导航栏赖着不走时再催一次，让系统把它收回去
            wasIme = ime;
        } catch (Exception ignored) {}
        w.postDelayed(this, 300);
    }};

    /** 启动内置服务器（只启一次）；读 assets/k8_config.json 里的 GLM 配置（没有就只用本地评分）。 */
    private void startServer() {
        if (server == null) {
            synchronized (MainActivity.class) {
                if (server == null) {
                    try {
                        java.io.InputStream in = getAssets().open("k8_config.json");
                        java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                        byte[] buf = new byte[4096];
                        int r;
                        while ((r = in.read(buf)) > 0) bo.write(buf, 0, r);
                        in.close();
                        org.json.JSONObject c = new org.json.JSONObject(new String(bo.toByteArray(), "UTF-8"));
                        Llm.key = c.optString("glm_key", "");
                        Llm.model = c.optString("glm_model", Llm.model);
                        Llm.url = c.optString("glm_url", Llm.url);
                         Llm.dashscopeKey = c.optString("dashscope_key", "");
                         Llm.asrUrl = c.optString("asr_url", "");
                         Llm.asrModel = c.optString("asr_model", "");
                        // AI 学习助手：免费模型 / 套餐模型 / 语音合成（不写就用默认值）
                        Llm.chatFreeUrl = c.optString("chat_free_url", Llm.chatFreeUrl);
                        Llm.chatFreeModel = c.optString("chat_free_model", Llm.chatFreeModel);
                        Llm.ttsUrl = c.optString("tts_url", Llm.ttsUrl);
                        Llm.ttsVoice = c.optString("tts_voice", Llm.ttsVoice);
                    } catch (Exception ignored) {}
                    server = new TrainerServer(getApplicationContext());
                    server.start();
                }
            }
        }
    }

    private String resolveUrl() {
        try {
            if (getIntent() != null && getIntent().getStringExtra("url") != null) {
                return getIntent().getStringExtra("url");
            }
            File f = new File(URL_FILE);
            if (f.exists()) {
                BufferedReader r = new BufferedReader(new FileReader(f));
                String line = r.readLine();
                r.close();
                if (line != null && line.trim().startsWith("http")) return line.trim();
            }
        } catch (Exception ignored) {}
        return DEFAULT_URL;
    }

    /** 「查一查」「百度地图」放行的百度站点：搜索、百科、知道、经验、汉语、地图。贴吧、百家号、视频、图片等不开。 */
    static final String[] LOOKUP_HOSTS = {
        "www.baidu.com", "m.baidu.com",            // 百度搜索（结果里的 /link?url= 跳转也在这）
        "baike.baidu.com", "wapbaike.baidu.com",    // 百科
        "zhidao.baidu.com", "jingyan.baidu.com",    // 知道、经验
        "hanyu.baidu.com", "dict.baidu.com",        // 百度汉语
        "map.baidu.com", "api.map.baidu.com", "maps.baidu.com",   // 百度地图
    };

    /** 只开上面的百度站点；本机页面永远放行。给孩子用的训练机，别的网站一律拦下。 */
    static boolean urlAllowed(String url) {
        if (url == null) return true;
        String u = url.toLowerCase();
        if (u.startsWith("http://127.0.0.1:") || u.startsWith("about:") || u.startsWith("data:")) return true;
        if (!u.startsWith("http://") && !u.startsWith("https://")) return true;
        String host;
        String path;
        try { java.net.URI uri = new java.net.URI(url); host = uri.getHost(); path = uri.getPath(); } catch (Exception e) { return false; }
        if (host == null) return false;
        host = host.toLowerCase();
        if (path == null) path = "";
        if (host.equals("map.baidu.com") && path.startsWith("/zt/client")) return false;   // 百度地图"免费安装 App"的下载页
        for (String h : LOOKUP_HOSTS) if (h.equals(host)) return true;
        return false;
    }

    /** 拦下不在开放范围的网站：退回上一页并提示；没地方退就回首页 */
    private void blockExternal(final WebView view, final boolean goBack) {
        runOnUiThread(new Runnable() { @Override public void run() {
            try { view.stopLoading(); } catch (Exception ignored) {}
            if (goBack) {
                if (view.canGoBack()) view.goBack(); else view.loadUrl(homeUrl);
            }
            android.widget.Toast.makeText(MainActivity.this, "训练机只开放查一查和百度地图，这个网页打不开", android.widget.Toast.LENGTH_SHORT).show();
        }});
    }

    private void showOffline() {
        final String html = "<html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
            + "<body style='font-family:sans-serif;text-align:center;padding-top:30%;color:#333;background:#F2F4F8'>"
            + "<h2>页面没打开</h2><p>可能是网络不好，或者训练机服务没启动。</p>"
            + "<p>点下面的按钮重试；还不行就重启学习机。</p>"
            + "<button onclick='K8.goHome()' style='font-size:22px;padding:14px 36px;border:0;border-radius:10px;background:#2D6CDF;color:#fff'>重试</button>"
            + "</body></html>";
        runOnUiThread(new Runnable() { @Override public void run() { web.loadDataWithBaseURL(null, html, "text/html", "utf-8", null); } });
    }

    private void immersive() {
        View v = getWindow().getDecorView();
        v.setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) immersive();
    }

    private void ensureMicPermission() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_PERM);
        }
    }

    @Override
    public void onBackPressed() {
        // 训练机专用：返回键只在网页内部后退，不退出（训练机自己就是桌面，按 HOME 键也回到这里）
        if (web.canGoBack()) web.goBack();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent != null && intent.getStringExtra("url") != null) {
            homeUrl = intent.getStringExtra("url");
            web.loadUrl(homeUrl);
        }
    }
}
