package com.k8trainer.app;

import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** 智谱 GLM（纠偏/点评）。没有网络或失败就返回 null，评分走本地兜底。绕开系统代理（电脑上的劫持代理），直连。 */
final class Llm {
    private static final String TAG = "K8Llm";
    static String url = "https://open.bigmodel.cn/api/coding/paas/v4/chat/completions";
    static String key = "";
    static String model = "glm-5.4";
    // 在线语音识别（阿里 DashScope qwen3-asr-flash）；key 为空就只用 Vosk 离线
    static String dashscopeKey = "";
    static String asrUrl = "";
    static String asrModel = "";
    // 「AI 学习助手」问答：平时用免费模型 glm-4.5-flash（普通接口，不扣套餐）；勾「深度思考」用套餐里的 glm（url + model 同上）
    // 两个接口都用同一个 key；一方忙不过来（429/5xx）自动换另一方
    static String chatFreeUrl = "https://open.bigmodel.cn/api/paas/v4/chat/completions";
    static String chatFreeModel = "glm-4.5-flash";
    // 语音合成（读答案）：智谱 glm-tts，走套餐的 coding 接口
    static String ttsUrl = "https://open.bigmodel.cn/api/coding/paas/v4/audio/speech";
    static String ttsModel = "glm-tts";
    static String ttsVoice = "tongtong";
    private static volatile long deadUntil = 0;   // 断网时 2 分钟内不再尝试，免得每题都等超时

    static String chat(String system, String user, double temperature, int maxTokens, int timeoutSec) {
        if (key.isEmpty()) return null;
        long now = System.currentTimeMillis();
        if (now < deadUntil) return null;
        HttpURLConnection c = null;
        try {
            JSONObject body = new JSONObject();
            body.put("model", model);
            body.put("temperature", temperature);
            body.put("max_tokens", maxTokens);
            JSONArray msgs = new JSONArray();
            if (system != null && !system.isEmpty()) msgs.put(new JSONObject().put("role", "system").put("content", system));
            msgs.put(new JSONObject().put("role", "user").put("content", user));
            body.put("messages", msgs);
            byte[] data = body.toString().getBytes(StandardCharsets.UTF_8);
            c = (HttpURLConnection) new URL(url).openConnection(Proxy.NO_PROXY);
            c.setConnectTimeout(timeoutSec * 1000);
            c.setReadTimeout(timeoutSec * 1000);
            c.setDoOutput(true);
            c.setRequestMethod("POST");
            c.setRequestProperty("Content-Type", "application/json");
            c.setRequestProperty("Authorization", "Bearer " + key);
            OutputStream os = c.getOutputStream();
            os.write(data);
            os.close();
            int code = c.getResponseCode();
            if (code != 200) {
                Log.w(TAG, "glm http " + code);
                if (code >= 500) deadUntil = now + 120_000;
                return null;
            }
            InputStream in = c.getInputStream();
            String resp = readAll(in);
            in.close();
            JSONObject j = new JSONObject(resp);
            return j.getJSONArray("choices").getJSONObject(0).getJSONObject("message").optString("content", "").trim();
        } catch (Throwable e) {
            Log.w(TAG, "glm fail: " + e);
            deadUntil = now + 120_000;   // 多半是没网：先别再试
            return null;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    static JSONObject chatJson(String user, int timeoutSec) {
        String out = chat("你是北京中考英语听说机考的阅卷老师，只输出 JSON，不要解释。", user, 0.1, 900, timeoutSec);
        if (out == null) return null;
        try {
            Matcher m = Pattern.compile("\\{.*\\}", Pattern.DOTALL).matcher(out);
            return new JSONObject(m.find() ? m.group() : out);
        } catch (Exception e) {
            return null;
        }
    }

    private static String readAll(InputStream in) throws Exception {
        java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int r;
        while ((r = in.read(buf)) > 0) bo.write(buf, 0, r);
        return new String(bo.toByteArray(), StandardCharsets.UTF_8);
    }
}
