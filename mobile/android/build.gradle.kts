// The Health Connect client is a Maven dependency, not vendored. The Samsung Health Data SDK is NOT included and is
// not on Maven: an app that holds Samsung's licence supplies its own SamsungHealthReader (see ../README.md).
plugins {
    id("com.android.library") version "9.5.3"
    id("com.android.application") version "9.5.3" apply false
    kotlin("plugin.serialization") version "2.2.10"
}

android {
    namespace = "com.koras.healthconnect.bridge"
    compileSdk = 37
    defaultConfig {
        minSdk = 28
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    lint {
        warningsAsErrors = true
        // Version-update hints depend on the day the build runs, not on this code.
        disable += setOf("GradleDependency", "NewerVersionAvailable", "AndroidGradlePluginVersion")
    }
}

kotlin { compilerOptions { allWarningsAsErrors = true } }

dependencies {
    api("androidx.health.connect:connect-client:1.1.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.9.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-core:1.10.2")
    testImplementation(kotlin("test-junit"))
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.10.2")
    // Google's fake client pins a pre-release connect-client; the tests must run against the stable one above.
    testImplementation("androidx.health.connect:connect-testing:1.0.0-alpha03") {
        exclude(group = "androidx.health.connect", module = "connect-client")
    }
    androidTestImplementation(kotlin("test-junit"))
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test:core:1.7.0")
}
