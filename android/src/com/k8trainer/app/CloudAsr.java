package com.k8trainer.app;

import android.util.Base64;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;

/** 在线语音识别（阿里 DashScope qwen3-asr-flash，整段 WAV base64 一次请求）。
 *  有网时用它（又快又准，英文远好于 Vosk 小模型）；失败/无网返回 null，调用方退回 Vosk 离线识别。 */
final class CloudAsr {
    private static final String TAG = "K8Asr";
    static final String DEFAULT_URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation";
    static final String DEFAULT_MODEL = "qwen3-asr-flash";

    private final String key;
    private String url = DEFAULT_URL;
    private String model = DEFAULT_MODEL;
    private volatile long cooldownUntil = 0;
    private volatile String lastError = "";

    CloudAsr(String key) { this.key = key == null ? "" : key.trim(); }

    void setUrl(String u) { if (u != null && u.length() > 0) url = u; }
    void setModel(String m) { if (m != null && m.length() > 0) model = m; }

    boolean enabled() { return key.length() > 0; }
    String error() { return lastError; }
    boolean inCooldown() { return System.currentTimeMillis() < cooldownUntil; }

    /** pcm: 16k 单声道 16bit。返回识别文本（带标点），失败返回 null。 */
    String recognize(byte[] pcm, int len) { return recognize(pcm, len, "en"); }

    /** lang：en = 英语（听说练习用，固定英文免得中文乱猜）；zh = 中文（AI 助手语音提问用）。 */
    String recognize(byte[] pcm, int len, String lang) {
        if (!enabled() || inCooldown()) return null;
        if (lang == null || lang.length() == 0 || !"zh".equals(lang)) lang = "en";
        try {
            byte[] wav = wavWrap(pcm, len);
            String b64 = Base64.encodeToString(wav, Base64.NO_WRAP);
            JSONObject audio = new JSONObject().put("audio", "data:audio/wav;base64," + b64);
            JSONObject content = new JSONObject().put("role", "user").put("content", new org.json.JSONArray().put(audio));
            JSONObject opts = new JSONObject().put("language", lang).put("enable_itn", true);
            JSONObject body = new JSONObject().put("model", model)
                    .put("input", new JSONObject().put("messages", new org.json.JSONArray().put(content)))
                    .put("parameters", new JSONObject().put("asr_options", opts));
            long t0 = System.currentTimeMillis();
            int code;
            String resp;
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection(Proxy.NO_PROXY);
            try {
                c.setRequestMethod("POST");
                c.setConnectTimeout(10000);
                c.setReadTimeout(60000);
                c.setDoOutput(true);
                c.setRequestProperty("Authorization", "Bearer " + key);
                c.setRequestProperty("Content-Type", "application/json");
                byte[] data = body.toString().getBytes("UTF-8");
                c.setFixedLengthStreamingMode(data.length);
                OutputStream os = c.getOutputStream();
                os.write(data);
                os.close();
                code = c.getResponseCode();
                InputStream is = code >= 400 ? c.getErrorStream() : c.getInputStream();
                resp = readAll(is);
                is.close();
            } finally {
                c.disconnect();
            }
            if (code != 200) {
                fail("http " + code + " " + resp.substring(0, Math.min(160, resp.length())));
                return null;
            }
            JSONObject j = new JSONObject(resp);
            String text = "";
            org.json.JSONArray ch = j.optJSONObject("output") == null ? null : j.optJSONObject("output").optJSONArray("choices");
            if (ch != null && ch.length() > 0) {
                org.json.JSONArray ct = ch.optJSONObject(0).optJSONObject("message").optJSONArray("content");
                if (ct != null && ct.length() > 0) text = ct.optJSONObject(0).optString("text", "");
            }
            text = text.trim();
            if (text.isEmpty()) { fail("empty text"); return null; }
            lastError = "";
            Log.i(TAG, "cloud asr ok in " + (System.currentTimeMillis() - t0) + " ms, " + len / 32000.0 + " s audio");
            return text;
        } catch (Throwable e) {
            fail(String.valueOf(e));
            return null;
        }
    }

    private void fail(String why) {
        lastError = why;
        cooldownUntil = System.currentTimeMillis() + 120000;   // 2 分钟内不再试（无网时别每次等超时）
        Log.w(TAG, "cloud asr failed, fallback to vosk for 2 min: " + why);
    }

    /** PCM 前面补 44 字节 RIFF/WAVE 头。 */
    static byte[] wavWrap(byte[] pcm, int len) {
        int dataLen = Math.min(len, pcm.length);
        ByteArrayOutputStream bo = new ByteArrayOutputStream(44 + dataLen);
        int byteRate = 32000;
        writeInt(bo, 0x52494646);                 // RIFF
        writeInt(bo, 36 + dataLen);
        writeInt(bo, 0x57415645);                 // WAVE
        writeInt(bo, 0x666D7420);                 // fmt
        writeInt(bo, 16);
        writeShort(bo, 1); writeShort(bo, 1);     // PCM, mono
        writeInt(bo, 16000); writeInt(bo, byteRate);
        writeShort(bo, 2); writeShort(bo, 16);
        writeInt(bo, 0x64617461);                 // data
        writeInt(bo, dataLen);
        bo.write(pcm, 0, dataLen);
        return bo.toByteArray();
    }

    private static void writeInt(ByteArrayOutputStream bo, int v) {
        bo.write(v & 0xFF); bo.write((v >> 8) & 0xFF); bo.write((v >> 16) & 0xFF); bo.write((v >> 24) & 0xFF);
    }

    private static void writeShort(ByteArrayOutputStream bo, int v) {
        bo.write(v & 0xFF); bo.write((v >> 8) & 0xFF);
    }

    private static String readAll(InputStream in) throws Exception {
        if (in == null) return "";
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
        return bo.toString("UTF-8");
    }
}
