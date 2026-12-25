// swift-tools-version:5.9
// Requires the HealthKit capability and entitlement in the consuming app. HealthKit is a system framework;
// nothing is vendored. Build and test through Xcode's toolchain: see ../README.md.
import PackageDescription

let package = Package(
    name: "KorasHealthConnectBridge",
    platforms: [.iOS(.v16), .watchOS(.v9)],
    products: [.library(name: "KorasHealthConnectBridge", targets: ["KorasHealthConnectBridge"])],
    targets: [
        .target(name: "KorasHealthConnectBridge", linkerSettings: [.linkedFramework("HealthKit")]),
        .testTarget(name: "KorasHealthConnectBridgeTests", dependencies: ["KorasHealthConnectBridge"]),
    ]
)
