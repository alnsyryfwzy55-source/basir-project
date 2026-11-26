package com.eyescreening.capture

import android.graphics.Bitmap
import android.graphics.Matrix
import android.os.SystemClock
import androidx.activity.ComponentActivity
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.content.ContextCompat
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.facelandmarker.FaceLandmarker
import java.util.concurrent.Executors
import kotlin.math.hypot

/** يحتفظ بآخر قياسات المسافة بين الحدقتين (مطبَّعة لعرض إطار 1000 بكسل) ويعطي وسيطها. آمن للخيوط. */
class DistanceTracker {
    private data class S(val t: Long, val ipd: Double)
    private val samples = ArrayDeque<S>()
    @Volatile var lastFrameMs: Long = 0
    @Volatile var lastIpd: Double = 0.0

    @Synchronized fun add(ipdNorm: Double?) {
        val now = SystemClock.uptimeMillis()
        lastFrameMs = now
        if (ipdNorm == null) return
        lastIpd = ipdNorm
        samples.addLast(S(now, ipdNorm))
        while (samples.isNotEmpty() && now - samples.first().t > 1500) samples.removeFirst()
    }

    /** وسيط قياسات آخر windowMs، أو null إن لم يتوفر وجه. */
    @Synchronized fun medianIpd(windowMs: Long = 600): Double? {
        val now = SystemClock.uptimeMillis()
        val v = samples.filter { now - it.t <= windowMs }.map { it.ipd }.sorted()
        if (v.size < 3) return null
        return v[v.size / 2]
    }

    fun currentCm(k: Double): Double? = medianIpd()?.let { FarPointMath.distanceCm(it, k) }
}

/** الكاميرا الأمامية + MediaPipe FaceLandmarker (حدقتا العينين: 468 و473). لا يُخزَّن أي إطار ولا يُرسل. */
class DistanceMeter(private val activity: ComponentActivity, private val tracker: DistanceTracker) {
    private var landmarker: FaceLandmarker? = null
    private val executor = Executors.newSingleThreadExecutor()
    @Volatile var error: String? = null

    fun start() {
        try {
            val base = BaseOptions.builder().setModelAssetPath("face_landmarker.task").build()
            val opts = FaceLandmarker.FaceLandmarkerOptions.builder()
                .setBaseOptions(base).setRunningMode(RunningMode.IMAGE).setNumFaces(1)
                .setMinFaceDetectionConfidence(0.3f).setMinFacePresenceConfidence(0.3f).build()
            landmarker = FaceLandmarker.createFromOptions(activity, opts)
        } catch (e: Exception) {
            error = "model: ${e.message}"; return
        }
        val future = ProcessCameraProvider.getInstance(activity)
        future.addListener({
            try {
                val provider = future.get()
                val rs = ResolutionSelector.Builder()
                    .setResolutionStrategy(ResolutionStrategy(android.util.Size(1280, 720), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER))
                    .build()
                val analysis = ImageAnalysis.Builder()
                    .setResolutionSelector(rs)
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                    .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
                    .build()
                analysis.setAnalyzer(executor) { proxy -> analyze(proxy) }
                provider.unbindAll()
                provider.bindToLifecycle(activity, CameraSelector.DEFAULT_FRONT_CAMERA, analysis)
            } catch (e: Exception) {
                error = "camera: ${e.message}"
            }
        }, ContextCompat.getMainExecutor(activity))
    }

    // آخر مركز وجه معروف (نسبة من الإطار) لقصّ الإطار حوله عند البعد
    @Volatile private var cxN = 0.5
    @Volatile private var cyN = 0.5

    /** كاشف الوجه يصغّر الصورة كلها إلى بضع مئات بكسل، فالوجه البعيد (>100 سم) يضيع. نجرّب الإطار كاملاً ثم قصاصات أصغر حول الوجه
     *  بلا تغيير مقياس البكسل، فتبقى المسافة بين الحدقتين بالبكسل الأصلي ونسبتها لعرض الإطار الكامل كما هي. */
    private fun measure(lm: FaceLandmarker, up: Bitmap): Double? {
        val w = up.width; val h = up.height
        for (frac in doubleArrayOf(1.0, 0.55, 0.36)) {
            val cw = (w * frac).toInt().coerceAtLeast(64); val ch = (h * frac).toInt().coerceAtLeast(64)
            val x0 = (cxN * w - cw / 2).toInt().coerceIn(0, w - cw); val y0 = (cyN * h - ch / 2).toInt().coerceIn(0, h - ch)
            val img = if (frac >= 1.0) up else Bitmap.createBitmap(up, x0, y0, cw, ch)
            val faces = lm.detect(BitmapImageBuilder(img).build()).faceLandmarks()
            if (faces.isEmpty() || faces[0].size < 478) continue
            val f = faces[0]
            val a = f[468]; val b = f[473]
            val ipdPx = hypot((a.x() - b.x()) * cw, (a.y() - b.y()) * ch)
            if (ipdPx < 5.0) continue
            cxN = (x0 + (a.x() + b.x()).toDouble() / 2 * cw) / w; cyN = (y0 + (a.y() + b.y()).toDouble() / 2 * ch) / h
            return ipdPx * 1000.0 / w
        }
        cxN = 0.5; cyN = 0.5
        return null
    }

    private fun analyze(proxy: ImageProxy) {
        try {
            val lm = landmarker ?: return
            val bmp = proxy.toBitmap()
            val rot = proxy.imageInfo.rotationDegrees
            val up: Bitmap = if (rot != 0) Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, Matrix().apply { postRotate(rot.toFloat()) }, true) else bmp
            tracker.add(measure(lm, up))
        } catch (e: Exception) {
            error = "analyze: ${e.message}"
        } finally {
            proxy.close()
        }
    }

    fun stop() {
        try { ProcessCameraProvider.getInstance(activity).get().unbindAll() } catch (_: Exception) {}
        try { landmarker?.close() } catch (_: Exception) {}
        executor.shutdown()
    }
}
