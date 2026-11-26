package com.eyescreening.capture

import org.junit.Assert.*
import org.junit.Test

class FaceMetricsTest {
    private fun good() = Quality(true, true, 0.4, 1.0, 0.02, 0.28, 60.0, 0.0, 120.0)

    @Test fun earOpenVersusClosed() {
        val open = FaceMetrics.ear(Pt(50.0, 40.0), Pt(50.0, 52.0), Pt(30.0, 46.0), Pt(70.0, 46.0))
        val closed = FaceMetrics.ear(Pt(50.0, 45.0), Pt(50.0, 47.0), Pt(30.0, 46.0), Pt(70.0, 46.0))
        assertEquals(0.30, open, 1e-9)
        assertTrue(closed < 0.1)
    }

    @Test fun rollIsZeroForLevelEyesAndSignedOtherwise() {
        assertEquals(0.0, FaceMetrics.rollDeg(Pt(0.0, 0.0), Pt(10.0, 0.0)), 1e-9)
        assertEquals(45.0, FaceMetrics.rollDeg(Pt(0.0, 0.0), Pt(10.0, 10.0)), 1e-9)
        assertEquals(-45.0, FaceMetrics.rollDeg(Pt(0.0, 10.0), Pt(10.0, 0.0)), 1e-9)
        assertEquals(45.0, FaceMetrics.rollDeg(Pt(10.0, 10.0), Pt(0.0, 0.0)), 1e-9)   // اتجاه الخط لا يتغير بقلب النقطتين
    }

    @Test fun yawIsZeroWhenSymmetricAndGrowsWhenTurned() {
        assertEquals(0.0, FaceMetrics.yawProxy(Pt(50.0, 60.0), Pt(20.0, 40.0), Pt(80.0, 40.0)), 1e-9)
        assertTrue(Math.abs(FaceMetrics.yawProxy(Pt(70.0, 60.0), Pt(20.0, 40.0), Pt(80.0, 40.0))) > 0.2)
    }

    @Test fun laplacianSeparatesSharpFromBlurred() {
        val w = 40; val h = 40
        val sharp = IntArray(w * h) { if ((it % w) < 20) 0 else 255 }
        val blur = IntArray(w * h) { val x = it % w; (255 * ((x - 10) / 20.0).coerceIn(0.0, 1.0)).toInt() }
        assertTrue(FaceMetrics.laplacianVar(sharp, w, h) > FaceMetrics.laplacianVar(blur, w, h) * 5)
    }

    @Test fun gateOrderAndAcceptance() {
        assertNull(Gate.firstProblem(good()))
        assertEquals(Problem.NO_FACE, Gate.firstProblem(good().copy(face = false)))
        assertEquals(Problem.TOO_FAR, Gate.firstProblem(good().copy(ipdFrac = 0.2)))
        assertEquals(Problem.TOO_CLOSE, Gate.firstProblem(good().copy(ipdFrac = 0.7)))
        assertEquals(Problem.ROLL, Gate.firstProblem(good().copy(rollDeg = 12.0)))
        assertEquals(Problem.BURNT, Gate.firstProblem(good().copy(overexp = 0.2)))
        assertEquals(Problem.BLUR, Gate.firstProblem(good().copy(sharp = 5.0)))
        assertEquals(Problem.EYES_CLOSED, Gate.firstProblem(good().copy(ear = 0.02)))
    }

    @Test fun densityEstimate() {
        // نصف عرض إطار 4032 للمسافة بين الحدقتين → 32 بكسل/ملم
        assertEquals(32.0, Gate.pxPerMmEstimate(0.5, 4032), 0.1)
    }
}
