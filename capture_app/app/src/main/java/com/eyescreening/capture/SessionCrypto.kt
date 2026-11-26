package com.eyescreening.capture

import java.security.KeyFactory
import java.security.PublicKey
import java.security.SecureRandom
import java.security.spec.MGF1ParameterSpec
import java.security.spec.X509EncodedKeySpec
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.OAEPParameterSpec
import javax.crypto.spec.PSource
import javax.crypto.spec.SecretKeySpec

/**
 * تشفير ملفات الجلسة للرفع (FR-05)، مطابق لـ core/io/package.py:
 * AES-256-GCM بمفتاح عشوائي للجلسة، nonce(12)||ciphertext||tag، والبيانات المصاحبة AAD = "<session_id>\n<name>".
 * المفتاح يُغلَّف بـ RSA-OAEP (SHA-256 للبصمة وللـMGF1؛ الافتراضي في JCE هو SHA-1 للـMGF1 فيُحدَّد صراحة).
 * مفتاح RSA العام فقط على الهاتف. لم يُجرَّب على جهاز، لكنه يعمل على JVM وله اختبار تطابق مع بايثون.
 */
object SessionCrypto {
    private val rng = SecureRandom()

    fun newSessionId(): String {
        val b = ByteArray(8); rng.nextBytes(b)
        return "S-" + b.joinToString("") { "%02x".format(it) }
    }

    fun newDataKey(): ByteArray = ByteArray(32).also { rng.nextBytes(it) }

    fun encrypt(key: ByteArray, sessionId: String, name: String, plain: ByteArray, nonce: ByteArray = ByteArray(12).also { rng.nextBytes(it) }): ByteArray {
        require(key.size == 32 && nonce.size == 12)
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce))
        c.updateAAD("$sessionId\n$name".toByteArray(Charsets.UTF_8))
        return nonce + c.doFinal(plain)
    }

    fun publicKeyFromPem(pem: String): PublicKey {
        val der = Base64.getDecoder().decode(pem.lines().filter { !it.startsWith("-----") }.joinToString(""))
        return KeyFactory.getInstance("RSA").generatePublic(X509EncodedKeySpec(der))
    }

    fun wrapKey(pub: PublicKey, key: ByteArray): ByteArray {
        val c = Cipher.getInstance("RSA/ECB/OAEPPadding")
        c.init(Cipher.ENCRYPT_MODE, pub, OAEPParameterSpec("SHA-256", "MGF1", MGF1ParameterSpec.SHA256, PSource.PSpecified.DEFAULT))
        return c.doFinal(key)
    }
}
