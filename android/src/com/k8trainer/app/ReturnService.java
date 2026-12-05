package com.k8trainer.app;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.graphics.drawable.GradientDrawable;
import android.util.Log;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;

/** "从 iEnglish 回来"服务。
 *  K8 的 ROM 把 HOME 键整个禁掉了（设谁当桌面都没用），iEnglish 的登录页又不理返回键，进去就出不来。
 *  这个无障碍服务只干两件事（只针对 iEnglish，别的 App 一律不碰）：
 *    1. iEnglish 在前台时，屏幕左上角浮一个「← 回训练机」按钮，点一下回训练机；
 *    2. 返回键：登录页/欢迎页按一下就回训练机；其它页面（登录后）按住 1 秒回训练机（短按照常交给 iEnglish）。
 *  打开方法（adb，重启后仍有效）：
 *    settings put secure enabled_accessibility_services com.k8trainer.app/.ReturnService
 *    settings put secure accessibility_enabled 1
 *    appops set com.k8trainer.app SYSTEM_ALERT_WINDOW allow   （浮按钮要画在别的 App 上面） */
public class ReturnService extends AccessibilityService {
    private static final String TAG = "K8";
    private static final String IENG = "com.ReadApp.client";
    private volatile int mode = 0;          // 0 不拦；1 = iEnglish 登录页，返回键一下就回；2 = iEnglish 其它页，长按才回
    private volatile long downAt = 0;
    private WindowManager wm;
    private ReturnButton btn;
    private WindowManager.LayoutParams lp;

    @Override
    public void onServiceConnected() {
        try {
            AccessibilityServiceInfo info = getServiceInfo();
            if (info == null) info = new AccessibilityServiceInfo();
            info.eventTypes = AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED;
            info.feedbackType = AccessibilityServiceInfo.FEEDBACK_GENERIC;
            info.flags |= AccessibilityServiceInfo.FLAG_REQUEST_FILTER_KEY_EVENTS;
            info.notificationTimeout = 50;
            setServiceInfo(info);
        } catch (Exception e) {
            Log.e(TAG, "ReturnService setServiceInfo: " + e);
        }
        Log.e(TAG, "ReturnService connected");
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent e) {
        if (e == null || e.getEventType() != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) return;
        CharSequence pk = e.getPackageName(), cl = e.getClassName();
        String p = pk == null ? "" : pk.toString(), c = cl == null ? "" : cl.toString();
        // 浮按钮自己弹出来也会产生一条"窗口状态变化"（包名是自己、类名 ReturnButton），别把它当成"离开了 iEnglish"
        if (ReturnButton.class.getName().equals(c)) return;
        int m;
        if (IENG.equals(p)) {
            String lc = c.toLowerCase();
            m = (lc.contains("login") || lc.contains("welcome")) ? 1 : 2;
        } else {
            // 输入法弹出/收起、锁屏/状态栏/提示条等也会报"窗口状态变化"，这些不算离开 iEnglish
            if (p.startsWith("com.android.inputmethod") || p.contains("inputmethod") || p.equals("android")
                    || p.equals("com.android.systemui")) return;
            m = 0;
        }
        Log.e(TAG, "ReturnService mode " + mode + " -> " + m + " (" + p + "/" + c + ")");
        mode = m;
        try {
            if (m > 0) showButton(); else hideButton();
        } catch (Exception ex) {
            Log.e(TAG, "ReturnService overlay: " + ex);
        }
    }

    /** 左上角浮一个「← 回训练机」 */
    private void showButton() {
        if (btn == null) {
            btn = new ReturnButton(this);
            btn.setText("← 回训练机");
            btn.setTextSize(15);
            btn.setTextColor(0xFFFFFFFF);
            btn.setPadding(22, 10, 22, 10);
            GradientDrawable d = new GradientDrawable();
            d.setColor(0xE03B82F6);
            d.setCornerRadius(28);
            btn.setBackground(d);
            btn.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) { goHome("floating button click"); }
            });
            // 有些 ROM 上浮窗的 click 不触发，touch 抬起时也直接当作点了一下
            btn.setOnTouchListener(new View.OnTouchListener() {
                @Override public boolean onTouch(View v, MotionEvent e) {
                    Log.e(TAG, "ReturnService: button touch " + e.getAction() + " clickable=" + v.isClickable());
                    if (e.getAction() == MotionEvent.ACTION_UP) { v.performClick(); return true; }
                    return true;
                }
            });
            lp = new WindowManager.LayoutParams(WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
                    WindowManager.LayoutParams.TYPE_SYSTEM_ALERT,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                    PixelFormat.TRANSLUCENT);
            lp.gravity = Gravity.TOP | Gravity.LEFT;
            lp.x = 8;
            lp.y = 40;
        }
        if (btn.getParent() == null) {
            if (wm == null) wm = (WindowManager) getSystemService(WINDOW_SERVICE);
            wm.addView(btn, lp);
            Log.e(TAG, "ReturnService: floating button shown");
        }
    }

    private void hideButton() {
        if (btn != null && btn.getParent() != null) {
            wm.removeView(btn);
            Log.e(TAG, "ReturnService: floating button hidden");
        }
    }

    @Override
    protected boolean onKeyEvent(KeyEvent e) {
        if (e == null || e.getKeyCode() != KeyEvent.KEYCODE_BACK || mode == 0) return false;
        Log.e(TAG, "ReturnService: BACK key action=" + e.getAction() + " mode=" + mode);
        if (e.getAction() == KeyEvent.ACTION_DOWN) {
            downAt = System.currentTimeMillis();
            if (mode == 1) { goHome("login back"); return true; }
            return false;                     // 登录后的 iEnglish：按下照常交给它，抬起时再判断是不是长按
        }
        // 抬起
        if (mode == 1) return true;
        if (System.currentTimeMillis() - downAt >= 600) { goHome("long back"); return true; }
        return false;
    }

    private void goHome(String why) {
        Log.e(TAG, "ReturnService: back to trainer (" + why + ")");
        hideButton();
        try {
            // 不能发 CATEGORY_HOME 的隐式意图：iEnglish 每次运行都会把自己重新登记成"默认桌面"，
            // 隐式意图会被它抢走（又回到登录页）。直接点名启动我们自己的 MainActivity。
            Intent i = new Intent(this, MainActivity.class);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            startActivity(i);
        } catch (Exception e) {
            Log.e(TAG, "ReturnService goHome: " + e);
        }
    }

    @Override
    public void onDestroy() {
        hideButton();
        super.onDestroy();
    }

    @Override
    public void onInterrupt() {}
}
