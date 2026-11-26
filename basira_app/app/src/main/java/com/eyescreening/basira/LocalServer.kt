package com.eyescreening.basira

import android.content.Context
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File

/**
 * تشغيل المنصة داخل الهاتف (ADR-39): ينسخ النواة والنموذج من assets إلى مجلد التطبيق عند أول تشغيل أو بعد كل تحديث،
 * ثم يشغّل خادم بايثون المحلي (127.0.0.1) الذي يعرضه الـ WebView. كل الاستدعاءات ثقيلة: تُنفَّذ خارج خيط الواجهة.
 */
object LocalServer {
    const val MARKER = "local"
    @Volatile private var port = 0

    @Synchronized
    fun ensure(ctx: Context, status: (String) -> Unit = {}): Int {
        if (port != 0) return port
        val root = File(ctx.filesDir, "basira_root")
        val stamp = File(ctx.filesDir, "basira_root.stamp")
        val want = try {
            val pi = ctx.packageManager.getPackageInfo(ctx.packageName, 0)
            "${pi.lastUpdateTime}-${pi.versionName}"
        } catch (e: Exception) { "x" }
        if (!root.exists() || !stamp.exists() || stamp.readText() != want) {
            status("تجهيز النموذج والنواة (مرة واحدة)…")
            root.deleteRecursively()
            copyAsset(ctx, "basira_root", root)
            stamp.writeText(want)
        }
        status("تشغيل المحرك…")
        if (!Python.isStarted()) Python.start(AndroidPlatform(ctx))
        val data = File(ctx.filesDir, "data").apply { mkdirs() }
        port = Python.getInstance().getModule("basira_host").callAttr("start", root.absolutePath, data.absolutePath, 8765).toInt()
        return port
    }

    fun url(): String = "http://127.0.0.1:$port/"

    private fun copyAsset(ctx: Context, path: String, dest: File) {
        val am = ctx.assets
        val kids = am.list(path)
        if (kids.isNullOrEmpty()) {
            dest.parentFile?.mkdirs()
            am.open(path).use { i -> dest.outputStream().use { o -> i.copyTo(o, 1 shl 16) } }
        } else {
            dest.mkdirs()
            for (k in kids) copyAsset(ctx, "$path/$k", File(dest, k))
        }
    }
}
