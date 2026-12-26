import HealthKit
import XCTest
@testable import KorasHealthConnectBridge

/// Stands in for HealthKit. It answers with whatever a test scripted, including samples and deletions of other sources,
/// and notes which sources each query was limited to.
private final class FakeStore: HealthStoreReading, @unchecked Sendable {
    struct Call: Equatable { let sources: Set<HealthSource>; let anchor: Data? }

    private let lock = NSLock()
    private var answers: [Result<StoreChanges, Error>] = []
    private var made: [Call] = []
    private var lookups = 0
    private var listed: [HealthSource]
    private var limited: Date?
    private var readable = false
    let withheld: [BridgeType: Set<String>]
    let delay: Duration?

    init(known: [HealthSource] = [], withheld: [BridgeType: Set<String>] = [:], delay: Duration? = nil) {
        (listed, self.withheld, self.delay) = (known, withheld, delay)
    }

    var isAvailable: Bool { true }
    var ownIdentifier: String { "com.example.own" }

    func list(_ sources: [HealthSource]) { lock.withLock { listed = sources } }
    func shareHistory(from date: Date?) { lock.withLock { limited = date } }
    func allowReading(_ allowed: Bool) { lock.withLock { readable = allowed } }
    func historyLimit(of type: BridgeType) async throws -> Date? { lock.withLock { limited } }

    func hasSamples(of type: BridgeType, from sources: [HealthSource], start: Date, end: Date?) async throws -> Bool {
        lock.withLock { readable }
    }

    var calls: [Call] { lock.withLock { made } }
    var sourceLookups: Int { lock.withLock { lookups } }

    func answer(_ added: [StoredSample] = [], deleted: [UUID] = [], anchor: String = "next") {
        lock.withLock { answers.append(.success(StoreChanges(added: added, deleted: deleted, anchor: Data(anchor.utf8)))) }
    }

    func fail(_ error: Error) { lock.withLock { answers.append(.failure(error)) } }

    func sources(of type: BridgeType) async throws -> StoredSources {
        lock.withLock {
            lookups += 1
            return StoredSources(usable: listed, withheld: withheld[type] ?? [])
        }
    }

    func changes(
        of type: BridgeType, from sources: [HealthSource], start: Date, end: Date?, anchor: Data?, limit: Int
    ) async throws -> StoreChanges {
        if let delay { try await Task.sleep(for: delay) }
        return try lock.withLock {
            made.append(Call(sources: Set(sources), anchor: anchor))
            return answers.isEmpty ? StoreChanges(anchor: Data("idle".utf8)) : try answers.removeFirst().get()
        }
    }
}

final class SourceAndTrackingTests: XCTestCase {
    private static let phoneID = "com.apple.health.00000000-0000-4000-8000-000000000001"
    private static let watchID = "com.apple.health.00000000-0000-4000-8000-000000000002"
    private let start = Date(timeIntervalSince1970: 1_780_207_200)
    private var end: Date { start + 86_400 }
    private let scope = HandoffScope(tenantID: "tenant-a", subjectID: "subject-1", consentGrantID: "grant-1")

    private func source(_ identifier: String, name: String = "Synthetic") -> HealthSource {
        HealthSource(kind: HealthSource.kind(of: identifier) ?? .app, name: name, identifier: identifier)
    }

    private var phone: HealthSource { source(Self.phoneID) }
    private var watch: HealthSource { source(Self.watchID) }

    private func bridge(
        _ store: FakeStore, _ sources: [HealthSource], scope: HandoffScope? = nil, at time: Date? = nil,
        timeout: Duration = .seconds(5)
    ) -> HealthKitBridge {
        let time = time ?? start
        return HealthKitBridge(
            connection: scope ?? self.scope, origins: OriginPolicy(sources: sources), timeout: timeout, store: store,
            now: { time })
    }

    private func steps(_ origin: String, typed: Bool = false) -> StoredSample {
        StoredSample(origin: origin, sample: HKQuantitySample(
            type: HKQuantityType(.stepCount), quantity: HKQuantity(unit: .count(), doubleValue: 10), start: start,
            end: start + 60, metadata: typed ? [HKMetadataKeyWasUserEntered: true] : nil))
    }

    private func assertThrows<T>(
        _ expected: HealthKitBridgeError, line: UInt = #line, _ work: () async throws -> T
    ) async {
        do {
            _ = try await work()
            XCTFail("expected \(expected)", line: line)
        } catch { XCTAssertEqual(error as? HealthKitBridgeError, expected, line: line) }
    }

    // MARK: Sources

    func testOnlyExactIdentifiersNameAnAppleDevice() {
        XCTAssertEqual(HealthSource.kind(of: Self.phoneID), .appleDevice)
        XCTAssertEqual(HealthSource.kind(of: "com.apple.Health"), .healthApp)
        XCTAssertEqual(HealthSource.kind(of: "com.example.tracker"), .app)
        for refused in [
            "com.apple.health", "com.apple.health.", "com.apple.health.fake", Self.phoneID + ".x", Self.phoneID + "\n",
            "COM.APPLE.HEALTH.00000000-0000-4000-8000-000000000001", "com.apple.Health.00000000-0000-4000-8000-000000000001",
            "00000000-0000-4000-8000-000000000001", "", " ", "com.\u{0455}ynthetic", "com.example\u{200B}.app",
            "com.strava", "COM.Strava.stravaride", "com.ouraring.oura", "com.\u{FF53}trava", "x-oura_v2", "com.mystrava",
            "com.s.trava", "com.strava\u{20DD}",
        ] { XCTAssertNil(HealthSource.kind(of: refused), refused) }
    }

    func testThePolicyComparesWholeIdentifiersAndNeverAdmitsHeldApps() {
        let policy = OriginPolicy(sources: [phone, source("com.example.tracker"), source("com.strava")])
        XCTAssertEqual(policy.sources.count, 2)
        XCTAssertEqual(policy.decide(Self.phoneID), .allowed)
        XCTAssertEqual(policy.decide(Self.watchID), .notAllowed)
        XCTAssertEqual(policy.decide(Self.phoneID.lowercased() + "0"), .notAllowed)
        XCTAssertEqual(policy.decide("com.example.Tracker"), .notAllowed)
        XCTAssertEqual(policy.decide("com.strava"), .policyHold)
        XCTAssertEqual(policy.decide(nil), .missing)
        XCTAssertEqual(policy.decide(" "), .missing)
        XCTAssertEqual(OriginPolicy(sources: []).decide(Self.phoneID), .notAllowed)
    }

    func testDevicesGetDistinctLabelsThatDoNotNameThem() {
        let label = OriginPolicy.handoffOrigin(phone, for: scope)
        XCTAssertNotNil(label.range(of: "\\Acom\\.apple\\.health\\.source-[0-9a-f]{16}\\z", options: .regularExpression))
        XCTAssertEqual(label, OriginPolicy.handoffOrigin(phone, for: scope))
        // A new consent grant keeps the label; another device, person or tenant does not.
        let renewed = HandoffScope(tenantID: "tenant-a", subjectID: "subject-1", consentGrantID: "grant-2")
        XCTAssertEqual(label, OriginPolicy.handoffOrigin(phone, for: renewed))
        let others = [
            OriginPolicy.handoffOrigin(watch, for: scope),
            OriginPolicy.handoffOrigin(phone, for: HandoffScope(tenantID: "tenant-b", subjectID: "subject-1", consentGrantID: "grant-1")),
            OriginPolicy.handoffOrigin(phone, for: HandoffScope(tenantID: "tenant-a", subjectID: "subject-2", consentGrantID: "grant-1")),
        ]
        XCTAssertEqual(Set(others + [label]).count, 4)
        XCTAssertEqual(OriginPolicy.handoffOrigin(source("com.example.tracker"), for: scope), "com.example.tracker")
        XCTAssertNotEqual(OriginPolicy.fingerprint(["ab", "c"]), OriginPolicy.fingerprint(["a", "bc"]))
    }

    func testNothingPrintableRevealsADeviceOrARecord() async throws {
        let store = FakeStore()
        let sample = steps(Self.phoneID)
        store.answer([sample])
        let bridge = bridge(store, [phone])
        let result = try await bridge.changes(.stepCount, try bridge.startTracking([.stepCount], from: start))
        var text = ""
        for value in [phone, [phone], result.tracking] as [Any] {
            text += "\(value) \(String(reflecting: value))"
            dump(value, to: &text)
        }
        for secret in ["0000-4000", "Synthetic", sample.sample.uuid.uuidString] { XCTAssertFalse(text.contains(secret), secret) }
        XCTAssertNil(phone.bundleID)
        XCTAssertEqual(source("com.example.tracker").bundleID, "com.example.tracker")
    }

    func testASourceThatHealthKitDidNotSupplyIsNeverQueried() async {
        XCTAssertNil(HealthSource.decode(Data("junk".utf8)))
        XCTAssertThrowsError(try phone.encode())
        let live = LiveHealthStore(store: HKHealthStore())
        for sources in [[], [phone]] {  // both would leave the query without a source filter
            await assertThrows(.invalidRequest) {
                try await live.changes(of: .stepCount, from: sources, start: self.start, end: nil, anchor: nil, limit: 1)
            }
        }
    }

    func testDiscoveryMergesTypesAndCountsWhatIsWithheld() async throws {
        let store = FakeStore(known: [watch, phone], withheld: [
            .stepCount: ["com.strava"], .heartRate: ["com.strava", "com.ouraring.oura"], .vo2Max: ["not asked for"],
        ])
        let found = try await bridge(store, []).discoverSources(for: [.stepCount, .heartRate])
        XCTAssertEqual(Set(found.sources), [phone, watch])
        XCTAssertEqual(found.sources.count, 2)  // same name, still two sources
        XCTAssertEqual(found.withheld, 2)
        XCTAssertTrue(store.calls.isEmpty)  // no samples were read
        await assertThrows(.invalidRequest) { try await self.bridge(store, []).discoverSources(for: []) }
    }

    // MARK: Plain reads

    func testWithoutAKnownSelectionNoSampleIsRequested() async throws {
        let store = FakeStore(known: [watch])
        let none = try await bridge(store, []).readPage(.stepCount, from: start, to: end)
        XCTAssertEqual(none, HealthKitPage(status: .noSourceSelected))
        XCTAssertEqual(store.sourceLookups, 0)
        let held = try await bridge(store, [source("com.strava")]).readPage(.stepCount, from: start, to: end)
        XCTAssertEqual(held.status, .noSourceSelected)
        let unknown = try await bridge(store, [phone]).readPage(.stepCount, from: start, to: end)
        XCTAssertEqual(unknown, HealthKitPage(status: .sourceNotFound))
        XCTAssertTrue(store.calls.isEmpty)
    }

    func testAReadAsksOnlyForSelectedSourcesAndChecksThemAgain() async throws {
        let store = FakeStore(known: [phone, watch])
        let good = steps(Self.phoneID)
        store.answer([good, steps(Self.watchID), steps("com.strava"), steps(Self.phoneID, typed: true)], deleted: [UUID()])
        let page = try await bridge(store, [phone]).readPage(.stepCount, from: start, to: end)
        XCTAssertEqual(store.calls, [.init(sources: [phone], anchor: nil)])
        XCTAssertEqual(page.records.map(\.source_record_id), [good.sample.uuid.uuidString])
        XCTAssertEqual(page.records.first?.source_origin, OriginPolicy.handoffOrigin(phone, for: scope))
        XCTAssertEqual(page.excludedByOrigin, 3)
        XCTAssertEqual(page.deletedRecordIDs, [])
        XCTAssertEqual(page.status, .read)
    }

    func testReadsAreBoundedAndPageTokensFitOneRead() async throws {
        let store = FakeStore(known: [phone, watch])
        let own = bridge(store, [phone])
        for (from, to, limit) in [(start, start, 10), (start, start + 1, 0), (start, start + 1, 10_001)] {
            await assertThrows(.invalidRequest) { try await own.readPage(.stepCount, from: from, to: to, limit: limit) }
        }
        store.answer([steps(Self.phoneID)], anchor: "one")
        let first = try await own.readPage(.stepCount, from: start, to: end, limit: 1)
        let token = try XCTUnwrap(first.nextPageToken)
        await assertThrows(.invalidAnchor) { try await own.readPage(.heartRate, from: self.start, to: self.end, pageToken: token) }
        await assertThrows(.invalidAnchor) { try await own.readPage(.stepCount, from: self.start, to: self.end + 1, pageToken: token) }
        await assertThrows(.invalidAnchor) {
            try await self.bridge(store, [self.watch]).readPage(.stepCount, from: self.start, to: self.end, pageToken: token)
        }
        await assertThrows(.invalidAnchor) {
            try await own.readPage(.stepCount, from: self.start, to: self.end, pageToken: Data("junk".utf8))
        }
        let last = try await own.readPage(.stepCount, from: start, to: end, pageToken: token, limit: 1)
        XCTAssertNil(last.nextPageToken)
        XCTAssertEqual(store.calls.map(\.anchor), [nil, Data("one".utf8)])
        store.list([])  // reading was switched off between two pages
        let cut = try await own.readPage(.stepCount, from: start, to: end, pageToken: token, limit: 1)
        XCTAssertEqual(cut.status, .sourceNotFound)
    }

    // MARK: Change tracking

    func testOnlyDeletionsOfDeliveredRecordsAreReported() async throws {
        let store = FakeStore(known: [phone])
        let own = bridge(store, [phone])
        let (kept, foreign, brief) = (steps(Self.phoneID), steps(Self.watchID), steps(Self.phoneID))
        store.answer([kept, foreign], anchor: "a")
        let first = try await own.changes(.stepCount, try own.startTracking([.stepCount], from: start))
        XCTAssertEqual(first.page.records.count, 1)
        store.answer([brief], deleted: [kept.sample.uuid, foreign.sample.uuid, UUID(), brief.sample.uuid], anchor: "b")
        let second = try await own.changes(.stepCount, first.tracking)
        XCTAssertEqual(second.page.deletedRecordIDs, [kept.sample.uuid.uuidString])
        store.answer(deleted: [kept.sample.uuid, brief.sample.uuid], anchor: "c")
        let third = try await own.changes(.stepCount, second.tracking)
        XCTAssertEqual(third.page.deletedRecordIDs, [brief.sample.uuid.uuidString])  // each deletion once
        XCTAssertEqual(store.calls.map(\.anchor), [nil, Data("a".utf8), Data("b".utf8)])
        XCTAssertTrue(store.calls.allSatisfy { $0.sources == [phone] })
        XCTAssertEqual(store.sourceLookups, 1)  // only before the first page
    }

    func testAFailedDeliveryIsRepeatedAndItsRecordsStayKnown() async throws {
        let store = FakeStore(known: [phone])
        let own = bridge(store, [phone])
        let sample = steps(Self.phoneID)
        let begun = try own.startTracking([.stepCount], from: start)
        store.answer([sample], anchor: "a")
        let page = try await own.changes(.stepCount, begun).page
        let sending = begun.remember(.stepCount, page)  // stored, then the app stops before the backend confirmed
        let restored = try XCTUnwrap(ChangeTracking.decode(try sending.encode()))
        XCTAssertEqual(restored, sending)
        store.answer(deleted: [sample.sample.uuid], anchor: "b")
        let after = try await own.changes(.stepCount, restored)
        XCTAssertEqual(after.page.deletedRecordIDs, [sample.sample.uuid.uuidString])
        XCTAssertEqual(store.calls.map(\.anchor), [nil, nil])
        XCTAssertNil(ChangeTracking.decode(Data("junk".utf8)))
        let text = try XCTUnwrap(String(data: try sending.encode(), encoding: .utf8))
        XCTAssertFalse(text.contains("tenant-a") || text.contains("subject-1") || text.contains(Self.phoneID))
        XCTAssertNil(ChangeTracking.decode(Data(text.replacingOccurrences(of: "\"version\":1", with: "\"version\":9").utf8)))
    }

    func testTrackingBelongsToOneTenantSubjectGrantAndSelection() async throws {
        let store = FakeStore(known: [phone])
        let tracking = try bridge(store, [phone]).startTracking([.stepCount], from: start)
        let scopes = [("tenant-b", "subject-1", "grant-1"), ("tenant-a", "subject-2", "grant-1"), ("tenant-a", "subject-1", "grant-2")]
        var strangers = scopes.map {
            bridge(store, [phone], scope: HandoffScope(tenantID: $0.0, subjectID: $0.1, consentGrantID: $0.2))
        }
        strangers += [bridge(store, [watch]), bridge(store, [phone, watch])]
        for stranger in strangers {
            let result = try await stranger.changes(.stepCount, tracking)
            XCTAssertEqual(result.page, HealthKitPage(resyncRequired: true, status: .selectionChanged))
            XCTAssertTrue(try stranger.startTracking([], from: start, previous: tracking).types.isEmpty)
        }
        let nobody = try await bridge(store, []).changes(.stepCount, tracking)
        XCTAssertEqual(nobody.page, HealthKitPage(status: .noSourceSelected))
        let other = try await bridge(store, [phone]).changes(.heartRate, tracking)
        XCTAssertEqual(other.page.status, .notTracked)
        XCTAssertTrue(store.calls.isEmpty)
        XCTAssertTrue(try bridge(store, []).startTracking([.stepCount], from: start).types.isEmpty)
    }

    func testThePositionMovesOnlyWhenTheSourcesAreSeenToBeReadable() async throws {
        let store = FakeStore(known: [phone, source("com.example.own")])
        let own = bridge(store, [phone, source("com.example.own")])
        let first = steps(Self.phoneID)
        store.answer([first], anchor: "a")
        let begun = try await own.changes(.stepCount, try own.startTracking([.stepCount], from: start)).tracking
        store.answer(anchor: "off")
        let silent = try await own.changes(.stepCount, begun)
        XCTAssertEqual(silent.page, HealthKitPage())  // no claim about why
        XCTAssertEqual(silent.tracking, begun)
        // The app's own samples and deletions are visible without permission, so neither proves anything.
        store.answer([steps("com.example.own")], deleted: [first.sample.uuid], anchor: "off")
        let misleading = try await own.changes(.stepCount, begun)
        XCTAssertEqual(misleading.page.records.count, 1)
        XCTAssertEqual(misleading.page.deletedRecordIDs, [first.sample.uuid.uuidString])
        store.allowReading(true)
        store.answer(anchor: "b")
        let back = try await own.changes(.stepCount, misleading.tracking)
        _ = try await own.changes(.stepCount, back.tracking)
        XCTAssertEqual(store.calls.map(\.anchor), [nil, "a", "a", "a", "b"].map { $0.map { Data($0.utf8) } })
    }

    func testPagesOfForeignDeletionsAreSkippedWithoutMoving() async throws {
        let store = FakeStore(known: [phone])
        let own = bridge(store, [phone])
        store.answer(deleted: [UUID()], anchor: "a")
        store.answer(deleted: [UUID()], anchor: "b")
        let begun = try own.startTracking([.stepCount], from: start)
        let result = try await own.changes(.stepCount, begun, limit: 1)
        XCTAssertFalse(result.hasMore)
        XCTAssertEqual(result.tracking, begun)
        XCTAssertEqual(store.calls.map(\.anchor), [nil, Data("a".utf8), Data("b".utf8)])
    }

    func testAQuietSourceThatIsStillReadableDoesNotExpire() async throws {
        let store = FakeStore(known: [phone])
        store.allowReading(true)
        var tracking = try bridge(store, [phone]).startTracking([.stepCount], from: start)
        for day in [20.0, 40, 60] {
            let result = try await bridge(store, [phone], at: start + day * 86_400).changes(.stepCount, tracking)
            XCTAssertEqual(result.page.status, .read)
            tracking = result.tracking
        }
    }

    func testASourceThatIsNotListedIsNotQueried() async throws {
        let store = FakeStore(known: [watch])
        let own = bridge(store, [phone])
        let begun = try own.startTracking([.stepCount], from: start)
        let result = try await own.changes(.stepCount, begun)
        XCTAssertEqual(result.page, HealthKitPage(status: .sourceNotFound))
        XCTAssertEqual(result.tracking, begun)
        XCTAssertTrue(store.calls.isEmpty)
    }

    func testLimitedHistoryIsReportedAndWideningItAsksForAResync() async throws {
        let store = FakeStore(known: [phone])
        let own = bridge(store, [phone])
        let limit = start + 3600
        store.shareHistory(from: limit)
        let read = try await own.readPage(.stepCount, from: start, to: end)
        XCTAssertEqual(read.readableFrom, limit)
        let inside = try await own.readPage(.stepCount, from: limit + 1, to: end)
        XCTAssertNil(inside.readableFrom)
        store.answer([steps(Self.phoneID)], anchor: "a")
        let first = try await own.changes(.stepCount, try own.startTracking([.stepCount], from: start))
        XCTAssertEqual(first.page.readableFrom, limit)
        for wider in [start + 60, nil] {
            store.shareHistory(from: wider)
            let result = try await own.changes(.stepCount, first.tracking)
            XCTAssertEqual(result.page, HealthKitPage(resyncRequired: true, status: .trackingEnded))
        }
        store.shareHistory(from: limit + 60)
        let narrower = try await own.changes(.stepCount, first.tracking)
        XCTAssertEqual(narrower.page.status, .read)
    }

    func testOldOrUnusableAnchorsEndTrackingButKeepWhatWasDelivered() async throws {
        let store = FakeStore(known: [phone])
        let sample = steps(Self.phoneID)
        store.answer([sample], anchor: "a")
        let now = bridge(store, [phone])
        let tracking = try await now.changes(.stepCount, try now.startTracking([.stepCount], from: start)).tracking
        for days in [31.0, -2.0] {
            let late = try await bridge(store, [phone], at: start + days * 86_400).changes(.stepCount, tracking)
            XCTAssertEqual(late.page, HealthKitPage(resyncRequired: true, status: .trackingEnded))
            XCTAssertTrue(late.tracking.types.isEmpty)
        }
        XCTAssertEqual(store.calls.count, 1)
        store.fail(HKError(.errorInvalidArgument))
        let refused = try await now.changes(.stepCount, tracking)
        XCTAssertEqual(refused.page.status, .trackingEnded)
        store.fail(HealthKitBridgeError.invalidAnchor)
        let broken = try await now.changes(.stepCount, tracking)
        XCTAssertEqual(broken.page.status, .trackingEnded)
        // Records whose delivery was never confirmed age as well.
        let sent = try now.startTracking([.stepCount], from: start)
            .remember(.stepCount, HealthKitPage(records: [try XCTUnwrap(HealthKitMapper.record(sample.sample, as: .stepCount, origin: "x"))]))
        let unconfirmed = try await bridge(store, [phone], at: start + 31 * 86_400).changes(.stepCount, sent)
        XCTAssertEqual(unconfirmed.page.status, .trackingEnded)
        let again = try now.startTracking([.stepCount], from: start, previous: broken.tracking)
        store.answer(deleted: [sample.sample.uuid])
        let deletions = try await now.changes(.stepCount, again)
        XCTAssertEqual(deletions.page.deletedRecordIDs, [sample.sample.uuid.uuidString])
        XCTAssertThrowsError(try LiveHealthStore.decode(Data("junk".utf8)))
    }

    func testALockedDeviceATimeoutAndCancellationThrow() async throws {
        let store = FakeStore(known: [phone])
        let own = bridge(store, [phone])
        let tracking = try own.startTracking([.stepCount], from: start)
        store.fail(HKError(.errorDatabaseInaccessible))
        await assertThrows(.deviceLocked) { try await own.changes(.stepCount, tracking) }
        await assertThrows(.invalidRequest) { try await own.changes(.stepCount, tracking, limit: 0) }
        XCTAssertThrowsError(try own.startTracking([.stepCount], from: start, to: start))
        let slow = FakeStore(known: [phone], delay: .seconds(20))
        await assertThrows(.timedOut) {
            try await self.bridge(slow, [self.phone], timeout: .milliseconds(20)).changes(.stepCount, tracking)
        }
        let waiting = bridge(slow, [phone])
        let task = Task { try await waiting.changes(.stepCount, tracking) }
        task.cancel()
        do {
            _ = try await task.value
            XCTFail("not cancelled")
        } catch { XCTAssertTrue(error is CancellationError) }
        XCTAssertTrue(slow.calls.isEmpty)
    }

    func testStartingAgainKeepsOtherTypes() throws {
        let own = bridge(FakeStore(), [phone])
        let heart = try own.startTracking([.heartRate], from: start)
        XCTAssertEqual(try own.startTracking([.stepCount], from: start, previous: heart).types, [.heartRate, .stepCount])
        XCTAssertEqual(try own.startTracking([.stepCount], from: start).types, [.stepCount])
        XCTAssertEqual(heart.stop(.heartRate).types, [])
    }
}
