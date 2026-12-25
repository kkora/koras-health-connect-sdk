import XCTest

/// Simulator only, synthetic samples only. It answers Apple's real permission sheet; nothing bypasses it.
final class HealthKitFlowTests: XCTestCase {
    private let app = XCUIApplication()

    override func setUpWithError() throws {
        continueAfterFailure = false
        #if !targetEnvironment(simulator)
        throw XCTSkip("simulator only: this test writes synthetic samples")
        #endif
    }

    private func tap(_ title: String) {
        let button = app.buttons[title]
        for _ in 0..<6 where !button.isHittable { app.swipeUp() }
        button.tap()
    }

    private func expect(_ text: String) {
        let line = app.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", text)).firstMatch
        for _ in 0..<4 where !line.waitForExistence(timeout: 3) { app.swipeUp() }
        let shown = app.staticTexts.allElementsBoundByIndex.map(\.label).joined(separator: " | ")  // counts only
        XCTAssertTrue(line.exists, "expected: \(text); shown: \(shown)")
    }

    /// Answers Apple's sheet the way a person does. Identifiers are used because the labels change ("Allow" or
    /// "Continue"). For reading, iOS then asks how much history to share; the narrower choice is taken.
    private func answerHealthSheet(asksForHistory: Bool) {
        let all = app.descendants(matching: .any)["UIA.Health.AuthSheet.AllCategoryButton"].firstMatch
        XCTAssertTrue(all.waitForExistence(timeout: 15), "no Health permission sheet")
        all.tap()
        let confirm = app.buttons["UIA.Health.Allow.Button"].firstMatch
        for _ in 0..<5 where !(confirm.exists && confirm.isHittable) { app.swipeUp() }  // below the fold on long lists
        let recent = app.descendants(matching: .any)
            .matching(NSPredicate(format: "label BEGINSWITH 'Past 30 Days'")).firstMatch
        for _ in 0..<4 {  // a tap that lands while the sheet is still scrolling is ignored
            confirm.tap()
            if asksForHistory ? recent.waitForExistence(timeout: 3) : confirm.waitForNonExistence(timeout: 3) { break }
        }
        if asksForHistory {
            recent.tap()
            app.buttons["Allow"].firstMatch.tap()
        }
        XCTAssertTrue(app.staticTexts["Health Access"].waitForNonExistence(timeout: 10), "the sheet did not close")
    }

    func testReadsSyntheticSamplesThroughHealthKit() {
        app.launch()
        expect("Health data available: true")
        tap("Seed synthetic samples")
        answerHealthSheet(asksForHistory: true)
        expect("Seeded")
        // Before the read-only request below: once that sheet is answered, iOS no longer lets the app delete.
        app.swipeDown()
        app.swipeDown()
        tap("Check paging and deletion")
        expect("paged 2 in 3 pages, refused 2 of 2, deleted both")
        app.swipeDown()
        app.swipeDown()
        tap("Select all")
        tap("Request read access")
        answerHealthSheet(asksForHistory: true)
        expect("Answered for 8 of 8 types")
        tap("Read selected types")
        expect("StepCount: 1 record(s), 0 from other apps")
        expect("HeartRate: 2 record(s), 0 from other apps")
        expect("VO2Max: 0 record(s)")
    }
}
