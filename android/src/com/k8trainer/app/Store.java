package com.k8trainer.app;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;

/** 练习记录 / 错题本 / 模拟考（与电脑版 data_v2.db 同结构）。 */
final class Store {
    private final SQLiteDatabase db;

    Store(Context ctx) {
        db = ctx.openOrCreateDatabase("data_v2.db", Context.MODE_PRIVATE, null);
        db.execSQL("CREATE TABLE IF NOT EXISTS attempts(" +
            " id INTEGER PRIMARY KEY, type TEXT, item_id TEXT, mode TEXT DEFAULT 'practice'," +
            " exam_id TEXT, transcript TEXT, answer TEXT, result TEXT, score REAL, full REAL," +
            " duration REAL, created_at REAL)");
        db.execSQL("CREATE INDEX IF NOT EXISTS ix_attempts_time ON attempts(created_at)");
        db.execSQL("CREATE TABLE IF NOT EXISTS wrong(" +
            " type TEXT, item_id TEXT, wrong_count INTEGER DEFAULT 0, right_count INTEGER DEFAULT 0," +
            " status TEXT DEFAULT 'open', last_at REAL, PRIMARY KEY(type, item_id))");
        db.execSQL("CREATE TABLE IF NOT EXISTS exams(id INTEGER PRIMARY KEY, created_at REAL, result TEXT)");
    }

    synchronized void insertAttempt(String type, String itemId, String mode, String examId, String transcript,
                                    String answer, String resultJson, double score, double full, double duration, double createdAt) {
        ContentValues cv = new ContentValues();
        cv.put("type", type); cv.put("item_id", itemId); cv.put("mode", mode == null ? "practice" : mode);
        cv.put("exam_id", examId); cv.put("transcript", transcript == null ? "" : transcript);
        cv.put("answer", answer == null ? "" : answer); cv.put("result", resultJson);
        cv.put("score", score); cv.put("full", full); cv.put("duration", duration); cv.put("created_at", createdAt);
        db.insert("attempts", null, cv);
    }

    synchronized void upsertWrong(String type, String itemId, boolean good, double now) {
        Cursor c = db.query("wrong", new String[]{"wrong_count", "right_count", "status"}, "type=? AND item_id=?",
                            new String[]{type, itemId}, null, null, null);
        if (c.moveToFirst()) {
            int w = c.getInt(0) + (good ? 0 : 1), r = c.getInt(1) + (good ? 1 : 0);
            String status = c.getString(2);
            if (w >= 1 && r >= 2) status = "mastered";
            ContentValues cv = new ContentValues();
            cv.put("wrong_count", w); cv.put("right_count", r); cv.put("status", status); cv.put("last_at", now);
            db.update("wrong", cv, "type=? AND item_id=?", new String[]{type, itemId});
        } else {
            ContentValues cv = new ContentValues();
            cv.put("type", type); cv.put("item_id", itemId);
            cv.put("wrong_count", good ? 0 : 1); cv.put("right_count", good ? 1 : 0);
            cv.put("status", "open"); cv.put("last_at", now);
            db.insert("wrong", null, cv);
        }
        c.close();
    }

    synchronized void master(String type, String itemId) {
        ContentValues cv = new ContentValues();
        cv.put("status", "mastered");
        db.update("wrong", cv, "type=? AND item_id=?", new String[]{type, itemId});
    }

    synchronized Cursor query(String sql, String[] args) { return db.rawQuery(sql, args); }
    synchronized void exec(String sql, Object[] args) {
        if (args == null) db.execSQL(sql); else db.execSQL(sql, args);
    }
}
