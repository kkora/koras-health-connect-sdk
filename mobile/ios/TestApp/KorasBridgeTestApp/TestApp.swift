import CryptoKit
import KorasHealthConnectBridge
import SwiftUI

/// Developer test app. Never distributed: read-only, no networking, shows counts instead of values.
@main
struct TestApp: App {
    var body: some Scene { WindowGroup { ContentView() } }
}

struct ContentView: View {
    /// Synthetic: this app has no user accounts and sends nothing.
    private static let connection = HandoffScope(
        tenantID: "test-tenant", subjectID: "test-subject", consentGrantID: "test-grant")

    @State private var selected: Set<BridgeType> = []
    @State private var found: [HealthSource] = []
    @State private var chosen: Set<HealthSource> = []
    /// Sources the user agreed to in the dialog. Every change of types or sources withdraws it.
    @State private var agreed: [HealthSource] = []
    /// In memory only: closing the app ends change tracking.
    @State private var tracking: ChangeTracking?
    @State private var asking = false
    @State private var busy = false
    @State private var log: [String] = []

    private var bridge: HealthKitBridge {
        HealthKitBridge(connection: Self.connection, origins: OriginPolicy(sources: agreed))
    }
    private var types: [BridgeType] { BridgeType.allCases.filter(selected.contains) }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                List {
                    Section("Reads the last 7 days, read-only, and shows counts only. Nothing is stored or sent.") {
                        ForEach(BridgeType.allCases, id: \.self) { type in
                            Toggle(type.shortName, isOn: member(type, of: $selected) { tracking = tracking?.stop(type) })
                        }
                        Button("Select all") { (selected, agreed) = (Set(BridgeType.allCases), []) }
                    }
                    Section {
                        Button("Request read access") { run(request) }.disabled(selected.isEmpty)
                        Button("Discover and select sources") { run(discover) }.disabled(selected.isEmpty)
                    }
                    if !found.isEmpty {
                        Section("Sources of the selected types. Names stay on this screen.") {
                            ForEach(Array(found.enumerated()), id: \.element) { index, source in
                                Toggle(isOn: member(source, of: $chosen)) {
                                    Text("\(index + 1). \(source.name)")
                                    Text(source.kindLabel).font(.footnote).foregroundStyle(.secondary)
                                }
                            }
                            Button("Agree to selected sources") { asking = true }.disabled(chosen.isEmpty)
                        }
                    }
                    Section("Agreed sources: \(agreed.count)") {
                        Button("Read selected types") { run(read) }.disabled(selected.isEmpty)
                        Button("Start change tracking") { run(start) }.disabled(selected.isEmpty)
                        Button("Read changes") { run(readChanges) }
                        Button("Reset change tracking") {
                            tracking = nil
                            report("Change tracking reset")
                        }
                        Button("Sign synthetic envelope") { run(seal) }
                    }
                    #if targetEnvironment(simulator)
                    Section("Simulator only") {
                        Button("Seed synthetic samples") { run { report(try await SimulatorSeed.write()) } }
                        Button("Delete seeded samples") { run { report(try await SimulatorSeed.delete()) } }
                        Button("Check selection and paging") {
                            run { report(try await SimulatorSeed.check(agreed, Self.connection)) }
                        }
                    }
                    #endif
                    Section("Cleanup") {
                        Text("Settings > Privacy & Security > Health > Bridge Test > Turn Off All, then delete this app.")
                    }
                }
                .disabled(busy)
                results
            }
            .navigationTitle("KORAS Bridge Test")
            .onAppear { if log.isEmpty { report("Health data available: \(bridge.deviceSupported)") } }
            .alert("Read from \(chosen.count) source(s)?", isPresented: $asking) {
                Button("Agree") {
                    agreed = found.filter(chosen.contains)
                    report("Agreed to \(agreed.count) source(s)")
                }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("The app will read \(types.count) selected type(s) of the last 7 days from the sources you chose, and "
                    + "from no others. It counts the records on this device and neither stores nor sends them.")
            }
        }
    }

    /// Always visible, newest line first.
    private var results: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 4) { ForEach(log.indices, id: \.self) { Text(log[$0]).font(.footnote) } }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding()
        }
        .frame(height: 150)
    }

    private func member<T: Hashable>(
        _ value: T, of set: Binding<Set<T>>, removed: @escaping () -> Void = {}
    ) -> Binding<Bool> {
        Binding(get: { set.wrappedValue.contains(value) }, set: { on in
            if on { set.wrappedValue.insert(value) } else {
                set.wrappedValue.remove(value)
                removed()
            }
            agreed = []
        })
    }

    private func report(_ line: String) { log.insert("\(log.count + 1). \(line)", at: 0) }

    private func run(_ work: @escaping @MainActor () async throws -> Void) {
        busy = true
        Task { @MainActor in
            defer { busy = false }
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

    private func discover() async throws {
        let result = try await bridge.discoverSources(for: types)
        (found, chosen, agreed) = (result.sources, [], [])
        let devices = found.filter { $0.kind == .appleDevice }.count
        report("Found \(found.count) source(s), \(devices) of them Apple devices; \(result.withheld) withheld."
            + (found.isEmpty ? " There may be no data, or reading may not be allowed." : ""))
    }

    private func read() async throws {
        let (bridge, end) = (bridge, Date())
        for type in types {
            var pages: [HealthKitPage] = []
            repeat {
                pages.append(try await bridge.readPage(
                    type, from: end - 7 * 86_400, to: end, pageToken: pages.last?.nextPageToken))
            } while pages.last?.nextPageToken != nil
            report("\(type.shortName): \(summary(pages))")
        }
    }

    private func start() async throws {
        let next = try bridge.startTracking(types, from: Date() - 7 * 86_400, previous: tracking)
        tracking = next
        report(next.types.isEmpty ? "Not started: no source agreed to" : "Tracking \(next.types.count) type(s)")
    }

    private func readChanges() async throws {
        guard let started = tracking, !started.types.isEmpty else { return report("Change tracking is not started") }
        for type in started.types {
            var pages: [HealthKitPage] = []
            var more = true
            while more {
                guard let current = tracking else { return }
                let changes = try await bridge.changes(type, current)
                pages.append(changes.page)
                (tracking, more) = (changes.tracking, changes.hasMore)  // an app would first deliver the page
            }
            report("\(type.shortName) changes: \(summary(pages)), \(pages.flatMap(\.deletedRecordIDs).count) deleted")
        }
    }

    private func summary(_ pages: [HealthKitPage]) -> String {
        switch pages.last?.status {
        case .noSourceSelected: return "not read, no source agreed to"
        case .sourceNotFound: return "not read, the agreed sources are not listed for this type"
        case .selectionChanged: return "not read, the sources changed; start tracking again"
        case .notTracked, .trackingEnded: return "not read, start tracking again"
        case .read, nil: break
        }
        let records = pages.flatMap(\.records)
        let origins = Set(records.map(\.source_origin)).count
        return "\(records.count) record(s) from \(origins) source(s), \(pages.map(\.excludedByOrigin).reduce(0, +)) refused"
            + (pages.contains { $0.readableFrom != nil } ? ", older history not shared" : "")
    }

    /// Synthetic data and a throw-away key: checks encoding and signing on this device without any health data.
    private func seal() async throws {
        let key = SymmetricKey(size: .bits256)
        let record = NativeRecord(
            native_type: BridgeType.stepCount.rawValue, source_record_id: "synthetic",
            start: HandoffTimestamp.string(Date()), value: 1, unit: "count", source_origin: "com.example.synthetic")
        let sealed = try HandoffSigner.seal(
            NativeHandoffEnvelope(scope: Self.connection, permissions: [], records: [record]), key: key)
        let valid = try HandoffSigner.sign(sealed.payload, key: key) == sealed.signature
        report("Synthetic envelope: \(sealed.payload.count) bytes, signature valid: \(valid)")
    }
}

private extension BridgeType {
    var shortName: String { rawValue.replacingOccurrences(of: "HKQuantityTypeIdentifier", with: "") }
}

private extension HealthSource {
    var kindLabel: String {
        switch kind {
        case .appleDevice: return "Apple device"
        case .healthApp: return "Health app (typed in)"
        case .app: return "App \(bundleID ?? "")"
        }
    }
}
