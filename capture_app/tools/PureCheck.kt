import com.eyescreening.capture.*

fun check(c: Boolean, m: String) { if (!c) { System.err.println("FAIL: $m"); kotlin.system.exitProcess(1) } }

fun main(args: Array<String>) {
    if (args.isNotEmpty()) { parity(java.io.File(args[0])); System.err.println("parity samples written"); return }
    val cfg = LockConfig(4.0, 400); val isoR = 50..1600; val expR = 10_000L..500_000_000L
    val a = LockPolicy.choose(AutoResult(8_000_000, 100, 2.5f), cfg, isoR, expR) as LockOutcome.Ok
    check(a.values.exposureNs == 4_000_000L && a.values.iso == 200, "cap exposure, raise ISO")
    val b = LockPolicy.choose(AutoResult(1_333_333, 200, 2.5f), cfg, isoR, expR) as LockOutcome.Ok
    check(b.values.exposureNs == 1_333_333L && b.values.iso == 200, "bright scene unchanged")
    check(LockPolicy.choose(AutoResult(33_000_000, 800, 2.5f), cfg, isoR, expR) is LockOutcome.Failed, "dark scene refused")
    System.err.println("LockPolicy checks passed")
    check(Math.abs(ProbeMath.pxPerMm(4000, 400.0, 6.4, 4.3) - 4000 / (400.0 * 6.4 / 4.3)) < 1e-9, "probe px/mm")
    check(ProbeMath.verdict(ProbeMath.pxPerMm(4032, 400.0, 5.6, 6.0)) == "LOW(<20)", "wide lens at 40 cm is low density")
    check(Math.abs(ProbeMath.pxPerMm(4032, ProbeMath.distanceForRequiredMm(4032, 5.6, 6.0), 5.6, 6.0) - 20.0) < 1e-9, "distance for 20 px/mm round trip")
    System.err.println("ProbeMath checks passed")
    val t0 = 1_000_000_000_000L; val nom = 16_666_667L
    for (i in 0 until 120) println(FrameLine.format(i.toLong(), t0 + i * nom, 1_333_333, 200, 2.5f, floatArrayOf(2.1f, 1f, 1f, 1.6f), "2"))
}

/** يولّد عيّنات تطابق مع بايثون في المجلد args[0]: جودة، سلسلة تدقيق، وتعبئة مشفرة. مفتاح الاختبار فقط. */
fun parity(dir: java.io.File) {
    val w = 64; val h = 48
    val y = ByteArray(w * h) { i -> val x = i % w; val r = i / w; ((((x * 37 + r * 91 + (x * r) % 17 * 5) % 200) + 20)).toByte() }
    val q = LiveQuality.assess(y, w, h, QualityThresholds(50.0, 0.02, 40.0, 215.0))
    java.io.File(dir, "kotlin_quality.json").writeText(
        "{\"sharpness\":${q.sharpness},\"mean_luma\":${q.meanLuma},\"clipped_fraction\":${q.clippedFraction},\"ok\":${q.ok}}\n")
    check(LiveQuality.assess(ByteArray(w * h) { 128.toByte() }, w, h, QualityThresholds(50.0, 0.02, 40.0, 215.0)).reasons == listOf("blur"), "flat frame is blur")
    check(LiveQuality.shouldRequestRedo(listOf(true, false, false, true, false), 0.8), "redo on mostly bad")
    check(!LiveQuality.shouldRequestRedo(listOf(true, true, true, true, false), 0.8), "no redo on mostly good")

    val audit = java.io.File(dir, "kotlin_audit.jsonl"); audit.delete()
    val aw = AuditChain.Writer(audit)
    aw.append("2026-11-18T10:00:00Z", "capture_app", "session_start", mapOf("session" to "S-0011223344556677", "note" to "عربي \"quote\"\n"))
    aw.append("2026-11-18T10:00:02Z", "capture_app", "lock_applied", mapOf("iso" to "200", "exp_ns" to "1333333"))
    aw.append("2026-11-18T10:01:02Z", "capture_app", "session_end")

    val sid = "S-0011223344556677"
    val key = ByteArray(32) { (it * 7 + 1).toByte() }
    val nonce = ByteArray(12) { (it + 3).toByte() }
    val plain = "session-bytes-عربي".toByteArray(Charsets.UTF_8)
    java.io.File(dir, "kotlin_package").apply { mkdirs() }
    java.io.File(dir, "kotlin_package/video.bin.enc").writeBytes(SessionCrypto.encrypt(key, sid, "video.bin", plain, nonce))
    val pub = SessionCrypto.publicKeyFromPem(java.io.File(dir, "TEST_ONLY_rsa_public.pem").readText())
    java.io.File(dir, "kotlin_package/key.wrap").writeBytes(SessionCrypto.wrapKey(pub, key))
    java.io.File(dir, "kotlin_package/package.json").writeText(
        "{\"session_id\":\"$sid\",\"plain_utf8\":\"${String(plain, Charsets.UTF_8)}\",\"name\":\"video.bin\"}\n")
    check(SessionCrypto.newSessionId().matches(Regex("S-[0-9a-f]{16}")), "session id format")
}
