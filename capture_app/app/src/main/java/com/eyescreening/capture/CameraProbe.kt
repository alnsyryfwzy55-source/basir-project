package com.eyescreening.capture

import android.content.Context
import android.graphics.ImageFormat
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.MediaRecorder
import android.os.Build
import android.util.Size
import java.io.File

/**
 * فحص الكاميرات (لا يفتح كاميرا ولا يصوّر): يسرد كل معرّفات Camera2 وكل الكاميرات الفيزيائية خلف الكاميرات المنطقية،
 * بالبعد البؤري وحجم المستشعر والمستوى والقدرات (MANUAL_SENSOR، RAW...) وأعلى دقة صورة وفيديو 4K/fps ومدى ISO والتعريض،
 * ويقدّر كثافة البكسل عند 40 سم (المطلوب 20 بكسل/ملم). الغرض: معرفة ما تراه تطبيقات الطرف الثالث فعلاً على هذا الهاتف.
 */
object CameraProbe {
    private val LEVELS = mapOf(0 to "LIMITED", 1 to "FULL", 2 to "LEGACY", 3 to "LEVEL_3", 4 to "EXTERNAL")
    private val CAPS = mapOf(0 to "BACKWARD_COMPATIBLE", 1 to "MANUAL_SENSOR", 2 to "MANUAL_POST_PROCESSING", 3 to "RAW", 4 to "PRIVATE_REPROCESSING",
        5 to "READ_SENSOR_SETTINGS", 6 to "BURST_CAPTURE", 7 to "YUV_REPROCESSING", 8 to "DEPTH_OUTPUT", 9 to "CONSTRAINED_HIGH_SPEED_VIDEO",
        10 to "MOTION_TRACKING", 11 to "LOGICAL_MULTI_CAMERA", 12 to "MONOCHROME", 13 to "SECURE_IMAGE_DATA", 14 to "SYSTEM_CAMERA", 15 to "OFFLINE_PROCESSING")

    fun report(ctx: Context, distanceMm: Double = 400.0): String {
        val mgr = ctx.getSystemService(Context.CAMERA_SERVICE) as CameraManager
        val sb = StringBuilder()
        sb.appendLine("device=${Build.MANUFACTURER} ${Build.MODEL} android=${Build.VERSION.RELEASE} sdk=${Build.VERSION.SDK_INT}")
        sb.appendLine("distance_mm=${distanceMm.toInt()} required_px_per_mm=${ProbeMath.REQUIRED_PX_PER_MM}")
        val listed = mgr.cameraIdList.toList()
        sb.appendLine("camera_ids=$listed")
        val physical = linkedSetOf<String>()
        for (id in listed) {
            val c = runCatching { mgr.getCameraCharacteristics(id) }.getOrElse { sb.appendLine("cam$id: ERROR ${it.message}"); null } ?: continue
            describe(sb, "cam$id", c, distanceMm)
            val ph = runCatching { c.physicalCameraIds }.getOrDefault(emptySet())
            if (ph.isNotEmpty()) sb.appendLine("  logical_camera: physical_ids=$ph")
            physical += ph
        }
        for (id in physical) {
            val tag = if (id in listed) "physical(listed) $id" else "physical(hidden) $id"
            if (id in listed) continue
            val c = runCatching { mgr.getCameraCharacteristics(id) }.getOrElse { sb.appendLine("$tag: not queryable (${it.javaClass.simpleName}: ${it.message})"); null } ?: continue
            describe(sb, tag, c, distanceMm)
        }
        return sb.toString()
    }

    fun save(ctx: Context, text: String): File = File(ctx.getExternalFilesDir(null), "camera_probe.txt").apply { writeText(text) }

    private fun describe(sb: StringBuilder, tag: String, c: CameraCharacteristics, distanceMm: Double) {
        val facing = when (c.get(CameraCharacteristics.LENS_FACING)) { CameraCharacteristics.LENS_FACING_BACK -> "BACK"; CameraCharacteristics.LENS_FACING_FRONT -> "FRONT"; else -> "EXTERNAL" }
        val level = c.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL)
        val caps = c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES)?.map { CAPS[it] ?: "cap$it" } ?: emptyList()
        val focals = c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS)
        val sensor = c.get(CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE)
        val active = c.get(CameraCharacteristics.SENSOR_INFO_ACTIVE_ARRAY_SIZE)
        val map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP)
        sb.appendLine("$tag: facing=$facing level=${LEVELS[level] ?: level} manual_sensor=${"MANUAL_SENSOR" in caps} raw=${"RAW" in caps}")
        sb.appendLine("  caps=$caps")
        sb.appendLine("  focal_mm=${focals?.toList()} sensor_mm=${sensor?.width}x${sensor?.height} active_px=${active?.width()}x${active?.height()}")
        val jpeg: Array<Size>? = map?.getOutputSizes(ImageFormat.JPEG)
        val maxJpeg = jpeg?.maxByOrNull { it.width.toLong() * it.height }
        sb.appendLine("  max_jpeg=${maxJpeg}")
        val rec = map?.getOutputSizes(MediaRecorder::class.java)
        val uhd = rec?.firstOrNull { it.width == 3840 && it.height == 2160 }
        val fps4k = uhd?.let { val d = map.getOutputMinFrameDuration(MediaRecorder::class.java, it); if (d > 0) 1_000_000_000L / d else -1L }
        sb.appendLine("  video_max=${rec?.maxByOrNull { it.width.toLong() * it.height }} 4k=${uhd != null} 4k_max_fps=$fps4k")
        val iso = c.get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE)
        val exp = c.get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE)
        sb.appendLine("  iso=$iso exposure_ns=$exp min_focus_diopters=${c.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE)} flash=${c.get(CameraCharacteristics.FLASH_INFO_AVAILABLE)} ois=${c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_OPTICAL_STABILIZATION)?.toList()}")
        if (focals != null && focals.isNotEmpty() && sensor != null && maxJpeg != null) {
            val f = focals.max().toDouble(); val w = sensor.width.toDouble()
            val ppm = ProbeMath.pxPerMm(maxJpeg.width, distanceMm, w, f)
            sb.appendLine("  hfov_deg=${"%.1f".format(ProbeMath.hfovDeg(w, f))} px_per_mm@${distanceMm.toInt()}mm=${"%.1f".format(ppm)} ${ProbeMath.verdict(ppm)} distance_for_20px_per_mm=${"%.0f".format(ProbeMath.distanceForRequiredMm(maxJpeg.width, w, f))}mm")
        }
    }
}
