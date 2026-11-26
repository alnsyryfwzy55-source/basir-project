package com.eyescreening.capture

import org.junit.Assert.*
import org.junit.Test

class BasirLogicTest {
    private val json = """{"id":"t","version":"1","title_ar":"ت","crop_aspect":2.0,"steps":[
        {"id":"a","title_ar":"أ","camera":"back","torch":true,"shots":6,"interval_ms":300,"cover":"none","analyze":true},
        {"id":"b","title_ar":"ب","camera":"front","shots":10,"cover":"left"}]}"""

    @Test fun parseProtocol() {
        val p = ExamProtocols.parse(json)
        assertEquals(2, p.steps.size)
        assertEquals("both", p.steps[0].openEyes)
        assertEquals("right", p.steps[1].openEyes)   // اليسرى مغطاة ← اليمنى مفتوحة
        assertEquals(10, p.steps[1].shots)
        assertTrue(p.steps[0].torch)
    }
    @Test fun parseRejectsBadInput() {
        assertThrows(IllegalArgumentException::class.java) { ExamProtocols.parse(json.replace("\"shots\":6", "\"shots\":0")) }
        assertThrows(IllegalArgumentException::class.java) { ExamProtocols.parse(json.replace("\"cover\":\"left\"", "\"cover\":\"both\"")) }
    }

    @Test fun cropFitKeepsAspectAndBounds() {
        val n = CropMath.fit(100.0, 100.0, 300.0, 140.0, 2.0, 1000, 800)
        assertEquals(2.0, (n.w * 1000) / (n.h * 800), 1e-6)
        assertTrue(n.l >= 0 && n.t >= 0 && n.r <= 1.0 && n.b <= 1.0)
        // مستطيل أكبر من الصورة يُقلَّص
        val big = CropMath.fit(0.0, 0.0, 5000.0, 100.0, 2.0, 1000, 800)
        assertTrue(big.r <= 1.0 && big.b <= 1.0)
        assertEquals(2.0, (big.w * 1000) / (big.h * 800), 1e-6)
    }
    @Test fun cropPixelsInsideImage() {
        val px = CropMath.toPixels(NRect(0.9, 0.9, 1.0, 1.0), 1000, 800)
        assertTrue(px[0] + px[2] <= 1000 && px[1] + px[3] <= 800 && px[2] >= 2 && px[3] >= 2)
    }

    @Test fun gazeMetrics() {
        val outer = Pt(0.0, 0.0); val inner = Pt(100.0, 0.0)
        assertEquals(0.5, FaceMetrics.gazeH(Pt(50.0, 3.0), outer, inner), 1e-9)
        assertEquals(0.25, FaceMetrics.gazeH(Pt(25.0, 0.0), outer, inner), 1e-9)
        assertEquals(0.5, FaceMetrics.gazeV(Pt(0.0, 5.0), Pt(0.0, 0.0), Pt(0.0, 10.0)), 1e-9)
    }

    private fun good() = Quality(true, true, 0.40, 1.0, 0.02, 0.30, 60.0, 0.0, 120.0)

    @Test fun gazeAwayIsAProblem() {
        val q = good().copy(gazeHR = 0.80, gazeHL = 0.80)
        assertEquals(Problem.GAZE, Gate.firstProblem(q))
        assertNull(Gate.firstProblem(good()))
    }
    @Test fun coveredEyeIsNotJudged() {
        // العين اليسرى مغطاة: انفتاحها 0 وحدتها منخفضة ونظرها شارد؛ لا يجوز أن يعيق ذلك والمفتوحة سليمة
        val q = good().copy(earL = 0.0, sharpL = 1.0, gazeHL = 0.9)
        assertNull(Gate.firstProblem(q, GateConfig(), "right"))
        assertNotNull(Gate.firstProblem(q, GateConfig(), "both"))   // لو حُكمت العينان لفشلت
    }
    @Test fun checksReflectGate() {
        val c = Gate.checks(good())
        assertTrue(c.all { it.ok })
        val bad = Gate.checks(good().copy(ipdFrac = 0.17))
        assertFalse(bad.first { it.key == "dist" }.ok)
    }
}
