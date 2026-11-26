package com.eyescreening.capture

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** صورة مقبولة في خانة من خطوة. file نسبي لمجلد الجلسة. */
data class ShotEntry(
    val step: String, val slot: Int, val file: String, val source: String, val camera: String, val torch: Boolean,
    val tMs: Long, val tier: String, val pxPerMm: Double, val quality: JSONObject? = null, var cropNorm: NRect? = null,
)

/** صورة مرفوضة (تبقى في سجل الجلسة للتدقيق، ولا تُحتسب). */
data class RejectEntry(val step: String, val file: String, val source: String, val tMs: Long, val reasons: List<String>)

/** حالة الجلسة: تُحفظ بعد كل تغيير فيمكن استئنافها. هذا هو عقد الحزمة بين تطبيق التصوير والمنصة (docs/session_package.md). */
class SessionData(
    val sessionId: String, val protocolId: String, val protocolVersion: String, val qualityVersion: String,
    val device: String, val android: Int,
) {
    val shots = ArrayList<ShotEntry>()
    val rejected = ArrayList<RejectEntry>()
    var finalized = false

    fun slotsOf(step: String) = shots.filter { it.step == step }
    fun entry(step: String, slot: Int) = shots.firstOrNull { it.step == step && it.slot == slot }
    fun firstEmptySlot(step: String, n: Int): Int? = (0 until n).firstOrNull { entry(step, it) == null }
    fun remove(step: String, slot: Int): ShotEntry? = entry(step, slot)?.also { shots.remove(it) }

    /** الخانات الناقصة لكل خطوة (الخطوات المكتملة لا تظهر). */
    fun missing(p: ExamProtocol): Map<String, Int> =
        p.steps.associate { it.id to (it.shots - slotsOf(it.id).size) }.filterValues { it > 0 }
    fun isComplete(p: ExamProtocol) = missing(p).isEmpty()

    fun toJson(): JSONObject {
        val o = JSONObject().put("schema_version", "1.1").put("app", "basir_capture").put("session_id", sessionId)
            .put("protocol", protocolId).put("protocol_version", protocolVersion).put("quality_config", qualityVersion)
            .put("device", device).put("android", android).put("finalized", finalized)
        val a = JSONArray()
        shots.sortedWith(compareBy({ it.step }, { it.slot })).forEach { s ->
            val j = JSONObject().put("step", s.step).put("slot", s.slot).put("file", s.file).put("source", s.source)
                .put("camera", s.camera).put("torch", s.torch).put("t_ms", s.tMs).put("tier", s.tier).put("px_per_mm", s.pxPerMm)
            if (s.quality != null) j.put("quality", s.quality)
            s.cropNorm?.let { c -> j.put("crop", JSONArray().put(c.l).put(c.t).put(c.r).put(c.b)) }
            a.put(j)
        }
        o.put("shots", a)
        val r = JSONArray()
        rejected.forEach { x -> r.put(JSONObject().put("step", x.step).put("file", x.file).put("source", x.source).put("t_ms", x.tMs).put("reasons", JSONArray(x.reasons))) }
        o.put("rejected", r)
        return o
    }

    /** بيان حزمة التصدير (للمنصة): file بمسار shots/ داخل الـ zip، وdevice كائن. بيان الاستئناف المحلي يبقى كما هو (ADR-41). */
    fun toPackageJson(): JSONObject {
        val o = toJson()
        o.put("device", JSONObject().put("model", device).put("android", android))
        val a = o.getJSONArray("shots")
        for (i in 0 until a.length()) { val j = a.getJSONObject(i); j.put("file", "shots/" + j.getString("file")) }
        return o
    }

    companion object {
        fun fromJson(o: JSONObject): SessionData {
            val d = SessionData(o.getString("session_id"), o.getString("protocol"), o.optString("protocol_version"), o.optString("quality_config"),
                o.optString("device"), o.optInt("android"))
            d.finalized = o.optBoolean("finalized", false)
            val a = o.optJSONArray("shots") ?: JSONArray()
            for (i in 0 until a.length()) {
                val j = a.getJSONObject(i)
                val c = j.optJSONArray("crop")
                d.shots.add(ShotEntry(j.getString("step"), j.getInt("slot"), j.getString("file"), j.optString("source", "camera"), j.optString("camera"),
                    j.optBoolean("torch"), j.optLong("t_ms"), j.optString("tier", "-"), j.optDouble("px_per_mm", 0.0), j.optJSONObject("quality"),
                    if (c != null && c.length() == 4) NRect(c.getDouble(0), c.getDouble(1), c.getDouble(2), c.getDouble(3)) else null))
            }
            val r = o.optJSONArray("rejected") ?: JSONArray()
            for (i in 0 until r.length()) {
                val j = r.getJSONObject(i)
                val rs = j.optJSONArray("reasons") ?: JSONArray()
                d.rejected.add(RejectEntry(j.getString("step"), j.optString("file"), j.optString("source"), j.optLong("t_ms"), (0 until rs.length()).map { rs.getString(it) }))
            }
            return d
        }
    }
}

object SessionIO {
    fun save(dir: File, s: SessionData) { dir.mkdirs(); File(dir, "session.json").writeText(s.toJson().toString(2)) }
    fun load(dir: File): SessionData = SessionData.fromJson(JSONObject(File(dir, "session.json").readText()))
    fun root(ctx: Context): File = File(ctx.getExternalFilesDir(null), "sessions")

    /** أحدث جلسة غير معتمدة (لزر «استئناف» في الشاشة الرئيسية)، أو null. */
    fun latestUnfinished(ctx: Context): Pair<File, SessionData>? =
        (root(ctx).listFiles() ?: emptyArray()).filter { File(it, "session.json").exists() }.sortedByDescending { it.name }
            .firstNotNullOfOrNull { d -> try { val s = load(d); if (!s.finalized && s.shots.isNotEmpty()) d to s else null } catch (_: Exception) { null } }
}
