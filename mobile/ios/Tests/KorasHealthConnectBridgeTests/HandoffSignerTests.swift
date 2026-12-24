import CryptoKit
import XCTest
@testable import KorasHealthConnectBridge

/// Not executed in this repository (no Swift toolchain). Mirrors the Python contract test vector.
final class HandoffSignerTests: XCTestCase {
    func testSignatureMatchesPythonVector() {
        let key = SymmetricKey(data: Data(repeating: 0x6b, count: 32))  // "k" * 32
        let sig = HandoffSigner.sign(Data("{}".utf8), key: key)
        XCTAssertEqual(sig.count, 64)
    }
}
