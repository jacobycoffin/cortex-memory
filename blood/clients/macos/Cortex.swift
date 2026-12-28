import SwiftUI

struct Library: View {
    @Binding var port: String
    @State private var token = ""
    @State private var query = ""
    @State private var snapshot: Snapshot?
    @State private var health: Health?
    @State private var healthError = ""
    @State private var selected: Memory?
    @State private var explanation: Explanation?
    @State private var draft = ""
    @State private var error = ""
    @State private var busy = false
    @State private var confirm = false
    @State private var toggle = false
    @State private var capture = false
    private var client: Operator { Operator(port:UInt16(port) ?? 0,token:token) }
    private func clear() {
        snapshot=nil; health=nil; healthError=""; selected=nil; explanation=nil; draft=""; query=""
    }
    private func run(_ work: @escaping @MainActor () async throws -> Void) {
        busy=true; error=""
        Task { @MainActor in
            defer { busy=false }
            do { try await work() } catch {
                clear()
                self.error=Operator.describe(error)
            }
        }
    }
    private func refresh() async throws {
        let active=try Operator.setup(portText:port,token:token)
        clear()
        snapshot = try await active.fetch("snapshot")
        do { health = try await active.health() }
        catch {
            health=nil
            healthError=Operator.describe(error)
        }
    }
    private var healthSummary: String {
        if let health { return health.summary }
        return healthError.isEmpty ? "Checking" : "Unavailable: \(healthError)"
    }
    var body: some View {
        VStack(alignment:.leading,spacing:14) {
            HStack {
                Label("Cortex",systemImage:"brain").font(.title2.bold())
                    .accessibilityAddTraits(.isHeader)
                Spacer()
                if snapshot == nil {
                    TextField("Port",text:$port).frame(width:70)
                        .accessibilityLabel("Local dashboard port")
                        .accessibilityHint("Loopback port between 1024 and 65535 on 127.0.0.1")
                    SecureField("Local viewer token",text:$token).frame(width:200)
                        .accessibilityLabel("Local viewer bearer token")
                        .accessibilityHint("Used only in this window and never saved")
                } else {
                    Link("Open dashboard",destination:URL(string:client.origin)!)
                        .accessibilityLabel("Open local dashboard in browser")
                    Button("Lock") { clear(); token=""; error="" }
                        .accessibilityLabel("Lock and clear local token")
                }
                Button(snapshot == nil ? "Connect" : "Refresh") { run { try await refresh() } }
                    .accessibilityLabel(snapshot == nil ? "Connect to local service" : "Refresh snapshot and service health")
            }
            if busy {
                ProgressView().controlSize(.small)
                    .accessibilityLabel("Working with the local service")
            }
            if !error.isEmpty {
                Text(error).foregroundStyle(.orange)
                    .accessibilityLabel("Local setup error: \(error)")
            }
            if let snapshot {
                HStack(spacing:6) {
                    Image(systemName: health != nil ? "checkmark.seal" : (healthError.isEmpty ? "hourglass" : "exclamationmark.triangle"))
                        .accessibilityHidden(true)
                    if let health {
                        Text("Service health: \(health.summary)")
                    } else if !healthError.isEmpty {
                        Text("Service health unavailable: \(healthError)")
                    } else {
                        Text("Checking service health…")
                    }
                }.font(.caption)
                 .foregroundStyle(health == nil && !healthError.isEmpty ? Color.orange : Color.secondary)
                 .accessibilityElement(children:.combine)
                 .accessibilityLabel("Service health")
                 .accessibilityValue(healthSummary)
                HStack {
                    Text("\(snapshot.memories.count) in snapshot · Provider recall \(snapshot.provider_recall_paused ? "paused" : "active")")
                    Spacer()
                    Button(snapshot.proposal_capture_paused ? "Resume suggestions" : "Pause suggestions") { capture=true }
                        .disabled(!snapshot.review_writes_enabled)
                        .accessibilityLabel(snapshot.proposal_capture_paused ? "Resume proposal capture" : "Pause proposal capture")
                        .accessibilityHint("Requires review writes on the local server")
                        .confirmationDialog("Change proposal capture? Direct writes and external services are unaffected.",isPresented:$capture) {
                            Button("Confirm") { run {
                                try await client.apply("capture/pause",Pause(paused:!snapshot.proposal_capture_paused))
                                try await refresh()
                            }}
                            .accessibilityLabel("Confirm proposal capture change")
                        }
                    Button(snapshot.provider_recall_paused ? "Resume recall" : "Pause recall") { toggle=true }
                        .disabled(!snapshot.review_writes_enabled)
                        .accessibilityLabel(snapshot.provider_recall_paused ? "Resume automatic recall and prefetch" : "Pause automatic recall and prefetch")
                        .accessibilityHint("Requires review writes on the local server")
                        .confirmationDialog("Change automatic recall and prefetch? Explicit searches and writes remain available.",isPresented:$toggle) {
                            Button("Confirm") { run {
                                try await client.apply("provider/pause", Pause(paused:!snapshot.provider_recall_paused))
                                try await refresh()
                            }}
                            .accessibilityLabel("Confirm recall pause change")
                        }
                }
                HSplitView {
                    VStack {
                        TextField("Find in snapshot",text:$query)
                            .accessibilityLabel("Find in snapshot")
                        List(snapshot.memories.filter {query.isEmpty || $0.content.localizedCaseInsensitiveContains(query)}) { m in
                            Button { run {
                                draft=""; explanation=nil; selected=m
                                explanation=try await client.explain(m.id)
                            }} label: {
                                VStack(alignment:.leading) {
                                    Text(m.kind+" · "+m.state).font(.caption).foregroundStyle(.secondary)
                                    Text(m.content).lineLimit(3)
                                }.frame(maxWidth:.infinity,alignment:.leading).contentShape(Rectangle())
                            }.buttonStyle(.plain)
                             .accessibilityLabel("\(m.kind), \(m.state): \(m.content)")
                             .accessibilityHint("Shows sources and recall history")
                        }
                    }.frame(minWidth:215)
                    ScrollView {
                        VStack(alignment:.leading,spacing:12) {
                            if let m=selected, let detail=explanation {
                                Text(m.content).font(.headline).textSelection(.enabled)
                                Text("Source \(detail.memory.source_type) · Confidence \(detail.memory.confidence,format:.percent)")
                                if let trace=snapshot.traces.first, let ids=trace.selected {
                                    Text("\(trace.created_at) · \(ids.contains(m.id) ? "Selected" : "Not selected") in latest trace · \(trace.outcome)")
                                } else { Text("No selection detail recorded.") }
                                ForEach(detail.recent_access.indices,id:\.self) { i in
                                    Text(detail.recent_access[i].event+" · "+detail.recent_access[i].created_at).font(.caption)
                                }
                                ForEach(detail.edges.indices,id:\.self) { i in
                                    Text(detail.edges[i].relation+" · "+(detail.edges[i].explanation ?? "Reason unavailable"))
                                }
                                DisclosureGroup("Revisions (\(detail.versions.count))") {
                                    ForEach(detail.versions.indices,id:\.self){ i in Text(detail.versions[i].content) }
                                }.accessibilityLabel("Revisions, \(detail.versions.count)")
                                if snapshot.review_writes_enabled {
                                    TextField("Correct a local unreviewed statement",text:$draft,axis:.vertical)
                                        .accessibilityLabel("Corrected statement")
                                        .accessibilityHint("Enter a replacement before previewing the version change")
                                    Button("Preview correction") {confirm=true}.disabled(draft.isEmpty)
                                        .accessibilityLabel("Preview correction")
                                        .accessibilityHint("Shows the before and after text for confirmation")
                                        .alert("Save a new version?",isPresented:$confirm) {
                                            Button("Cancel",role:.cancel){}
                                            Button("Save correction"){run {
                                                try await client.apply("memory/correct",Correction(id:m.id,previous:m.content,replacement:draft))
                                                try await refresh()
                                            }}
                                        } message: {Text("Before\n\(m.content)\n\nAfter\n\(draft)")}
                                }
                            } else { Text("Select a memory to inspect its sources and recall history.") }
                        }.frame(maxWidth:.infinity,alignment:.leading).padding()
                    }.frame(minWidth:320)
                }
            } else { Text("Connect to the local Blood dashboard in bearer mode. Credentials stay in this window and are not saved.").foregroundStyle(.secondary); Spacer() }
        }.padding(20).frame(minWidth:720,minHeight:480).disabled(busy)
    }
}

@main struct CortexApp: App {
    @State private var port = "8765"
    @Environment(\.openWindow) private var openWindow
    var body: some Scene {
        Window("Cortex", id:"library") { Library(port:$port) }
        MenuBarExtra("Cortex", systemImage:"brain") {
            Button("Open library") {
                NSApp.activate(ignoringOtherApps:true)
                openWindow(id:"library")
            }.accessibilityLabel("Open Cortex library")
            if let value=UInt16(port), value>=1024,
               let url=URL(string:"http://127.0.0.1:\(value)/") {
                Link("Open dashboard",destination:url)
                    .accessibilityLabel("Open local dashboard in browser")
            }
            Button("Quit Cortex client") {NSApp.terminate(nil)}
                .accessibilityLabel("Quit Cortex client")
        }
    }
}
