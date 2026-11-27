package com.eyescreening.basir

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.net.http.SslError
import android.os.Bundle
import android.print.PrintAttributes
import android.print.PrintManager
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.SslErrorHandler
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.CookieManager
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import com.eyescreening.capture.CaptureActivity
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/**
 * حاوية منصة بصير: تعرض المنصة كتطبيق كامل على الهاتف، إما تعمل داخل الهاتف نفسه (الافتراضي، ADR-39) أو على حاسوب في الشبكة.
 * تدير: إذن الكاميرا لـ getUserMedia، اختيار صور متعددة، شهادة الشبكة المحلية لخادم المستخدم فقط، وطباعة التقرير PDF.
 * لا منطق طبي في Kotlin: التحليل والقرار في نواة بايثون نفسها (محلية على الهاتف أو على الحاسوب).
 */
class MainActivity : ComponentActivity() {
    private lateinit var web: WebView
    private lateinit var server: String
    private var local = false
    private var pendingPermission: PermissionRequest? = null
    private var fileCallback: ValueCallback<Array<Uri>>? = null

    private val cameraPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        val req = pendingPermission
        pendingPermission = null
        if (granted) req?.grant(arrayOf(PermissionRequest.RESOURCE_VIDEO_CAPTURE)) else req?.deny()
    }
    private var capturePatient = ""
    private val captureLauncher = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        val pkg = r.data?.getStringExtra("package")
        if (r.resultCode == RESULT_OK && pkg != null) importPackage(File(pkg)) else jsCapture("{\"cancelled\":true}")
    }
    /** يكتب أي استثناء غير ملتقَط في data/crash.log ليظهر في الإعدادات (تقرير الأعطال) ثم يترك النظام يتصرف. */
    private fun installCrashLog() {
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { t, e ->
            try {
                val dir = File(filesDir, "data").apply { mkdirs() }
                File(dir, "crash.log").appendText("--- ${java.util.Date()} thread=${t.name}\n${android.util.Log.getStackTraceString(e)}\n")
            } catch (_: Throwable) {}
            previous?.uncaughtException(t, e)
        }
    }

    private fun jsCapture(json: String) = web.evaluateJavascript("window.__basirCapture&&window.__basirCapture($json)", null)

    /** حزمة التصوير الأصلي تُستورد إلى المنصة المحلية نفسها: المنصة (نواة بايثون) هي المحكّم، والتطبيق الأصلي إرشاد فقط. */
    private fun importPackage(zip: File) {
        Thread {
            val res = try {
                val c = URL(server.trimEnd('/') + "/api/p/import?patient_id=" + URLEncoder.encode(capturePatient, "UTF-8")).openConnection() as HttpURLConnection
                c.requestMethod = "POST"; c.doOutput = true; c.connectTimeout = 10000; c.readTimeout = 300000
                c.setRequestProperty("Content-Type", "application/zip"); c.setFixedLengthStreamingMode(zip.length())
                zip.inputStream().use { i -> c.outputStream.use { o -> i.copyTo(o, 1 shl 16) } }
                val ok = c.responseCode in 200..299
                val body = (if (ok) c.inputStream else c.errorStream).bufferedReader().readText()
                if (ok) body else "{\"error\":" + JSONObject.quote(body.take(240)) + "}"
            } catch (e: Exception) { "{\"error\":" + JSONObject.quote((e.message ?: "تعذّر الاستيراد").take(200)) + "}" }
            runOnUiThread { jsCapture(res) }
        }.start()
    }

    private val chooser = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { r ->
        val cb = fileCallback
        fileCallback = null
        cb?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(r.resultCode, r.data))
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        installCrashLog()
        val prefs = getSharedPreferences("basir", MODE_PRIVATE)
        val saved = prefs.getString("server", null) ?: LocalServer.MARKER.also { prefs.edit().putString("server", it).apply() }
        local = saved == LocalServer.MARKER
        server = if (local) "http://127.0.0.1:8765/" else saved
        window.statusBarColor = Color.parseColor("#0B2F73")
        window.navigationBarColor = Color.parseColor("#0B2F73")
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        web = WebView(this)
        val frame = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#0B2F73"))
            fitsSystemWindows = true
            addView(web, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        }
        setContentView(frame)
        with(web.settings) {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            cacheMode = WebSettings.LOAD_DEFAULT
            setSupportZoom(false)
            userAgentString = userAgentString + " BasirApp/2.0"
        }
        CookieManager.getInstance().setAcceptCookie(true)
        web.addJavascriptInterface(Bridge(), "BasirBridge")
        web.webViewClient = object : WebViewClient() {
            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
                // شهادة ذاتية التوقيع لخادم المستخدم نفسه فقط
                val host = ServerUrl.hostOf(error.url ?: "")
                if (host != null && host == ServerUrl.hostOf(server)) handler.proceed() else handler.cancel()
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) showError()
            }

            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val u = request.url
                if (u.host?.lowercase() == ServerUrl.hostOf(server) || u.scheme == "about" || u.scheme == "data") return false
                if (u.scheme == "http" || u.scheme == "https") {
                    try { startActivity(Intent(Intent.ACTION_VIEW, u)) } catch (e: Exception) { /* لا متصفح */ }
                }
                return true
            }

            override fun onPageFinished(view: WebView, url: String?) {
                view.evaluateJavascript("window.__BASIR_APP__=true;window.print=function(){BasirBridge.print()};", null)
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                runOnUiThread {
                    val fromServer = request.origin.host?.lowercase() == ServerUrl.hostOf(server)
                    if (!fromServer || !request.resources.contains(PermissionRequest.RESOURCE_VIDEO_CAPTURE)) { request.deny(); return@runOnUiThread }
                    if (ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                        request.grant(arrayOf(PermissionRequest.RESOURCE_VIDEO_CAPTURE))
                    } else {
                        pendingPermission = request
                        cameraPermission.launch(Manifest.permission.CAMERA)
                    }
                }
            }

            override fun onShowFileChooser(w: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                fileCallback?.onReceiveValue(null)
                fileCallback = cb
                return try {
                    chooser.launch(params.createIntent()); true
                } catch (e: Exception) {
                    fileCallback = null; cb.onReceiveValue(null); false
                }
            }
        }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (web.canGoBack()) web.goBack() else { isEnabled = false; onBackPressedDispatcher.onBackPressed() }
            }
        })
        if (local) startLocal() else web.loadUrl(server)
    }

    /** المنصة على الهاتف نفسه: تجهيز المحرك في خيط خلفي ثم فتح الصفحة المحلية (ADR-39). */
    private fun startLocal() {
        showBusy("جارٍ تهيئة بصير…")
        Thread {
            try {
                val p = LocalServer.ensure(applicationContext) { msg -> runOnUiThread { showBusy(msg) } }
                runOnUiThread { server = LocalServer.url(); web.loadUrl(server) }
            } catch (e: Throwable) {
                runOnUiThread { showError("تعذّر تشغيل المحرك على الهاتف: ${e.javaClass.simpleName}: ${(e.message ?: "").take(160)}") }
            }
        }.start()
    }

    private fun showBusy(text: String) {
        val html = """<html dir="rtl" lang="ar"><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
            <body style="margin:0;background:#0b2f73;color:#fff;font-family:sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center;text-align:center;padding:24px;box-sizing:border-box">
            <div><div style="font-size:44px;font-weight:800">بصير</div><p style="opacity:.9;font-size:18px">$text</p></div></body></html>"""
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null)
    }

    private fun showError(detail: String? = null) {
        val html = """<html dir="rtl" lang="ar"><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
            <body style="margin:0;background:#0b2f73;color:#fff;font-family:sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center;text-align:center;padding:24px;box-sizing:border-box">
            <div><h2>تعذّر تشغيل المنصة</h2>
            <p style="opacity:.85">${detail ?: if (local) "أعد المحاولة، وإن تكرر أعد تشغيل التطبيق." else "تأكد أن المنصة تعمل على الحاسوب وأن الهاتف على الشبكة نفسها، ثم أعد المحاولة."}</p>
            <p><button style="font-size:18px;padding:12px 28px;border:0;border-radius:12px;background:#fff;color:#074a9e" onclick="BasirBridge.retry()">إعادة المحاولة</button></p>
            ${if (local) "" else "<p><button style=\"font-size:16px;padding:10px 24px;border:1px solid #fff;border-radius:12px;background:transparent;color:#fff\" onclick=\"BasirBridge.changeServer()\">تغيير عنوان الخادم</button></p>"}</div></body></html>"""
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null)
    }

    private fun doPrint() {
        val pm = getSystemService(PRINT_SERVICE) as PrintManager
        val adapter = web.createPrintDocumentAdapter("Basir-report")
        pm.print("Basir report", adapter, PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build())
    }

    inner class Bridge {
        @JavascriptInterface fun print() { runOnUiThread { doPrint() } }
        @JavascriptInterface fun retry() { runOnUiThread { if (local) startLocal() else web.loadUrl(server) } }
        @JavascriptInterface fun changeServer() {
            runOnUiThread { startActivity(Intent(this@MainActivity, SetupActivity::class.java).putExtra("change", true)); finish() }
        }
        @JavascriptInterface fun deviceInfo(): String = DeviceInfo.read(this@MainActivity)
        @JavascriptInterface fun version(): String = "2.0.0"
        @JavascriptInterface fun hasNativeCapture(): Boolean = true
        @JavascriptInterface fun startCapture(patientId: String, protocol: String) {
            runOnUiThread {
                capturePatient = patientId
                captureLauncher.launch(Intent(this@MainActivity, CaptureActivity::class.java)
                    .putExtra(CaptureActivity.EXTRA_PROTOCOL, protocol.ifBlank { "primary_gaze" }).putExtra(CaptureActivity.EXTRA_RETURN, true))
            }
        }
        @JavascriptInterface fun mode(): String = if (local) "local" else "remote"
        @JavascriptInterface fun useLocal() {
            getSharedPreferences("basir", MODE_PRIVATE).edit().putString("server", LocalServer.MARKER).apply()
            runOnUiThread { startActivity(Intent(this@MainActivity, MainActivity::class.java)); finish() }
        }
    }

    override fun onPause() { if (::web.isInitialized) web.onPause(); super.onPause() }
    override fun onResume() { super.onResume(); if (::web.isInitialized) web.onResume() }
    override fun onDestroy() { if (::web.isInitialized) web.destroy(); super.onDestroy() }
}
