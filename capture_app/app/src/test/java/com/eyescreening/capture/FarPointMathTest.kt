package com.eyescreening.capture

import org.junit.Assert.*
import org.junit.Test

class FarPointMathTest {
    private fun sim(m: Double, stroke: Double): FarPointMath.Estimate {
        val blocks = mutableListOf<FarPointMath.Block>()
        for (d in FarPointMath.FAR_CM) {
            val readable = m - 100.0 / d <= FarPointMath.TOL_PER_STROKE_D * stroke
            blocks.add(FarPointMath.Block(d, if (readable) 5 else 1, 5, stroke))
            if (readable) break
        }
        return FarPointMath.estimate(blocks)
    }

    @Test fun recoversMildMyopia() {
        val e = sim(1.5, 1.5)
        assertEquals(FarPointMath.Kind.RANGE, e.kind)
        assertEquals(1.5, e.m!!, 0.25)
        assertTrue(e.lo!! <= 1.5 && 1.5 <= e.hi!!)
    }

    @Test fun recoversModerateMyopiaWithLargerLetter() {
        val e = sim(3.0, 2.0)
        assertEquals(FarPointMath.Kind.RANGE, e.kind)
        assertEquals(3.0, e.m!!, 0.35)
    }

    @Test fun emmetropeReadsFarthestDistance() {
        val e = sim(0.0, 1.5)
        assertEquals(FarPointMath.Kind.BELOW, e.kind)
    }

    @Test fun veryHighMyopiaGivesLowerBound() {
        val e = sim(8.0, 1.5)
        assertEquals(FarPointMath.Kind.ABOVE, e.kind)
    }

    @Test fun unitSizeMatchesGeometry() {
        // 1 دقيقة قوسية عند 100 سم = 0.2909 ملم؛ بـ 20 بكسل/ملم = 5.82 بكسل
        assertEquals(5.82, FarPointMath.unitPx(100.0, 1.0, 20.0), 0.02)
    }

    @Test fun distanceRoundTripsThroughCalibration() {
        val k = FarPointMath.calibrateK(60.0, 98.0)
        assertEquals(60.0, FarPointMath.distanceCm(98.0, k), 1e-9)
        assertEquals(100.0, FarPointMath.distanceCm(58.8, k), 1e-6)
    }

    @Test fun pickStrokeIsFirstPassingSize() {
        val b = listOf(
            FarPointMath.Block(40, 2, 5, 1.0), FarPointMath.Block(40, 4, 5, 1.5), FarPointMath.Block(40, 5, 5, 2.0))
        assertEquals(1.5, FarPointMath.pickStroke(b)!!, 0.0)
        assertNull(FarPointMath.pickStroke(listOf(FarPointMath.Block(40, 1, 5, 1.0))))
    }
}
