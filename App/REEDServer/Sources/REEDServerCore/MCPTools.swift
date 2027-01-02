import Foundation
import REEDCore

public actor MCPTools: MCPToolProvider {
    private let libraryFile: LibraryFile
    private let stateStore: PerArticleStateStore
    private let server: any ServerControlPort
    private let cloudRoot: URL

    private var cachedSnapshot: LibrarySnapshot?
    private var cachedProgress = ReadingProgress()
    private var cachedQueries: LibraryQueries?
    private var cachedStates: [String: PerArticleState] = [:]
    private var cachedDeleted: [LibraryItem] = []
    private var cachedSearchIndex: SearchIndex?
    private var searchOpened = false

    public init(
        storageRoot: URL = LibraryFile.defaultStorageURL,
        cloudRoot: URL = DevFolderStorage.defaultMacRootURL(),
        server: any ServerControlPort
    ) {
        self.cloudRoot = cloudRoot
        self.libraryFile = LibraryFile(url: storageRoot)
        self.stateStore = PerArticleStateStore(cloudRoot: cloudRoot)
        self.server = server
    }

    public nonisolated var toolSpecs: [MCPToolSpec] {
        [
            MCPToolSpec(
                name: "list",
                description: "List REED items with metadata, filtering, sorting, pagination, and counts.",
                schemaJSON: #"{"type":"object","properties":{"scope":{"type":"string","enum":["all","active","continue","unsorted","read","collection","source","author","month","type","annotated"]},"collection":{"type":"string"},"key":{"type":"string"},"kinds":{"type":"array","items":{"type":"string","enum":["article","video","book","link","hub"]}},"status":{"type":"string","enum":["unread","started","read"]},"hasAnnotations":{"type":"boolean"},"query":{"type":"string"},"includeDeleted":{"type":"boolean"},"sort":{"type":"string","enum":["newest","oldest","title","opened"]},"offset":{"type":"integer"},"limit":{"type":"integer"},"refresh":{"type":"boolean"}}}"#
            ),
            MCPToolSpec(
                name: "groups",
                description: "List collections, sources, authors, types, or months with counts.",
                schemaJSON: #"{"type":"object","properties":{"grouping":{"type":"string","enum":["collections","sources","authors","types","months"]},"sort":{"type":"string","enum":["standard","name","size","recent","opened"]},"refresh":{"type":"boolean"}}}"#
            ),
            MCPToolSpec(
                name: "read",
                description: "Read metadata, state, annotations, packagePath, and text/transcript for one id or batch ids.",
                schemaJSON: #"{"type":"object","properties":{"id":{"type":"string"},"ids":{"type":"array","items":{"type":"string"}},"includeContent":{"type":"boolean"},"maxChars":{"type":"integer"},"refresh":{"type":"boolean"}}}"#
            ),
            MCPToolSpec(
                name: "search",
                description: "Search titles, article text, transcripts, and annotations via REED SearchIndex.",
                schemaJSON: #"{"type":"object","properties":{"query":{"type":"string"},"limit":{"type":"integer"},"refresh":{"type":"boolean"}},"required":["query"]}"#
            ),
            MCPToolSpec(
                name: "collections",
                description: "Create, rename, or delete collections via REEDCore LibraryChange.",
                schemaJSON: #"{"type":"object","properties":{"action":{"type":"string","enum":["create","rename","delete"]},"name":{"type":"string"},"newName":{"type":"string"},"actions":{"type":"array","items":{"type":"object","properties":{"action":{"type":"string","enum":["create","rename","delete"]},"name":{"type":"string"},"newName":{"type":"string"}},"required":["action","name"]}}}}"#
            ),
            MCPToolSpec(
                name: "update",
                description: "Batch update items selected by ids or where filter (collections, read status, resetProgress, rename, soft delete, dryRun).",
                schemaJSON: #"{"type":"object","properties":{"ids":{"type":"array","items":{"type":"string"}},"where":{"type":"object"},"addCollections":{"type":"array","items":{"type":"string"}},"removeCollections":{"type":"array","items":{"type":"string"}},"setCollections":{"type":"array","items":{"type":"string"}},"setRead":{"type":"boolean"},"resetProgress":{"type":"boolean"},"rename":{"type":"string"},"delete":{"type":"boolean"},"dryRun":{"type":"boolean"}}}"#
            ),
            MCPToolSpec(
                name: "annotate",
                description: "List annotations or apply note/highlight/strikethrough/remove actions via REEDCore LibraryChange.",
                schemaJSON: #"{"type":"object","properties":{"itemID":{"type":"string"},"query":{"type":"string"},"limit":{"type":"integer"},"actions":{"type":"array","items":{"type":"object","properties":{"action":{"type":"string","enum":["note","highlight","strikethrough","unmark_highlight","unmark_strikethrough","remove"]},"itemID":{"type":"string"},"piece":{"type":"integer"},"seconds":{"type":"number"},"text":{"type":"string"},"quote":{"type":"string"},"note":{"type":"string"},"annotationID":{"type":"string"}},"required":["action"]}}}}"#
            ),
            MCPToolSpec(
                name: "import",
                description: "Batch import URLs, local files, videos, or captions via the local REED server (companion=true).",
                schemaJSON: #"{"type":"object","properties":{"urls":{"type":"array","items":{"type":"string"}},"files":{"type":"array","items":{"type":"string"}},"folders":{"type":"array","items":{"type":"string"}},"items":{"type":"array","items":{"type":"object","properties":{"kind":{"type":"string","enum":["url","file","video","captions"]},"target":{"type":"string"},"folders":{"type":"array","items":{"type":"string"}}},"required":["kind","target"]}},"skipDuplicates":{"type":"boolean"},"wait":{"type":"boolean"},"timeoutSeconds":{"type":"integer"}}}"#
            ),
            MCPToolSpec(
                name: "jobs",
                description: "List jobs, cancel jobs by id/ids, or inspect live server status (action=list|cancel|status).",
                schemaJSON: #"{"type":"object","properties":{"action":{"type":"string","enum":["list","cancel","status"]},"phase":{"type":"string","enum":["all","active","failed","succeeded"]},"limit":{"type":"integer"},"id":{"type":"string"},"ids":{"type":"array","items":{"type":"string"}}}}"#
            ),
            MCPToolSpec(
                name: "open",
                description: "Open an item (optional piece/seconds), continue, or inbox in REED.app via reed://.",
                schemaJSON: #"{"type":"object","properties":{"target":{"type":"string","enum":["item","continue","inbox"]},"id":{"type":"string"},"piece":{"type":"integer"},"seconds":{"type":"number"}}}"#
            ),
        ]
    }

    public func callTool(name: String, argumentsData: Data) async -> (json: Data, isError: Bool) {
        let args = (try? JSONSerialization.jsonObject(with: argumentsData) as? [String: Any]) ?? [:]
        do {
            let result = try await dispatch(name: name, args: args)
            let data = try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
            return (data, false)
        } catch let error as ServerControlError {
            return encodeFailure(error.diagnostic.summary, code: error.diagnostic.code)
        } catch {
            return encodeFailure(error.localizedDescription, code: "tool_error")
        }
    }

    private func encodeFailure(_ message: String, code: String) -> (Data, Bool) {
        let data = (try? JSONSerialization.data(withJSONObject: ["error": message, "code": code])) ?? Data("{}".utf8)
        return (data, true)
    }

    private func dispatch(name: String, args: [String: Any]) async throws -> [String: Any] {
        switch name {
        case "list": return try await handleList(args)
        case "groups": return try await handleGroups(args)
        case "read": return try await handleRead(args)
        case "search": return try await handleSearch(args)
        case "collections": return try await handleCollections(args)
        case "update": return try await handleUpdate(args)
        case "annotate": return try await handleAnnotate(args)
        case "import": return try await handleImport(args)
        case "jobs": return try await handleJobs(args)
        case "open": return try await handleOpen(args)
        default: throw ToolFailure("Unknown tool: \(name)")
        }
    }

    private func ensureLoaded(forceRefresh: Bool = false) async throws {
        if !forceRefresh && cachedSnapshot != nil && cachedQueries != nil {
            return
        }
        await libraryFile.useCloudFolder(cloudRoot)
        let loaded = try await libraryFile.load()
        let scan = try await libraryFile.scanItemsFolder()
        var baseSnapshot = loaded.catalog
        let knownFolders = Set(baseSnapshot.articles.map { PerArticleStateStore.folderName(for: $0.material.id) })
        for entry in scan.packages where !entry.isPending && !knownFolders.contains(entry.folderName) {
            if let prepared = try? await libraryFile.prepareItemFolder(entry.url) {
                _ = try? baseSnapshot.importPackage(prepared.package, at: prepared.deliveredAt ?? Date(), deliveredAt: prepared.deliveredAt)
            }
        }
        let applied = PerArticleStateMigration.apply(
            states: scan.states,
            collections: scan.collections,
            to: baseSnapshot,
            progress: loaded.progress
        )
        var deletedSnapshot = LibrarySnapshot()
        deletedSnapshot.articles = baseSnapshot.articles.filter { applied.snapshot.deletedAt[$0.material.id] != nil }
        deletedSnapshot.addedAt = baseSnapshot.addedAt

        cachedSnapshot = applied.snapshot
        cachedProgress = applied.progress
        cachedStates = scan.states
        cachedQueries = LibraryQueries(applied.snapshot, readIDs: applied.progress.readIDs)
        cachedDeleted = deletedSnapshot.articles.isEmpty ? [] : LibraryQueries(deletedSnapshot).allItems
        if !searchOpened {
            searchOpened = true
            cachedSearchIndex = (await SearchIndex.openExisting(storageURL: libraryFile.searchIndexURL))?.index
        }
    }

    private func applyChange(_ change: LibraryChange) async throws {
        guard let previous = cachedSnapshot else {
            return
        }
        let now = Date()
        let next = try previous.applying(change, at: now)
        try await libraryFile.persistChange(change, previous: previous, snapshot: next, at: now)
        cachedSnapshot = next
        cachedQueries = LibraryQueries(next, readIDs: cachedProgress.readIDs)
    }

    private func handleList(_ args: [String: Any]) async throws -> [String: Any] {
        try await ensureLoaded(forceRefresh: args["refresh"] as? Bool ?? false)
        guard let snapshot = cachedSnapshot, let queries = cachedQueries else {
            return [:]
        }
        let sort = ItemSort(rawValue: args["sort"] as? String ?? "newest") ?? .newest
        let opened = cachedProgress.readings.compactMapValues(\.openedAt)
        let selected = selectItems(args: args, includeDeleted: args["includeDeleted"] as? Bool ?? false)
        let ordered = LibraryQueries.arrange(selected, sortedBy: sort, groupedBy: .none, opened: opened).first?.items ?? []
        let offset = max(0, args["offset"] as? Int ?? 0)
        let limit = min(1000, max(1, args["limit"] as? Int ?? 100))
        let page = offset >= ordered.count ? [] : Array(ordered[offset..<min(ordered.count, offset + limit)])

        return [
            "total": ordered.count,
            "offset": offset,
            "hasMore": offset + page.count < ordered.count,
            "stats": [
                "all": queries.allItems.count,
                "active": queries.items.count,
                "read": queries.readItems.count,
                "unsorted": queries.unsortedItems.count,
                "collections": snapshot.albums.count,
                "annotations": snapshot.annotations.count,
                "searchIndex": cachedSearchIndex != nil,
            ],
            "items": page.map(encodeItem),
        ]
    }

    private func handleGroups(_ args: [String: Any]) async throws -> [String: Any] {
        try await ensureLoaded(forceRefresh: args["refresh"] as? Bool ?? false)
        guard let queries = cachedQueries else {
            return [:]
        }
        let groupingName = args["grouping"] as? String ?? "collections"
        if groupingName == "sources" {
            return [
                "grouping": "sources",
                "total": queries.sources.count,
                "groups": queries.sources.map { ["id": $0.id, "name": $0.name, "count": $0.count, "homepage": $0.source.homepage?.absoluteString ?? ""] },
                "standalone": queries.standaloneSources.map { ["id": $0.id, "name": $0.name, "url": $0.url?.absoluteString ?? ""] },
            ]
        }
        let grouping: LibraryGrouping = LibraryGrouping(rawValue: groupingName == "collections" ? "albums" : groupingName) ?? .albums
        let sort = GroupSort(rawValue: args["sort"] as? String ?? "standard") ?? .standard
        let groups = queries.groups(by: grouping, sortedBy: sort, progress: cachedProgress)
        return [
            "grouping": groupingName,
            "total": groups.count,
            "unsortedCount": queries.unsortedItems.count,
            "groups": groups.map { ["key": $0.key, "name": $0.name, "count": $0.count, "samples": $0.front.map(\.title)] },
        ]
    }

    private func handleRead(_ args: [String: Any]) async throws -> [String: Any] {
        try await ensureLoaded(forceRefresh: args["refresh"] as? Bool ?? false)
        guard let queries = cachedQueries else {
            return [:]
        }
        let batchIDs = args["ids"] as? [String]
        let targetIDs = batchIDs ?? (args["id"] as? String).map { [$0] } ?? []
        guard !targetIDs.isEmpty else {
            throw ToolFailure("Provide id or ids.")
        }
        let includeContent = args["includeContent"] as? Bool ?? (batchIDs == nil)
        let maxChars = min(200_000, max(500, args["maxChars"] as? Int ?? 40_000))
        var items: [[String: Any]] = []
        var missing: [String] = []
        for id in targetIDs {
            guard let item = queries.item(id) else {
                missing.append(id)
                continue
            }
            var row = encodeItem(item)
            row["packagePath"] = stateStore.packageFileURL(for: id).path
            row["annotations"] = encodeCodable(queries.annotations(for: id).values.flatMap { $0 })
            if includeContent, let pkg = loadPackage(id) {
                let text = packageText(pkg)
                row["truncated"] = text.count > maxChars
                row["content"] = text.count > maxChars ? String(text.prefix(maxChars)) : text
                row["outline"] = ArticleBody.headings(in: text).map { ["level": $0.level, "title": $0.title, "piece": $0.piece] }
            }
            items.append(row)
        }
        if batchIDs == nil {
            guard let first = items.first else {
                throw ToolFailure("Item not found.")
            }
            return first
        }
        return ["items": items, "missing": missing]
    }

    private func handleSearch(_ args: [String: Any]) async throws -> [String: Any] {
        guard let query = args["query"] as? String, query.contains(where: { !$0.isWhitespace }) else {
            throw ToolFailure("query must be non-empty.")
        }
        try await ensureLoaded(forceRefresh: args["refresh"] as? Bool ?? false)
        guard let snapshot = cachedSnapshot, let queries = cachedQueries else {
            return [:]
        }
        let index: SearchIndex
        if let cachedSearchIndex {
            index = cachedSearchIndex
        } else {
            index = await SearchIndex.load(bodies: [:], plainText: SearchIndex.fastPlainText)
        }
        let limit = min(500, max(1, args["limit"] as? Int ?? 50))
        let hits = await index.hits(query: query, articles: snapshot.articles, annotations: snapshot.annotations, addedAt: snapshot.addedAt)
        return [
            "query": query,
            "searchIndex": cachedSearchIndex != nil,
            "total": hits.count,
            "hits": hits.prefix(limit).map { hit -> [String: Any] in
                [
                    "itemID": hit.itemID,
                    "title": queries.item(hit.itemID)?.title ?? "",
                    "source": hit.source.rawValue,
                    "text": hit.text,
                    "piece": hit.piece as Any,
                    "seconds": hit.seconds as Any,
                    "collections": snapshot.albums(of: hit.itemID),
                ].compactMapValues { ($0 is NSNull) ? nil : $0 }
            },
        ]
    }

    private func handleCollections(_ args: [String: Any]) async throws -> [String: Any] {
        try await ensureLoaded(forceRefresh: true)
        let actions = (args["actions"] as? [[String: Any]]) ?? [args]
        for entry in actions {
            guard let action = entry["action"] as? String, let name = entry["name"] as? String else {
                throw ToolFailure("Each action requires action and name.")
            }
            switch action {
            case "create":
                try await applyChange(.createCollection(name))
            case "rename":
                guard let newName = entry["newName"] as? String else {
                    throw ToolFailure("rename requires newName.")
                }
                try await applyChange(.renameCollection(name, to: newName))
            case "delete":
                try await applyChange(.deleteCollection(name))
            default:
                throw ToolFailure("Unknown action: \(action)")
            }
        }
        cachedSnapshot = nil
        try await ensureLoaded(forceRefresh: true)
        return ["collections": cachedSnapshot?.albums ?? []]
    }

    private func handleUpdate(_ args: [String: Any]) async throws -> [String: Any] {
        try await ensureLoaded(forceRefresh: true)
        guard let snapshot = cachedSnapshot, let queries = cachedQueries else {
            return [:]
        }
        let targetIDs: [String]
        if let ids = args["ids"] as? [String] {
            targetIDs = ids
        } else if let filter = args["where"] as? [String: Any] {
            targetIDs = selectItems(args: filter, includeDeleted: false).map(\.id)
        } else {
            throw ToolFailure("Provide ids or where.")
        }
        let validIDs = targetIDs.filter { queries.item($0) != nil || cachedStates[$0] != nil }
        let skippedIDs = targetIDs.filter { !validIDs.contains($0) }
        let dryRun = args["dryRun"] as? Bool ?? false
        let addCols = args["addCollections"] as? [String] ?? []
        let removeCols = args["removeCollections"] as? [String] ?? []
        let setCols = args["setCollections"] as? [String]
        let createdCols = ((setCols ?? []) + addCols).filter { !$0.isEmpty && !snapshot.albums.contains($0) }
        let rename = args["rename"] as? String
        if rename != nil && validIDs.count > 1 {
            throw ToolFailure("rename applies to a single item only.")
        }
        if dryRun {
            return ["dryRun": true, "updatedCount": validIDs.count, "updatedIDs": validIDs, "skippedIDs": skippedIDs, "createdCollections": Array(Set(createdCols)).sorted()]
        }

        for name in Set(createdCols) {
            try await applyChange(.createCollection(name))
        }
        for name in addCols {
            try await applyChange(.addToCollection(name, itemIDs: validIDs))
        }
        if let setCols {
            for itemID in validIDs {
                for existing in snapshot.albums(of: itemID) where !setCols.contains(existing) {
                    try await applyChange(.removeFromCollection(existing, itemID: itemID))
                }
            }
            for name in setCols {
                try await applyChange(.addToCollection(name, itemIDs: validIDs))
            }
        }
        for name in removeCols {
            for itemID in validIDs {
                try await applyChange(.removeFromCollection(name, itemID: itemID))
            }
        }
        if let rename {
            try await applyChange(.renameMaterial(itemID: validIDs[0], title: rename))
        }
        if args["delete"] as? Bool == true {
            for itemID in validIDs {
                try await applyChange(.delete(itemID: itemID))
            }
        }
        let setRead = args["setRead"] as? Bool
        let reset = args["resetProgress"] as? Bool ?? false
        if setRead != nil || reset {
            let now = Date()
            for itemID in validIDs {
                var delta = PerArticleState(itemID: itemID, addedAt: snapshot.addedAt[itemID])
                if let setRead {
                    delta.isRead = setRead
                    delta.isReadUpdatedAt = now
                }
                if reset {
                    delta.resetAt = now
                }
                try stateStore.writeState(delta)
            }
        }
        cachedSnapshot = nil
        return ["dryRun": false, "updatedCount": validIDs.count, "updatedIDs": validIDs, "skippedIDs": skippedIDs, "createdCollections": Array(Set(createdCols)).sorted()]
    }

    private func handleAnnotate(_ args: [String: Any]) async throws -> [String: Any] {
        try await ensureLoaded(forceRefresh: true)
        guard let queries = cachedQueries else {
            return [:]
        }
        if let actions = args["actions"] as? [[String: Any]] {
            for entry in actions {
                try await applyChange(annotationChange(entry))
            }
            return ["applied": actions.count]
        }
        let groups = queries.annotationGroups(matching: args["query"] as? String ?? "")
        let itemID = args["itemID"] as? String
        let annotations = groups
            .filter { itemID == nil || $0.id == itemID }
            .flatMap(\.annotations)
        let limit = min(1000, max(1, args["limit"] as? Int ?? 100))
        return ["total": annotations.count, "annotations": encodeCodable(Array(annotations.prefix(limit)))]
    }

    private func annotationChange(_ entry: [String: Any]) throws -> LibraryChange {
        guard let action = entry["action"] as? String else {
            throw ToolFailure("Missing annotation action.")
        }
        if action == "remove" {
            guard let raw = entry["annotationID"] as? String, let id = UUID(uuidString: raw) else {
                throw ToolFailure("remove requires annotationID UUID.")
            }
            return .removeAnnotation(id)
        }
        guard let itemID = entry["itemID"] as? String, let piece = entry["piece"] as? Int else {
            throw ToolFailure("\(action) requires itemID and piece.")
        }
        let text = (entry["text"] as? String) ?? resolvePieceText(itemID: itemID, piece: piece)
        let span = (entry["quote"] as? String).flatMap { quote -> TextSpan? in
            let range = (text as NSString).range(of: quote)
            return range.location == NSNotFound ? nil : TextSpan(start: range.location, length: range.length)
        }
        let target = AnnotationTarget(materialID: itemID, piece: piece, text: text, span: span, seconds: entry["seconds"] as? Double)
        switch action {
        case "note":
            guard let note = entry["note"] as? String else {
                throw ToolFailure("note requires note text.")
            }
            return .note(note, target)
        case "highlight": return .mark(.highlight, target)
        case "strikethrough": return .mark(.strikethrough, target)
        case "unmark_highlight": return .unmark(.highlight, target)
        case "unmark_strikethrough": return .unmark(.strikethrough, target)
        default: throw ToolFailure("Unknown annotation action: \(action)")
        }
    }

    private func handleImport(_ args: [String: Any]) async throws -> [String: Any] {
        try await ensureLoaded(forceRefresh: true)
        guard let snapshot = cachedSnapshot else {
            return [:]
        }
        let folders = args["folders"] as? [String] ?? []
        var entries = (args["urls"] as? [String] ?? []).map { ("url", $0, folders) }
        entries += (args["files"] as? [String] ?? []).map { ("file", $0, folders) }
        for item in args["items"] as? [[String: Any]] ?? [] {
            guard let kind = item["kind"] as? String, let target = item["target"] as? String else {
                throw ToolFailure("items entries require kind and target.")
            }
            entries.append((kind, target, item["folders"] as? [String] ?? folders))
        }
        guard !entries.isEmpty else {
            throw ToolFailure("Provide urls, files, or items.")
        }
        let skipDuplicates = args["skipDuplicates"] as? Bool ?? true
        var submitted: [ServerJob] = []
        var skipped: [[String: Any]] = []
        var errors: [[String: Any]] = []

        for entry in entries {
            if entry.0 == "url", skipDuplicates, let url = URL(string: entry.1), let existing = snapshot.materialID(forPage: url) {
                skipped.append(["target": entry.1, "existingID": existing])
                continue
            }
            do {
                submitted.append(try await submitEntry(entry))
            } catch {
                errors.append(["target": entry.1, "error": error.localizedDescription])
            }
        }
        var timedOut = false
        if args["wait"] as? Bool == true && !submitted.isEmpty {
            let deadline = Date().addingTimeInterval(TimeInterval(min(1800, max(5, args["timeoutSeconds"] as? Int ?? 120))))
            var latest = Dictionary(uniqueKeysWithValues: submitted.map { ($0.id, $0) })
            while Date() < deadline {
                if let list = await server.listDiskJobs() {
                    for job in list where latest[job.id] != nil {
                        latest[job.id] = job
                    }
                }
                if !latest.values.contains(where: { $0.phase.isActive }) {
                    break
                }
                try? await Task.sleep(for: .seconds(1))
            }
            timedOut = latest.values.contains(where: { $0.phase.isActive })
            submitted = submitted.compactMap { latest[$0.id] }
        }
        return ["submittedCount": submitted.count, "skippedCount": skipped.count, "errorCount": errors.count, "timedOut": timedOut, "jobs": submitted.map(encodeJob), "skipped": skipped, "errors": errors]
    }

    private func submitEntry(_ entry: (kind: String, target: String, folders: [String])) async throws -> ServerJob {
        switch entry.kind {
        case "file":
            return try await server.importFile(at: URL(fileURLWithPath: entry.target))
        case "url", "video", "captions":
            guard let url = URL(string: entry.target) else {
                throw ToolFailure("Invalid URL: \(entry.target)")
            }
            if entry.kind == "video" {
                return try await server.submitVideo(url: url)
            }
            if entry.kind == "captions" {
                return try await server.submitCaptions(url: url, folders: entry.folders)
            }
            return try await server.submitWebsite(url: url, folders: entry.folders)
        default:
            throw ToolFailure("Unknown import kind: \(entry.kind)")
        }
    }

    private func handleJobs(_ args: [String: Any]) async throws -> [String: Any] {
        let action = args["action"] as? String ?? "list"
        if action == "status" {
            let status = try await server.fetchSnapshot()
            return ["healthy": status.isLocalHealthy, "localAddress": status.localAddress, "tailscale": String(describing: status.tailscale), "narration": String(describing: status.narration), "modules": status.modules.map { ["id": $0.id, "available": $0.available, "reason": $0.reason ?? ""] }]
        }
        if action == "cancel" {
            let ids = (args["ids"] as? [String]) ?? (args["id"] as? String).map { [$0] } ?? []
            for id in ids {
                try await server.cancelJob(id: id)
            }
            return ["cancelled": ids]
        }
        guard let jobs = await server.listDiskJobs() else {
            throw ToolFailure("Could not list jobs.")
        }
        let phase = args["phase"] as? String ?? "all"
        let filtered = jobs.filter { job in
            switch phase {
            case "active": return job.phase.isActive
            case "failed": return job.phase.diagnosticError != nil
            case "succeeded":
                if case .succeeded = job.phase {
                    return true
                }
                return false
            default: return true
            }
        }
        .sorted { $0.updatedAt > $1.updatedAt }
        return ["total": filtered.count, "jobs": filtered.prefix(min(500, max(1, args["limit"] as? Int ?? 50))).map(encodeJob)]
    }

    private func handleOpen(_ args: [String: Any]) async throws -> [String: Any] {
        let target = args["target"] as? String ?? (args["id"] != nil ? "item" : "continue")
        let url: URL
        if target == "continue" || target == "inbox" {
            url = URL(string: "reed://\(target)")!
        } else {
            guard let id = args["id"] as? String, !id.isEmpty else {
                throw ToolFailure("target=item requires id.")
            }
            var parts = URLComponents()
            parts.scheme = "reed"
            parts.host = "item"
            var query = [URLQueryItem(name: "id", value: id)]
            if let piece = args["piece"] as? Int {
                query.append(URLQueryItem(name: "piece", value: String(piece)))
            }
            if let seconds = args["seconds"] as? Double {
                query.append(URLQueryItem(name: "seconds", value: String(seconds)))
            }
            parts.queryItems = query
            guard let built = parts.url else {
                throw ToolFailure("Invalid reed:// URL.")
            }
            url = built
        }
        try await server.openURL(url)
        return ["opened": true, "url": url.absoluteString]
    }

    private func selectItems(args: [String: Any], includeDeleted: Bool) -> [LibraryItem] {
        guard let snapshot = cachedSnapshot, let queries = cachedQueries else {
            return []
        }
        let scope = args["scope"] as? String ?? "all"
        let collection = args["collection"] as? String
        let key = args["key"] as? String
        var items: [LibraryItem] = switch scope {
        case "active": queries.items
        case "continue": queries.continueItems(cachedProgress)
        case "unsorted": queries.unsortedItems
        case "read": queries.readItems(cachedProgress)
        case "collection": queries.items(inAlbum: collection ?? key ?? "")
        case "source": queries.items(fromSource: key ?? "")
        case "author": queries.items(in: .authors, key: key ?? "")
        case "month": queries.items(in: .months, key: key ?? "")
        case "type": queries.items(in: .types, key: key ?? "")
        case "annotated": queries.allItems.filter { queries.annotatedIDs.contains($0.id) }
        default: queries.allItems
        }
        if includeDeleted && scope == "all" {
            items.append(contentsOf: cachedDeleted)
        }
        if let collection, scope != "collection" {
            items = items.filter { snapshot.albums(of: $0.id).contains(collection) }
        }
        if let kinds = args["kinds"] as? [String] {
            let allowed = Set(kinds)
            items = items.filter { allowed.contains(String(describing: $0.kind)) }
        }
        if let status = args["status"] as? String {
            items = items.filter { String(describing: cachedProgress.status(of: $0.id)) == status }
        }
        if let hasAnnotations = args["hasAnnotations"] as? Bool {
            items = items.filter { queries.annotatedIDs.contains($0.id) == hasAnnotations }
        }
        if let query = args["query"] as? String, query.contains(where: { !$0.isWhitespace }) {
            items = queries.search(query, in: items)
        }
        return items
    }

    private func encodeItem(_ item: LibraryItem) -> [String: Any] {
        let reading = cachedProgress.readings[item.id]
        let row: [String: Any?] = [
            "id": item.id,
            "kind": String(describing: item.kind),
            "title": item.title,
            "customTitle": cachedSnapshot?.titles[item.id],
            "byline": item.byline,
            "source": item.source?.name,
            "sourceURL": item.originalURL?.absoluteString,
            "collections": cachedSnapshot?.albums(of: item.id) ?? [],
            "status": String(describing: cachedProgress.status(of: item.id)),
            "progress": reading?.progress,
            "lastOpened": reading?.openedAt?.ISO8601Format(.iso8601),
            "addedAt": item.addedAt?.ISO8601Format(.iso8601),
            "annotations": cachedQueries?.annotations(for: item.id).values.reduce(0) { $0 + $1.count } ?? 0,
            "folderPath": stateStore.itemFolder(for: item.id).path,
            "deletedAt": (cachedStates[item.id]?.deletedAt ?? cachedSnapshot?.deletedAt[item.id])?.ISO8601Format(.iso8601),
        ]
        return row.compactMapValues { $0 }
    }

    private func encodeJob(_ job: ServerJob) -> [String: Any] {
        [
            "id": job.id,
            "title": job.title,
            "phase": String(describing: job.phase),
            "updatedAt": job.updatedAt.ISO8601Format(.iso8601),
        ]
    }

    private func encodeCodable<T: Encodable>(_ value: T) -> Any {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        guard let data = try? encoder.encode(value),
              let json = try? JSONSerialization.jsonObject(with: data) else {
            return []
        }
        return json
    }

    private func loadPackage(_ itemID: String) -> ImportPackage? {
        guard let data = try? Data(contentsOf: stateStore.packageFileURL(for: itemID)) else {
            return nil
        }
        return try? JSONDecoder().decode(ImportPackage.self, from: data)
    }

    private func packageText(_ pkg: ImportPackage) -> String {
        if pkg.material.kind == .video && (pkg.body ?? "").isEmpty {
            return pkg.blocks
                .filter { $0.kind == .transcript }
                .map { "[\(Int($0.startSeconds ?? 0))s] \($0.html.trimmingCharacters(in: .whitespacesAndNewlines))" }
                .joined(separator: "\n")
        }
        return ArticleBody.readingMarkdown(body: pkg.body, blocks: pkg.blocks)
    }

    private func resolvePieceText(itemID: String, piece: Int) -> String {
        guard let pkg = loadPackage(itemID) else {
            return ""
        }
        if pkg.material.kind == .video {
            let cues = pkg.blocks.filter { $0.kind == .transcript }
            return (piece >= 0 && piece < cues.count) ? cues[piece].html.trimmingCharacters(in: .whitespacesAndNewlines) : ""
        }
        let blocks = ArticleBody.blocks(in: ArticleBody.readingMarkdown(body: pkg.body, blocks: pkg.blocks))
        if piece >= 0 && piece < blocks.count, case let .text(text) = blocks[piece] {
            return text
        }
        return ""
    }
}

private struct ToolFailure: LocalizedError {
    let message: String
    var errorDescription: String? {
        message
    }
    init(_ message: String) {
        self.message = message
    }
}
