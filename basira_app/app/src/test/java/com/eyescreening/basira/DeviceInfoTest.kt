package com.eyescreening.basira

import org.junit.Assert.*
import org.junit.Test

class DeviceInfoTest {
    @Test fun hfovFromSensor() {
        val d = DeviceInfo.hfovDeg(4.8f, 3.4f)!!
        assertEquals(70.5, d, 1.0)
    }
    @Test fun hfovRejectsBadValues() {
        assertNull(DeviceInfo.hfovDeg(null, 3f)); assertNull(DeviceInfo.hfovDeg(5f, 0f)); assertNull(DeviceInfo.hfovDeg(1f, 10f))
    }
    @Test fun jsonDefaultsWhenUnknown() {
        val j = DeviceInfo.toJson(400f, 401f, null, "camera2", "SM-\"G975\"")
        assertTrue(j.contains("\"frontHfovSource\":\"default\"")); assertTrue(j.contains("\"frontHfovDeg\":70.00")); assertTrue(j.contains("\"xdpi\":400.00")); assertFalse(j.contains("\\\""))
    }
    @Test fun jsonKeepsCamera2Source() {
        assertTrue(DeviceInfo.toJson(400f, 400f, 68.0, "camera2", "x").contains("\"frontHfovSource\":\"camera2\""))
    }
}
