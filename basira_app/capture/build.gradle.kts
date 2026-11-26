plugins {
    id("com.android.library")
    id("org.jetbrains.kotlin.android")
}
// وحدة التصوير الأصلية («بصير للتصوير»): تُترجَم من مصادر capture_app نفسها (بلا نسخ ولا تكرار)، فيبقى مصدر واحد للكود.
android {
    namespace = "com.eyescreening.capture"
    compileSdk = 34
    defaultConfig { minSdk = 28 }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    sourceSets {
        getByName("main") {
            java.srcDir("../../capture_app/app/src/main/java")
            res.srcDir("../../capture_app/app/src/main/res")
            assets.srcDir("../../capture_app/app/src/main/assets")        // face_landmarker.task يُجلب في CI (غير مخزَّن في git)
        }
        getByName("test") { java.srcDir("../../capture_app/app/src/test/java") }
    }
}
dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-ktx:1.9.2")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.5")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    implementation("androidx.camera:camera-core:1.3.4")
    implementation("androidx.camera:camera-camera2:1.3.4")
    implementation("androidx.camera:camera-lifecycle:1.3.4")
    implementation("androidx.camera:camera-view:1.3.4")
    implementation("com.google.mediapipe:tasks-vision:0.10.14")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}
