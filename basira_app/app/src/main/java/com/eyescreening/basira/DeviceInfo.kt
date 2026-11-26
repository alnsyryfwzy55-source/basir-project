package com.eyescreening.basira

import android.content.Context
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import kotlin.math.atan

/**
 * معرفة الجهاز (ADR-47): حجم الشاشة الحقيقي (xdpi) وزاوية الكاميرا الأمامية الأفقية،
 * فلا يُسأل المستخدم عن قطر الشاشة ولا يحمل بطاقة. المنطق النقي قابل للاختبار بلا أندرويد.
 */
object DeviceInfo {
    const val DEFAULT_HFOV_DEG = 70.0

    /** زاوية الرؤية الأفقية من عرض المستشعر والبعد البؤري؛ null إن كانت القيم غير معقولة. */
    fun hfovDeg(sensorWidthMm: Float?, focalMm: Float?): Double? {
        if (sensorWidthMm == null || focalMm == null || sensorWidthMm <= 0f || focalMm <= 0f) return null
        val deg = Math.toDegrees(2.0 * atan(sensorWidthMm / 2.0 / focalMm))
        return if (deg in 30.0..120.0) deg else null
    }

    /** يبني نص JSON يدوياً (org.json غير متاح في اختبارات JVM). */
    fun toJson(xdpi: Float, ydpi: Float, hfov: Double?, source: String, model: String): String {
        val d = hfov ?: DEFAULT_HFOV_DEG
        val src = if (hfov != null) source else "default"
        val m = model.replace("\\", "").replace("\"", "")
        return "{\"xdpi\":${"%.2f".format(java.util.Locale.US, xdpi)},\"ydpi\":${"%.2f".format(java.util.Locale.US, ydpi)}," +
            "\"frontHfovDeg\":${"%.2f".format(java.util.Locale.US, d)},\"frontHfovSource\":\"$src\",\"model\":\"$m\"}"
    }

    fun read(ctx: Context): String {
        val dm = ctx.resources.displayMetrics
        var hfov: Double? = null
        try {
            val cm = ctx.getSystemService(Context.CAMERA_SERVICE) as CameraManager
            for (id in cm.cameraIdList) {
                val c = cm.getCameraCharacteristics(id)
                if (c.get(CameraCharacteristics.LENS_FACING) != CameraCharacteristics.LENS_FACING_FRONT) continue
                val size = c.get(CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE)
                val f = c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS)?.firstOrNull()
                hfov = hfovDeg(size?.width, f)
                if (hfov != null) break
            }
        } catch (_: Exception) { /* احتياطي: القيمة الافتراضية */ }
        return toJson(dm.xdpi, dm.ydpi, hfov, "camera2", android.os.Build.MODEL ?: "")
    }
}
