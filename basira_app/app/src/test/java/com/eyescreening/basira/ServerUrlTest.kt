package com.eyescreening.basira

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ServerUrlTest {
    @Test fun addsHttpsAndKeepsPort() = assertEquals("https://192.168.0.229:8765", ServerUrl.normalize("192.168.0.229:8765"))
    @Test fun trimsAndDropsPath() = assertEquals("https://192.168.0.229:8765", ServerUrl.normalize("  https://192.168.0.229:8765/static/x?y=1 "))
    @Test fun keepsExplicitHttp() = assertEquals("http://192.168.1.5:8765", ServerUrl.normalize("http://192.168.1.5:8765"))
    @Test fun lowercasesHost() = assertEquals("https://basira.local:8765", ServerUrl.normalize("HTTPS://Basira.Local:8765"))
    @Test fun acceptsLocalhost() = assertEquals("https://localhost:8765", ServerUrl.normalize("localhost:8765"))
    @Test fun rejectsEmptyAndGarbage() {
        assertNull(ServerUrl.normalize(""))
        assertNull(ServerUrl.normalize(null))
        assertNull(ServerUrl.normalize("not a url"))
        assertNull(ServerUrl.normalize("ftp://192.168.0.1"))
        assertNull(ServerUrl.normalize("justaword"))
    }
    @Test fun hostOfReturnsHost() = assertEquals("192.168.0.229", ServerUrl.hostOf("https://192.168.0.229:8765"))
}
