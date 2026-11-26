package com.eyescreening.capture

import java.io.File
import java.security.MessageDigest

/**
 * سجل تدقيق مسلسل بالبصمات (FR-20)، صيغته مطابقة لـ core/io/audit_log.py:
 * hash = SHA-256(prev + "\n" + canonical_json(body)) والمفاتيح مرتبة أبجدياً بلا مسافات.
 * التفاصيل قيم نصية فقط (حتى يبقى التسلسل الكنسي مطابقاً لبايثون بلا مكتبات).
 * ملاحظة: يكشف العبث ولا يمنعه، والحذف من الذيل لا يُكشف بالسلسلة وحدها.
 */
object AuditChain {
    const val GENESIS = "0000000000000000000000000000000000000000000000000000000000000000"

    private fun esc(s: String): String {
        val b = StringBuilder("\"")
        for (c in s) when {
            c == '"' -> b.append("\\\"")
            c == '\\' -> b.append("\\\\")
            c == '\n' -> b.append("\\n")
            c == '\r' -> b.append("\\r")
            c == '\t' -> b.append("\\t")
            c == '\b' -> b.append("\\b")
            c == '\u000c' -> b.append("\\f")
            c.code < 0x20 -> b.append(String.format("\\u%04x", c.code))
            else -> b.append(c)
        }
        return b.append('"').toString()
    }

    fun canonicalBody(seq: Long, ts: String, actor: String, event: String, detail: Map<String, String>, prev: String): String {
        val d = detail.toSortedMap().entries.joinToString(",", "{", "}") { "${esc(it.key)}:${esc(it.value)}" }
        // ترتيب المفاتيح: actor, detail, event, prev, seq, ts
        return "{\"actor\":${esc(actor)},\"detail\":$d,\"event\":${esc(event)},\"prev\":${esc(prev)},\"seq\":$seq,\"ts\":${esc(ts)}}"
    }

    private fun sha256Hex(s: String): String =
        MessageDigest.getInstance("SHA-256").digest(s.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }

    /** يرجع السطر الكامل (مع hash) الذي يُلحق بالملف. */
    fun line(seq: Long, ts: String, actor: String, event: String, detail: Map<String, String>, prev: String): Pair<String, String> {
        val body = canonicalBody(seq, ts, actor, event, detail, prev)
        val h = sha256Hex(prev + "\n" + body)
        // hash يأتي بعد event وقبل prev أبجدياً: actor, detail, event, hash, prev, seq, ts
        val rec = body.replaceFirst("\"prev\":", "\"hash\":\"$h\",\"prev\":")
        return rec to h
    }

    class Writer(private val file: File) {
        private var seq = 0L
        private var prev = GENESIS
        fun append(ts: String, actor: String, event: String, detail: Map<String, String> = emptyMap()) {
            val (rec, h) = line(seq, ts, actor, event, detail, prev)
            file.appendText(rec + "\n", Charsets.UTF_8)
            prev = h; seq++
        }
    }
}
