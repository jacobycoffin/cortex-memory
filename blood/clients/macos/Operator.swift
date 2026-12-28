import Foundation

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
    private static let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.connectionProxyDictionary = [:]
        config.httpShouldSetCookies = false
        config.urlCredentialStorage = nil
        config.urlCache = nil
        return URLSession(configuration: config, delegate: LocalOnly(), delegateQueue: nil)
    }()
    func fetch<T: Decodable>(_ route: String, body: Data? = nil) async throws -> T {
        guard port >= 1024, token.range(of: "^[a-zA-Z0-9_-]{32,128}$",options:.regularExpression) != nil,
              let url = URL(string: origin + "/api/" + route) else { throw URLError(.badURL) }
        var request = URLRequest(url: url, timeoutInterval: 8)
        request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        if let body {
            request.httpMethod = "POST"
            request.httpBody = body
            request.setValue(origin,forHTTPHeaderField:"Origin")
            request.setValue("1",forHTTPHeaderField:"X-Cortex-Request")
            request.setValue("application/json",forHTTPHeaderField:"Content-Type")
        }
        let (data,response) = try await Self.session.data(for:request)
        guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw URLError(.badServerResponse) }
        return try JSONDecoder().decode(T.self,from:data)
    }
    func explain(_ id: String) async throws -> Explanation {
        guard let key = id.addingPercentEncoding(withAllowedCharacters:CharacterSet.alphanumerics.union(CharacterSet(charactersIn:"-_"))) else {throw URLError(.badURL)}
        return try await fetch("memory?id=" + key)
    }
    func apply<T: Encodable>(_ path: String, _ change: T) async throws {
        let result: Acknowledgement = try await fetch(path,body:JSONEncoder().encode(change))
        if !result.success { throw URLError(.badServerResponse) }
    }
}
