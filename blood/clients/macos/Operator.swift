import Foundation

enum LocalSetupError: Error, LocalizedError, Equatable {
    case invalidPort
    case invalidToken
    case loopbackOnly
    var errorDescription: String? {
        switch self {
        case .invalidPort:
            return "Enter a local loopback port between 1024 and 65535."
        case .invalidToken:
            return "Enter the local bearer token: 32-128 letters, digits, underscore or hyphen. It is not saved."
        case .loopbackOnly:
            return "Only the local loopback viewer at 127.0.0.1 is supported."
        }
    }
}

enum ClientError: Error, LocalizedError, Equatable {
    case authenticationRequired
    case permissionDenied
    case serviceUnavailable
    case notFound
    case unexpectedStatus(Int)
    case invalidResponse
    var errorDescription: String? {
        switch self {
        case .authenticationRequired:
            return "Authentication refused. Check the local bearer token and try again."
        case .permissionDenied:
            return "The local service refused this request. Check the loopback origin, review permissions and store visibility."
        case .serviceUnavailable:
            return "The local Blood service is unavailable or its store is not ready. Start the dashboard process and try again."
        case .notFound:
            return "The local service does not expose that route. Check that it is a Blood dashboard."
        case .unexpectedStatus(let status):
            return "The local service returned HTTP \(status)."
        case .invalidResponse:
            return "The local service returned data this client could not read."
        }
    }
}

struct Health: Decodable, Equatable {
    let schema_version, store_schema: Int
    let revision_scope: String
    let retrieval_revision: [Int]
    let memories: Int
    var summary: String {
        "Healthy · schema \(store_schema) · \(memories) memories · \(revision_scope)"
    }
}

// This client has no database access. Even previewed edits go back through
// the same authenticated operator routes and version checks as headless tools.
struct Memory: Decodable, Identifiable {
    let id, content, kind, state: String
}
struct Snapshot: Decodable {
    let memories: [Memory]
    let provider_recall_paused, proposal_capture_paused, review_writes_enabled: Bool
    struct Trace: Decodable { let selected: [String]?; let outcome, created_at: String }
    let traces: [Trace]
}
struct Explanation: Decodable {
    struct Record: Decodable { let source_type: String; let confidence: Double }
    struct Link: Decodable { let relation: String; let explanation: String? }
    struct Access: Decodable { let event, created_at: String }
    struct Revision: Decodable { let content: String }
    let memory: Record
    let versions: [Revision]
    let edges: [Link]
    let recent_access: [Access]
}
struct Acknowledgement: Decodable { let success: Bool }
struct Correction: Encodable { let id, previous, replacement: String; let confirm = true }
struct Pause: Encodable { let paused: Bool; let confirm = true }

final class LocalOnly: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
}

struct Operator {
    let port: UInt16
    let token: String
    var origin: String { "http://127.0.0.1:\(port)" }
    static func setup(portText: String, token: String) throws -> Operator {
        guard let value = UInt16(portText), value >= 1024 else { throw LocalSetupError.invalidPort }
        let client = Operator(port: value, token: token)
        try client.validate()
        return client
    }
    static func validToken(_ value: String) -> Bool {
        value.range(of: "^[a-zA-Z0-9_-]{32,128}$",options:.regularExpression) != nil
    }
    func validate() throws {
        guard port >= 1024 else { throw LocalSetupError.invalidPort }
        guard Self.validToken(token) else { throw LocalSetupError.invalidToken }
        guard origin == "http://127.0.0.1:\(port)" else { throw LocalSetupError.loopbackOnly }
    }
    static func describe(_ error: Error) -> String {
        if let setup = error as? LocalSetupError {
            return setup.errorDescription ?? "Local setup is invalid."
        }
        if let client = error as? ClientError {
            return client.errorDescription ?? "The local service request failed."
        }
        if let url = error as? URLError {
            switch url.code {
            case .cannotConnectToHost, .cannotFindHost, .dnsLookupFailed, .networkConnectionLost,
                 .notConnectedToInternet, .timedOut:
                return "Could not reach the local Blood service on 127.0.0.1. Check that the dashboard is running and try again."
            case .badURL:
                return "Local setup is invalid. Check the loopback port and bearer token."
            default:
                return "The local service request failed. Check that the Blood dashboard is running on 127.0.0.1 and try again."
            }
        }
        if error is DecodingError {
            return "The local service returned data this client could not read."
        }
        return "Request failed or refused. Check the local server, token and write permissions, then reconnect."
    }
    private static let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.connectionProxyDictionary = [:]
        config.httpShouldSetCookies = false
        config.urlCredentialStorage = nil
        config.urlCache = nil
        return URLSession(configuration: config, delegate: LocalOnly(), delegateQueue: nil)
    }()
    private func request(path: String, body: Data? = nil) throws -> URLRequest {
        try validate()
        guard let url = URL(string: origin + path), url.scheme == "http", url.host == "127.0.0.1",
              url.port == Int(port) else { throw LocalSetupError.loopbackOnly }
        var request = URLRequest(url: url, timeoutInterval: 8)
        request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        if let body {
            request.httpMethod = "POST"
            request.httpBody = body
            request.setValue(origin,forHTTPHeaderField:"Origin")
            request.setValue("1",forHTTPHeaderField:"X-Cortex-Request")
            request.setValue("application/json",forHTTPHeaderField:"Content-Type")
        }
        return request
    }
    private func send<T: Decodable>(_ path: String, body: Data? = nil) async throws -> T {
        let prepared = try request(path: path, body: body)
        let fetched: (Data, URLResponse)
        do {
            fetched = try await Self.session.data(for: prepared)
        } catch let error as URLError {
            throw error
        } catch {
            throw ClientError.invalidResponse
        }
        guard let http = fetched.1 as? HTTPURLResponse else { throw ClientError.invalidResponse }
        switch http.statusCode {
        case 200:
            break
        case 401:
            throw ClientError.authenticationRequired
        case 403:
            throw ClientError.permissionDenied
        case 404:
            throw ClientError.notFound
        case 503:
            throw ClientError.serviceUnavailable
        default:
            throw ClientError.unexpectedStatus(http.statusCode)
        }
        do {
            return try JSONDecoder().decode(T.self, from: fetched.0)
        } catch {
            throw ClientError.invalidResponse
        }
    }
    func fetch<T: Decodable>(_ route: String, body: Data? = nil) async throws -> T {
        try await send("/api/" + route, body: body)
    }
    func health() async throws -> Health {
        try await send("/health")
    }
    func explain(_ id: String) async throws -> Explanation {
        guard let key = id.addingPercentEncoding(withAllowedCharacters:CharacterSet.alphanumerics.union(CharacterSet(charactersIn:"-_"))) else {throw URLError(.badURL)}
        return try await fetch("memory?id=" + key)
    }
    func apply<T: Encodable>(_ path: String, _ change: T) async throws {
        let result: Acknowledgement = try await fetch(path,body:JSONEncoder().encode(change))
        if !result.success { throw ClientError.permissionDenied }
    }
}
