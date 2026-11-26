package com.eyescreening.capture

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

data class StepRecord(val name: String, val tStartMs: Long, val tEndMs: Long)

/** بيان الجلسة session.json بالمخطط 1.0 (core/io/session.py)، مع بصمة كل ملف (FR-05). */
object SessionManifest {
    fun sha256(f: File): String {
        val md = MessageDigest.getInstance("SHA-256")
        f.inputStream().use { s -> val buf = ByteArray(1 shl 20); while (true) { val n = s.read(buf); if (n < 0) break; md.update(buf, 0, n) } }
        return md.digest().joinToString("") { "%02x".format(it) }
    }

    fun build(
        sessionId: String, p: Protocol, model: String, lens: String, bitrateMbps: Int, locked: LockedValues,
        awbGains: FloatArray?, steps: List<StepRecord>, files: List<File>,
    ): JSONObject = JSONObject().apply {
        put("schema_version", "1.0"); put("session_id", sessionId); put("protocol_version", p.version)
        put("device", JSONObject().put("model", model).put("lens", lens).put("resolution", JSONArray(listOf(p.width, p.height)))
            .put("fps", p.fps).put("bitrate_mbps", bitrateMbps).put("codec", "HEVC").put("ois", p.ois))
        put("locked", JSONObject().put("exposure_ns", locked.exposureNs).put("iso", locked.iso)
            .put("focus_diopters", locked.focusDiopters.toDouble()).put("awb", "locked")
            .apply { if (awbGains != null) put("awb_gains", JSONArray(awbGains.map { it.toDouble() })) })
        put("calibration_sticker_mm", p.stickerMm)
        put("steps", JSONArray(steps.map { JSONObject().put("name", it.name).put("t_start_ms", it.tStartMs).put("t_end_ms", it.tEndMs) }))
        put("consent_ref", JSONObject.NULL)
        put("files", JSONArray(files.map { JSONObject().put("name", it.name).put("bytes", it.length()).put("sha256", sha256(it)) }))
    }
}
