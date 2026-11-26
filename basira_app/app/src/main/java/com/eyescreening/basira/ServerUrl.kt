package com.eyescreening.basira

import java.net.URI

/** تنظيف عنوان خادم المنصة الذي يكتبه المستخدم (منطق نقي بلا اعتماد على أندرويد فيُختبر وحدةً). */
object ServerUrl {
    /** يرجع https://host[:port] أو null إن لم يكن العنوان صالحاً. بلا مخطط ← https. المسار والاستعلام يُحذفان. */
    fun normalize(input: String?): String? {
        var s = (input ?: "").trim().replace("‏", "").replace("‎", "")
        if (s.isEmpty() || s.any { it.isWhitespace() }) return null
        if (!s.contains("://")) s = "https://$s"
        val uri = try { URI(s) } catch (e: Exception) { return null }
        val scheme = uri.scheme?.lowercase() ?: return null
        val host = uri.host ?: return null
        if (scheme != "https" && scheme != "http") return null
        if (host.isBlank() || (!host.contains('.') && host != "localhost" && !host.contains(':'))) return null
        val port = if (uri.port > 0) ":${uri.port}" else ""
        return "$scheme://${host.lowercase()}$port"
    }

    fun hostOf(url: String): String? = try { URI(url).host?.lowercase() } catch (e: Exception) { null }
}
