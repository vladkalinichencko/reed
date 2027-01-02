import Foundation
import os

public struct MCPToolSpec: Sendable {
    public let name: String
    public let description: String
    public let schemaJSON: String

    public init(name: String, description: String, schemaJSON: String) {
        self.name = name
        self.description = description
        self.schemaJSON = schemaJSON
    }
}

public protocol MCPToolProvider: Sendable {
    var toolSpecs: [MCPToolSpec] {
        get
    }
    func callTool(name: String, argumentsData: Data) async -> (json: Data, isError: Bool)
}

public final class MCPServer: Sendable {
    private static let supportedVersions = ["2025-06-18", "2025-03-26", "2024-11-05"]

    private let serverName: String
    private let serverVersion: String
    private let provider: any MCPToolProvider

    public init(
        serverName: String = "reed",
        serverVersion: String = "1.0.0",
        provider: any MCPToolProvider
    ) {
        self.serverName = serverName
        self.serverVersion = serverVersion
        self.provider = provider
    }

    public func handleMessage(_ data: Data) async -> Data? {
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let method = object["method"] as? String else {
            return encodeError(id: NSNull(), code: -32700, message: "Parse error")
        }
        guard let id = object["id"] else {
            return nil
        }

        let params = object["params"] as? [String: Any] ?? [:]
        switch method {
        case "initialize":
            let requested = params["protocolVersion"] as? String
            let version = requested.flatMap { Self.supportedVersions.contains($0) ? $0 : nil } ?? "2025-03-26"
            return encodeResult(
                id: id,
                result: [
                    "protocolVersion": version,
                    "capabilities": ["tools": ["listChanged": false]],
                    "serverInfo": ["name": serverName, "version": serverVersion],
                ]
            )
        case "ping":
            return encodeResult(id: id, result: [:])
        case "tools/list":
            let tools = provider.toolSpecs.map { spec -> [String: Any] in
                let schema = (try? JSONSerialization.jsonObject(with: Data(spec.schemaJSON.utf8))) ?? ["type": "object"]
                return [
                    "name": spec.name,
                    "description": spec.description,
                    "inputSchema": schema,
                ]
            }
            return encodeResult(id: id, result: ["tools": tools])
        case "tools/call":
            guard let name = params["name"] as? String, !name.isEmpty else {
                return encodeError(id: id, code: -32602, message: "Missing tool name")
            }
            let args = params["arguments"] as? [String: Any] ?? [:]
            let argsData = (try? JSONSerialization.data(withJSONObject: args)) ?? Data("{}".utf8)
            let output = await provider.callTool(name: name, argumentsData: argsData)
            let text = String(decoding: output.json, as: UTF8.self)
            return encodeResult(
                id: id,
                result: [
                    "content": [["type": "text", "text": text]],
                    "isError": output.isError,
                ]
            )
        default:
            return encodeError(id: id, code: -32601, message: "Method not found: \(method)")
        }
    }

    public func runStdio(
        input: FileHandle = .standardInput,
        output: FileHandle = .standardOutput
    ) async -> Int32 {
        var buffer = Data()
        let newline = UInt8(ascii: "\n")
        let carriageReturn = UInt8(ascii: "\r")

        while true {
            let chunk = input.availableData
            if chunk.isEmpty {
                break
            }
            buffer.append(chunk)
            while let index = buffer.firstIndex(of: newline) {
                var line = buffer[..<index]
                buffer.removeSubrange(...index)
                if line.last == carriageReturn {
                    line = line.dropLast()
                }
                if line.isEmpty {
                    continue
                }
                if let reply = await handleMessage(Data(line)) {
                    var framed = reply
                    framed.append(newline)
                    output.write(framed)
                }
            }
        }
        return 0
    }

    @MainActor
    public static func runStdioBlocking(
        serverName: String = "reed",
        serverVersion: String = "1.0.0"
    ) -> Int32 {
        let state = ExitState()
        Task.detached(priority: .userInitiated) {
            let provider = MCPTools(server: LiveServerControlAdapter())
            let server = MCPServer(
                serverName: serverName,
                serverVersion: serverVersion,
                provider: provider
            )
            let code = await server.runStdio()
            state.finish(code)
        }
        while !state.isDone {
            RunLoop.main.run(mode: .default, before: Date().addingTimeInterval(0.02))
        }
        return state.code
    }

    private func encodeResult(id: Any, result: [String: Any]) -> Data? {
        try? JSONSerialization.data(
            withJSONObject: ["jsonrpc": "2.0", "id": id, "result": result],
            options: [.sortedKeys]
        )
    }

    private func encodeError(id: Any, code: Int, message: String) -> Data? {
        try? JSONSerialization.data(
            withJSONObject: [
                "jsonrpc": "2.0",
                "id": id,
                "error": ["code": code, "message": message],
            ],
            options: [.sortedKeys]
        )
    }
}

private final class ExitState: Sendable {
    private let box = OSAllocatedUnfairLock<(done: Bool, code: Int32)>(initialState: (false, 0))

    var isDone: Bool {
        box.withLock { $0.done }
    }

    var code: Int32 {
        box.withLock { $0.code }
    }

    func finish(_ value: Int32) {
        box.withLock { $0 = (true, value) }
    }
}
