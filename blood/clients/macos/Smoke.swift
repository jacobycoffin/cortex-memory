// Only run from the disposable fixture in tests/parity/viewer_native.py.
import Foundation

@main struct Smoke {
    static func main() async {
        do { try await exercise() } catch { print("Native smoke failed",error);exit(1) }
    }
    static func fail(_ status:Int32,_ reason:String) -> Never {
        print("Native smoke failed: \(reason)")
        exit(status)
    }
    static func expectSetupError(port:UInt16,token:String,expected:LocalSetupError,exit status:Int32) async {
        do {
            _ = try await Operator(port:port,token:token).health()
            fail(status,"invalid local setup was accepted")
        } catch let error as LocalSetupError {
            guard error == expected, let message=error.errorDescription, !message.isEmpty,
                  !message.contains(token) else { fail(status,"local setup error was not specific") }
        } catch {
            fail(status,"invalid local setup produced the wrong error")
        }
    }
    static func expectAuthRefused(port:UInt16,token:String,exit status:Int32) async {
        do {
            _ = try await Operator(port:port,token:token).health()
            fail(status,"health accepted a wrong bearer token")
        } catch ClientError.authenticationRequired {
        } catch {
            fail(status,"wrong bearer token produced the wrong error")
        }
    }
    static func exercise() async throws {
        guard let port=UInt16(readLine() ?? ""), port >= 1024, let token=readLine() else {exit(2)}
        do {
            _ = try Operator.setup(portText:"not-a-port",token:token)
            fail(6,"nonnumeric port was accepted")
        } catch LocalSetupError.invalidPort {
        } catch {
            fail(6,"port validation produced the wrong error")
        }
        await expectSetupError(port:80,token:token,expected:.invalidPort,exit:6)
        await expectSetupError(port:port,token:"short",expected:.invalidToken,exit:6)
        await expectSetupError(port:port,token:String(repeating:"s",count:31),expected:.invalidToken,exit:6)
        let client=try Operator.setup(portText:String(port),token:token)
        let wrong=token==String(repeating:"a",count:64) ? String(repeating:"b",count:64) : String(repeating:"a",count:64)
        await expectAuthRefused(port:port,token:wrong,exit:7)
        let health=try await client.health()
        guard health.schema_version==1, health.store_schema==34,
              health.revision_scope=="fresh_connection",
              health.retrieval_revision.count==2, health.memories==1 else {
            fail(8,"service health shape or count did not match")
        }
        let snapshot:Snapshot=try await client.fetch("snapshot")
        guard snapshot.review_writes_enabled, snapshot.memories.count==1,
              snapshot.memories.first?.id=="synthetic-dial" else {exit(3)}
        let item=snapshot.memories[0]
        let change=Correction(id:item.id,previous:item.content,replacement:"The observatory uses a blue dial.")
        try await client.apply("memory/correct",change)
        let detail=try await client.explain(item.id)
        guard detail.versions.count==2,detail.recent_access.first?.event=="corrected" else {exit(4)}
        let revised=try await client.health()
        guard revised.schema_version==1, revised.store_schema==34,
              revised.revision_scope=="fresh_connection", revised.memories==1 else {
            fail(8,"service health changed after correction")
        }
        for paused in [true,false] {
            try await client.apply("provider/pause",Pause(paused:paused))
            try await client.apply("capture/pause",Pause(paused:paused))
            let updated:Snapshot=try await client.fetch("snapshot")
            guard updated.provider_recall_paused==paused, updated.proposal_capture_paused==paused else {exit(5)}
        }
        print("PASS native client setup validation, authentication, service health, status, correction, explanation, pause and resume")
    }
}
