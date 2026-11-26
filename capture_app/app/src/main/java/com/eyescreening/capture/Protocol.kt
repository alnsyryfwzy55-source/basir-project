package com.eyescreening.capture

import org.json.JSONObject

data class StepDef(val name: String, val durationS: Double, val instructionAr: String)

/** يقرأ assets/protocol_v1.json المولَّد من configs/protocol_v1.yaml (capture_app/tools/sync_protocol.py). */
data class Protocol(
    val version: String, val width: Int, val height: Int, val fps: Int, val minBitrateMbps: Int,
    val settleS: Double, val exposureMsMax: Double, val isoMax: Int, val ois: String, val noiseReduction: String,
    val stickerMm: Double, val steps: List<StepDef>, val quality: QualityThresholds, val redoGoodFractionBelow: Double,
) {
    companion object {
        fun fromJson(text: String): Protocol {
            val j = JSONObject(text)
            val cam = j.getJSONObject("camera"); val lock = j.getJSONObject("lock"); val geo = j.getJSONObject("geometry")
            val q = j.getJSONObject("quality"); val defs = j.getJSONObject("steps"); val enabled = j.getJSONArray("steps_enabled")
            val steps = (0 until enabled.length()).map { i ->
                val name = enabled.getString(i); val d = defs.getJSONObject(name)
                StepDef(name, d.getDouble("duration_s"), d.optString("instruction_ar", ""))
            }
            return Protocol(j.getString("version"), cam.getInt("width"), cam.getInt("height"), cam.getInt("fps"),
                cam.getInt("min_bitrate_mbps"), lock.getDouble("settle_s"), lock.getDouble("exposure_ms"),
                lock.getInt("iso_max"), lock.getString("ois"), lock.getString("noise_reduction"),
                geo.getDouble("calibration_sticker_mm"), steps,
                QualityThresholds(q.getDouble("min_sharpness"), q.getDouble("max_clipped_fraction"), q.getDouble("min_mean_luma"), q.getDouble("max_mean_luma")),
                q.getDouble("redo_if_good_fraction_below"))
        }
    }
}
