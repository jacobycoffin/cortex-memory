// Only run from the disposable fixture in tests/parity/viewer_native.py.
import Foundation

@main struct Smoke {
    static func main() async {
        do { try await exercise() } catch { print("Native smoke failed",error);exit(1) }
    }
    static func exercise() async throws {
        guard let port=UInt16(readLine() ?? ""), let token=readLine() else {exit(2)}
        let client=Operator(port:port,token:token)
        let snapshot:Snapshot=try await client.fetch("snapshot")
        guard snapshot.review_writes_enabled, snapshot.memories.count==1,
              snapshot.memories.first?.id=="synthetic-dial" else {exit(3)}
        let item=snapshot.memories[0]
        let change=Correction(id:item.id,previous:item.content,replacement:"The observatory uses a blue dial.")
        try await client.apply("memory/correct",change)
        let detail=try await client.explain(item.id)
        guard detail.versions.count==2,detail.recent_access.first?.event=="corrected" else {exit(4)}
        for paused in [true,false] {
            try await client.apply("provider/pause",Pause(paused:paused))
            try await client.apply("capture/pause",Pause(paused:paused))
            let updated:Snapshot=try await client.fetch("snapshot")
            guard updated.provider_recall_paused==paused, updated.proposal_capture_paused==paused else {exit(5)}
        }
        print("PASS native client status, correction, explanation, pause and resume")
    }
}
