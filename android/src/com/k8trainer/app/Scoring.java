package com.k8trainer.app;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 评分（v2 scoring.py 的 Java 移植）：朗读对齐 / 听后回答关键词（含否定守卫）/ 转述要点本地兜底。
 * 只用 Java 7 语法和 API 24 已有的类。
 */
final class Scoring {
    private Scoring() {}

    // ---------------- 文本归一 ----------------
    private static final String[][] EQUIV = {
        {"\\btwo times\\b", "twice"}, {"\\bone time\\b", "once"}, {"\\bthree times\\b", "three times"},
        {"\\b(\\d+) times\\b", "$1 times"},
        {"\\btill\\b", "until"}, {"\\bok\\b", "okay"}, {"\\byeah\\b", "yes"},
        {"\\bcause\\b", "because"}, {"\\bcoz\\b", "because"}, {"\\bcos\\b", "because"},
        {"\\bgonna\\b", "going to"}, {"\\bwanna\\b", "want to"}, {"\\bgotta\\b", "got to"},
        {"\\bmr\\.\\b", "mister"}, {"\\bmrs\\.\\b", "missus"}, {"\\bdr\\.\\b", "doctor"},
        {"\\bcan't\\b", "cannot"}, {"\\bcannot\\b", "can not"}, {"\\bwon't\\b", "will not"},
        {"\\bdon't\\b", "do not"}, {"\\bdoesn't\\b", "does not"}, {"\\bdidn't\\b", "did not"},
        {"\\bisn't\\b", "is not"}, {"\\baren't\\b", "are not"}, {"\\bwasn't\\b", "was not"},
        {"\\bweren't\\b", "were not"}, {"\\bhasn't\\b", "has not"}, {"\\bhaven't\\b", "have not"},
        {"\\bi'm\\b", "i am"}, {"\\bit's\\b", "it is"}, {"\\bthat's\\b", "that is"}, {"\\bthere's\\b", "there is"},
        {"\\bwhat's\\b", "what is"}, {"\\blet's\\b", "let us"}, {"\\bi'll\\b", "i will"}, {"\\bwe'll\\b", "we will"},
        {"\\bhe's\\b", "he is"}, {"\\bshe's\\b", "she is"}, {"\\byou're\\b", "you are"}, {"\\bthey're\\b", "they are"},
        {"\\bi've\\b", "i have"}, {"\\bwe've\\b", "we have"}, {"\\bthey've\\b", "they have"},
        {"\\bwouldn't\\b", "would not"}, {"\\bcouldn't\\b", "could not"}, {"\\bshouldn't\\b", "should not"},
    };
    private static final Pattern[] EQUIV_P = new Pattern[EQUIV.length];
    static {
        for (int i = 0; i < EQUIV.length; i++) EQUIV_P[i] = Pattern.compile(EQUIV[i][0]);
    }
    // 识别易混的近音词：映射到标准词
    private static final String[][] HOMO_ARR = {
        {"add", "at"}, {"awe", "of"}, {"ov", "of"}, {"den", "then"}, {"z", "the"},
        {"wear", "where"}, {"hear", "here"}, {"write", "right"}, {"no", "know"}, {"sea", "see"}, {"bee", "be"},
        {"won", "one"}, {"son", "sun"}, {"meat", "meet"}, {"week", "weak"}, {"weather", "whether"},
        {"hour", "our"}, {"flour", "flower"}, {"peace", "piece"}, {"break", "brake"},
    };
    private static final Set<String>[] HOMOPHONES = new Set[] {
        set("to", "too", "two"), set("their", "there"), set("its", "it"), set("by", "buy", "bye"), set("for", "four"),
    };
    private static final String[] ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ");
    private static final String[] TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split(" ");
    private static final Pattern P_DOTNUM = Pattern.compile("(\\d)[.:](\\d)");
    private static final Pattern P_NUM = Pattern.compile("(?<!\\d)(\\d+)(?!\\d)");
    private static final Pattern P_TOK = Pattern.compile("[a-z']+");

    static Set<String> set(String... xs) { return new HashSet<String>(Arrays.asList(xs)); }

    static String homo(String w) {
        for (String[] h : HOMO_ARR) if (h[0].equals(w)) return h[1];
        return w;
    }

    static String num2words(long n) {
        if (n < 20) return ONES[(int) n];
        if (n < 100) return TENS[(int) (n / 10)] + (n % 10 == 0 ? "" : " " + ONES[(int) (n % 10)]);
        if (n < 1000) return ONES[(int) (n / 100)] + " hundred" + (n % 100 == 0 ? "" : " " + num2words(n % 100));
        StringBuilder sb = new StringBuilder();
        for (char c : String.valueOf(n).toCharArray()) {
            if (sb.length() > 0) sb.append(' ');
            if (c < '0' || c > '9') sb.append(c); else sb.append(ONES[c - '0']);
        }
        return sb.toString();
    }

    /** 文本 -> 小写词元列表（数字转英文、缩写展开、近音词归一）。 */
    static List<String> normTokens(String s) {
        s = " " + (s == null ? "" : s.toLowerCase()) + " ";
        s = P_DOTNUM.matcher(s).replaceAll("$1 $2");
        Matcher m = P_NUM.matcher(s);
        StringBuffer sb = new StringBuffer();
        while (m.find()) {
            String d = m.group(1);
            String w;
            try { w = num2words(Long.parseLong(d)); } catch (Exception e) { w = d; }
            m.appendReplacement(sb, Matcher.quoteReplacement(w));
        }
        m.appendTail(sb);
        s = sb.toString();
        for (int i = 0; i < EQUIV_P.length; i++) s = EQUIV_P[i].matcher(s).replaceAll(EQUIV[i][1]);
        List<String> out = new ArrayList<String>();
        Matcher t = P_TOK.matcher(s);
        while (t.find()) out.add(homo(t.group()));
        return out;
    }

    private static final Set<String> F_PLURALS = set("wolf", "knife", "leaf", "loaf", "half", "calf", "self", "shelf", "thief", "wife", "elf", "scarf", "dwarf", "hoof", "sheaf");

    /** 极简词干：复数/三单/过去式/进行时（与 scoring._stem 一致）。 */
    static String stem(String w) {
        if (w.endsWith("'s") && w.length() >= 3) w = w.substring(0, w.length() - 2);
        w = stripTrailingApos(w);
        if (w.length() == 0) return "";
        if (w.endsWith("ves") && w.length() >= 5 && F_PLURALS.contains(w.substring(0, w.length() - 3) + "f"))
            return w.substring(0, w.length() - 3) + "f";
        if (w.endsWith("ies") && w.length() >= 4) return w.substring(0, w.length() - 3) + "y";
        String[] sufs = {"ing", "ed", "es", "s"};
        for (String suf : sufs) {
            if (w.endsWith(suf) && w.length() - suf.length() >= 3) {
                if (suf.equals("es") && !endsWithAny(w.substring(0, w.length() - 2), "s", "x", "z", "ch", "sh")) continue;
                if (suf.equals("s") && w.endsWith("ss")) continue;
                return w.substring(0, w.length() - suf.length());
            }
        }
        return w;
    }
    private static String stripTrailingApos(String w) {
        int n = w.length();
        while (n > 0 && w.charAt(n - 1) == '\'') n--;
        return w.substring(0, n);
    }
    private static boolean endsWithAny(String s, String... sufs) {
        for (String x : sufs) if (s.endsWith(x)) return true;
        return false;
    }

    /** 两个归一后的词是否算同一个（词形变化 + 同音容错）。 */
    static boolean wordsEqual(String a, String b) {
        if (a.equals(b)) return true;
        if (stem(a).equals(stem(b))) return true;
        for (Set<String> g : HOMOPHONES) if (g.contains(a) && g.contains(b)) return true;
        return false;
    }

    static final Set<String> STOP = set("a", "an", "the", "in", "at", "on", "to", "of", "for", "and", "or", "but", "is", "are",
        "was", "were", "be", "been", "it", "its", "this", "that", "there", "he", "she", "they", "we", "i",
        "his", "her", "their", "my", "will", "would", "can", "could", "have", "has", "had", "do", "does", "did",
        "with", "from", "by", "as", "s", "not", "no");

    // ---------------- 朗读 ----------------
    static double interp(double x, double[][] pts) {
        if (x >= pts[0][0]) return pts[0][1];
        for (int i = 0; i < pts.length - 1; i++) {
            double x0 = pts[i][0], y0 = pts[i][1], x1 = pts[i + 1][0], y1 = pts[i + 1][1];
            if (x1 <= x && x < x0) return x0 != x1 ? y1 + (y0 - y1) * (x - x1) / (x0 - x1) : y0;
        }
        return pts[pts.length - 1][1];
    }

    static String band(double score, double full) {
        double r = full != 0 ? score / full : 0;
        return r >= 0.9 ? "优秀" : r >= 0.72 ? "良好" : r >= 0.5 ? "合格" : "待加强";
    }

    /** 词级对齐：精确复刻 Python difflib.SequenceMatcher(autojunk=False).get_opcodes()。
     *  返回 {tag, i1, i2, j1, j2}，tag: 0 equal, -1 delete, 1 insert, 2 replace */
    private static int[][] opcodes(List<String> a, List<String> b) {
        int la = a.size(), lb = b.size();
        // 1) matching blocks（与 difflib 相同的递归切分 + 排序 + 去相邻）
        List<int[]> blocks = new ArrayList<int[]>();
        ArrayList<int[]> queue = new ArrayList<int[]>();
        queue.add(new int[]{0, la, 0, lb});
        while (!queue.isEmpty()) {
            int[] q = queue.remove(queue.size() - 1);
            int alo = q[0], ahi = q[1], blo = q[2], bhi = q[3];
            int[] m = findLongestMatch(a, b, alo, ahi, blo, bhi);
            if (m[2] > 0) {
                blocks.add(m);
                if (alo < m[0] && blo < m[1]) queue.add(new int[]{alo, m[0], blo, m[1]});
                if (m[0] + m[2] < ahi && m[1] + m[2] < bhi) queue.add(new int[]{m[0] + m[2], ahi, m[1] + m[2], bhi});
            }
        }
        Collections.sort(blocks, new Comparator<int[]>() {
            @Override public int compare(int[] x, int[] y) {
                if (x[0] != y[0]) return x[0] - y[0];
                if (x[1] != y[1]) return x[1] - y[1];
                return x[2] - y[2];
            }
        });
        // 2) opcodes（与 difflib.get_opcodes 相同：每个匹配块前先出 gap 操作，再出 equal）
        List<int[]> ops = new ArrayList<int[]>();
        int i = 0, j = 0;
        for (int[] blk : blocks) {
            int ai = blk[0], bj = blk[1], size = blk[2];
            if (i < ai && j < bj) ops.add(new int[]{2, i, ai, j, bj});
            else if (i < ai) ops.add(new int[]{-1, i, ai, j, bj});
            else if (j < bj) ops.add(new int[]{1, i, ai, j, bj});
            i = ai + size; j = bj + size;
            ops.add(new int[]{0, ai, ai + size, bj, bj + size});
        }
        if (i < la && j < lb) ops.add(new int[]{2, i, la, j, lb});
        else if (i < la) ops.add(new int[]{-1, i, la, j, lb});
        else if (j < lb) ops.add(new int[]{1, i, la, j, lb});
        return ops.toArray(new int[0][]);
    }

    private static int[] findLongestMatch(List<String> a, List<String> b, int alo, int ahi, int blo, int bhi) {
        int besti = alo, bestj = blo, bestsize = 0;
        int[] j2len = new int[bhi - blo + 1];
        int[] newj2len = new int[bhi - blo + 1];
        for (int i = alo; i < ahi; i++) {
            Arrays.fill(newj2len, 0);
            for (int j = blo; j < bhi; j++) {
                if (a.get(i).equals(b.get(j))) {
                    int k = (j > blo ? j2len[j - 1 - blo] : 0) + 1;
                    newj2len[j - blo] = k;
                    if (k > bestsize) { besti = i - k + 1; bestj = j - k + 1; bestsize = k; }
                }
            }
            int[] t = j2len; j2len = newj2len; newj2len = t;
        }
        while (besti > alo && bestj > blo && a.get(besti - 1).equals(b.get(bestj - 1))) { besti--; bestj--; bestsize++; }
        while (besti + bestsize < ahi && bestj + bestsize < bhi && a.get(besti + bestsize).equals(b.get(bestj + bestsize))) bestsize++;
        return new int[]{besti, bestj, bestsize};
    }

    /** 原文 vs 识别文本的词级对齐（返回 LinkedHashMap，键同 Python 版）。 */
    static java.util.Map<String, Object> alignReading(String original, String transcript, List<int[]> wordTimes, List<String> wordTexts, double duration) {
        List<String> ref = normTokens(original), hyp = normTokens(transcript == null ? "" : transcript);
        int n = ref.size();
        java.util.Map<String, Object> R = new java.util.LinkedHashMap<String, Object>();
        if (n == 0) { R.put("error", "empty reference"); return R; }
        int matched = 0;
        List<Integer> deleted = new ArrayList<Integer>(), substituted = new ArrayList<Integer>();
        List<String> inserted = new ArrayList<String>();
        for (int[] op : opcodes(ref, hyp)) {
            int tag = op[0], i1 = op[1], i2 = op[2], j1 = op[3], j2 = op[4];
            if (tag == 0) matched += i2 - i1;
            else if (tag == -1) { for (int i = i1; i < i2; i++) deleted.add(i); }
            else if (tag == 1) { for (int j = j1; j < j2; j++) inserted.add(hyp.get(j)); }
            else {
                Set<Integer> used = new HashSet<Integer>();
                for (int ri = i1; ri < i2; ri++) {
                    Integer hit = null;
                    for (int hj = j1; hj < j2; hj++) {
                        if (used.contains(hj)) continue;
                        if (wordsEqual(ref.get(ri), hyp.get(hj))) { hit = hj; break; }
                    }
                    if (hit == null) substituted.add(ri); else { used.add(hit); matched++; }
                }
                for (int hj = j1; hj < j2; hj++) if (!used.contains(hj)) inserted.add(hyp.get(hj));
            }
        }
        List<Integer> missed = new ArrayList<Integer>(deleted);
        missed.addAll(substituted);
        Collections.sort(missed);
        double coverage = (double) matched / n;
        Pattern pSuf = Pattern.compile("(es|ed|s)$");
        List<Integer> suffixIds = new ArrayList<Integer>();
        for (int i = 0; i < n; i++) if (ref.get(i).length() >= 4 && pSuf.matcher(ref.get(i)).find()) suffixIds.add(i);
        double suffixHit = 0;
        if (!suffixIds.isEmpty()) {
            int c = 0;
            for (int i : suffixIds) if (!missed.contains(i)) c++;
            suffixHit = (double) c / suffixIds.size();
        }
        double speechSec = -1;
        int pauses1 = 0, pauses3 = 0;
        Pattern pEndPunct = Pattern.compile("[,.!?;:]$");
        if (wordTimes != null && wordTimes.size() >= 2) {
            double t0 = wordTimes.get(0)[1] / 1000.0, t1 = wordTimes.get(wordTimes.size() - 1)[2] / 1000.0;
            speechSec = Math.max(0.1, t1 - t0);
            for (int k = 0; k < wordTimes.size() - 1; k++) {
                int[] a = wordTimes.get(k), b = wordTimes.get(k + 1);
                double gap = (b[1] - a[2]) / 1000.0;
                if (gap >= 3.0) pauses3++;
                else if (gap >= 1.0 && !(wordTexts != null && k < wordTexts.size() && pEndPunct.matcher(wordTexts.get(k).trim()).find())) pauses1++;
            }
        }
        if (speechSec < 0) speechSec = Math.max(0.1, duration);
        double wpm = hyp.size() / speechSec * 60;
        int repeats = 0;
        for (int k = 0; k + 3 < hyp.size(); k++)
            if (hyp.get(k).equals(hyp.get(k + 2)) && hyp.get(k + 1).equals(hyp.get(k + 3))) repeats++;
        List<String> ins2 = new ArrayList<String>();
        for (String w : inserted) if (!STOP.contains(w)) ins2.add(w);
        inserted = ins2;
        double accuracy = Math.max(0.0, 1 - (double) (substituted.size() + inserted.size()) / n);
        double cScore = interp(coverage, new double[][]{{0.95, 1.8}, {0.85, 1.5}, {0.70, 1.1}, {0.50, 0.6}, {0.0, 0.0}});
        double acc = 1 - (double) missed.size() / n;
        double lang, floor;
        if (acc >= 0.90 && accuracy >= 0.90 && pauses3 == 0 && suffixHit >= 0.9) { lang = 7.2; floor = 6.0; }
        else if (acc >= 0.80 && accuracy >= 0.80 && pauses3 <= 1) { lang = 6.0; floor = 4.3; }
        else if (acc >= 0.65) { lang = 4.3; floor = 2.5; }
        else { lang = (1.0 + 1.5 * Math.max(0.0, acc) / 0.65) * Math.min(1.0, acc / 0.2); floor = 0.0; }
        lang = Math.max(floor, lang - 0.1 * Math.min(pauses1, 5) - 0.2 * repeats);
        double score = Math.round((cScore + lang) * 10.0) / 10.0;
        List<String> tips = new ArrayList<String>();
        if (coverage < 0.95) tips.add("有漏读：先把文章读全，再追求速度。");
        if (!suffixIds.isEmpty() && suffixHit < 0.9) tips.add("注意词尾 -s / -ed，别吞掉。");
        long wpmL = Math.round(wpm);
        if (wpm > 0 && wpm < 60) tips.add("语速偏慢（" + wpmL + " 词/分），考试 2 分钟可能读不完。");
        if (wpm > 160) tips.add("语速偏快（" + wpmL + " 词/分），小心吞音。");
        if (pauses3 > 0) tips.add("有 " + pauses3 + " 处停顿超过 3 秒，长停顿会影响流畅度评分。");
        if (repeats > 0) tips.add("有 " + repeats + " 处回读/重复，读错了直接往下读，不要回头。");
        if (tips.isEmpty()) tips.add("读得完整又流畅，保持！");
        List<String> missedW = new ArrayList<String>(), delW = new ArrayList<String>(), subW = new ArrayList<String>();
        for (int i : missed) missedW.add(ref.get(i));
        for (int i : deleted) delW.add(ref.get(i));
        for (int i : substituted) subW.add(ref.get(i));
        R.put("n", n); R.put("matched", matched);
        R.put("coverage", Math.round(coverage * 1000.0) / 1000.0);
        R.put("accuracy", Math.round(accuracy * 1000.0) / 1000.0);
        R.put("missed", missedW); R.put("deleted", delW); R.put("substituted", subW); R.put("inserted", inserted);
        R.put("suffix_hit", Math.round(suffixHit * 100.0) / 100.0);
        R.put("wpm", (long) wpmL); R.put("speech_sec", Math.round(speechSec * 10.0) / 10.0);
        R.put("pauses1", pauses1); R.put("pauses3", pauses3); R.put("repeats", repeats);
        R.put("score", score); R.put("full", 9); R.put("band", band(score, 9)); R.put("tips", tips);
        return R;
    }

    // ---------------- 听后回答 ----------------
    private static final Set<String> NEG = set("not", "no", "never", "nothing", "nobody", "none", "neither", "nor", "without");
    private static final Set<String> NT_FORMS = set("don't", "doesn't", "didn't", "isn't", "aren't", "wasn't", "weren't", "can't", "couldn't", "won't", "wouldn't", "hasn't", "haven't", "hadn't");
    private static final Pattern CLAUSE_SPLIT = Pattern.compile("[.,;:!?]+|\\b(?:but|because|so|although|though|however|then)\\b", Pattern.CASE_INSENSITIVE);

    static boolean isNeg(String w) {
        if (NEG.contains(w)) return true;
        if (w.contains("n't")) return true;
        return w.endsWith("nt") && NT_FORMS.contains(w.substring(0, w.length() - 2) + "n't");
    }

    /** (词元列表, 否定标记列表) */
    static Object[][] negFlags(String text) {
        List<String> toks = new ArrayList<String>();
        List<Boolean> flags = new ArrayList<Boolean>();
        String[] clauses = text == null ? new String[0] : CLAUSE_SPLIT.split(text == null ? "" : text);
        for (String clause : clauses) {
            List<String> ct = normTokens(clause);
            toks.addAll(ct);
            int lastNeg = -99, cidx = 0;
            for (int k = 0; k < ct.size(); k++) {
                String t = ct.get(k);
                boolean isNegWord = isNeg(t) || (t.equals("know") && k > 0 && (ct.get(k - 1).equals("have") || ct.get(k - 1).equals("has") || ct.get(k - 1).equals("had")));
                if (isNegWord) { lastNeg = cidx; flags.add(true); continue; }
                flags.add(0 <= cidx - lastNeg && cidx - lastNeg <= 2);
                if (!STOP.contains(t)) cidx++;
            }
        }
        return new Object[][]{toks.toArray(new String[0]), flags.toArray(new Boolean[0])};
    }

    /** keywords: 每组任一词命中即算该组命中；否定守卫。返回 {hit, total, hits, missing} */
    static java.util.Map<String, Object> keywordHits(List<String[]> keywords, String transcript) {
        Object[][] nf = negFlags(transcript);
        String[] toks = transcript == null || transcript.isEmpty() ? new String[0] : (String[]) nf[0];
        Boolean[] neg = (Boolean[]) nf[1];
        int hit = 0, total = 0;
        List<String> hits = new ArrayList<String>(), missing = new ArrayList<String>();
        for (String[] grp : keywords) {
            total++;
            List<String> alts = normTokens(join(grp, " "));
            boolean grpHasNeg = false;
            for (String a : alts) if (isNeg(a)) { grpHasNeg = true; break; }
            boolean ok = false;
            for (int i = 0; i < toks.length && !ok; i++) {
                for (String a : alts) {
                    if (wordsEqual(toks[i], a) || stem(toks[i]).equals(stem(a))) {
                        if (grpHasNeg || !neg[i]) { ok = true; break; }
                    }
                }
            }
            if (ok) { hit++; hits.add(grp[0]); } else missing.add(grp[0]);
        }
        java.util.Map<String, Object> R = new java.util.LinkedHashMap<String, Object>();
        R.put("hit", hit); R.put("total", total); R.put("hits", hits); R.put("missing", missing);
        return R;
    }

    static String join(List<String> xs, String sep) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < xs.size(); i++) { if (i > 0) sb.append(sep); sb.append(xs.get(i)); }
        return sb.toString();
    }

    static String join(String[] xs, String sep) { return join(Arrays.asList(xs), sep); }

    static java.util.Map<String, Object> scoreQaLocal(List<String[]> keywords, String transcript) {
        java.util.Map<String, Object> kh = keywordHits(keywords, transcript);
        int hit = (Integer) kh.get("hit"), total = (Integer) kh.get("total");
        double k = total != 0 ? (double) hit / total : 0;
        double score = (total != 0 && k >= 1.0) ? 2 : (k > 0 ? 1 : 0);
        java.util.Map<String, Object> R = new java.util.LinkedHashMap<String, Object>();
        R.put("k", Math.round(k * 100.0) / 100.0); R.put("hits", kh.get("hits")); R.put("missing", kh.get("missing"));
        R.put("score", score); R.put("full", 2);
        R.put("band", transcript != null && !transcript.isEmpty() ? band(score, 2) : "未识别");
        return R;
    }

    // ---------------- 听后转述（本地兜底） ----------------
    /** p: {id, text, alts[]} */
    static boolean pointHit(org.json.JSONObject p, List<String> toks) {
        List<List<String>> groups = new ArrayList<List<String>>();
        List<String> content = contentWords(p.optString("text", ""));
        if (!content.isEmpty()) groups.add(content);
        org.json.JSONArray alts = p.optJSONArray("alts");
        if (alts != null) {
            for (int i = 0; i < alts.length(); i++) {
                List<String> g = contentWords(alts.optString(i, ""));
                if (!g.isEmpty()) groups.add(g);
            }
        }
        for (List<String> g : groups) {
            int c = 0;
            for (String w : g) {
                for (String t : toks) if (wordsEqual(w, t)) { c++; break; }
            }
            if ((double) c / g.size() >= 0.6) return true;
        }
        return false;
    }

    static List<String> contentWords(String s) {
        List<String> out = new ArrayList<String>();
        for (String w : normTokens(s)) if (!STOP.contains(w)) out.add(w);
        return out;
    }

    /** points: JSONArray of {id, text, alts[]} */
    static java.util.Map<String, Object> scoreRetellLocal(org.json.JSONArray points, String opening, String transcript) {
        List<String> toks = normTokens(transcript == null ? "" : transcript);
        List<Object> hitIds = new ArrayList<Object>();
        for (int i = 0; i < points.length(); i++) {
            org.json.JSONObject p = points.optJSONObject(i);
            if (p == null) continue;
            if (pointHit(p, toks)) hitIds.add(p.opt("id"));
        }
        boolean openingHit = false;
        if (opening != null && !opening.isEmpty()) {
            List<String> ocAll = contentWords(opening);
            List<String> oc = ocAll.subList(0, Math.min(4, ocAll.size()));
            int c = 0;
            for (String w : oc) for (String t : toks) if (wordsEqual(w, t)) { c++; break; }
            openingHit = !oc.isEmpty() && c >= Math.max(1, oc.size() - 1);
        }
        double h = points.length() != 0 ? (double) hitIds.size() / points.length() : 0;
        double contentScore = 1.0 * (openingHit ? 1 : 0) + 3.5 * h;
        java.util.Map<String, Object> R = new java.util.LinkedHashMap<String, Object>();
        R.put("opening_hit", openingHit); R.put("hit_ids", hitIds); R.put("h", Math.round(h * 100.0) / 100.0);
        R.put("content_score", Math.round(contentScore * 10.0) / 10.0); R.put("note", "local-fallback");
        return R;
    }
}
