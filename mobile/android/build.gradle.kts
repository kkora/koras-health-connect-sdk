// Contract library — not built in this repository (no Gradle/Kotlin toolchain).
// The Health Connect client (androidx.health.connect:connect-client) is consumed as a Maven dependency, not vendored.
// The Samsung Health Data SDK is NOT included; it must be added by an app holding Samsung partnership approval.
plugins {
    id("com.android.library")
    kotlin("android")
    kotlin("plugin.serialization")
}

android {
    namespace = "com.koras.healthconnect.bridge"
    compileSdk = 35
    defaultConfig { minSdk = 28 }
}

dependencies {
    implementation("androidx.health.connect:connect-client:1.1.0")
    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.7.3")
    testImplementation(kotlin("test"))
}
