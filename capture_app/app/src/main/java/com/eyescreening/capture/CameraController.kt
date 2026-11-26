package com.eyescreening.capture

import android.annotation.SuppressLint
import android.content.Context
import android.hardware.camera2.*
import android.hardware.camera2.params.OutputConfiguration
import android.hardware.camera2.params.RggbChannelVector
import android.hardware.camera2.params.SessionConfiguration
import android.media.MediaRecorder
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.util.Range
import android.view.Surface
import java.io.BufferedWriter
import java.io.File
import java.util.concurrent.Executor

/**
 * تدفق الجلسة (المرحلة 0): اختيار العدسة ← تهيئة تلقائية settle_s ← حساب القفل ← تطبيق قفل يدوي كامل
 * ← التحقق من أن القيم المقفلة هي ما تُعيده الكاميرا ← تسجيل 4K/60 HEVC مع سجل لكل إطار.
 * لا يبدأ التسجيل قبل اكتمال القفل، فكل إطار في الفيديو بعد القفل (FR-02).
 * لم يُصرَّف هذا الملف ولم يُجرَّب على جهاز بعد (انظر README).
 */
class CameraController(
    private val ctx: Context,
    private val protocol: Protocol,
    private val onStatus: (String) -> Unit,
    private val onDone: (Result<File>) -> Unit,
) {
    private val mgr = ctx.getSystemService(Context.CAMERA_SERVICE) as CameraManager
    private val thread = HandlerThread("capture").apply { start() }
    private val handler = Handler(thread.looper)
    private val executor = Executor { handler.post(it) }

    private class Choice(val id: String, val chars: CameraCharacteristics, val focalMm: Float)

    private var device: CameraDevice? = null
    private var session: CameraCaptureSession? = null
    private var recorder: MediaRecorder? = null
    private lateinit var choice: Choice
    private lateinit var preview: Surface
    private lateinit var dir: File
    private lateinit var sessionId: String
    private lateinit var locked: LockedValues
    private var lockedGains: RggbChannelVector? = null
    private var lockedTransform: android.hardware.camera2.params.ColorSpaceTransform? = null
    private var lastAuto: TotalCaptureResult? = null
    private var logWriter: BufferedWriter? = null
    private var firstTs = 0L
    private var lastTs = 0L
    private var stopped = false
    private var recordedFrames = 0L
    private var audit: AuditChain.Writer? = null
    private fun log(event: String, vararg kv: Pair<String, String>) {
        runCatching { audit?.append(java.time.Instant.now().toString(), "capture_app", event, kv.toMap()) }
    }

    fun start(previewSurface: Surface, sessionId: String) {
        preview = previewSurface; this.sessionId = sessionId
        handler.post {
            try {
                choice = chooseCamera() ?: return@post fail("no_rear_camera_with_manual_4k60 [" + rejections.joinToString("; ") + "]")
                dir = File(ctx.getExternalFilesDir(null), "sessions/$sessionId").apply { mkdirs() }
                audit = AuditChain.Writer(File(dir, "audit.jsonl")); log("session_start", "session" to sessionId, "protocol" to protocol.version, "device" to Build.MODEL)
                onStatus("camera ${choice.id} focal=${choice.focalMm}mm")
                openCamera()
            } catch (t: Throwable) { fail(t) }
        }
    }

    /** سبب رفض كل كاميرا، يظهر في رسالة الفشل ليُعرف السبب على الهاتف بدل التخمين. */
    private val rejections = ArrayList<String>()

    private fun chooseCamera(): Choice? {
        var best: Choice? = null
        rejections.clear()
        for (id in mgr.cameraIdList) {
            val c = mgr.getCameraCharacteristics(id)
            if (c.get(CameraCharacteristics.LENS_FACING) != CameraCharacteristics.LENS_FACING_BACK) continue
            fun no(why: String) { rejections += "cam$id:$why" }
            val level = c.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL)
            if (level != CameraMetadata.INFO_SUPPORTED_HARDWARE_LEVEL_FULL && level != CameraMetadata.INFO_SUPPORTED_HARDWARE_LEVEL_3) { no("level=$level(need FULL=1/L3=3)"); continue }
            val caps = c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES)
            if (caps == null || !caps.contains(CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_SENSOR)) { no("no_manual_sensor"); continue }
            val map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP) ?: run { no("no_stream_map"); null } ?: continue
            val sizes = map.getOutputSizes(MediaRecorder::class.java)
            val size = sizes?.firstOrNull { it.width == protocol.width && it.height == protocol.height }
            if (size == null) { no("no_${protocol.width}x${protocol.height}_for_recorder(max=${sizes?.maxByOrNull { it.width * it.height }})"); continue }
            val minDur = map.getOutputMinFrameDuration(MediaRecorder::class.java, size)
            if (minDur > 1_000_000_000L / protocol.fps + 100_000L) { no("4k_max_fps=${if (minDur > 0) 1_000_000_000L / minDur else -1}(need ${protocol.fps})"); continue }
            val focal = c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS)?.maxOrNull() ?: run { no("no_focal"); null } ?: continue
            if (best == null || focal > best.focalMm) best = Choice(id, c, focal)   // المقرِّبة إن وُجدت
        }
        return best
    }

    @SuppressLint("MissingPermission")
    private fun openCamera() {
        mgr.openCamera(choice.id, object : CameraDevice.StateCallback() {
            override fun onOpened(camera: CameraDevice) { device = camera; createSession() }
            override fun onDisconnected(camera: CameraDevice) { fail("camera_disconnected") }
            override fun onError(camera: CameraDevice, error: Int) { fail("camera_error_$error") }
        }, handler)
    }

    private fun prepareRecorder(): MediaRecorder {
        val r = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(ctx) else @Suppress("DEPRECATION") MediaRecorder()
        r.setVideoSource(MediaRecorder.VideoSource.SURFACE)
        r.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
        r.setOutputFile(File(dir, "video.mp4").absolutePath)
        r.setVideoEncoder(MediaRecorder.VideoEncoder.HEVC)
        r.setVideoSize(protocol.width, protocol.height)
        r.setVideoFrameRate(protocol.fps)
        r.setVideoEncodingBitRate(protocol.minBitrateMbps * 1_000_000)
        r.prepare()
        return r
    }

    private fun createSession() {
        try {
            val rec = prepareRecorder().also { recorder = it }
            val outs = listOf(OutputConfiguration(preview), OutputConfiguration(rec.surface))
            device!!.createCaptureSession(SessionConfiguration(SessionConfiguration.SESSION_REGULAR, outs, executor,
                object : CameraCaptureSession.StateCallback() {
                    override fun onConfigured(s: CameraCaptureSession) { session = s; settle() }
                    override fun onConfigureFailed(s: CameraCaptureSession) { fail("session_configure_failed") }
                }))
        } catch (t: Throwable) { fail(t) }
    }

    // ---- التهيئة التلقائية ثم حساب القفل
    private fun settle() {
        val b = device!!.createCaptureRequest(CameraDevice.TEMPLATE_RECORD).apply {
            addTarget(preview)
            set(CaptureRequest.CONTROL_MODE, CameraMetadata.CONTROL_MODE_AUTO)
            set(CaptureRequest.CONTROL_AE_MODE, CameraMetadata.CONTROL_AE_MODE_ON)
            set(CaptureRequest.CONTROL_AF_MODE, CameraMetadata.CONTROL_AF_MODE_CONTINUOUS_VIDEO)
            set(CaptureRequest.CONTROL_AWB_MODE, CameraMetadata.CONTROL_AWB_MODE_AUTO)
            set(CaptureRequest.FLASH_MODE, CameraMetadata.FLASH_MODE_TORCH)
            set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, Range(protocol.fps, protocol.fps))
        }
        onStatus("settling ${protocol.settleS}s")
        session!!.setRepeatingRequest(b.build(), object : CameraCaptureSession.CaptureCallback() {
            override fun onCaptureCompleted(s: CameraCaptureSession, r: CaptureRequest, res: TotalCaptureResult) { lastAuto = res }
        }, handler)
        handler.postDelayed({ waitForConvergence(System.nanoTime()) }, (protocol.settleS * 1000).toLong())
    }

    private fun waitForConvergence(t0: Long) {
        val r = lastAuto
        val aeOk = r?.get(CaptureResult.CONTROL_AE_STATE).let { it == CameraMetadata.CONTROL_AE_STATE_CONVERGED || it == CameraMetadata.CONTROL_AE_STATE_LOCKED }
        val afOk = r?.get(CaptureResult.CONTROL_AF_STATE).let { it == CameraMetadata.CONTROL_AF_STATE_PASSIVE_FOCUSED || it == CameraMetadata.CONTROL_AF_STATE_FOCUSED_LOCKED }
        if (r != null && aeOk && afOk) return computeLock(r)
        if ((System.nanoTime() - t0) > 6_000_000_000L) return fail("3a_not_converged")
        handler.postDelayed({ waitForConvergence(t0) }, 200)
    }

    private fun computeLock(r: TotalCaptureResult) {
        val c = choice.chars
        val isoR = c.get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE)!!
        val expR = c.get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE)!!
        val auto = AutoResult(r.get(CaptureResult.SENSOR_EXPOSURE_TIME)!!, r.get(CaptureResult.SENSOR_SENSITIVITY)!!,
            r.get(CaptureResult.LENS_FOCUS_DISTANCE)!!)
        when (val o = LockPolicy.choose(auto, LockConfig(protocol.exposureMsMax, protocol.isoMax), isoR.lower..isoR.upper, expR.lower..expR.upper)) {
            is LockOutcome.Failed -> fail(o.reason)
            is LockOutcome.Ok -> {
                locked = o.values
                log("lock_computed", "exp_ns" to o.values.exposureNs.toString(), "iso" to o.values.iso.toString())
                lockedGains = r.get(CaptureResult.COLOR_CORRECTION_GAINS)
                lockedTransform = r.get(CaptureResult.COLOR_CORRECTION_TRANSFORM)
                onStatus("locking exp=${locked.exposureNs}ns iso=${locked.iso} focus=${locked.focusDiopters}")
                verifyLock()
            }
        }
    }

    // ---- القفل اليدوي الكامل
    private fun manual(targets: List<Surface>): CaptureRequest.Builder {
        val c = choice.chars
        val b = device!!.createCaptureRequest(CameraDevice.TEMPLATE_RECORD)
        targets.forEach { b.addTarget(it) }
        b.set(CaptureRequest.CONTROL_MODE, CameraMetadata.CONTROL_MODE_OFF)
        b.set(CaptureRequest.CONTROL_AE_MODE, CameraMetadata.CONTROL_AE_MODE_OFF)
        b.set(CaptureRequest.SENSOR_EXPOSURE_TIME, locked.exposureNs)
        b.set(CaptureRequest.SENSOR_SENSITIVITY, locked.iso)
        b.set(CaptureRequest.SENSOR_FRAME_DURATION, 1_000_000_000L / protocol.fps)
        b.set(CaptureRequest.CONTROL_AF_MODE, CameraMetadata.CONTROL_AF_MODE_OFF)
        b.set(CaptureRequest.LENS_FOCUS_DISTANCE, locked.focusDiopters)
        b.set(CaptureRequest.CONTROL_AWB_MODE, CameraMetadata.CONTROL_AWB_MODE_OFF)
        b.set(CaptureRequest.COLOR_CORRECTION_MODE, CameraMetadata.COLOR_CORRECTION_MODE_TRANSFORM_MATRIX)
        lockedGains?.let { b.set(CaptureRequest.COLOR_CORRECTION_GAINS, it) }
        lockedTransform?.let { b.set(CaptureRequest.COLOR_CORRECTION_TRANSFORM, it) }
        b.set(CaptureRequest.FLASH_MODE, CameraMetadata.FLASH_MODE_TORCH)
        b.set(CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE, CameraMetadata.CONTROL_VIDEO_STABILIZATION_MODE_OFF)
        pickMode(c.get(CameraCharacteristics.NOISE_REDUCTION_AVAILABLE_NOISE_REDUCTION_MODES), CameraMetadata.NOISE_REDUCTION_MODE_OFF, CameraMetadata.NOISE_REDUCTION_MODE_MINIMAL)
            ?.let { b.set(CaptureRequest.NOISE_REDUCTION_MODE, it) }
        when (protocol.ois) {
            "off" -> pickMode(c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_OPTICAL_STABILIZATION), CameraMetadata.LENS_OPTICAL_STABILIZATION_MODE_OFF)
            "on" -> pickMode(c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_OPTICAL_STABILIZATION), CameraMetadata.LENS_OPTICAL_STABILIZATION_MODE_ON)
            else -> null   // device_default: لا نلمسه، ويُسجَّل في البيان
        }?.let { b.set(CaptureRequest.LENS_OPTICAL_STABILIZATION_MODE, it) }
        return b
    }

    private fun pickMode(available: IntArray?, vararg preferred: Int): Int? = preferred.firstOrNull { p -> available?.contains(p) == true }

    /** يشغّل القفل على المعاينة فقط ويقارن ما تُرجعه الكاميرا بالمطلوب قبل بدء التسجيل. */
    private fun verifyLock() {
        var ok = 0
        session!!.setRepeatingRequest(manual(listOf(preview)).build(), object : CameraCaptureSession.CaptureCallback() {
            override fun onCaptureCompleted(s: CameraCaptureSession, r: CaptureRequest, res: TotalCaptureResult) {
                if (stopped || recorder == null) return
                val same = res.get(CaptureResult.SENSOR_EXPOSURE_TIME) == locked.exposureNs &&
                    res.get(CaptureResult.SENSOR_SENSITIVITY) == locked.iso &&
                    Math.abs((res.get(CaptureResult.LENS_FOCUS_DISTANCE) ?: -1f) - locked.focusDiopters) < 1e-3f
                ok = if (same) ok + 1 else 0
                if (ok == 30) { ok = -1_000_000; handler.post { startRecording() } }
            }
        }, handler)
        handler.postDelayed({ if (recordedFrames == 0L && !stopped && recorder != null && lastTs == 0L && ok in 0..29) fail("lock_not_applied_by_hal") }, 5000)
    }

    // ---- التسجيل وسجل الإطارات
    private fun startRecording() {
        try {
            logWriter = File(dir, "capture_frames.jsonl").bufferedWriter()
            log("recording_start")
            session!!.stopRepeating()
            recorder!!.start()
            val step = protocol.steps.first()
            onStatus("recording ${step.durationS}s: ${step.instructionAr}")
            session!!.setRepeatingRequest(manual(listOf(preview, recorder!!.surface)).build(), object : CameraCaptureSession.CaptureCallback() {
                override fun onCaptureCompleted(s: CameraCaptureSession, r: CaptureRequest, res: TotalCaptureResult) {
                    if (stopped) return
                    val ts = res.get(CaptureResult.SENSOR_TIMESTAMP) ?: return
                    if (firstTs == 0L) firstTs = ts
                    lastTs = ts; recordedFrames++
                    val g = res.get(CaptureResult.COLOR_CORRECTION_GAINS)
                    logWriter?.apply {
                        write(FrameLine.format(res.frameNumber, ts, res.get(CaptureResult.SENSOR_EXPOSURE_TIME) ?: -1L,
                            res.get(CaptureResult.SENSOR_SENSITIVITY) ?: -1, res.get(CaptureResult.LENS_FOCUS_DISTANCE) ?: -1f,
                            g?.let { floatArrayOf(it.red, it.greenEven, it.greenOdd, it.blue) }, choice.id)); newLine()
                    }
                    if ((ts - firstTs) >= (step.durationS * 1e9).toLong()) handler.post { finish(step.name) }
                }
            }, handler)
        } catch (t: Throwable) { fail(t) }
    }

    private fun finish(stepName: String) {
        if (stopped) return
        stopped = true
        try {
            session?.stopRepeating(); session?.abortCaptures()
            recorder?.stop()
            logWriter?.flush(); logWriter?.close()
            val gains = lockedGains?.let { floatArrayOf(it.red, it.greenEven, it.greenOdd, it.blue) }
            val tEnd = (lastTs - firstTs) / 1_000_000L
            log("recording_end", "frames" to recordedFrames.toString())
            val files = listOf(File(dir, "video.mp4"), File(dir, "capture_frames.jsonl"))
            val manifest = SessionManifest.build(sessionId, protocol, Build.MODEL, choice.id, protocol.minBitrateMbps, locked, gains,
                listOf(StepRecord(stepName, 0, tEnd)), files)
            File(dir, "session.json").writeText(manifest.toString(2))
            cleanup(); onDone(Result.success(dir))
        } catch (t: Throwable) { fail(t) }
    }

    private fun cleanup() {
        runCatching { session?.close() }; runCatching { device?.close() }; runCatching { recorder?.release() }
        runCatching { thread.quitSafely() }
    }

    private fun fail(msg: String) = fail(IllegalStateException(msg))
    private fun fail(t: Throwable) {
        if (stopped && recordedFrames == 0L) return
        stopped = true
        log("session_failed", "reason" to (t.message ?: t.javaClass.simpleName))
        runCatching { logWriter?.close() }
        cleanup(); onDone(Result.failure(t))
    }
}
