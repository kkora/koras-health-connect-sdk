// swift-tools-version:5.9
// Contract package — not built in this repository (no Swift toolchain). Requires the HealthKit capability
// and entitlement in the consuming app; HealthKit is a system framework (nothing vendored).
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
