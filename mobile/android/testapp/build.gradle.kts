// Developer test app. Never published: read-only, no network permission, shows counts instead of values.
plugins { id("com.android.application") }

android {
    namespace = "com.koras.healthconnect.testapp"
    compileSdk = 37
    defaultConfig {
        applicationId = "com.koras.healthconnect.testapp"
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

// Debug only: a release variant could be mistaken for something to ship.
androidComponents { beforeVariants(selector().withBuildType("release")) { it.enable = false } }

dependencies {
    implementation(project(":"))
    implementation("androidx.activity:activity-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.11.1")
}
