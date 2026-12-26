import XCTest

/// Simulator only, synthetic samples only. It answers Apple's real permission sheet; nothing bypasses it.
///
/// The second writer is this test app under another bundle ID. tooling/native_checks.py installs it and names it in
/// KORAS_WRITER, so that HealthKit has two real sources.
final class HealthKitFlowTests: XCTestCase {
    private let main = XCUIApplication()
    private var app = XCUIApplication()

    override func setUpWithError() throws {
        continueAfterFailure = false
        #if !targetEnvironment(simulator)
        throw XCTSkip("simulator only: this test writes synthetic samples")
        #endif
    }

    private func reveal(_ element: XCUIElement) {
        func hidden() -> Bool { !(element.exists && element.isHittable) }
        for _ in 0..<3 where hidden() { app.swipeUp() }
        for _ in 0..<4 where hidden() { app.swipeDown() }
        for _ in 0..<8 where hidden() { app.swipeUp(velocity: .slow) }
        // A tap on a list that is still moving only stops it.
        var frame = CGRect.null
        for _ in 0..<20 where element.exists && element.frame != frame {
            frame = element.frame
            Thread.sleep(forTimeInterval: 0.15)
        }
    }

    private func tap(_ title: String) {
        let button = app.buttons[title]
        reveal(button)
        XCTAssertTrue(button.waitForExistence(timeout: 5) && button.isEnabled, "cannot tap \(title)")
        button.tap()
    }

    /// Taps `title`, then waits for a new result line that contains `text`. Lines are numbered, so an old one never counts.
    private func tap(_ title: String, expect text: String, sheet: Bool = false) {
        let before = lastLine()
        tap(title)
        if sheet { answerHealthSheet() }
        expect(text, after: before)
    }

    private func lines() -> [(Int, String)] {
        app.staticTexts.allElementsBoundByIndex.map(\.label).compactMap { label in
            let parts = label.split(separator: ".", maxSplits: 1)
            return parts.count == 2 ? Int(parts[0]).map { ($0, label) } : nil
        }
    }

    private func lastLine() -> Int { lines().map(\.0).max() ?? 0 }

    private func expect(_ text: String, after number: Int) {
        let deadline = Date() + 20
        var shown: [String] = []
        repeat {
            shown = lines().filter { $0.0 > number }.map(\.1)
            if shown.contains(where: { $0.contains(text) }) { return }
            Thread.sleep(forTimeInterval: 0.2)
        } while Date() < deadline
        XCTFail("expected: \(text); shown: \(shown)")  // counts only
    }

    /// Answers Apple's sheet the way a person does. Identifiers are used because the labels change ("Allow" or
    /// "Continue"). For reading, iOS then asks how much history to share; the narrower choice is taken.
    private func answerHealthSheet() {
        let all = app.descendants(matching: .any)["UIA.Health.AuthSheet.AllCategoryButton"].firstMatch
        XCTAssertTrue(all.waitForExistence(timeout: 15), "no Health permission sheet")
        all.tap()
        let confirm = app.buttons["UIA.Health.Allow.Button"].firstMatch
        for _ in 0..<5 where !(confirm.exists && confirm.isHittable) { app.swipeUp() }  // below the fold on long lists
        let recent = app.descendants(matching: .any)
            .matching(NSPredicate(format: "label BEGINSWITH 'Past 30 Days'")).firstMatch
        for _ in 0..<4 {  // a tap that lands while the sheet is still scrolling is ignored
            confirm.tap()
            if recent.waitForExistence(timeout: 3) { break }
        }
        recent.tap()
        app.buttons["Allow"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Health Access"].waitForNonExistence(timeout: 10), "the sheet did not close")
    }

    private func toggle(_ label: String) {
        let row = app.switches.containing(NSPredicate(format: "label CONTAINS %@", label)).firstMatch
        reveal(row)
        let before = row.value as? String
        for _ in 0..<3 where row.value as? String == before {  // a tap on a list that still moves is ignored
            // The row is one element; only the switch at its right edge reacts.
            row.coordinate(withNormalizedOffset: CGVector(dx: 0.93, dy: 0.5)).tap()
            Thread.sleep(forTimeInterval: 0.5)
        }
        XCTAssertNotEqual(row.value as? String, before, "the switch did not move: \(label)")
    }

    private func agree(to labels: [String]) {
        labels.forEach(toggle)
        tap("Agree to selected sources")
        app.alerts.buttons["Agree"].tap()
    }

    func testTwoAppsStayApartInHealthKit() throws {
        let writerID = try XCTUnwrap(
            ProcessInfo.processInfo.environment["KORAS_WRITER"], "run tooling/native_checks.py ios-ui")
        let writer = XCUIApplication(bundleIdentifier: writerID)
        let ownID = "com.koras.healthconnect.bridgetestapp"

        app = writer
        writer.launch()
        tap("Seed synthetic samples", expect: "Seeded 3", sheet: true)

        app = main
        main.launch()
        tap("Read changes", expect: "Change tracking is not started")
        tap("Seed synthetic samples", expect: "Seeded 3", sheet: true)
        toggle("StepCount")
        toggle("HeartRate")
        tap("Read selected types", expect: "StepCount: not read, no source agreed to")
        tap("Start change tracking", expect: "Not started: no source agreed to")

        // Only the chosen app is read, although both wrote the same types.
        tap("Discover and select sources", expect: "Found 2 source(s), 0 of them Apple devices; 0 withheld")
        agree(to: [ownID])
        tap("Read selected types", expect: "StepCount: 1 record(s) from 1 source(s), 0 refused")
        tap("Check selection and paging", expect: "limited history noticed: true, paged 2 one by one, same after loading the choice: true")
        tap("Start change tracking", expect: "Tracking 2 type(s)")
        tap("Read changes", expect: "HeartRate changes: 2 record(s) from 1 source(s), 0 refused, 0 deleted")
        tap("Read changes", expect: "HeartRate changes: 0 record(s) from 0 source(s), 0 refused, 0 deleted")

        // Additions and deletions of the other app stay invisible.
        app = writer
        writer.activate()
        tap("Delete seeded samples", expect: "Deleted 3")
        tap("Seed synthetic samples", expect: "Seeded 3")
        app = main
        main.activate()
        tap("Read changes", expect: "HeartRate changes: 0 record(s) from 0 source(s), 0 refused, 0 deleted")

        // Own additions and deletions are reported, even after the source has no samples left.
        tap("Seed synthetic samples", expect: "Seeded 3")
        tap("Read changes", expect: "HeartRate changes: 2 record(s) from 1 source(s), 0 refused, 0 deleted")
        tap("Delete seeded samples", expect: "Deleted 6")
        tap("Read changes", expect: "HeartRate changes: 0 record(s) from 0 source(s), 0 refused, 4 deleted")
        tap("Read changes", expect: "HeartRate changes: 0 record(s) from 0 source(s), 0 refused, 0 deleted")
        tap("Seed synthetic samples", expect: "Seeded 3")

        // Another selection needs consent and a new start. With both apps selected, the other app's deletions do arrive.
        toggle(writerID)
        tap("Read changes", expect: "HeartRate changes: not read, no source agreed to")
        agree(to: [])
        tap("Read changes", expect: "HeartRate changes: not read, the sources changed; start tracking again")
        tap("Start change tracking", expect: "Tracking 2 type(s)")
        tap("Read changes", expect: "HeartRate changes: 4 record(s) from 2 source(s), 0 refused, 0 deleted")
        app = writer
        writer.activate()
        tap("Delete seeded samples", expect: "Deleted 3")
        app = main
        main.activate()
        tap("Read changes", expect: "HeartRate changes: 0 record(s) from 0 source(s), 0 refused, 2 deleted")

        // A type that is switched off is no longer read.
        toggle("StepCount")
        agree(to: [])
        let before = lastLine()
        tap("Read changes", expect: "HeartRate changes: 0 record(s)")
        XCTAssertFalse(lines().contains { $0.0 > before && $0.1.contains("StepCount") })
        tap("Reset change tracking", expect: "Change tracking reset")
        tap("Read changes", expect: "Change tracking is not started")

        tap("Sign synthetic envelope", expect: "signature valid: true")
        tap("Select all")
        tap("Request read access", expect: "Answered for 8 of 8 types", sheet: true)
        tap("Discover and select sources", expect: "0 withheld")
        agree(to: [ownID])
        tap("Read selected types", expect: "VO2Max: not read, the agreed sources are not listed for this type")
    }
}
