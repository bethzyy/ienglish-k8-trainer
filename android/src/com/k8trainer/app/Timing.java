package com.k8trainer.app;

import java.util.ArrayList;
import java.util.List;

/** 没有词级时间戳的识别结果（在线 ASR）用能量 VAD 反推：按有声段切分、把文本词按段时长比例摊进去。
 *  得到的 {idx, startMs, endMs} 和 Vosk 的 words 同一格式，用于语速/停顿统计。 */
final class Timing {
    private static final int FRAME = 320;          // 20 ms @16k 16bit mono
    private static final double MIN_SEG = 0.12;    // 短于 120 ms 的“有声段”当咔哒声丢掉
    private static final double MERGE_GAP = 0.25;  // 有声段之间小于 250 ms 的空隙并掉

    private Timing() {}

    static List<int[]> assign(String text, byte[] pcm, int len) {
        List<int[]> out = new ArrayList<int[]>();
        String[] toks = text == null ? new String[0] : text.trim().split("\\s+");
        if (text == null || text.trim().isEmpty()) toks = new String[0];
        if (toks.length == 0) return out;
        double[][] segs = voicedSegments(pcm, len);
        if (segs.length == 0) {
            // 没切出有声段（整段都响）：整段平均摊
            double dur = Math.max(0.1, len / 32000.0);
            fill(out, toks, 0, toks.length, 0, dur);
            return out;
        }
        double total = 0;
        for (double[] s : segs) total += s[1] - s[0];
        int done = 0;
        for (int k = 0; k < segs.length; k++) {
            double[] s = segs[k];
            int remain = toks.length - done;
            int left = segs.length - k - 1;
            if (remain <= left) break;                        // 剩的词不够给后面每段留一个 → 后面的段不放词
            int cnt = (int) Math.round(remain * (s[1] - s[0]) / Math.max(0.001, total));
            if (cnt > remain - left) cnt = remain - left;    // 后面每段至少留 1 个词
            if (cnt < 1) cnt = 1;
            fill(out, toks, done, done + cnt, s[0], s[1]);
            done += cnt;
            total -= (s[1] - s[0]);
        }
        if (done < toks.length) {   // 剩下的词塞到最后一段末尾
            double[] last = segs[segs.length - 1];
            double end = Math.max(last[1] + 0.3 * (toks.length - done), last[1]);
            fill(out, toks, done, toks.length, last[1], end);
        }
        return out;
    }

    private static void fill(List<int[]> out, String[] toks, int from, int to, double start, double end) {
        int n = to - from;
        if (n <= 0) return;
        double step = (end - start) / n;
        for (int i = 0; i < n; i++)
            out.add(new int[]{from + i, (int) Math.round((start + i * step) * 1000), (int) Math.round((start + (i + 1) * step) * 1000)});
    }

    /** 有声段 {startSec, endSec}：按能量分帧 → 相对阈值 → 合并/过滤。 */
    static double[][] voicedSegments(byte[] pcm, int len) {
        int frames = len / FRAME;
        if (frames < 3) return new double[0][];
        double[] e = new double[frames];
        for (int f = 0; f < frames; f++) {
            long sum = 0;
            int base = f * FRAME;
            for (int i = base; i + 1 < base + FRAME; i += 2) {
                int v = (short) (((pcm[i + 1] & 0xFF) << 8) | (pcm[i] & 0xFF));
                sum += (long) v * v;
            }
            e[f] = Math.log10(sum / (FRAME / 2) + 1.0);
        }
        double[] sorted = e.clone();
        java.util.Arrays.sort(sorted);
        double floor = sorted[(int) (sorted.length * 0.15)];
        double peak = sorted[(int) (sorted.length * 0.95)];
        double thr = Math.max(floor + 3.0, floor + 0.35 * (peak - floor));
        // 帧 → 段
        List<double[]> raw = new ArrayList<double[]>();
        int start = -1;
        for (int f = 0; f < frames; f++) {
            boolean v = e[f] >= thr;
            if (v && start < 0) start = f;
            if (!v && start >= 0) { raw.add(new double[]{start * 0.02, f * 0.02}); start = -1; }
        }
        if (start >= 0) raw.add(new double[]{start * 0.02, frames * 0.02});
        // 合并小空隙
        List<double[]> merged = new ArrayList<double[]>();
        for (double[] s : raw) {
            if (!merged.isEmpty() && s[0] - merged.get(merged.size() - 1)[1] < MERGE_GAP) merged.get(merged.size() - 1)[1] = s[1];
            else merged.add(new double[]{s[0], s[1]});
        }
        // 去掉太短的段（但至少留一段）
        List<double[]> out = new ArrayList<double[]>();
        for (double[] s : merged) if (s[1] - s[0] >= MIN_SEG) out.add(s);
        if (out.isEmpty() && !merged.isEmpty()) out.add(merged.get(0));
        return out.toArray(new double[0][]);
    }

}
