package com.eyescreening.capture

import android.content.Context
import org.json.JSONObject

/** عتبات فحص الصورة المحفوظة (بعد الالتقاط). أوسع قليلاً من عتبات المعاينة الحية. كلها من assets/quality_v1.json. */
data class ValidatorConfig(
    val minPxPerMmA: Double = 20.0, val minPxPerMmB: Double = 10.0,
    val sharpMin: Double = 25.0, val overexpMax: Double = 0.03, val lumaMin: Double = 45.0, val lumaMax: Double = 215.0,
    val earMin: Double = 0.10, val rollMaxDeg: Double = 8.0, val yawMax: Double = 0.15,
    val gazeHMax: Double = 0.16, val gazeVMax: Double = 0.32,
    val minLongSidePx: Int = 1600, val maxRejectsInRow: Int = 3, val cameraAllowTierB: Boolean = false,
)

data class QualityConfig(val version: String, val gate: GateConfig, val validator: ValidatorConfig) {
    companion object {
        fun default() = QualityConfig("default", GateConfig(), ValidatorConfig())

        fun parse(text: String): QualityConfig {
            val j = JSONObject(text)
            val g = j.optJSONObject("gate") ?: JSONObject(); val v = j.optJSONObject("validator") ?: JSONObject()
            val gd = GateConfig(); val vd = ValidatorConfig()
            val gate = GateConfig(
                ipdFracMin = g.optDouble("ipd_frac_min", gd.ipdFracMin), ipdFracMax = g.optDouble("ipd_frac_max", gd.ipdFracMax),
                rollMaxDeg = g.optDouble("roll_max_deg", gd.rollMaxDeg), yawMax = g.optDouble("yaw_max", gd.yawMax),
                earMin = g.optDouble("ear_min", gd.earMin), sharpMin = g.optDouble("sharp_min", gd.sharpMin),
                overexpMax = g.optDouble("overexp_max", gd.overexpMax), lumaMin = g.optDouble("luma_min", gd.lumaMin),
                lumaMax = g.optDouble("luma_max", gd.lumaMax), gazeHMax = g.optDouble("gaze_h_max", gd.gazeHMax),
                gazeVMax = g.optDouble("gaze_v_max", gd.gazeVMax),
            )
            val val_ = ValidatorConfig(
                minPxPerMmA = v.optDouble("min_px_per_mm_a", vd.minPxPerMmA), minPxPerMmB = v.optDouble("min_px_per_mm_b", vd.minPxPerMmB),
                sharpMin = v.optDouble("sharp_min", vd.sharpMin), overexpMax = v.optDouble("overexp_max", vd.overexpMax),
                lumaMin = v.optDouble("luma_min", vd.lumaMin), lumaMax = v.optDouble("luma_max", vd.lumaMax),
                earMin = v.optDouble("ear_min", vd.earMin), rollMaxDeg = v.optDouble("roll_max_deg", vd.rollMaxDeg),
                yawMax = v.optDouble("yaw_max", vd.yawMax), gazeHMax = v.optDouble("gaze_h_max", vd.gazeHMax),
                gazeVMax = v.optDouble("gaze_v_max", vd.gazeVMax), minLongSidePx = v.optInt("min_long_side_px", vd.minLongSidePx),
                maxRejectsInRow = v.optInt("max_rejects_in_row", vd.maxRejectsInRow), cameraAllowTierB = v.optBoolean("camera_allow_tier_b", vd.cameraAllowTierB),
            )
            require(val_.minPxPerMmB <= val_.minPxPerMmA) { "tier B must not exceed tier A" }
            return QualityConfig(j.optString("version", "unknown"), gate, val_)
        }

        fun load(ctx: Context): QualityConfig = parse(ctx.assets.open("quality_v1.json").bufferedReader().use { it.readText() })
    }
}
