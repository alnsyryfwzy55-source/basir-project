plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}
android {
    namespace = "com.eyescreening.basir"
    compileSdk = 34
    defaultConfig {
        applicationId = "com.eyescreening.basir"
        minSdk = 28                                               // يوحَّد مع وحدة التصوير (CameraX وMediaPipe)
        targetSdk = 34
        versionCode = 3
        versionName = "2.0.1"
        ndk { abiFilters += listOf((project.findProperty("abi") as String?) ?: "arm64-v8a") }   // الافتراضي 64 بت للهواتف؛ x86_64 لاختبار المحاكي في CI                  // هواتف 64 بت فقط: يبقي الحجم معقولاً (OpenCV وSciPy وNumPy)
    }
    signingConfigs {
        getByName("debug") {
            storeFile = rootProject.file("../capture_app/debug.keystore")   // مفتاح التصحيح الثابت نفسه: كل نسخة تُثبَّت فوق السابقة
            storePassword = "android"; keyAlias = "androiddebugkey"; keyPassword = "android"
        }
    }
    packaging { jniLibs { useLegacyPackaging = true } }        // ضغط المكتبات الأصلية داخل الـ APK: تنزيل أصغر (هاتف صاحب المشروع ضيق المساحة وانقطعت تنزيلاته)
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
}
chaquopy {
    defaultConfig {
        version = "3.10"
        // أقرب نسخ متاحة في مستودع Chaquopy لما اختبرناه (المكدس القديم مختبَر محلياً: tests/unit بـ NumPy 1.26 وOpenCV 4.5 وSciPy 1.10)
        pip {
            install("numpy==1.26.2")
            install("opencv-python==4.5.1.48")
            install("scipy==1.8.1")
            install("PyYAML==6.0.3")
            install("cryptography==42.0.8")
        }
    }
}

// نواة بايثون والنموذج تُجهَّز في assets/basir_root بسكربت stage_platform.sh (يشغله CI قبل البناء)
tasks.named("preBuild") {
    doFirst {
        val model = file("src/main/assets/basir_root/models/model_best_1.onnx")
        if (!model.exists()) throw GradleException("شغّل basir_app/stage_platform.sh أولاً لتجهيز النواة والنموذج داخل assets")
    }
}

dependencies {
    implementation(project(":capture"))
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-ktx:1.9.2")
    testImplementation("junit:junit:4.13.2")
}
