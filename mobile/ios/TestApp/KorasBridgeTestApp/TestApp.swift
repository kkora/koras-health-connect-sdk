import CryptoKit
import KorasHealthConnectBridge
import SwiftUI

/// Developer test app. Never distributed: read-only, no networking, shows counts instead of values.
@main
struct TestApp: App {
    var body: some Scene { WindowGroup { ContentView() } }
}

struct ContentView: View {
    @State private var selected: Set<BridgeType> = []
    @State private var origin = "com.apple.health"
    @State private var log: [String] = []

    private var bridge: HealthKitBridge { HealthKitBridge(origins: OriginPolicy(allowedOrigins: [origin])) }
    private var types: [BridgeType] { BridgeType.allCases.filter(selected.contains) }

    var body: some View {
        NavigationStack {
            List {
                Section("Reads the last 7 days, read-only, and shows counts only. Nothing is stored or sent.") {
                    ForEach(BridgeType.allCases, id: \.self) { type in
                        Toggle(type.shortName, isOn: Binding(
                            get: { selected.contains(type) },
                            set: { if $0 { selected.insert(type) } else { selected.remove(type) } }))
                    }
                    Button("Select all") { selected = Set(BridgeType.allCases) }
                }
                Section("Allowed writing app (bundle ID)") {
                    TextField("Bundle ID", text: $origin).textInputAutocapitalization(.never).autocorrectionDisabled()
                }
                Section {
                    Button("Request read access") { run(request) }.disabled(selected.isEmpty)
                    Button("Read selected types") { run(read) }.disabled(selected.isEmpty)
                    Button("Sign a synthetic envelope") { run(seal) }
                    #if targetEnvironment(simulator)
                    Button("Seed synthetic samples") {
                        run {
                            origin = Bundle.main.bundleIdentifier ?? ""
                            try await SimulatorSeed.write()
                            report("Seeded")
                        }
                    }
                    Button("Check paging and deletion") { run { report(try await SimulatorSeed.check(origin: origin)) } }
                    #endif
                }
                Section("Result") { ForEach(log.indices, id: \.self) { Text(log[$0]).font(.footnote) } }
                Section("Cleanup") {
                    Text("Settings > Privacy & Security > Health > Bridge Test > Turn Off All, then delete this app.")
                }
            }
            .navigationTitle("KORAS Bridge Test")
            .onAppear { report("Health data available: \(bridge.deviceSupported)") }
        }
    }

    private func report(_ line: String) { log.append(line) }

    private func run(_ work: @escaping @MainActor () async throws -> Void) {
        Task { @MainActor in
            do { try await work() } catch let error as HealthKitBridgeError { report("Error: \(error)") } catch {
                let system = error as NSError  // no message: it could describe health data
                report("Error: \(system.domain) \(system.code)")
            }
        }
    }

    private func request() async throws {
        try await bridge.requestAuthorization(for: types)
        let answered = try await bridge.permissions(for: types).filter(\.granted).count
        report("Answered for \(answered) of \(types.count) types. iOS does not reveal whether reading was allowed.")
    }

    private func read() async throws {
        let end = Date()
        for type in types {
            var anchor: Data?
            var (count, excluded, more) = (0, 0, true)
            while more {
                let page = try await bridge.readPage(type, from: end - 7 * 86_400, to: end, anchor: anchor)
                (anchor, more) = (page.anchor, page.hasMore)
                count += page.records.count
                excluded += page.excludedByOrigin
            }
            report("\(type.shortName): \(count) record(s), \(excluded) from other apps kept on the device")
        }
    }

    /// Synthetic data and a throw-away key: checks encoding and signing on this device without any health data.
    private func seal() async throws {
        let key = SymmetricKey(size: .bits256)
        let record = NativeRecord(
            native_type: BridgeType.stepCount.rawValue, source_record_id: "synthetic",
            start: HandoffTimestamp.string(Date()), value: 1, unit: "count", source_origin: "com.example.synthetic")
        let scope = HandoffScope(tenantID: "synthetic", subjectID: "synthetic", consentGrantID: "synthetic")
        let sealed = try HandoffSigner.seal(
            NativeHandoffEnvelope(scope: scope, permissions: [], records: [record]), key: key)
        let valid = try HandoffSigner.sign(sealed.payload, key: key) == sealed.signature
        report("Synthetic envelope: \(sealed.payload.count) bytes, signature valid: \(valid)")
    }
}

private extension BridgeType {
    var shortName: String { rawValue.replacingOccurrences(of: "HKQuantityTypeIdentifier", with: "") }
}
