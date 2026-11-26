package com.eyescreening.capture

import org.junit.Assert.*
import org.junit.Test

class LockPolicyTest {
    private val cfg = LockConfig(exposureMsMax = 4.0, isoMax = 400)
    private val isoR = 50..1600
    private val expR = 10_000L..500_000_000L

    @Test fun capsExposureAndRaisesIsoKeepingProduct() {
        val o = LockPolicy.choose(AutoResult(8_000_000, 100, 2.5f), cfg, isoR, expR) as LockOutcome.Ok
        assertEquals(4_000_000L, o.values.exposureNs); assertEquals(200, o.values.iso)
    }
    @Test fun keepsBrightSceneUnchanged() {
        val o = LockPolicy.choose(AutoResult(1_333_333, 200, 2.5f), cfg, isoR, expR) as LockOutcome.Ok
        assertEquals(1_333_333L, o.values.exposureNs); assertEquals(200, o.values.iso)
    }
    @Test fun refusesWhenLightInsufficient() {
        assertTrue(LockPolicy.choose(AutoResult(33_000_000, 800, 2.5f), cfg, isoR, expR) is LockOutcome.Failed)
    }
}
