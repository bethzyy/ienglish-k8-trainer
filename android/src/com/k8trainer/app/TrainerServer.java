package com.k8trainer.app;

import android.content.Context;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketException;
import java.net.URL;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.Collections;
import java.util.Comparator;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Random;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 训练机内置服务器：WebView 打开 http://127.0.0.1:8766/ ，接口与电脑版 v2/server.py 完全一致。
 * 题库/音频/网页都在 APK 里；识别在本机（Vosk）；只有 GLM 纠偏/点评走网络，没网也能练。
 */
public class TrainerServer {
    static final String TAG = "K8Server";
    static final int PORT = 8766;
    static final String[] TYPES = {"choice", "qa", "retell", "read", "gkrecord", "gkretell", "gkqa"};
    static final Map<String, String> SECTION_NAMES = new HashMap<String, String>();
    static final Map<String, Double> DEFAULT_FULL = new HashMap<String, Double>();
    static final Map<String, Double> GK_SECTION_FULL = new HashMap<String, Double>();
    static {
        SECTION_NAMES.put("choice", "听后选择"); SECTION_NAMES.put("qa", "听后回答"); SECTION_NAMES.put("retell", "听后转述");
        SECTION_NAMES.put("read", "短文朗读"); SECTION_NAMES.put("gkrecord", "听后记录"); SECTION_NAMES.put("gkretell", "听后转述");
        SECTION_NAMES.put("gkqa", "回答问题");
        DEFAULT_FULL.put("qa", 2.0); DEFAULT_FULL.put("retell", 10.0); DEFAULT_FULL.put("read", 9.0);
        DEFAULT_FULL.put("gkrecord", 6.0); DEFAULT_FULL.put("gkretell", 9.0); DEFAULT_FULL.put("gkqa", 2.0);
        GK_SECTION_FULL.put("choice", 21.0); GK_SECTION_FULL.put("gkrecord", 6.0); GK_SECTION_FULL.put("gkretell", 9.0);
        GK_SECTION_FULL.put("read", 8.0); GK_SECTION_FULL.put("gkqa", 6.0);
    }

    private final Context ctx;
    final Store store;
    final Asr asr;
    final CloudAsr cloud;
    private ServerSocket ss;
    private File override;          // /sdcard/Android/data/<pkg>/files/k8_override ：推文件进来即可覆盖网页/题库/音频（调试用）
    final Map<String, List<JSONObject>> items = new LinkedHashMap<String, List<JSONObject>>();
    final Map<String, JSONObject> byId = new HashMap<String, JSONObject>();
    final Map<String, List<String[]>> kwCache = new HashMap<String, List<String[]>>();
    volatile JSONArray papers = new JSONArray();
    volatile boolean loaded;
    String ver = "";
    private final Random rnd = new Random();

    TrainerServer(Context ctx) {
        this.ctx = ctx;
        store = new Store(ctx);
        for (String t : TYPES) items.put(t, new ArrayList<JSONObject>());
        try {
            File ext = ctx.getExternalFilesDir(null);
            if (ext != null) override = new File(ext, "k8_override");
        } catch (Exception ignore) {}
        asr = new Asr(ctx);
        cloud = new CloudAsr(Llm.dashscopeKey);
        cloud.setUrl(Llm.asrUrl);
        cloud.setModel(Llm.asrModel);
        new Thread(new Runnable() { @Override public void run() { loadContent(); } }, "content-load").start();
    }

    // ===================== 内容 =====================
    private byte[] readAssetOrOverride(String rel) throws IOException {
        if (override != null) {
            File f = new File(override, rel);
            if (f.isFile() && f.length() > 0) return readFile(f);
        }
        InputStream in = ctx.getAssets().open(rel);
        try { return readAll(in); } finally { in.close(); }
    }

    synchronized void loadContent() {
        try {
            long t0 = System.currentTimeMillis();
            String json = new String(readAssetOrOverride("content/items.json"), StandardCharsets.UTF_8);
            JSONArray arr = new JSONArray(json);
            int n = 0, audioN = 0;
            for (String t : TYPES) items.get(t).clear();
            byId.clear(); kwCache.clear();
            for (int i = 0; i < arr.length(); i++) {
                JSONObject it = arr.getJSONObject(i);
                String t = it.optString("type", ""), id = it.optString("id", "");
                List<JSONObject> l = items.get(t);
                if (l == null) continue;
                l.add(it);
                byId.put(t + ":" + id, it);
                n++;
            }
            try {
                String pj = new String(readAssetOrOverride("content/papers.json"), StandardCharsets.UTF_8);
                papers = new JSONArray(pj);
            } catch (Exception e) { papers = new JSONArray(); }
            try { audioN = ctx.getAssets().list("audio").length; } catch (Exception ignore) {}
            ver = String.format("%d-%d", audioN, n);
            loaded = true;
            Log.i(TAG, "content loaded: " + n + " items, " + papers.length() + " papers in " + (System.currentTimeMillis() - t0) + " ms");
        } catch (Throwable e) {
            Log.e(TAG, "content load failed", e);
        }
    }

    private void ensureLoaded() {
        int wait = 0;
        while (!loaded && wait < 60000) {
            try { Thread.sleep(100); wait += 100; } catch (InterruptedException e) { break; }
        }
    }

    JSONObject item(String type, String id) { return byId.get(type + ":" + id); }

    List<String[]> keywordsOf(JSONObject item) {
        String k = item.optString("type", "") + ":" + item.optString("id", "");
        List<String[]> kw = kwCache.get(k);
        if (kw != null) return kw;
        kw = meaningfulKeywords(item);
        kwCache.put(k, kw);
        return kw;
    }

    // ===================== 抽题 =====================
    private boolean ready(JSONObject it) { return "ready".equals(it.optString("status", "ready")); }
    private boolean isBj(JSONObject it) { return it.optString("source", "").contains("北京"); }

    JSONArray pickItems(String t, int count, String topic, Set<String> exclude, String bygroup, String readId, String prefer) {
        ensureLoaded();
        List<JSONObject> pool = new ArrayList<JSONObject>();
        for (JSONObject it : items.get(t)) {
            if (!ready(it) || exclude.contains(it.optString("id"))) continue;
            if (topic != null && !topic.equals(it.optString("topic", null))) continue;
            if (readId != null && !readId.equals(it.optString("read_id", null))) continue;
            pool.add(it);
        }
        Collections.shuffle(pool, rnd);
        if ("bj".equals(prefer)) stableSortBj(pool);
        List<JSONObject> out = new ArrayList<JSONObject>();
        if ("choice".equals(t)) {
            List<List<JSONObject>> groups = new ArrayList<List<JSONObject>>();
            Set<String> seen = new HashSet<String>();
            for (JSONObject it : pool) {
                String g = it.optString("group", ""); if (g.isEmpty()) g = it.optString("id");
                if (!seen.add(g)) continue;
                List<JSONObject> gl = new ArrayList<JSONObject>();
                for (JSONObject x : items.get(t)) {
                    String xg = x.optString("group", ""); if (xg.isEmpty()) xg = x.optString("id");
                    if (xg.equals(g) && ready(x) && !exclude.contains(x.optString("id"))) gl.add(x);
                }
                groups.add(gl);
            }
            Collections.shuffle(groups, rnd);
            if ("bj".equals(prefer)) {
                Collections.sort(groups, new Comparator<List<JSONObject>>() {
                    @Override public int compare(List<JSONObject> a, List<JSONObject> b) {
                        return (isBj(a.get(0)) ? 0 : 1) - (isBj(b.get(0)) ? 0 : 1);
                    }
                });
            }
            for (List<JSONObject> g : groups) {
                Collections.sort(g, new Comparator<JSONObject>() { @Override public int compare(JSONObject a, JSONObject b) { return a.optString("id").compareTo(b.optString("id")); } });
                out.addAll(g);
                if (out.size() >= count) break;
            }
            return toJson(out);
        }
        // 电脑版里 bygroup 默认 "0" 也是真值（Python 非空字符串），非选择题都按组抽 —— 这里保持一致
        if (bygroup != null && bygroup.length() > 0) {
            Map<String, List<JSONObject>> groups = new LinkedHashMap<String, List<JSONObject>>();
            for (JSONObject it : pool) {
                String g = it.optString("group", "");
                if (g.isEmpty()) g = it.optString("read_id", "");
                if (g.isEmpty()) g = it.optString("id");
                List<JSONObject> l = groups.get(g);
                if (l == null) { l = new ArrayList<JSONObject>(); groups.put(g, l); }
                l.add(it);
            }
            List<List<JSONObject>> gl = new ArrayList<List<JSONObject>>(groups.values());
            Collections.shuffle(gl, rnd);
            if ("bj".equals(prefer)) {
                Collections.sort(gl, new Comparator<List<JSONObject>>() {
                    @Override public int compare(List<JSONObject> a, List<JSONObject> b) {
                        return (isBj(a.get(0)) ? 0 : 1) - (isBj(b.get(0)) ? 0 : 1);
                    }
                });
            }
            Comparator<JSONObject> byIdCmp = new Comparator<JSONObject>() { @Override public int compare(JSONObject a, JSONObject b) { return a.optString("id").compareTo(b.optString("id")); } };
            if ("same".equals(bygroup)) {
                List<List<JSONObject>> big = new ArrayList<List<JSONObject>>();
                for (List<JSONObject> g : gl) if (g.size() >= count) big.add(g);
                List<JSONObject> g = !big.isEmpty() ? big.get(rnd.nextInt(big.size())) : gl.get(0);
                Collections.sort(g, byIdCmp);
                return toJson(g.subList(0, Math.min(count, g.size())));
            }
            List<JSONObject> two = null;
            for (List<JSONObject> g : gl) if (g.size() >= 2) { two = g; break; }
            for (List<JSONObject> g : gl) {
                int take = (g == two && out.size() + 2 <= count) ? 2 : 1;
                if (take == 2) { Collections.sort(g, byIdCmp); out.addAll(g.subList(0, Math.min(2, g.size()))); }
                else out.add(g.get(rnd.nextInt(g.size())));
                if (out.size() >= count) break;
            }
            return toJson(out.subList(0, Math.min(count, out.size())));
        }
        return toJson(pool.subList(0, Math.min(count, pool.size())));
    }

    private void stableSortBj(List<JSONObject> pool) {
        // 稳定排序：北京真题排前，同层保持随机顺序
        List<JSONObject> bj = new ArrayList<JSONObject>(), other = new ArrayList<JSONObject>();
        for (JSONObject it : pool) (isBj(it) ? bj : other).add(it);
        pool.clear(); pool.addAll(bj); pool.addAll(other);
    }

    private static JSONArray toJson(List<JSONObject> l) { return new JSONArray(l); }

    // ===================== 统计 / 错题本 / 成绩单 =====================
    private static String day(double ts) {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd", Locale.US);
        return f.format(new Date((long) (ts * 1000)));
    }
    private double dayStart(double ts) {
        Calendar c = Calendar.getInstance();
        c.setTimeInMillis((long) (ts * 1000));
        c.set(Calendar.HOUR_OF_DAY, 0); c.set(Calendar.MINUTE, 0); c.set(Calendar.SECOND, 0); c.set(Calendar.MILLISECOND, 0);
        return c.getTimeInMillis() / 1000.0;
    }

    JSONObject stats() {
        ensureLoaded();
        double now = System.currentTimeMillis() / 1000.0;
        double today0 = dayStart(now);
        List<Object[]> rows = new ArrayList<Object[]>();
        List<String[]> wrongRows = new ArrayList<String[]>();
        android.database.Cursor c = store.query("SELECT type,score,full,created_at,result FROM attempts WHERE created_at>? ORDER BY created_at",
                new String[]{String.valueOf(now - 30 * 86400)});
        while (c.moveToNext()) rows.add(new Object[]{c.getString(0), c.getDouble(1), c.getDouble(2), c.getDouble(3), c.getString(4)});
        c.close();
        c = store.query("SELECT type,item_id,status FROM wrong", null);
        while (c.moveToNext()) wrongRows.add(new String[]{c.getString(0), c.getString(1), c.getString(2)});
        c.close();
        JSONObject byType = new JSONObject();
        Map<String, List<Integer>> recent = new HashMap<String, List<Integer>>();
        try {
            for (String t : new String[]{"choice", "qa", "retell", "read"}) {
                JSONObject o = new JSONObject(); o.put("count", 0); o.put("recent", new JSONArray()); o.put("avg", 0);
                byType.put(t, o); recent.put(t, new ArrayList<Integer>());
            }
            Set<String> days = new HashSet<String>();
            JSONObject today = new JSONObject();
            today.put("count", 0); today.put("choice", 0); today.put("qa", 0); today.put("retell", 0); today.put("read", 0);
            for (Object[] r : rows) {
                JSONObject res;
                try { res = new JSONObject((String) r[4]); } catch (Exception e) { continue; }
                if (res.optBoolean("unrecognized")) continue;
                String d = day((Double) r[3]);
                days.add(d);
                if ((Double) r[3] >= today0) {
                    today.put("count", today.optInt("count") + 1);
                    today.put((String) r[0], today.optInt((String) r[0]) + 1);
                }
                List<Integer> rc = recent.get((String) r[0]);
                if (rc != null) {
                    double full = (Double) r[2];
                    int pct = (int) Math.round(full != 0 ? (Double) r[1] / full * 100 : 0);
                    rc.add(pct);
                }
            }
            for (String t : recent.keySet()) {
                List<Integer> rc = recent.get(t);
                List<Integer> last = rc.subList(Math.max(0, rc.size() - 10), rc.size());
                int sum = 0; for (int v : last) sum += v;
                JSONObject o = byType.getJSONObject(t);
                o.put("recent", new JSONArray(last)); o.put("count", last.size());
                o.put("avg", last.isEmpty() ? 0 : (int) Math.round((double) sum / last.size()));
            }
            int streak = 0;
            String d = day(now);
            while (days.contains(d)) {
                streak++;
                Calendar cal = Calendar.getInstance();
                cal.setTime(new SimpleDateFormat("yyyy-MM-dd", Locale.US).parse(d));
                cal.add(Calendar.DAY_OF_MONTH, -1);
                d = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(cal.getTime());
            }
            int wrongOpen = 0;
            for (String[] w : wrongRows) if ("open".equals(w[2])) wrongOpen++;
            JSONObject itemsN = new JSONObject();
            for (String t : TYPES) {
                int n = 0;
                for (JSONObject it : items.get(t)) if (ready(it)) n++;
                itemsN.put(t, n);
            }
            return new JSONObject().put("today", today).put("streak", streak).put("by_type", byType)
                    .put("wrong_open", wrongOpen).put("ver", ver).put("items", itemsN);
        } catch (Exception e) {
            return err(e);
        }
    }

    JSONArray wrongbook() {
        ensureLoaded();
        JSONArray out = new JSONArray();
        try {
            android.database.Cursor c = store.query("SELECT type,item_id,wrong_count,right_count FROM wrong WHERE status='open' ORDER BY last_at DESC", null);
            List<String[]> rows = new ArrayList<String[]>();
            while (c.moveToNext()) rows.add(new String[]{c.getString(0), c.getString(1), c.getString(2), c.getString(3)});
            c.close();
            for (String[] w : rows) {
                JSONObject it = item(w[0], w[1]);
                if (it == null) it = new JSONObject();
                Object last = JSONObject.NULL;
                android.database.Cursor a = store.query("SELECT transcript,result FROM attempts WHERE type=? AND item_id=? ORDER BY id DESC LIMIT 1", new String[]{w[0], w[1]});
                if (a.moveToFirst()) {
                    JSONObject l = new JSONObject();
                    l.put("transcript", a.getString(0));
                    try { l.put("result", new JSONObject(a.getString(1))); } catch (Exception e) { l.put("result", new JSONObject()); }
                    last = l;
                }
                a.close();
                String question = it.optString("question", null);
                if (question == null || question.isEmpty()) {
                    JSONObject table = it.optJSONObject("table");
                    if ("gkrecord".equals(w[0]) && table != null) question = table.optString("title", null);
                }
                if ((question == null || question.isEmpty()) && !it.optString("text", "").isEmpty())
                    question = it.optString("text", "").substring(0, Math.min(60, it.optString("text", "").length())) + "…";
                JSONObject o = new JSONObject();
                o.put("type", w[0]); o.put("item_id", w[1]); o.put("wrong_count", Integer.parseInt(w[2])); o.put("right_count", Integer.parseInt(w[3]));
                o.put("question", question == null ? JSONObject.NULL : question);
                o.put("topic", it.optString("topic", ""));
                o.put("options", it.opt("options")); o.put("answer", it.opt("answer")); o.put("ref_answers", it.opt("ref_answers"));
                o.put("answers", it.opt("answers")); o.put("audio", it.opt("audio")); o.put("last", last);
                out.put(o);
            }
        } catch (Exception e) { JSONArray ea = new JSONArray(); ea.put(err(e)); return ea; }
        return out;
    }

    JSONObject examSummary(String examId) {
        ensureLoaded();
        try {
            Map<String, JSONObject> secs = new LinkedHashMap<String, JSONObject>();
            Map<String, List<Double>> acc = new HashMap<String, List<Double>>();
            android.database.Cursor c = store.query("SELECT type,item_id,transcript,answer,result FROM attempts WHERE exam_id=? ORDER BY id", new String[]{examId});
            List<String[]> rows = new ArrayList<String[]>();
            while (c.moveToNext()) rows.add(new String[]{c.getString(0), c.getString(1), c.getString(2), c.getString(3), c.getString(4)});
            c.close();
            for (String[] r : rows) {
                String type = r[0];
                if (!SECTION_NAMES.containsKey(type)) continue;
                JSONObject res;
                try { res = new JSONObject(r[4]); } catch (Exception e) { res = new JSONObject(); }
                JSONObject s = secs.get(type);
                if (s == null) {
                    s = new JSONObject(); s.put("name", SECTION_NAMES.get(type)); s.put("score", 0.0); s.put("full", 0.0); s.put("items", new JSONArray());
                    secs.put(type, s); acc.put(type, new ArrayList<Double>(new ArrayList<Double>()));
                }
                JSONObject it = item(type, r[1]);
                if (it == null) it = new JSONObject();
                JSONArray sItems = s.getJSONArray("items");
                if ("choice".equals(type)) {
                    s.put("full", s.optDouble("full") + 1.5);
                    boolean good = res.optBoolean("correct");
                    if (good) s.put("score", s.optDouble("score") + 1.5);
                    sItems.put(new JSONObject().put("id", r[1]).put("question", it.optString("question", "")).put("options", it.opt("options"))
                            .put("answer", it.optString("answer", "")).put("mine", r[3]).put("correct", good)
                            .put("explain", it.optString("explain", "")).put("text", it.optString("text", "")).put("source", it.optString("source", "")));
                } else if ("gkrecord".equals(type)) {
                    double full = res.optDouble("full", 6);
                    s.put("full", s.optDouble("full") + full);
                    s.put("score", s.optDouble("score") + res.optDouble("score", 0));
                    sItems.put(new JSONObject().put("id", r[1]).put("question", it.optString("topic", "")).put("mine", res.opt("mine"))
                            .put("answers", it.opt("answers")).put("cells", res.opt("cells")).put("correct", res.optDouble("score", 0) / full >= 0.72)
                            .put("score", res.opt("score")).put("full", full).put("table", it.opt("table")).put("source", it.optString("source", "")));
                } else {
                    double full = res.optDouble("full", 0);
                    if (full == 0) full = DEFAULT_FULL.containsKey(type) ? DEFAULT_FULL.get(type) : 0;
                    s.put("full", s.optDouble("full") + full);
                    if (res.optBoolean("unrecognized")) {
                        sItems.put(new JSONObject().put("id", r[1]).put("question", it.optString("question", it.optString("topic", ""))).put("mine", r[2])
                                .put("correct", false).put("unrecognized", true)
                                .put("ref", it.opt("ref_answers") != null ? it.opt("ref_answers") : it.optString("sample", ""))
                                .put("source", it.optString("source", "")).put("score", 0).put("full", full));
                    } else {
                        double sc = res.optDouble("score", 0);
                        s.put("score", s.optDouble("score") + sc);
                        double rfull = res.optDouble("full", 0);
                        sItems.put(new JSONObject().put("id", r[1]).put("question", it.optString("question", it.optString("topic", ""))).put("mine", r[2])
                                .put("correct", rfull != 0 && sc / rfull >= 0.72).put("score", round1(sc)).put("full", rfull)
                                .put("ref", it.opt("ref_answers") != null ? it.opt("ref_answers") : it.optString("sample", ""))
                                .put("source", it.optString("source", "")).put("issues", res.opt("issues") != null ? res.opt("issues") : new JSONArray())
                                .put("comment", res.optString("comment", "")));
                    }
                }
            }
            for (String k : new ArrayList<String>(secs.keySet())) {
                JSONObject s = secs.get(k);
                if (s.optDouble("full") != 0) s.put("score", round1(s.optDouble("score")));
                else secs.remove(k);
            }
            boolean gk = examId.startsWith("G");
            for (String k : secs.keySet()) if (k.startsWith("gk")) gk = true;
            if (gk) {
                for (String k : secs.keySet()) {
                    JSONObject s = secs.get(k);
                    if (!GK_SECTION_FULL.containsKey(k)) continue;
                    double target = GK_SECTION_FULL.get(k);
                    if (s.optDouble("full") != 0 && target != s.optDouble("full")) {
                        s.put("score", round1(s.optDouble("score") * target / s.optDouble("full")));
                        JSONArray its = s.getJSONArray("items");
                        for (int i = 0; i < its.length(); i++) {
                            JSONObject it = its.getJSONObject(i);
                            if (it.optDouble("full") != 0) {
                                it.put("score", round1(it.optDouble("score") * target / it.optDouble("full")));
                                it.put("full", target);
                            }
                        }
                        s.put("full", target);
                    }
                }
            }
            double total = 0, full = 0;
            for (JSONObject s : secs.values()) { total += s.optDouble("score"); full += s.optDouble("full"); }
            boolean done = gk ? secs.containsKey("gkqa") : (secs.containsKey("retell") && secs.containsKey("read"));
            int wrong = 0;
            for (JSONObject s : secs.values()) {
                JSONArray its = s.getJSONArray("items");
                for (int i = 0; i < its.length(); i++) if (!its.getJSONObject(i).optBoolean("correct")) wrong++;
            }
            Double started = null;
            android.database.Cursor sc = store.query("SELECT created_at FROM attempts WHERE exam_id=? ORDER BY id LIMIT 1", new String[]{examId});
            if (sc.moveToFirst()) started = sc.getDouble(0);
            sc.close();
            JSONObject out = new JSONObject().put("id", examId).put("done", done).put("kind", gk ? "gaokao" : "zhongkao")
                    .put("sections", new JSONObject(secs)).put("total", round1(total)).put("full", round1(full)).put("wrong", wrong);
            out.put("started", started == null ? JSONObject.NULL : started);
            return out;
        } catch (Exception e) { return err(e); }
    }

    JSONArray exams() {
        JSONArray out = new JSONArray();
        android.database.Cursor c = store.query("SELECT DISTINCT exam_id FROM attempts WHERE exam_id IS NOT NULL AND exam_id!='' ORDER BY id DESC", null);
        List<String> ids = new ArrayList<String>();
        while (c.moveToNext()) ids.add(c.getString(0));
        c.close();
        List<String> last = ids.subList(Math.max(0, ids.size() - 30), ids.size());
        for (String id : last) out.put(examSummary(id));
        return out;
    }

    // ===================== 识别 =====================
    private static final Pattern BAD_WORDS = Pattern.compile("\\b(fuck\\w*|shit\\w*|bitch\\w*|cunt\\w*|dick\\w*|asshole\\w*|bastard\\w*|nigg\\w*|penis|vagina)\\b", Pattern.CASE_INSENSITIVE);
    private static final Pattern NON_WORD = Pattern.compile("[^a-z0-9']");

    JSONObject transcribe(byte[] body) {
        byte[] pcm = Asr.pcmFromWav(body);
        Asr.Result r = asr.probe(pcm, pcm.length);
        String engine = "none";
        if (!r.silent) {
            // 1) 在线（qwen3-asr-flash：快、准）；2) 失败/无网 → Vosk 离线（慢一点，但能用）
            String text = cloud.recognize(pcm, pcm.length);
            if (text != null) {
                r.text = text;
                r.words = Timing.assign(text, pcm, pcm.length);
                engine = "qwen";
            } else {
                r = asr.recognize(pcm, pcm.length);
                engine = "vosk";
            }
        }
        // 幻觉循环（同一短语重复 N 遍）→ 当作没识别到
        List<int[]> words = r.words;
        List<String> ws = new ArrayList<String>();
        List<String> rawW = new ArrayList<String>();
        for (int[] w : words) { String t = wordAt(r.text, w[0]); rawW.add(t); ws.add(NON_WORD.matcher(t.toLowerCase()).replaceAll("")); }
        String why = "";
        int n = ws.size();
        if (n >= 6) {
            for (int p = 1; p <= 6 && p < n; p++) {
                List<String> head = ws.subList(0, p);
                int i = p;
                while (i + p <= n && ws.subList(i, i + p).equals(head)) i += p;
                if (i >= 3 * p && i >= 0.8 * n) { why = "loop:" + join(rawW.subList(0, p), " "); break; }
            }
        }
        JSONArray jw = new JSONArray();
        String t = r.text;
        if (!why.isEmpty()) { t = ""; words = new ArrayList<int[]>(); }
        else if (BAD_WORDS.matcher(t).find()) {
            for (int i = 0; i < rawW.size(); i++) if (BAD_WORDS.matcher(rawW.get(i)).find()) rawW.set(i, "***");
            t = BAD_WORDS.matcher(t).replaceAll("***");
        }
        for (int i = 0; i < words.size(); i++) {
            int[] w = words.get(i);
            try { jw.put(new JSONObject().put("w", i < rawW.size() ? rawW.get(i) : "").put("s", w[1] / 1000.0).put("e", w[2] / 1000.0)); } catch (Exception ignore) {}
        }
        try {
            return new JSONObject().put("text", t).put("words", jw).put("dur", round1(r.dur)).put("rms", Math.round(r.rms))
                    .put("silent", t.trim().isEmpty()).put("why", why + (r.why.isEmpty() ? "" : " " + r.why)).put("engine", engine);
        } catch (Exception e) { return err(e); }
    }

    /** 中文语音识别（AI 助手"按住说话"用）：只走在线 qwen，失败不退回 Vosk（Vosk 是英文小模型，中文会出乱码）。 */
    JSONObject transcribeZh(byte[] body) {
        byte[] pcm = Asr.pcmFromWav(body);
        double dur = pcm.length / 32000.0;
        try {
            Asr.Result r = asr.probe(pcm, pcm.length);
            dur = r.dur;
            if (r.silent) return new JSONObject().put("text", "").put("silent", true).put("dur", round1(dur));
        } catch (Exception ignore) {}
        String text = cloud.recognize(pcm, pcm.length, "zh");
        if (text == null) return err(new Exception(cloud.enabled() ? "语音识别没成功（需要联网），请直接打字" : "没有配置语音识别的 key（k8_config.json 的 dashscope_key）"));
        String t = BAD_WORDS.matcher(text).replaceAll("***");
        try {
            return new JSONObject().put("text", t).put("engine", "qwen").put("dur", round1(dur));
        } catch (Exception e) { return err(e); }
    }

    /** Vosk 的 text 是空格分开的小写词串，按序号取第 i 个词（** 的词也在同一位置）。 */
    private static String wordAt(String text, int idx) {
        if (text == null) return "";
        String[] parts = text.trim().split("\\s+");
        return idx < parts.length ? parts[idx] : "";
    }

    // ===================== 评分 =====================
    static double round1(double x) { return Math.round(x * 10.0) / 10.0; }
    static double round2(double x) { return Math.round(x * 100.0) / 100.0; }
    static JSONObject err(Throwable e) { try { return new JSONObject().put("error", String.valueOf(e).substring(0, Math.min(200, String.valueOf(e).length()))); } catch (Exception x) { return new JSONObject(); } }

    private static String join(List<String> xs, String sep) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < xs.size(); i++) { if (i > 0) sb.append(sep); sb.append(xs.get(i)); }
        return sb.toString();
    }

    private static List<int[]> wordTimes(Object wordsOpt) {
        List<int[]> out = new ArrayList<int[]>();
        if (!(wordsOpt instanceof JSONArray)) return out;
        JSONArray ws = (JSONArray) wordsOpt;
        for (int i = 0; i < ws.length(); i++) {
            JSONObject w = ws.optJSONObject(i);
            if (w == null) continue;
            out.add(new int[]{i, (int) Math.round(w.optDouble("s", 0) * 1000), (int) Math.round(w.optDouble("e", 0) * 1000)});
        }
        return out;
    }

    /** 词文本（带标点），用于判断停顿是不是句末自然停顿。 */
    private static List<String> wordTexts(Object wordsOpt) {
        List<String> out = new ArrayList<String>();
        if (!(wordsOpt instanceof JSONArray)) return out;
        JSONArray ws = (JSONArray) wordsOpt;
        for (int i = 0; i < ws.length(); i++) {
            JSONObject w = ws.optJSONObject(i);
            if (w != null) out.add(w.optString("w", ""));
        }
        return out;
    }

    private static JSONObject unrecognized(String tr) {
        try { return new JSONObject().put("unrecognized", true).put("transcript", tr).put("msg", "没识别到英语内容，请靠近麦克风、读大声一点再试。"); }
        catch (Exception e) { return new JSONObject(); }
    }

    JSONObject gradeRead(JSONObject item, String tr, JSONArray words, double duration) {
        JSONObject r = alignToJson(Scoring.alignReading(item.optString("text", ""), tr, wordTimes(words), wordTexts(words), duration));
        if (tr.trim().isEmpty()) return unrecognized(tr);
        String fb = Llm.chat("", "你是中考英语听说机考的评分老师。学生朗读下面短文，这是语音识别结果。\n原文：" + item.optString("text", "") + "\n识别：" + tr +
                String.format("\n指标：完整度 %.0f%%，漏读/读错：%s，语速 %d 词/分，长停顿 %d 处。\n", r.optDouble("coverage") * 100, join(jsonStrings(r.optJSONArray("missed")), ", "), r.optInt("wpm"), r.optInt("pauses3")) +
                "要求：只看漏读/读错的词，不要评价数字格式或拼写差异；用 2 句中文、以鼓励为主，指出最该改进的 1–2 个具体词；不要罗列分数。", 0.5, 200, 20);
        try { r.put("feedback", fb == null ? "" : fb); r.put("transcript", tr); } catch (Exception ignore) {}
        return r;
    }

    private static List<String> jsonStrings(JSONArray a) {
        List<String> out = new ArrayList<String>();
        if (a == null) return out;
        for (int i = 0; i < a.length(); i++) out.add(a.optString(i, ""));
        return out;
    }

    private static JSONObject alignToJson(Map<String, Object> m) {
        JSONObject o = new JSONObject();
        for (Map.Entry<String, Object> e : m.entrySet()) {
            try { o.put(e.getKey(), e.getValue() == null ? JSONObject.NULL : e.getValue()); } catch (Exception ignore) {}
        }
        return o;
    }

    /** 只由代词/问题里已有的词组成的关键词组不算要点（宁可多给分）。 */
    static List<String[]> meaningfulKeywords(JSONObject item) {
        JSONArray kws = item.optJSONArray("keywords");
        List<String[]> out = parseKeywords(kws);
        if (out.isEmpty()) return out;
        Set<String> q = new HashSet<String>();
        for (String w : Scoring.normTokens(item.optString("question", ""))) q.add(Scoring.stem(w));
        List<String[]> keep1 = new ArrayList<String[]>();
        boolean anyC = false;
        for (String[] g : out) {
            boolean c = !Scoring.contentWords(Scoring.join(g, " ")).isEmpty();
            if (!c) for (String x : g) if (x != null && x.matches(".*\\d.*")) { c = true; break; }
            if (c) { keep1.add(g); anyC = true; }
        }
        List<String[]> kws2 = anyC && !keep1.isEmpty() ? keep1 : out;
        List<String[]> out2 = new ArrayList<String[]>();
        for (String[] g : kws2) {
            List<String> c = Scoring.contentWords(Scoring.join(g, " "));
            boolean allInQ = !c.isEmpty();
            for (String w : c) if (!q.contains(Scoring.stem(w))) { allInQ = false; break; }
            if (allInQ) continue;
            out2.add(g);
        }
        return out2.isEmpty() ? kws2 : out2;
    }

    /** keywords 是嵌套数组 [[...],[...]]（每组任一词命中即算）。 */
    static List<String[]> parseKeywords(JSONArray kws) {
        List<String[]> out = new ArrayList<String[]>();
        if (kws == null) return out;
        for (int i = 0; i < kws.length(); i++) {
            JSONArray g = kws.optJSONArray(i);
            if (g != null) {
                List<String> l = new ArrayList<String>();
                for (int j = 0; j < g.length(); j++) l.add(g.optString(j, ""));
                out.add(l.toArray(new String[0]));
            } else {
                String s = kws.optString(i, "");
                if (!s.isEmpty()) out.add(new String[]{s});
            }
        }
        return out;
    }

    JSONObject gradeQa(JSONObject item, String tr, boolean strict) {
        if (tr.trim().isEmpty()) return unrecognized(tr);
        Map<String, Object> km = Scoring.keywordHits(keywordsOf(item), tr);
        int hit = (Integer) km.get("hit"), total = (Integer) km.get("total");
        double k = total != 0 ? (double) hit / total : 0;
        double score = (total != 0 && k >= 1.0) ? 2 : (k > 0 ? 1 : 0);
        JSONObject r = new JSONObject();
        try {
            r.put("k", round2(k)); r.put("hits", new JSONArray((List<String>) km.get("hits"))); r.put("missing", new JSONArray((List<String>) km.get("missing")));
            r.put("score", score); r.put("full", 2);
            JSONArray refA = item.optJSONArray("ref_answers");
            List<String> ra = jsonStrings(refA);
            JSONObject j = Llm.chatJson("听后回答题。问题：" + item.optString("question", "") + "\n原文：" + item.optString("text", "") + "\n参考答案：" + Scoring.join(ra.toArray(new String[0]), " / ") +
                    "\n学生口头回答（识别）：" + tr + "\n请判断：1) hits: 学生答对的关键信息（中文短语数组）；2) missing: 漏掉的关键信息（中文短语数组）；" +
                    "3) issues: 时态/人称/结构问题数组（中文，每条 ≤15 字，没有就空数组；注意：短语回答和完整句子都算对，首字母大小写、标点、数字格式、缩写展开都不算问题）；" +
                    "4) score2: 0、1 或 2（关键信息完整=2，部分=1，没有=0）。\n输出格式：{\"hits\":[],\"missing\":[],\"issues\":[],\"score2\":1}", 25);
            if (j != null) {
                r.put("hits_cn", j.opt("hits_cn") != null ? j.opt("hits_cn") : j.optJSONArray("hits"));
                r.put("missing_cn", j.optJSONArray("missing"));
                r.put("issues", j.optJSONArray("issues") != null ? j.optJSONArray("issues") : new JSONArray());
                int s2 = j.optInt("score2", -1);
                JSONArray missingCn = j.optJSONArray("missing");
                boolean missingEmpty = missingCn == null || missingCn.length() == 0;
                if (s2 >= 0 && Math.abs(s2 - score) == 1 && ((s2 > score) == missingEmpty)) score = s2;
            }
            r.put("score", score);
            r.put("band", Scoring.band(score, 2));
            if (strict) {
                JSONArray issues = r.optJSONArray("issues");
                score = Math.max(0, score - 0.25 * (issues == null ? 0 : issues.length()));
                r.put("score", round2(score)); r.put("band", Scoring.band(score, 2));
            }
            r.put("transcript", tr);
            r.put("ref_answers", refA != null ? refA : new JSONArray());
        } catch (Exception e) { return err(e); }
        return r;
    }

    JSONObject gradeRetell(JSONObject item, String tr, JSONArray words, double duration, double full) {
        if (tr.trim().isEmpty()) return unrecognized(tr);
        JSONArray pts = item.optJSONArray("points");
        if (pts == null) pts = new JSONArray();
        Map<String, Object> loc = Scoring.scoreRetellLocal(pts, item.optString("opening", ""), tr);
        boolean openingHit = (Boolean) loc.get("opening_hit");
        List<Object> hitIds = new ArrayList<Object>((List<Object>) loc.get("hit_ids"));
        int extras = 0; double sr = 1.0; JSONArray issues = new JSONArray(); String comment = "";
        JSONObject j = Llm.chatJson(String.format("听后转述题（%d 分）。独白原文：%s\n开头句：%s\n要点清单（id: 要点）：\n%s\n\n学生转述（识别）：%s\n", (int) full, item.optString("text", ""), item.optString("opening", ""), pointsList(pts), tr) +
                "请判断：1) opening: 学生是否说出开头句（允许小差异）true/false；2) hit_ids: 命中的要点 id 数组（同义替换算命中）；" +
                "3) extras: 导图之外、与原文一致的正确补充信息条数（整数）；4) sentence_ratio: 用完整句子表达的要点比例（0~1，小数）；" +
                "5) issues: 人称/时态/语法问题数组（中文，每条 ≤15 字，最多 4 条）；6) comment: 一句中文总评（≤40 字）。\n" +
                "输出：{\"opening\":true,\"hit_ids\":[1,2],\"extras\":1,\"sentence_ratio\":0.9,\"issues\":[],\"comment\":\"\"}", 30);
        if (j != null) {
            openingHit = j.optBoolean("opening", openingHit) || openingHit;
            Set<String> ids = new HashSet<String>();
            for (int i = 0; i < pts.length(); i++) ids.add(String.valueOf(pts.optJSONObject(i).opt("id")));
            Set<String> hits = new HashSet<String>();
            JSONArray hj = j.optJSONArray("hit_ids");
            if (hj != null) for (int i = 0; i < hj.length(); i++) { String h = String.valueOf(hj.opt(i)); if (ids.contains(h)) hits.add(h); }
            for (Object x : hitIds) hits.add(String.valueOf(x));
            List<String> hl = new ArrayList<String>(hits);
            Collections.sort(hl, new Comparator<String>() { @Override public int compare(String a, String b) { return Integer.compare(toInt(a), toInt(b)); } });
            hitIds = new ArrayList<Object>();
            boolean allDigits = true;
            for (int i = 0; i < pts.length(); i++) if (!String.valueOf(pts.optJSONObject(i).opt("id")).matches("\\d+")) { allDigits = false; break; }
            for (String h : hl) hitIds.add(allDigits ? (Object) Integer.valueOf(toInt(h)) : (Object) h);
            extras = Math.max(0, Math.min(2, j.optInt("extras", 0)));
            sr = Math.max(0.0, Math.min(1.0, j.optDouble("sentence_ratio", 1.0)));
            JSONArray ji = j.optJSONArray("issues");
            if (ji != null) for (int i = 0; i < ji.length() && i < 4; i++) issues.put(ji.opt(i));
            comment = j.optString("comment", "");
        }
        double h = pts.length() != 0 ? (double) hitIds.size() / pts.length() : 0;
        double contentScore = 1.0 * (openingHit ? 1 : 0) + 3.5 * h + 1.5 * Math.min(1, extras / 2.0);
        int nPtIssue = 0;
        for (int i = 0; i < issues.length(); i++) { String s = issues.optString(i, ""); if (s.contains("人称") || s.contains("时态")) nPtIssue++; }
        double lang = 4.0 - 0.6 * (1 - sr) * 4 - 0.3 * Math.min(nPtIssue, 3);
        lang = Math.max(0.0, lang);
        Map<String, Object> fl = Scoring.alignReading(item.optString("text", ""), tr, wordTimes(words), wordTexts(words), duration);
        lang = Math.max(0.0, lang - 0.1 * (Integer) fl.get("pauses3") - 0.2 * (Integer) fl.get("repeats"));
        lang = lang * (h >= 0.5 ? 1.0 : Math.max(0.0, h * 2));
        double score = round1((contentScore + lang) * full / 10.0);
        List<String> missedPts = new ArrayList<String>();
        Set<String> hitStr = new HashSet<String>();
        for (Object x : hitIds) hitStr.add(String.valueOf(x));
        for (int i = 0; i < pts.length(); i++) {
            JSONObject p = pts.optJSONObject(i);
            if (!hitStr.contains(String.valueOf(p.opt("id")))) missedPts.add(p.optString("text", ""));
        }
        try {
            return new JSONObject().put("opening_hit", openingHit).put("hit_ids", new JSONArray(hitIds)).put("missed_points", new JSONArray(missedPts))
                    .put("h", round2(h)).put("extras", extras).put("sentence_ratio", round2(sr)).put("issues", issues).put("comment", comment)
                    .put("content_score", round1(contentScore)).put("lang_score", round1(lang)).put("wpm", fl.get("wpm")).put("pauses3", fl.get("pauses3"))
                    .put("repeats", fl.get("repeats")).put("duration", round1(duration)).put("score", score).put("full", full)
                    .put("band", Scoring.band(score, full)).put("transcript", tr);
        } catch (Exception e) { return err(e); }
    }

    private static int toInt(String s) { try { return Integer.parseInt(s); } catch (Exception e) { return 0; } }

    private static String pointsList(JSONArray pts) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < pts.length(); i++) { JSONObject p = pts.optJSONObject(i); if (p == null) continue; sb.append(p.opt("id")).append(": ").append(p.optString("text", "")).append('\n'); }
        return sb.toString();
    }

    JSONObject gradeRecord(JSONObject item, JSONArray mine) {
        List<String> answers = jsonStrings(item.optJSONArray("answers"));
        List<List<String>> alts = new ArrayList<List<String>>();
        JSONObject table = item.optJSONObject("table");
        JSONArray rows = table == null ? null : table.optJSONArray("rows");
        if (rows != null) {
            for (int i = 0; i < rows.length(); i++) {
                JSONArray row = rows.optJSONArray(i);
                if (row == null) continue;
                for (int j = 0; j < row.length(); j++) {
                    JSONObject cell = row.optJSONObject(j);
                    if (cell != null && cell.optBoolean("blank")) alts.add(jsonStrings(cell.optJSONArray("alts")));
                }
            }
        }
        double sc = 0;
        JSONArray cells = new JSONArray(), mineA = new JSONArray();
        try {
            for (int i = 0; i < answers.size(); i++) {
                String m = mine != null && i < mine.length() ? mine.optString(i, "") : "";
                String nm = Scoring.join(Scoring.normTokens(m), " "), na = Scoring.join(Scoring.normTokens(answers.get(i)), " ");
                List<String> al = i < alts.size() ? alts.get(i) : new ArrayList<String>();
                boolean ok = !nm.isEmpty() && (nm.equals(na) || eqAnyAlt(nm, al) || ((nm.startsWith(na + " ") || nm.endsWith(" " + na)) && nm.split(" ").length - na.split(" ").length <= 2));
                sc += ok ? 1.5 : 0;
                cells.put(new JSONObject().put("mine", m).put("answer", answers.get(i)).put("correct", ok));
                mineA.put(m);
            }
            return new JSONObject().put("cells", cells).put("mine", mineA).put("answers", new JSONArray(answers)).put("score", round1(sc))
                    .put("full", 6.0).put("band", Scoring.band(sc, 6.0)).put("transcript", "");
        } catch (Exception e) { return err(e); }
    }

    private static boolean eqAnyAlt(String nm, List<String> alts) {
        for (String a : alts) if (nm.equals(Scoring.join(Scoring.normTokens(a), " "))) return true;
        return false;
    }

    JSONObject[] grade(JSONObject req) {
        String t = req.optString("type", ""), itemId = req.optString("item_id", "");
        JSONObject item = item(t, itemId);
        if (item == null) return new JSONObject[]{err(new Exception("unknown item")), null};
        String tr = req.optString("transcript", "");
        JSONArray words = req.optJSONArray("words");
        double dur = req.optDouble("duration", 0);
        try {
            if ("choice".equals(t)) {
                String ans = req.optString("answer", "").trim().toUpperCase(Locale.US);
                if (ans.length() > 1) ans = ans.substring(0, 1); else if (ans.isEmpty()) ans = "";
                String key = item.optString("answer", "").trim().toUpperCase(Locale.US);
                key = key.isEmpty() ? "" : key.substring(0, 1);
                boolean ok = ans.equals(key);
                return new JSONObject[]{new JSONObject().put("correct", ok).put("answer", item.opt("answer")).put("score", ok ? 1.5 : 0).put("full", 1.5)
                        .put("band", ok ? "优秀" : "待加强").put("explain", item.optString("explain", "")).put("text", item.optString("text", "")), item};
            }
            if ("read".equals(t)) return new JSONObject[]{gradeRead(item, tr, words, dur), item};
            if ("qa".equals(t) || "gkqa".equals(t)) return new JSONObject[]{gradeQa(item, tr, "exam".equals(req.optString("mode", ""))), item};
            if ("retell".equals(t)) return new JSONObject[]{gradeRetell(item, tr, words, dur, 10), item};
            if ("gkretell".equals(t)) return new JSONObject[]{gradeRetell(item, tr, words, dur, 9), item};
            if ("gkrecord".equals(t)) return new JSONObject[]{gradeRecord(item, req.optJSONArray("answers")), item};
            return new JSONObject[]{err(new Exception("bad type")), item};
        } catch (Exception e) { return new JSONObject[]{err(e), item}; }
    }

    void record(JSONObject req, JSONObject res) {
        String t = req.optString("type", ""), id = req.optString("item_id", "");
        double now = System.currentTimeMillis() / 1000.0;
        store.insertAttempt(t, id, req.optString("mode", "practice"), req.optString("exam_id", ""), req.optString("transcript", ""),
                req.optString("answer", ""), res.toString(), res.optDouble("score", 0), res.optDouble("full", 0), req.optDouble("duration", 0), now);
        if (res.optBoolean("unrecognized")) return;
        boolean good;
        if ("choice".equals(t)) good = res.optBoolean("correct");
        else { double full = res.optDouble("full", 0); good = full != 0 && res.optDouble("score", 0) / full >= 0.72; }
        store.upsertWrong(t, id, good, now);
    }

    // ===================== HTTP =====================
    boolean start() {
        try {
            ss = new ServerSocket();
            ss.setReuseAddress(true);
            ss.bind(new InetSocketAddress("127.0.0.1", PORT));
            Thread t = new Thread(new Runnable() { @Override public void run() { acceptLoop(); } }, "k8-http");
            t.setDaemon(true);
            t.start();
            Log.i(TAG, "server on 127.0.0.1:" + PORT);
            return true;
        } catch (IOException e) {
            Log.e(TAG, "server bind failed", e);
            return false;
        }
    }

    void stop() { try { if (ss != null) ss.close(); } catch (Exception ignore) {} }

    private void acceptLoop() {
        while (!ss.isClosed()) {
            Socket s;
            try { s = ss.accept(); } catch (IOException e) { break; }
            Thread t = new Thread(new Runnable() { @Override public void run() { handle(s); } }, "k8-conn");
            t.setDaemon(true);
            t.start();
        }
    }

    static final class Req {
        String method, path;
        Map<String, String> q = new HashMap<String, String>();
        Map<String, String> h = new HashMap<String, String>();
        byte[] body = new byte[0];
        String param(String k, String d) { String v = q.get(k); return v == null ? d : v; }
    }

    private static String readLine(InputStream in) throws IOException {
        ByteArrayOutputStream bo = new ByteArrayOutputStream(128);
        int prev = -1;
        while (true) {
            int b = in.read();
            if (b < 0) { if (bo.size() == 0) return null; break; }
            if (b == '\n') break;
            if (b != '\r') bo.write(b);
        }
        return new String(bo.toByteArray(), StandardCharsets.ISO_8859_1);
    }

    private static void readFully(InputStream in, byte[] buf, int off, int len) throws IOException {
        int done = 0;
        while (done < len) {
            int r = in.read(buf, off + done, len - done);
            if (r < 0) throw new IOException("eof");
            done += r;
        }
    }

    private void handle(Socket s) {
        try {
            s.setTcpNoDelay(true);
            s.setSoTimeout(120000);
            InputStream in = new BufferedInputStream(s.getInputStream(), 65536);
            OutputStream out = s.getOutputStream();
            boolean keep = true;
            while (keep) {
                Req r = new Req();
                String line = readLine(in);
                if (line == null) break;
                if (line.isEmpty()) continue;
                String[] parts = line.split(" ");
                if (parts.length < 2) break;
                r.method = parts[0];
                String url = parts[1];
                int qi = url.indexOf('?');
                r.path = qi >= 0 ? url.substring(0, qi) : url;
                if (qi >= 0) for (String kv : url.substring(qi + 1).split("&")) {
                    int eq = kv.indexOf('=');
                    String k = URLDecoder.decode(eq >= 0 ? kv.substring(0, eq) : kv, "UTF-8");
                    String v = eq >= 0 ? URLDecoder.decode(kv.substring(eq + 1), "UTF-8") : "";
                    if (!r.q.containsKey(k)) r.q.put(k, v);
                }
                while (true) {
                    String hl = readLine(in);
                    if (hl == null || hl.isEmpty()) break;
                    int c = hl.indexOf(':');
                    if (c > 0) r.h.put(hl.substring(0, c).trim().toLowerCase(Locale.US), hl.substring(c + 1).trim());
                }
                boolean chunked = r.h.get("transfer-encoding") != null && r.h.get("transfer-encoding").contains("chunked");
                int n = 0;
                try { n = Integer.parseInt(r.h.get("content-length")); } catch (Exception ignore) {}
                if (chunked) {
                    ByteArrayOutputStream bo = new ByteArrayOutputStream();
                    while (true) {
                        String cl = readLine(in);
                        if (cl == null) break;
                        int sz;
                        try { sz = Integer.parseInt(cl.split(";")[0].trim(), 16); } catch (Exception e) { break; }
                        if (sz == 0) { readLine(in); break; }
                        byte[] b = new byte[sz]; readFully(in, b, 0, sz); bo.write(b); readLine(in);
                    }
                    r.body = bo.toByteArray();
                } else if (n > 0) {
                    if (n > 32 * 1024 * 1024) { writeJson(out, 413, err(new Exception("too large")), false); break; }
                    r.body = new byte[n];
                    readFully(in, r.body, 0, n);
                }
                keep = !"close".equals(r.h.get("connection"));
                keep = dispatch(r, out, keep);
            }
            s.close();
        } catch (SocketException e) {
            try { s.close(); } catch (Exception ignore) {}
        } catch (Exception e) {
            Log.w(TAG, "conn: " + e);
            try { s.close(); } catch (Exception ignore) {}
        }
    }

    private interface Body { byte[] bytes() throws Exception; String type(); }

    /** 返回是否继续 keep-alive */
    private boolean dispatch(Req r, final OutputStream out, boolean keep) {
        try {
            String p = r.path;
            if ("GET".equals(r.method)) {
                if (p.equals("/") || p.equals("/index.html")) return sendAsset(out, "web/index.html", "text/html; charset=utf-8", false, r, keep);
                if (p.equals("/app.js")) return sendAsset(out, "web/app.js", "application/javascript; charset=utf-8", false, r, keep);
                if (p.equals("/style.css")) return sendAsset(out, "web/style.css", "text/css; charset=utf-8", false, r, keep);
                if (p.equals("/chat.html")) return sendAsset(out, "web/chat.html", "text/html; charset=utf-8", false, r, keep);
                if (p.equals("/chat.js")) return sendAsset(out, "web/chat.js", "application/javascript; charset=utf-8", false, r, keep);
                if (p.equals("/mic.js")) return sendAsset(out, "web/mic.js", "application/javascript; charset=utf-8", false, r, keep);   // 麦克风语音输入（chat + lookup 共用）
                if (p.equals("/lookup.html")) return sendAsset(out, "web/lookup.html", "text/html; charset=utf-8", false, r, keep);   // 查一查
                if (p.startsWith("/audio/")) {
                    String name = p.substring(7);
                    if (!name.matches("[A-Za-z0-9_.-]+")) return writeJson(out, 404, err(new Exception("bad name")), keep);
                    return sendAsset(out, "audio/" + name, "audio/mpeg", true, r, keep);
                }
                if (p.equals("/api/health")) {
                    JSONObject o = new JSONObject().put("ok", true).put("loaded", loaded).put("asr", asr.ready()).put("asr_error", asr.error() == null ? "" : asr.error())
                            .put("llm_key", !Llm.key.isEmpty()).put("cloud_asr", cloud.enabled()).put("asr_cooldown", cloud.inCooldown()).put("ver", ver)
                            .put("assistant", !Llm.key.isEmpty()).put("assistant_model", Llm.chatFreeModel).put("assistant_deep_model", Llm.model).put("tts", !Llm.key.isEmpty());
                    return writeJson(out, 200, o, keep);
                }
                if (p.equals("/api/home")) return writeJson(out, 200, stats(), keep);
                if (p.equals("/api/items")) {
                    int cnt = Integer.parseInt(r.param("count", "5"));
                    Set<String> ex = new HashSet<String>();
                    for (String x : r.param("exclude", "").split(",")) if (!x.isEmpty()) ex.add(x);
                    String topic = r.param("topic", ""); String readId = r.param("read_id", ""); String prefer = r.param("prefer", "");
                    return writeJson(out, 200, pickItems(r.param("type", "qa"), cnt, topic.isEmpty() ? null : topic, ex, r.param("bygroup", "0"),
                            readId.isEmpty() ? null : readId, prefer.isEmpty() ? null : prefer), keep);
                }
                if (p.equals("/api/item")) {
                    JSONObject it = item(r.param("type", ""), r.param("id", ""));
                    return writeJson(out, 200, it != null ? it : err(new Exception("not found")), keep);
                }
                if (p.equals("/api/papers")) return writeJson(out, 200, papers, keep);
                if (p.equals("/api/wrongbook")) return writeJson(out, 200, wrongbook(), keep);
                if (p.equals("/api/exam")) return writeJson(out, 200, examSummary(r.param("id", "")), keep);
                if (p.equals("/api/exams")) return writeJson(out, 200, exams(), keep);
                if (p.equals("/api/topics")) {
                    List<String> ts = new ArrayList<String>();
                    Set<String> seen = new HashSet<String>();
                    for (JSONObject it : items.get(r.param("type", "qa"))) { String t = it.optString("topic", ""); if (!t.isEmpty() && seen.add(t)) ts.add(t); }
                    Collections.sort(ts);
                    return writeJson(out, 200, new JSONArray(ts), keep);
                }
                return writeJson(out, 404, err(new Exception("not found")), keep);
            }
            if ("POST".equals(r.method)) {
                if (p.equals("/api/chat")) return chatStream(r, out);
                if (p.equals("/api/tts")) return tts(r, out);
                if (p.equals("/api/transcribe")) {
                    return "zh".equals(r.param("lang", "en")) ? writeJson(out, 200, transcribeZh(r.body), false) : writeJson(out, 200, transcribe(r.body), keep);
                }
                JSONObject data;
                try { data = new JSONObject(new String(r.body, StandardCharsets.UTF_8)); }
                catch (Exception e) { data = new JSONObject(); }
                if (p.equals("/api/grade")) {
                    JSONObject[] g = grade(data);
                    if (!g[0].has("error")) record(data, g[0]);
                    return writeJson(out, 200, g[0], keep);
                }
                if (p.equals("/api/wrongbook/master")) {
                    store.master(data.optString("type", ""), data.optString("item_id", ""));
                    return writeJson(out, 200, new JSONObject().put("ok", 1), keep);
                }
                return writeJson(out, 404, err(new Exception("not found")), keep);
            }
            return writeJson(out, 405, err(new Exception("method")), keep);
        } catch (Exception e) {
            Log.w(TAG, "dispatch " + r.path + ": " + e);
            try { return writeJson(out, 500, err(e), keep); } catch (Exception e2) { return false; }
        }
    }

    // ===================== AI 学习助手 =====================
    private static final String FALLBACK_PROMPT = "你是「AI 学习助手」，面对的是一名中国初中生。用简体中文、大白话、分步骤讲解，先讲思路再给答案。内容必须适合未成年人。";

    /** 上游在"还没开始回数据"阶段就失败：可以换另一个模型重试；fatal = 请求本身被拒（参数/内容问题），换模型也没用 */
    private static final class ChatStartFail extends Exception {
        final boolean fatal;
        ChatStartFail(String m, boolean f) { super(m); fatal = f; }
    }

    private String assistantPrompt(boolean voice) {
        String base = FALLBACK_PROMPT;
        try { base = new String(readAssetOrOverride("web/assistant_prompt.txt"), StandardCharsets.UTF_8); } catch (Exception ignore) {}
        if (voice) base += "\n\n【这次回答要朗读给学生听】按上面「朗读模式」那一条回答：口语化、150 字以内、不用标题/列表/表格/代码块、不画图，公式用口语说。";
        return base;
    }

    /** 历史太长时只留最近的消息（按字数，最多 24 条），免得越聊越慢、越聊越贵。 */
    private static JSONArray trimMessages(JSONArray in) {
        try {
            JSONArray out = new JSONArray();
            if (in == null) return out;
            ArrayList<JSONObject> keep = new ArrayList<JSONObject>();
            int budget = 14000;
            for (int i = in.length() - 1; i >= 0; i--) {
                JSONObject m = in.optJSONObject(i);
                if (m == null) continue;
                String role = m.optString("role", ""), c = m.optString("content", "");
                if (c.trim().isEmpty() || !(role.equals("user") || role.equals("assistant"))) continue;
                if (keep.size() > 0 && budget - c.length() < 0) break;
                keep.add(m);
                budget -= c.length();
                if (keep.size() >= 24) break;
            }
            for (int i = keep.size() - 1; i >= 0; i--) out.put(keep.get(i));
            return out;
        } catch (Exception e) {
            return new JSONArray();
        }
    }

    private static String upstreamMsg(int code, InputStream is) {
        String resp = "";
        try { if (is != null) resp = new String(readAll(is), StandardCharsets.UTF_8); } catch (Exception ignore) {}
        String msg = resp;
        try { msg = new JSONObject(resp).getJSONObject("error").optString("message", resp); } catch (Exception ignore) {}
        if (msg.length() > 160) msg = msg.substring(0, 160);
        return "AI 接口返回 " + code + "：" + msg;
    }

    private static void emit(OutputStream out, JSONObject j) throws IOException {
        out.write((j.toString() + "\n").getBytes(StandardCharsets.UTF_8));
        out.flush();
    }

    /** 学习助手问答（流式）。网页 POST {"messages":[{role,content}...],"deep":是否深度思考,"voice":是否语音模式}。
     *  平时先用免费模型 glm-4.5-flash，勾了深度思考先用套餐模型；一方忙不过来（429/5xx/断网）自动换另一方。
     *  回给网页的是一行一个 JSON：{"m":模型} {"c":"正文片段"} {"r":"思考片段"} {"d":1} 结束；出错时 {"e":"原因"} 或普通 JSON {"error":..}。 */
    private boolean chatStream(Req r, OutputStream out) {
        try {
            return chatStream0(r, out);
        } catch (IOException e) {
            return false;   // 网页已经关了 / 点了停止
        }
    }

    private boolean chatStream0(Req r, OutputStream out) throws IOException {
        JSONObject data;
        try { data = new JSONObject(new String(r.body, StandardCharsets.UTF_8)); } catch (Exception e) { return writeJson(out, 400, err(new Exception("bad json")), false); }
        JSONArray msgs = trimMessages(data.optJSONArray("messages"));
        if (msgs.length() == 0) return writeJson(out, 400, err(new Exception("no messages")), false);
        if (Llm.key.isEmpty()) return writeJson(out, 200, err(new Exception("还没配置 AI 的 key：把智谱的 key 写进 k8_config.json 的 glm_key")), false);
        boolean planFirst = data.optBoolean("deep", false);
        String system = assistantPrompt(data.optBoolean("voice", false));
        String[] urls = planFirst ? new String[]{Llm.url, Llm.chatFreeUrl} : new String[]{Llm.chatFreeUrl, Llm.url};
        String[] models = planFirst ? new String[]{Llm.model, Llm.chatFreeModel} : new String[]{Llm.chatFreeModel, Llm.model};
        int[] toks = planFirst ? new int[]{8000, 5000} : new int[]{4000, 8000};
        boolean[] think = planFirst ? new boolean[]{true, false} : new boolean[]{false, true};
        String lastErr = "";
        for (int i = 0; i < 2; i++) {
            try {
                pumpChat(urls[i], models[i], msgs, system, toks[i], think[i], out, i > 0);
                return false;
            } catch (ChatStartFail e) {
                lastErr = e.getMessage();
                Log.w(TAG, "chat " + models[i] + " failed: " + lastErr);
                if (e.fatal) break;
            }
        }
        return writeJson(out, 200, err(new Exception(lastErr.isEmpty() ? "AI 暂时连不上，等一会儿再试" : lastErr)), false);
    }

    /** 向上游发一次流式请求并转发给网页。
     *  上游还没开始回数据就报错 → 抛 ChatStartFail（此时还没给网页写任何东西，可以换模型）；
     *  给网页写数据失败（网页关了 / 点了停止）→ 抛 IOException，调用方直接收工。 */
    private void pumpChat(String upUrl, String model, JSONArray msgs, String system, int maxTokens, boolean think, OutputStream out, boolean retry) throws ChatStartFail, IOException {
        HttpURLConnection c = null;
        boolean started = false;   // 是否已经开始给网页写数据（写了就不能再换模型）
        try {
            JSONArray all = new JSONArray();
            all.put(new JSONObject().put("role", "system").put("content", system));
            for (int i = 0; i < msgs.length(); i++) all.put(msgs.get(i));
            JSONObject body = new JSONObject().put("model", model).put("messages", all).put("stream", true).put("max_tokens", maxTokens);
            body.put("thinking", new JSONObject().put("type", think ? "enabled" : "disabled"));
            byte[] data = body.toString().getBytes(StandardCharsets.UTF_8);
            c = (HttpURLConnection) new URL(upUrl).openConnection(Proxy.NO_PROXY);
            c.setRequestMethod("POST");
            c.setConnectTimeout(15000);
            c.setReadTimeout(90000);
            c.setDoOutput(true);
            c.setRequestProperty("Authorization", "Bearer " + Llm.key);
            c.setRequestProperty("Content-Type", "application/json");
            OutputStream os = c.getOutputStream();
            os.write(data);
            os.close();
            int code = c.getResponseCode();
            if (code != 200) throw new ChatStartFail(upstreamMsg(code, code >= 400 ? c.getErrorStream() : c.getInputStream()), code >= 400 && code < 500 && code != 429 && code != 408);
            BufferedReader br = new BufferedReader(new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8), 8192);
            String line, finish = "";
            boolean any = false;
            while ((line = br.readLine()) != null) {
                if (!line.startsWith("data:")) continue;
                String p = line.substring(5).trim();
                if (p.equals("[DONE]")) break;
                JSONObject j;
                try { j = new JSONObject(p); } catch (Exception e) { continue; }
                JSONArray ch = j.optJSONArray("choices");
                if (ch == null || ch.length() == 0) continue;
                JSONObject c0 = ch.optJSONObject(0);
                JSONObject d = c0 == null ? null : c0.optJSONObject("delta");
                if (d == null) continue;
                String rc = d.optString("reasoning_content", "");
                String cc = d.optString("content", "");
                boolean say = think && !rc.isEmpty();
                if (!say && cc.isEmpty()) continue;
                if (!started) {   // 等到上游真的开始吐字，才给网页发响应头（之前失败都还能换模型）
                    out.write("HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n".getBytes(StandardCharsets.ISO_8859_1));
                    emit(out, new JSONObject().put("m", model).put("retry", retry ? 1 : 0));
                    started = true;
                }
                if (say) emit(out, new JSONObject().put("r", rc));
                if (!cc.isEmpty()) { any = true; emit(out, new JSONObject().put("c", cc)); }
                String fr = c0.optString("finish_reason", "");
                if (!fr.isEmpty()) finish = fr;
            }
            br.close();
            if (!started) throw new ChatStartFail("empty", false);
            emit(out, new JSONObject().put("d", 1).put("finish", finish));
        } catch (IOException e) {
            if (!started) throw new ChatStartFail(String.valueOf(e), false);
            throw e;
        } catch (JSONException e) {
            if (started) throw new IOException(e);
            throw new ChatStartFail(String.valueOf(e), false);
        } finally {
            if (c != null) c.disconnect();
        }
    }

    /** 语音合成（读答案）：网页 POST {"text":"..."}，返回 audio/wav（智谱 glm-tts，走套餐的 coding 接口）。失败回 JSON {"error":..}。 */
    private boolean tts(Req r, OutputStream out) {
        try {
            return tts0(r, out);
        } catch (IOException e) {
            return false;
        }
    }

    private boolean tts0(Req r, OutputStream out) throws IOException {
        JSONObject data;
        try { data = new JSONObject(new String(r.body, StandardCharsets.UTF_8)); } catch (Exception e) { data = new JSONObject(); }
        String text = data.optString("text", "").trim();
        if (text.isEmpty()) return writeJson(out, 400, err(new Exception("no text")), false);
        if (text.length() > 600) text = text.substring(0, 600);
        if (Llm.key.isEmpty()) return writeJson(out, 200, err(new Exception("还没配置 AI 的 key")), false);
        HttpURLConnection c = null;
        try {
            byte[] body = new JSONObject().put("model", Llm.ttsModel).put("input", text).put("voice", Llm.ttsVoice).put("response_format", "wav")
                    .toString().getBytes(StandardCharsets.UTF_8);
            c = (HttpURLConnection) new URL(Llm.ttsUrl).openConnection(Proxy.NO_PROXY);
            c.setRequestMethod("POST");
            c.setConnectTimeout(15000);
            c.setReadTimeout(60000);
            c.setDoOutput(true);
            c.setRequestProperty("Authorization", "Bearer " + Llm.key);
            c.setRequestProperty("Content-Type", "application/json");
            OutputStream os = c.getOutputStream();
            os.write(body);
            os.close();
            int code = c.getResponseCode();
            if (code != 200) return writeJson(out, 200, err(new Exception(upstreamMsg(code, code >= 400 ? c.getErrorStream() : c.getInputStream()))), false);
            byte[] wav = readAll(c.getInputStream());
            if (wav.length < 100) return writeJson(out, 200, err(new Exception("语音合成返回空")), false);
            return write(out, 200, "audio/wav", null, wav, null, "no-store", false);
        } catch (Exception e) {
            Log.w(TAG, "tts: " + e);
            try { return writeJson(out, 200, err(new Exception("语音合成失败：" + e)), false); } catch (IOException e2) { return false; }
        } finally {
            if (c != null) c.disconnect();
        }
    }
    private boolean sendAsset(OutputStream out, String rel, String ctype, boolean cache, Req r, boolean keep) throws IOException {
        byte[] data;
        String etag;
        try { data = readAssetOrOverride(rel); } catch (IOException e) { return writeJson(out, 404, err(new Exception("not found: " + rel)), keep); }
        etag = "\"" + ver + "-" + data.length + "\"";
        if (cache && etag.equals(r.h.get("if-none-match"))) {
            return write(out, 304, null, null, new byte[0], etag, "public, max-age=86400", keep);
        }
        int start = 0, end = data.length - 1, status = 200;
        String rng = r.h.get("range");
        if (rng != null && rng.startsWith("bytes=")) {
            Matcher m = Pattern.compile("bytes=(\\d*)-(\\d*)").matcher(rng);
            if (m.find()) {
                if (!m.group(1).isEmpty()) start = Integer.parseInt(m.group(1));
                if (!m.group(2).isEmpty()) end = Math.min(Integer.parseInt(m.group(2)), end);
                status = 206;
            }
        }
        byte[] body = status == 206 ? java.util.Arrays.copyOfRange(data, start, end + 1) : data;
        String cc = cache ? "public, max-age=86400" : "no-store";
        boolean ok = write(out, status, ctype, status == 206 ? "bytes " + start + "-" + end + "/" + data.length : null, body, cache ? etag : null, cc, keep);
        return ok && keep;
    }

    private boolean writeJson(OutputStream out, int code, JSONObject j, boolean keep) throws IOException {
        byte[] b = j.toString().getBytes(StandardCharsets.UTF_8);
        return write(out, code, "application/json; charset=utf-8", null, b, null, "no-store", keep);
    }

    private boolean writeJson(OutputStream out, int code, JSONArray j, boolean keep) throws IOException {
        byte[] b = j.toString().getBytes(StandardCharsets.UTF_8);
        return write(out, code, "application/json; charset=utf-8", null, b, null, "no-store", keep);
    }

    private boolean write(OutputStream out, int code, String ctype, String contentRange, byte[] body, String etag, String cache, boolean keep) throws IOException {
        StringBuilder sb = new StringBuilder();
        sb.append("HTTP/1.1 ").append(code).append(code == 200 ? " OK" : code == 206 ? " Partial Content" : code == 304 ? " Not Modified" : code == 404 ? " Not Found" : " X").append("\r\n");
        if (ctype != null) sb.append("Content-Type: ").append(ctype).append("\r\n");
        sb.append("Content-Length: ").append(body.length).append("\r\n");
        if (contentRange != null) sb.append("Content-Range: ").append(contentRange).append("\r\n");
        if (etag != null) sb.append("ETag: ").append(etag).append("\r\n");
        sb.append("Cache-Control: ").append(cache).append("\r\n");
        sb.append("Accept-Ranges: bytes\r\n");
        sb.append("Connection: ").append(keep ? "keep-alive" : "close").append("\r\n\r\n");
        out.write(sb.toString().getBytes(StandardCharsets.ISO_8859_1));
        out.write(body);
        out.flush();
        return true;
    }

    static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[65536];
        int r;
        while ((r = in.read(buf)) > 0) bo.write(buf, 0, r);
        return bo.toByteArray();
    }

    static byte[] readFile(File f) throws IOException {
        FileInputStream in = new FileInputStream(f);
        try { return readAll(in); } finally { in.close(); }
    }
}
