package com.k8trainer.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.net.http.SslError;
import android.provider.Settings;
import android.util.Log;
import android.util.TypedValue;
import android.widget.Button;
import android.widget.FrameLayout;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;

/**
 * K8 听说训练机：全屏 WebView，自带麦克风授权，开机自启。
 * 独立版：训练机自己内置服务器（TrainerServer，127.0.0.1:8766），题库/音频/识别全在本机，不依赖电脑。
 *
 * 两个 WebView：web 永远只放训练机自己的页面（127.0.0.1）；ext 放「查一查 / 百度地图」的百度页面。
 * 分开的原因：百度页面 2.5 MB HTML、一百多个脚本，在这台 1 GB 内存的机器上，从它按返回键要等 ~5 秒（卸载太重），
 * 像是返回键坏了。现在按返回 = 先把 ext 藏起来露出训练机，200ms 后再把它卸掉；左侧还常驻一个"返回"页签。
 */
public class MainActivity extends Activity {
    static final String DEFAULT_URL = "http://127.0.0.1:" + TrainerServer.PORT + "/";
    static final String URL_FILE = "/sdcard/k8_trainer_url.txt";   // 调试用：写了别的地址就加载别的
    private static final int REQ_PERM = 1;

    private static TrainerServer server;   // 进程内唯一，Activity 重建也不重启

    private FrameLayout root;
    private WebView web;
    private WebView ext;            // 外网页面（百度），第一次用到才创建
    private Button tab;             // ext 露出时压在它上面的"返回"页签
    private Runnable extBlank;      // closeExt 延迟清空 ext 用的任务（openExt 时要取消）
    private Runnable extKill;       // closeExt 延迟销毁 ext 用的任务（openExt 时要取消）
    private String homeUrl = DEFAULT_URL;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        homeUrl = resolveUrl();
        startServer();
        root = new FrameLayout(this);
        web = new WebView(this);
        setupSettings(web);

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
                if (isLocal(url)) return false;                     // 本机页面：在本窗口打开
                // 本机页面以外的一律进第二个 WebView（查一查 / 百度地图）：本窗口永远不被百度页面占住
                if (urlAllowed(url)) openExt(url); else blockExternal(web, false);
                return true;
            }
            @Override
            public void doUpdateVisitedHistory(WebView view, String url, boolean isReload) {
                // 百度站内的跳转链接（…/link?url=…）会 302 到别的网站，要到这一步才看得到真正要去的地方
                if (!isLocal(url) && !urlAllowed(url)) blockExternal(web, true);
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
                runOnUiThread(new Runnable() { @Override public void run() { closeExt(); web.loadUrl(homeUrl); } });
            }
            @android.webkit.JavascriptInterface
            public void openApp(String name) {
                if (!"ienglish".equals(name)) return;
                // 开机时不想看见 iEnglish 的登录页：它的"桌面"入口（AppActivity）平时是禁用的（见 hideIenglishHome），
                // 这台 ROM 开机会把排在最前面的"桌面"设成默认桌面。要用原系统时先临时解禁再启动；回到训练机（onResume）再禁回去。
                iengOpening = true;
                iengPending = true;   // 用完后回到训练机时要禁回去
                new Thread(new Runnable() { @Override public void run() {
                    su("pm enable " + IENG_HOME);
                    runOnUiThread(new Runnable() { @Override public void run() {
                        try {
                            Intent i = new Intent().setClassName("com.ReadApp.client", "com.readapp.newreadappeng.AppActivity");
                            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(i);
                        } catch (Exception e) { iengOpening = false; hideIenglishHome(1500, false); }
                    }});
                }}).start();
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
        root.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);   // ext 和"返回"页签在第一次查百度时才加进来，压在 web 上面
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

    /** 两个 WebView 共用的一套设置（本机页面和百度页面一样：开 JS、DOM 存储、允许混合内容、不许缩放） */
    private void setupSettings(WebView v) {
        WebSettings s = v.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setLoadWithOverviewMode(true);
        v.setKeepScreenOn(true);
        v.setBackgroundColor(0xFFF2F4F8);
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
                if (ext != null && ext.getVisibility() == View.VISIBLE) {   // 百度页面露着时它也要躲开键盘（在百度里也要打字）
                    android.view.ViewGroup.LayoutParams elp = ext.getLayoutParams();
                    elp.height = target;
                    ext.setLayoutParams(elp);
                }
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

    /** 本机页面（训练机自己的网页）：永远放行 */
    static boolean isLocal(String url) {
        if (url == null) return true;
        String u = url.toLowerCase();
        return u.startsWith("http://127.0.0.1:") || u.startsWith("about:") || u.startsWith("data:");
    }

    /** 「查一查」「百度地图」放行的站点：百度搜索、百科、知道、经验、汉语、地图，加上有道词典（英语单词：页面只有 30KB，最省）。
     *  贴吧、百家号、视频、图片等不开。 */
    static final String[] LOOKUP_HOSTS = {
        "m.youdao.com",                                  // 有道词典（手机版）
        "www.baidu.com", "m.baidu.com",            // 百度搜索（结果里的 /link?url= 跳转也在这）
        "baike.baidu.com", "wapbaike.baidu.com",    // 百科
        "zhidao.baidu.com", "jingyan.baidu.com",    // 知道、经验
        "hanyu.baidu.com", "dict.baidu.com",        // 百度汉语
        "map.baidu.com", "api.map.baidu.com", "maps.baidu.com",   // 百度地图
    };

    /** 百度页面自带的统计 / 广告 / 分享脚本：在 ext 里直接返回空内容，少跑几十个脚本，页面轻一点、返回快一点。
     *  真机抓过的别拦：t7–t15.baidu.com、gips*.baidu.com、gimg3.baidu.com、psstatic.cdn.bcebos.com、ms.bdstatic.com、gss3.bdstatic.com 是图片 / 字体 / 页面 JS。 */
    static final String[] BLOCK_HOSTS = {
        "hm.baidu.com", "tongji.baidu.com", "pos.baidu.com", "cpro.baidu.com", "eclick.baidu.com",
        "union.baidu.com", "nsclick.baidu.com", "api.share.baidu.com", "bdimg.share.baidu.com", "tui.baidu.com",
        "nv00.cdn.bcebos.com",   // 电商 / 广告 SDK 脚本
    };
    /** 按主机 + 路径拦：s.bdstatic.com/common/openjs/ 下的 openBox.js 是"打开 App"的推广 */
    static final String BLOCK_PATH_HOST = "s.bdstatic.com", BLOCK_PATH_PREFIX = "/common/openjs/";

    /** 只开上面的百度站点；本机页面永远放行。给孩子用的训练机，别的网站一律拦下。 */
    static boolean urlAllowed(String url) {
        if (url == null) return true;
        String u = url.toLowerCase();
        if (isLocal(url)) return true;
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

    /** 拦下不在开放范围的网站：退回上一页并提示；没地方退就回首页（ext 里没地方退就直接关掉 ext） */
    private void blockExternal(final WebView view, final boolean goBack) {
        runOnUiThread(new Runnable() { @Override public void run() {
            try { view.stopLoading(); } catch (Exception ignored) {}
            if (goBack) {
                if (view.canGoBack()) view.goBack();
                else if (view == ext) closeExt();   // 别把训练机首页装进 ext（那里面没有 K8 桥）
                else view.loadUrl(homeUrl);
            }
            android.widget.Toast.makeText(MainActivity.this, "训练机只开放查一查和百度地图，这个网页打不开", android.widget.Toast.LENGTH_SHORT).show();
        }});
    }

    /** 在第二个 WebView 里打开百度页面：第一次用才创建，"返回"页签压在最上面 */
    private void openExt(String url) {
        if (ext != null && extKill != null) { ext.removeCallbacks(extKill); extKill = null; }   // 7 秒内又打开：别把它销毁掉
        if (ext == null) {
            ext = new WebView(this);
            setupSettings(ext);
            ext.setWebViewClient(extClient);
            root.addView(ext, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        }
        if (extBlank != null) { ext.removeCallbacks(extBlank); extBlank = null; }   // 刚关掉 200ms 内又打开：别再把它清空
        if (tab == null) {
            tab = makeReturnTab();
            root.addView(tab, tabLayoutParams());
        }
        ext.setVisibility(View.VISIBLE);
        tab.setVisibility(View.VISIBLE);
        tab.bringToFront();
        android.view.ViewGroup.LayoutParams elp = ext.getLayoutParams();   // 键盘正露着时进百度：和 web 一样高，搜索框才不会被盖住
        elp.height = Math.max(web.getHeight(), 200);
        ext.setLayoutParams(elp);
        android.widget.Toast.makeText(this, "正在打开百度，稍等几秒…", android.widget.Toast.LENGTH_SHORT).show();
        ext.loadUrl(url);
    }

    /** 关掉百度页面：先把训练机露出来，200ms 后再卸掉那个重型页面（马上卸会卡好几秒，像是返回键失灵）。重复调用没事。 */
    private void closeExt() {
        final WebView v = ext;
        if (v == null || v.getVisibility() != View.VISIBLE) return;
        v.stopLoading();
        v.setVisibility(View.GONE);
        if (tab != null) tab.setVisibility(View.GONE);
        if (extBlank != null) v.removeCallbacks(extBlank);
        extBlank = new Runnable() { @Override public void run() {
            try { v.loadUrl("about:blank"); } catch (Exception ignored) {}   // 历史最底下会多一条空白页：后退退到它就等于关掉
        } };
        v.postDelayed(extBlank, 200);
        // 百度页面卸完（约 5 秒）还留着 150 MB 内存不还（1 GB 的机器扛不住）。等它卸完再把这个 WebView 整个销毁，下次查再新建。
        if (extKill != null) v.removeCallbacks(extKill);
        extKill = new Runnable() { @Override public void run() {
            try { root.removeView(v); v.destroy(); } catch (Exception ignored) {}
            if (ext == v) ext = null;
        } };
        v.postDelayed(extKill, 7000);
    }

    /** iEnglish 原系统的"桌面"入口。平时禁用：这台 ROM 开机会把排在最前面的"桌面"组件设成默认桌面（iEnglish 排在我们前面），
     *  它一露面就是登录页。禁掉它（和没用的 Launcher3）之后，开机直接进训练机。要用原系统时临时解禁，回来再禁。 */
    static final String IENG_HOME = "com.ReadApp.client/com.readapp.newreadappeng.AppActivity";
    private volatile boolean iengOpening = false;   // 正在打开 iEnglish：这时别急着禁回去
    private static volatile boolean iengPending = true;   // 入口可能还解禁着（进程刚起来 / 刚打开过 iEnglish）：回到前台后要禁回去，禁成功了才清

    /** 用 root 跑一条命令（这台机器刷过 /system/bin/su，SELinux 是 Permissive）。su 用不了返回 -1，调用方自己兜底。 */
    static int su(String cmd) {
        try {
            Process p = Runtime.getRuntime().exec(new String[]{"/system/bin/su", "-c", cmd});
            return p.waitFor();
        } catch (Exception e) { return -1; }
    }

    /** 过 delayMs 后把 iEnglish 的桌面入口禁回去（只在训练机在前台时做，别把正要打开的 iEnglish 挡住；
     *  用户还停在 iEnglish 里就先不动，下次回到前台再做） */
    private void hideIenglishHome(final long delayMs, final boolean alsoLauncher) {
        new Handler(Looper.getMainLooper()).postDelayed(new Runnable() { @Override public void run() {
            if (iengOpening || !hasWindowFocus()) return;
            new Thread(new Runnable() { @Override public void run() {
                if (su("pm disable " + IENG_HOME) == 0) iengPending = false;
                if (alsoLauncher) su("pm disable com.android.launcher3/.Launcher");   // 没用的 Launcher3 也排在我们前面，第一次检查时顺手禁掉
            }}).start();
        }}, delayMs);
    }

    private static boolean iengChecked = false;    // 进程起来后至少检查一次（上次用 iEnglish 时断电，入口会留着解禁状态）

    @Override
    protected void onResume() {
        super.onResume();
        // 从 iEnglish 回来了（或进程刚起来）：把它的桌面入口禁回去。平时从输入法/弹窗回来不重复做，省 CPU。
        if (iengPending || iengOpening) {
            boolean first = !iengChecked;
            iengChecked = true;
            iengOpening = false;      // 已经回到训练机了，"正在打开"结束
            hideIenglishHome(2000, first);
        }
    }

    /** 左侧悬浮的"返回"页签：百度页面再卡，也总有办法回训练机 */
    private Button makeReturnTab() {
        Button b = new Button(this);
        b.setText("返\n回");
        b.setTextColor(0xFFFFFFFF);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        b.setMinWidth(0);
        b.setMinHeight(0);
        b.setPadding(0, 0, 0, 0);
        float d = getResources().getDisplayMetrics().density;
        android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable();
        bg.setColor(0xAA000000);
        float r = 10 * d;
        bg.setCornerRadii(new float[]{0, 0, r, r, r, r, 0, 0});   // 只有右侧两个角是圆的
        b.setBackground(bg);
        b.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { closeExt(); } });
        return b;
    }

    private FrameLayout.LayoutParams tabLayoutParams() {
        float d = getResources().getDisplayMetrics().density;
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(Math.round(46 * d), Math.round(112 * d));
        lp.gravity = Gravity.LEFT | Gravity.CENTER_VERTICAL;
        return lp;
    }

    /** ext 的客户端：白名单外退回并提示；拦统计/广告脚本；退到历史最底下的空白页就关掉 ext */
    private final WebViewClient extClient = new WebViewClient() {
        @Override
        public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
            if (urlAllowed(error.getUrl())) handler.proceed(); else handler.cancel();   // 和本机 WebView 一致：放行的站点证书问题不拦
        }
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, String url) {
            if (url == null) return false;
            String u = url.toLowerCase();
            if (!u.startsWith("http://") && !u.startsWith("https://")) return true;   // 唤起百度App 之类的链接：吞掉
            if (!urlAllowed(url)) { blockExternal(ext, true); return true; }        // 跳到别的网站：退回并提示
            return false;
        }
        @Override
        public void doUpdateVisitedHistory(WebView view, String url, boolean isReload) {
            if ("about:blank".equals(url)) { closeExt(); return; }   // 退到最底下那条空白页 = 关掉百度页面，露出训练机
            if (!urlAllowed(url)) blockExternal(ext, true);          // 站内跳转链接 302 到别的网站，要到这一步才看得到
        }
        @Override
        public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
            if (req.isForMainFrame()) toastNet();
        }
        @SuppressWarnings("deprecation")
        @Override
        public void onReceivedError(WebView view, int code, String desc, String url) {
            toastNet();
        }
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
            if (req.isForMainFrame() || !"GET".equals(req.getMethod())) return null;
            String host = req.getUrl().getHost();
            if (host == null) return null;
            host = host.toLowerCase();
            for (String h : BLOCK_HOSTS) {
                if (host.equals(h) || host.endsWith("." + h)) {
                    return new WebResourceResponse("text/plain", "utf-8", new java.io.ByteArrayInputStream(new byte[0]));
                }
            }
            if (host.equals(BLOCK_PATH_HOST) && req.getUrl().getPath() != null && req.getUrl().getPath().startsWith(BLOCK_PATH_PREFIX)) {
                return new WebResourceResponse("text/plain", "utf-8", new java.io.ByteArrayInputStream(new byte[0]));
            }
            return null;
        }
    };

    private void toastNet() {
        runOnUiThread(new Runnable() { @Override public void run() {
            android.widget.Toast.makeText(MainActivity.this, "页面没打开，可能是网络不好", android.widget.Toast.LENGTH_SHORT).show();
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
        // 百度页面露着：在它里面后退；退到头（最底下那条空白页）就关掉它，露出训练机
        if (ext != null && ext.getVisibility() == View.VISIBLE) {
            if (ext.canGoBack() && !"about:blank".equals(ext.getUrl())) ext.goBack(); else closeExt();
            return;
        }
        // 训练机专用：返回键只在网页内部后退，不退出（训练机自己就是桌面，按 HOME 键也回到这里）
        if (web.canGoBack()) web.goBack();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (intent != null && intent.getStringExtra("url") != null) {
            closeExt();
            homeUrl = intent.getStringExtra("url");
            web.loadUrl(homeUrl);
        }
    }
}
