plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}
android {
    namespace = "com.eyescreening.capture"
    compileSdk = 34
    defaultConfig {
        applicationId = "com.eyescreening.capture"
        minSdk = 28
        targetSdk = 34
        versionCode = 1
        versionName = "0.1.0"
        ndk { abiFilters += "arm64-v8a" }          // أحدث هواتف سامسونج 64 بت؛ يُقلّص الملف إلى نحو الثلث ويقلل انقطاع التنزيل
    }
    signingConfigs {
        getByName("debug") {
            storeFile = rootProject.file("debug.keystore")   // مفتاح تصحيح ثابت: تُثبَّت كل نسخة فوق السابقة بلا حذف
            storePassword = "android"; keyAlias = "androiddebugkey"; keyPassword = "android"
        }
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    packaging { jniLibs { useLegacyPackaging = true } }      // يضغط المكتبات الأصلية داخل الـ APK فيصغر الملف إلى النصف تقريباً (أسهل تنزيلاً)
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
