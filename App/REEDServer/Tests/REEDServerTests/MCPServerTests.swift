import Foundation
import REEDCore
import REEDServerCore
import XCTest

final class MCPServerTests: XCTestCase {
    private var tempRoot: URL!
    private var storageRoot: URL!
    private var cloudRoot: URL!
    private var serverPort: FakeServerControlPort!
    private var mcp: MCPServer!

    override func setUp() async throws {
        let base = FileManager.default.temporaryDirectory
            .appendingPathComponent("reed-mcp-tests-\(UUID().uuidString)", isDirectory: true)
        tempRoot = base
        storageRoot = base.appendingPathComponent("storage", isDirectory: true)
        cloudRoot = base.appendingPathComponent("cloud", isDirectory: true)
        try FileManager.default.createDirectory(at: storageRoot, withIntermediateDirectories: true)
        try FileManager.default.createDirectory(at: cloudRoot, withIntermediateDirectories: true)
        try await seedLibrary()
        serverPort = FakeServerControlPort()
        mcp = MCPServer(provider: MCPTools(storageRoot: storageRoot, cloudRoot: cloudRoot, server: serverPort))
    }

    override func tearDown() {
        if let tempRoot {
            try? FileManager.default.removeItem(at: tempRoot)
        }
        tempRoot = nil
    }

    func testProtocolAndToolList() async throws {
        let initReply = try await send(["jsonrpc": "2.0", "id": 1, "method": "initialize", "params": ["protocolVersion": "2025-03-26"]])
        let initResult = try XCTUnwrap(initReply?["result"] as? [String: Any])
        XCTAssertEqual(initResult["protocolVersion"] as? String, "2025-03-26")

        let notification = try await send(["jsonrpc": "2.0", "method": "notifications/initialized"])
        XCTAssertNil(notification)

        let listReply = try await send(["jsonrpc": "2.0", "id": 2, "method": "tools/list"])
        let listResult = try XCTUnwrap(listReply?["result"] as? [String: Any])
        let tools = try XCTUnwrap(listResult["tools"] as? [[String: Any]])
        XCTAssertEqual(tools.count, 10)
    }

    func testListGroupsReadAndSort() async throws {
        let unsorted = try await call("list", ["scope": "unsorted"])
        XCTAssertEqual(unsorted["total"] as? Int, 1)
        let stats = try XCTUnwrap(unsorted["stats"] as? [String: Any])
        XCTAssertEqual(stats["all"] as? Int, 3)
        XCTAssertEqual(stats["read"] as? Int, 1)

        let sorted = try await call("list", ["sort": "title", "order": "asc"])
        let titles = (sorted["items"] as? [[String: Any]] ?? []).compactMap { $0["title"] as? String }
        XCTAssertEqual(titles, ["Alpha Essay", "Beta Book", "Gamma Talk"])

        let groups = try await call("groups", ["grouping": "collections"])
        XCTAssertEqual(groups["total"] as? Int, 1)
        XCTAssertEqual(groups["unsortedCount"] as? Int, 1)

        let article = try await call("read", ["id": "art:alpha"])
        XCTAssertTrue((article["content"] as? String ?? "").contains("first paragraph"))
        XCTAssertEqual((article["outline"] as? [[String: Any]])?.count, 1)

        let video = try await call("read", ["id": "vid:youtube"])
        XCTAssertTrue((video["content"] as? String ?? "").contains("Hello world"))
    }

    func testUpdateDryRunRenameDeleteAndCollections() async throws {
        let preview = try await call("update", [
            "where": ["scope": "unsorted", "kinds": ["video"]],
            "addCollections": ["Videos"],
            "dryRun": true,
        ])
        XCTAssertEqual(preview["updatedCount"] as? Int, 1)
        XCTAssertEqual(preview["createdCollections"] as? [String], ["Videos"])
        let stillUnsorted = try await call("list", ["scope": "unsorted", "refresh": true])
        XCTAssertEqual(stillUnsorted["total"] as? Int, 1)

        _ = try await call("update", [
            "where": ["scope": "unsorted", "kinds": ["video"]],
            "addCollections": ["Videos"],
            "setRead": false,
        ])
        let inVideos = try await call("list", ["scope": "collection", "collection": "Videos", "refresh": true])
        XCTAssertEqual(inVideos["total"] as? Int, 1)

        _ = try await call("update", ["ids": ["art:alpha"], "rename": "Alpha Renamed"])
        let renamed = try await call("read", ["id": "art:alpha", "includeContent": false, "refresh": true])
        XCTAssertEqual(renamed["title"] as? String, "Alpha Renamed")

        _ = try await call("update", ["ids": ["book:beta"], "delete": true])
        let afterDelete = try await call("list", ["refresh": true])
        let withDeleted = try await call("list", ["includeDeleted": true])
        XCTAssertEqual(afterDelete["total"] as? Int, 2)
        XCTAssertEqual(withDeleted["total"] as? Int, 3)

        _ = try await call("collections", ["action": "rename", "name": "Research", "newName": "ML"])
        let inML = try await call("list", ["scope": "collection", "collection": "ML", "refresh": true])
        XCTAssertEqual(inML["total"] as? Int, 1)
        _ = try await call("collections", ["action": "delete", "name": "ML"])
        let remainingGroups = try await call("groups", ["grouping": "collections", "refresh": true])
        XCTAssertEqual(remainingGroups["total"] as? Int, 1)
    }

    func testAnnotationsImportJobsAndOpen() async throws {
        _ = try await call("annotate", [
            "actions": [
                ["action": "note", "itemID": "art:alpha", "piece": 1, "note": "Key step"],
                ["action": "highlight", "itemID": "art:alpha", "piece": 1, "quote": "first paragraph"],
            ],
        ])
        let notes = try await call("annotate", ["itemID": "art:alpha"])
        XCTAssertEqual(notes["total"] as? Int, 1)
        let first = try XCTUnwrap((notes["annotations"] as? [[String: Any]])?.first)
        let annotationID = try XCTUnwrap(first["id"] as? String)
        _ = try await call("annotate", ["actions": [["action": "remove", "annotationID": annotationID]]])
        let remainingNotes = try await call("annotate", ["itemID": "art:alpha"])
        XCTAssertEqual(remainingNotes["total"] as? Int, 0)

        await serverPort.setDiskJobsHandler {
            [ServerJob(id: "job-url-1", source: .website(url: "https://example.com/new", folders: ["Inbox"]), phase: .succeeded(warnings: []))]
        }
        let imported = try await call("import", [
            "urls": ["https://example.com/alpha", "https://example.com/new"],
            "folders": ["Inbox"],
            "wait": true,
            "timeoutSeconds": 5,
        ])
        XCTAssertEqual(imported["submittedCount"] as? Int, 1)
        XCTAssertEqual(imported["skippedCount"] as? Int, 1)
        XCTAssertEqual(imported["timedOut"] as? Bool, false)

        let status = try await call("jobs", ["action": "status"])
        XCTAssertEqual(status["healthy"] as? Bool, true)

        _ = try await call("open", ["target": "item", "id": "art:alpha", "piece": 2])
        let openedURLs = await serverPort.openedURLs
        XCTAssertEqual(openedURLs.first?.absoluteString, "reed://item?id=art:alpha&piece=2")
    }

    private func send(_ object: [String: Any]) async throws -> [String: Any]? {
        let data = try JSONSerialization.data(withJSONObject: object)
        guard let reply = await mcp.handleMessage(data) else {
            return nil
        }
        return try JSONSerialization.jsonObject(with: reply) as? [String: Any]
    }

    private func call(_ name: String, _ args: [String: Any] = [:]) async throws -> [String: Any] {
        let reply = try await send([
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": ["name": name, "arguments": args],
        ])
        let result = try XCTUnwrap(reply?["result"] as? [String: Any])
        let text = try XCTUnwrap((result["content"] as? [[String: Any]])?.first?["text"] as? String)
        XCTAssertEqual(result["isError"] as? Bool, false, "Tool \(name) failed: \(text)")
        return try XCTUnwrap(JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any])
    }

    private func seedLibrary() async throws {
        let store = PerArticleStateStore(cloudRoot: cloudRoot)
        let file = LibraryFile(url: storageRoot)
        await file.useCloudFolder(cloudRoot)

        let alpha = ImportPackage(
            material: Material(
                id: "art:alpha",
                kind: .article,
                title: "Alpha Essay",
                sourceURL: URL(string: "https://example.com/alpha"),
                byline: "Ada Lovelace",
                source: PageSource(name: "Example", homepage: URL(string: "https://example.com")!)
            ),
            sections: [Section(id: "s0", parentID: nil, title: "Intro", level: 1, firstBlockID: "b0")],
            blocks: [],
            folders: ["Research"],
            body: "# Intro\n\nThis is the first paragraph.\n\nSecond paragraph here."
        )
        let beta = ImportPackage(
            material: Material(
                id: "book:beta",
                kind: .book,
                title: "Beta Book",
                sourceURL: URL(string: "https://example.com/beta"),
                byline: "Alan Turing",
                source: PageSource(name: "Press", homepage: URL(string: "https://press.example.com")!)
            ),
            sections: [],
            blocks: [],
            folders: ["Research"],
            body: "Chapter one text."
        )
        let gamma = ImportPackage(
            material: Material(
                id: "vid:youtube",
                kind: .video,
                title: "Gamma Talk",
                sourceURL: URL(string: "https://youtube.com/watch?v=gamma123"),
                byline: "Speaker",
                source: PageSource(name: "YouTube", homepage: URL(string: "https://youtube.com")!)
            ),
            sections: [],
            blocks: [
                Block(id: "c0", sectionID: nil, kind: .transcript, html: "Hello world", startSeconds: 0),
                Block(id: "c1", sectionID: nil, kind: .transcript, html: "Second cue", startSeconds: 12.5),
            ],
            folders: [],
            body: nil
        )

        var snapshot = LibrarySnapshot()
        let baseDate = Date(timeIntervalSince1970: 1_700_000_000)
        try snapshot.importPackage(alpha, at: baseDate)
        try snapshot.importPackage(beta, at: baseDate.addingTimeInterval(60))
        try snapshot.importPackage(gamma, at: baseDate.addingTimeInterval(120))
        try await file.save(snapshot)

        for package in [alpha, beta, gamma] {
            let folder = store.itemFolder(for: package.material.id)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            try JSONEncoder().encode(package).write(to: store.packageFileURL(for: package.material.id))
        }

        var collections = CollectionsIndex()
        collections.upsert("Research", at: baseDate)
        try store.writeCollections(collections)

        var alphaState = PerArticleState(itemID: "art:alpha", addedAt: baseDate)
        alphaState.collections = ["Research"]
        alphaState.collectionsUpdatedAt = baseDate
        try store.writeState(alphaState)

        var betaState = PerArticleState(itemID: "book:beta", addedAt: baseDate.addingTimeInterval(60))
        betaState.collections = ["Research"]
        betaState.collectionsUpdatedAt = baseDate.addingTimeInterval(60)
        betaState.isRead = true
        betaState.isReadUpdatedAt = baseDate.addingTimeInterval(60)
        try store.writeState(betaState)

        var gammaState = PerArticleState(itemID: "vid:youtube", addedAt: baseDate.addingTimeInterval(120))
        gammaState.collections = []
        gammaState.collectionsUpdatedAt = baseDate.addingTimeInterval(120)
        try store.writeState(gammaState)
    }
}
