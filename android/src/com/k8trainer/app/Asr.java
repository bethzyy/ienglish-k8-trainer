package com.k8trainer.app;

import android.content.Context;
import android.content.res.AssetManager;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;
import org.vosk.Model;
import org.vosk.Recognizer;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

/** 离线语音识别（Vosk 小模型，装在 APK 里）：16k 单声道 16bit PCM → {text, words[{w,s,e}]}。 */
final class Asr {
    private static final String TAG = "K8Asr";
    private static final String MODEL_DIR = "vosk-model";          // assets 里的目录名
    private volatile Model model;
    private volatile String error;
    private final Context ctx;
    private final Object lock = new Object();

    Asr(Context ctx) {
        this.ctx = ctx;
        Thread t = new Thread(new Runnable() { @Override public void run() { get(); } }, "vosk-load");
        t.setPriority(Thread.MIN_PRIORITY);
        t.start();
    }

    boolean ready() { return model != null; }

    Model get() {
        if (model != null) return model;
        synchronized (lock) {
            if (model != null) return model;
            try {
                long t0 = System.currentTimeMillis();
                File dir = extractModel();
                if (dir == null) { error = "model missing"; return null; }
                model = new Model(dir.getAbsolutePath());
                Log.i(TAG, "vosk model loaded in " + (System.currentTimeMillis() - t0) + " ms");
            } catch (Throwable e) {
                error = String.valueOf(e);
                Log.e(TAG, "vosk model load failed", e);
            }
        }
        return model;
    }

    String error() { return error; }

    /** 把 assets/vosk-model/** 解到私有目录（首次 ~几十 MB，几秒）。 */
    private File extractModel() throws Exception {
        File dir = new File(ctx.getFilesDir(), MODEL_DIR);
        String[] names = ctx.getAssets().list(MODEL_DIR);
        if (names == null || names.length == 0) return null;
        File done = new File(dir, ".ok");
        if (done.exists()) return dir;
        dir.mkdirs();
        copyAssets(ctx.getAssets(), MODEL_DIR, dir);
        new FileOutputStream(done).close();
        return dir;
    }

    private static void copyAssets(AssetManager am, String path, File dst) throws Exception {
        String[] names = am.list(path);
        if (names == null) return;
        for (String n : names) {
            String sub = path + "/" + n;
            File out = new File(dst, n);
            String[] inner = am.list(sub);
            if (inner != null && inner.length > 0) { out.mkdirs(); copyAssets(am, sub, out); continue; }
            InputStream in = am.open(sub);
            OutputStream os = new FileOutputStream(out);
            byte[] buf = new byte[65536];
            int r;
            while ((r = in.read(buf)) > 0) os.write(buf, 0, r);
            os.close(); in.close();
        }
    }

    static final class Result {
        String text = "";
        List<int[]> words = new ArrayList<int[]>();   // {idx, startMs, endMs}
        double dur;
        double rms;
        boolean silent;
        String why = "";
    }

    /** 只看音量/时长：太轻（rms<600）或太短（<0.5s）直接当没说话，不浪费识别。 */
    Result probe(byte[] pcm, int len) {
        Result r = new Result();
        r.dur = len / 32000.0;
        long sum = 0; int n = len / 2;
        for (int i = 0; i + 1 < len; i += 2) {
            int v = (short) (((pcm[i + 1] & 0xFF) << 8) | (pcm[i] & 0xFF));
            sum += v * v;
        }
        r.rms = n > 0 ? Math.sqrt((double) sum / n) : 0;
        if (r.rms < 600 || r.dur < 0.5) r.silent = true;
        return r;
    }

    /** pcm: 16k 单声道 16bit 小端。识别在调用线程里做（服务器每连接一线程）。 */
    Result recognize(byte[] pcm, int len) {
        Result r = probe(pcm, len);
        if (r.silent) return r;
        Model m = get();
        if (m == null) { r.silent = true; r.why = "vosk:" + error; return r; }
        synchronized (m) {
            try {
                Recognizer rec = new Recognizer(m, 16000.0f);
                rec.setWords(true);
                rec.acceptWaveForm(pcm, len);   // 一次喂完，native 内部按帧处理
                String fin = rec.getFinalResult();
                JSONObject j = new JSONObject(fin);
                r.text = j.optString("text", "");
                JSONArray ws = j.optJSONArray("result");
                if (ws != null) {
                    for (int i = 0; i < ws.length(); i++) {
                        JSONObject w = ws.getJSONObject(i);
                        r.words.add(new int[]{i, (int) Math.round(w.optDouble("start", 0) * 1000), (int) Math.round(w.optDouble("end", 0) * 1000)});
                    }
                }
            } catch (Throwable e) {
                r.why = "vosk-fail:" + e;
                Log.e(TAG, "recognize failed", e);
            }
        }
        return r;
    }

    /** 从 WAV（WebView 产的 16k/16bit/单声道）里取出 PCM。 */
    static byte[] pcmFromWav(byte[] wav) {
        if (wav == null || wav.length < 12) return wav == null ? new byte[0] : wav;
        if (!(wav[0] == 'R' && wav[1] == 'I' && wav[2] == 'F' && wav[3] == 'F')) return wav;  // 已经是裸 PCM
        int pos = 12;
        while (pos + 8 <= wav.length) {
            int id = (wav[pos] & 0xFF) | ((wav[pos + 1] & 0xFF) << 8) | ((wav[pos + 2] & 0xFF) << 16) | ((wav[pos + 3] & 0xFF) << 24);
            int sz = (wav[pos + 4] & 0xFF) | ((wav[pos + 5] & 0xFF) << 8) | ((wav[pos + 6] & 0xFF) << 16) | ((wav[pos + 7] & 0xFF) << 24);
            if (id == 0x61746164) { // 'data'
                int n = Math.min(sz, wav.length - pos - 8);
                byte[] out = new byte[n];
                System.arraycopy(wav, pos + 8, out, 0, n);
                return out;
            }
            pos += 8 + sz + (sz & 1);
        }
        return wav;
    }
}
