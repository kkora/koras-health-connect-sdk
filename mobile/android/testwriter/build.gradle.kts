// A second app that writes synthetic records, so that the emulator test can check isolation between apps.
// Emulator only and never published: it refuses to run anywhere else.
plugins { id("com.android.application") }

android {
    namespace = "com.koras.healthconnect.testwriter"
    compileSdk = 37
    defaultConfig {
        applicationId = "com.koras.healthconnect.testwriter"
        minSdk = 28
        targetSdk = 37
        versionCode = 1
        versionName = "0.2.0"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    lint {
        warningsAsErrors = true
        disable += setOf("GradleDependency", "NewerVersionAvailable", "AndroidGradlePluginVersion")
    }
}

androidComponents { beforeVariants(selector().withBuildType("release")) { it.enable = false } }

dependencies {
    implementation("androidx.health.connect:connect-client:1.1.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2")
}
