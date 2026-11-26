package com.eyescreening.capture

import org.junit.Assert.*
import org.junit.Test

class CaptureLogicTest {
    private val cfg = ValidatorConfig()
    private fun good() = Measurements(
        faceFound = true, eyesInside = true, longSidePx = 4032, irisDiamPx = 250.0, rollDeg = 1.0, yaw = 0.02,
        earR = 0.30, earL = 0.30, sharpR = 60.0, sharpL = 60.0, gazeHR = 0.5, gazeHL = 0.5, gazeVR = 0.5, gazeVL = 0.5, luma = 120.0, overexp = 0.0)

    @Test fun goodShotAcceptedTierA() {
        val v = ShotValidator.check(good(), cfg)
        assertTrue(v.accepted); assertEquals("A", v.tier); assertTrue(v.pxPerMm >= 20.0)
    }
    @Test fun noFaceRejectedImmediately() {
        val v = ShotValidator.check(Measurements.none(4032), cfg)
        assertFalse(v.accepted); assertEquals(listOf(Reject.NO_FACE), v.reasons)
    }
    @Test fun lowResolutionRejectedUnlessTierBAllowed() {
        val m = good().copy(irisDiamPx = 150.0)   // ≈12.8 بكسل/ملم
        val cam = ShotValidator.check(m, cfg, allowTierB = false)
        assertFalse(cam.accepted); assertTrue(Reject.LOW_RES in cam.reasons)
        val gal = ShotValidator.check(m, cfg, allowTierB = true)
        assertTrue(gal.accepted); assertEquals("B", gal.tier)
        assertFalse(ShotValidator.check(good().copy(irisDiamPx = 80.0), cfg, allowTierB = true).accepted)   // دون B
    }
    @Test fun eachDefectGivesItsReason() {
        assertTrue(Reject.BLUR in ShotValidator.check(good().copy(sharpR = 5.0), cfg).reasons)
        assertTrue(Reject.DARK in ShotValidator.check(good().copy(luma = 20.0), cfg).reasons)
        assertTrue(Reject.BURNT in ShotValidator.check(good().copy(overexp = 0.2), cfg).reasons)
        assertTrue(Reject.CLOSED in ShotValidator.check(good().copy(earR = 0.02, earL = 0.02), cfg).reasons)       // رمشة العينين معاً
        assertTrue(Reject.TILT in ShotValidator.check(good().copy(rollDeg = 20.0), cfg).reasons)
        assertTrue(Reject.EYES_CUT in ShotValidator.check(good().copy(eyesInside = false), cfg).reasons)
        assertTrue(Reject.LOW_RES in ShotValidator.check(good().copy(longSidePx = 800), cfg).reasons)
    }
    @Test fun coveredEyeNotJudgedAndGazeCheckCanBeDisabled() {
        val m = good().copy(earL = 0.0, sharpL = 1.0, gazeHL = 0.95)
        assertTrue(ShotValidator.check(m, cfg, open = "right").accepted)
        assertFalse(ShotValidator.check(m, cfg, open = "both").accepted)
        assertTrue(ShotValidator.check(good().copy(gazeHR = 0.9, gazeHL = 0.9), cfg, checkGazeH = false).accepted)
    }
    @Test fun pathologicalSignsAreFlaggedNotRejected() {       // ADR-46: النظر المائل وعين واحدة شبه مغلقة إشارتان مرضيتان
        val gaze = ShotValidator.check(good().copy(gazeHR = 0.9, gazeHL = 0.9), cfg)
        assertTrue(gaze.accepted && gaze.gazeOff && Reject.GAZE !in gaze.reasons)
        val oneEye = ShotValidator.check(good().copy(earL = 0.02), cfg)
        assertTrue(oneEye.accepted && Reject.CLOSED !in oneEye.reasons)
    }
    @Test fun partialPtosisIsNotRejected() {
        // التدلي الحقيقي: عين نصف مفتوحة (ear 0.15) يجب أن تُقبل، فهي الإشارة المطلوبة للمنصة
        assertTrue(ShotValidator.check(good().copy(earR = 0.15, earL = 0.24), cfg).accepted)
    }

    @Test fun sessionSlotsAndMissing() {
        val p = ExamProtocols.parse("""{"id":"t","version":"1","title_ar":"ت","steps":[{"id":"a","title_ar":"أ","shots":3},{"id":"b","title_ar":"ب","shots":2}]}""")
        val s = SessionData("S-1", "t", "1", "quality_v1", "dev", 34)
        assertEquals(mapOf("a" to 3, "b" to 2), s.missing(p))
        fun e(step: String, slot: Int) = ShotEntry(step, slot, "$step$slot.jpg", "camera", "back", true, 1L, "A", 21.0)
        s.shots.add(e("a", 0)); s.shots.add(e("a", 2))
        assertEquals(1, s.firstEmptySlot("a", 3))
        assertEquals(mapOf("a" to 1, "b" to 2), s.missing(p))
        s.shots.add(e("a", 1)); s.shots.add(e("b", 0)); s.shots.add(e("b", 1))
        assertTrue(s.isComplete(p))
        assertNotNull(s.remove("a", 1))
        assertFalse(s.isComplete(p)); assertEquals(1, s.firstEmptySlot("a", 3))
    }
    @Test fun sessionJsonRoundTrip() {
        val s = SessionData("S-2", "primary_gaze", "1.0", "quality_v1", "SM-G975F", 34)
        s.shots.add(ShotEntry("primary_gaze", 0, "primary_gaze_1.jpg", "gallery", "", false, 5L, "B", 11.5, null, NRect(0.1, 0.2, 0.9, 0.7)))
        s.rejected.add(RejectEntry("primary_gaze", "rejected/x.jpg", "camera", 3L, listOf("blur", "gaze")))
        s.finalized = true
        val r = SessionData.fromJson(org.json.JSONObject(s.toJson().toString()))
        assertEquals("S-2", r.sessionId); assertTrue(r.finalized)
        assertEquals("B", r.shots[0].tier); assertEquals("gallery", r.shots[0].source)
        assertEquals(0.7, r.shots[0].cropNorm!!.b, 1e-9)
        assertEquals(listOf("blur", "gaze"), r.rejected[0].reasons)
    }

    @Test fun qualityConfigParseAndDefaults() {
        val q = QualityConfig.parse("""{"version":"v9","gate":{"ipd_frac_min":0.4},"validator":{"min_px_per_mm_a":25,"camera_allow_tier_b":true}}""")
        assertEquals("v9", q.version); assertEquals(0.4, q.gate.ipdFracMin, 1e-9)
        assertEquals(GateConfig().ipdFracMax, q.gate.ipdFracMax, 1e-9)       // الغائب يأخذ الافتراضي
        assertEquals(25.0, q.validator.minPxPerMmA, 1e-9); assertTrue(q.validator.cameraAllowTierB)
        assertThrows(IllegalArgumentException::class.java) { QualityConfig.parse("""{"validator":{"min_px_per_mm_a":5,"min_px_per_mm_b":10}}""") }
    }

    private fun img(w: Int, h: Int, bg: Int = 0xFF4A3426.toInt()) = IntArray(w * h) { bg }
    private fun dot(a: IntArray, w: Int, x: Int, y: Int, c: Int = 0xFFFFFFFF.toInt()) { for (dy in -1..1) for (dx in -1..1) a[(y + dy) * w + x + dx] = c }

    @Test fun glintInsideIrisIsDetectedButLidHighlightIsNot() {
        val w = 200; val h = 200
        val a = img(w, h); dot(a, w, 108, 96)                       // داخل القزحية (نصف قطر 60 عند (100،100))
        assertTrue(GlintCheck.present(a, w, h, 100.0, 100.0, 60.0))
        val b = img(w, h); dot(b, w, 100, 170)                      // لمعان حافة الجفن السفلي خارج 0.85 نصف القطر
        assertFalse(GlintCheck.present(b, w, h, 100.0, 100.0, 60.0))
        assertFalse(GlintCheck.present(img(w, h), w, h, 100.0, 100.0, 60.0))      // لا ساطع أصلاً
        assertFalse(GlintCheck.present(img(w, h, 0xFFFFFFFF.toInt()), w, h, 100.0, 100.0, 60.0))   // مفرط الإضاءة كله ليس انعكاساً
    }
    @Test fun missingGlintRejectedOnlyWhenRequired() {
        val m = good().copy(glintL = false)
        assertTrue(ShotValidator.check(m, cfg).accepted)
        val v = ShotValidator.check(m, cfg, requireGlint = true)
        assertFalse(v.accepted); assertTrue(Reject.NO_GLINT in v.reasons)
        assertTrue(ShotValidator.check(m, cfg, open = "right", requireGlint = true).accepted)   // اليسرى مغطاة
        assertTrue(ExamProtocols.parse("""{"id":"t","version":"1","title_ar":"ت","steps":[{"id":"a","title_ar":"أ","shots":2,"require_glint":true}]}""").steps[0].requireGlint)
    }

    @Test fun packageManifestMatchesPlatformImporter() {
        val s = SessionData("S-3", "primary_gaze", "1.0", "quality_v1", "SM-G975F", 34)
        s.shots.add(ShotEntry("primary_gaze", 0, "primary_gaze_1.jpg", "camera", "back", true, 1L, "A", 21.0))
        val p = s.toPackageJson()
        assertEquals("shots/primary_gaze_1.jpg", p.getJSONArray("shots").getJSONObject(0).getString("file"))
        assertEquals("SM-G975F", p.getJSONObject("device").getString("model"))
        assertEquals("primary_gaze_1.jpg", s.toJson().getJSONArray("shots").getJSONObject(0).getString("file"))   // المحلي لم يتغير
    }
}
