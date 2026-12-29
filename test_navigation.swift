// Exercise the native workspace against a private test worker without a live account.
import Foundation

@main
struct NavigationTests {
    @MainActor static func main() async throws {
        let assets=Preferences()
        assets.root=URL(string:CommandLine.arguments[1])!
        let ws=Workspace(assets)
        ws.setup()
        await ws.setupTask?.value
        precondition(ws.page=="home" && ws.canNavigate)
        precondition(ws.items.isEmpty && assets.items.count==3)
        precondition(assets.items.values.allSatisfy{!$0.available && !$0.enabled})
        ws.navigate("models")
        precondition(ws.page=="models" && ws.canNavigate)
        let writer=ws.writer
        ws.writer="manual"
        ws.navigate("home")
        precondition(ws.page=="home")
        ws.navigate("models")
        precondition(ws.writer==writer)
        ws.navigate("assets")
        precondition(ws.page=="assets")
        while assets.pending {try await Task.sleep(for:.milliseconds(20))}
        ws.navigate("models")
        ws.back()
        precondition(ws.page=="assets")
        while assets.pending {try await Task.sleep(for:.milliseconds(20))}
        ws.back()
        precondition(ws.page=="home")

        let d=Episode(id:"test",name:"Test",file:"recording.wav",directory:"/tmp",title:"Saved",
                      description:"Saved notes",day:"",sha:"",link:"",error:"",stage:"",
                      rev:1,start:1000,end:91000,duration:120000,busy:false,canStop:false,
                      pending:false,manual:false,intro:false,outro:false,offline:true,
                      length:nil,introDelay:nil,artwork:nil,peaks:nil,episodePeaks:nil,loudness:nil,truePeak:nil)
        ws.episode=d; ws.page=d.id; ws.title="Unsaved"; ws.notes="Draft text"
        ws.editing=true; ws.start=2000; ws.end=90000
        ws.navigate("models")
        ws.setup("models")
        ws.navigate(d.id)
        await ws.setupTask?.value
        precondition(ws.viewing && ws.notes=="Draft text" && ws.title=="Unsaved")
        precondition(ws.editing && ws.start==2000 && ws.end==90000)
        ws.navigate("models")
        ws.setup("models")
        await ws.setupTask?.value
        precondition(ws.canNavigate && ws.models?.choosing==true)
        ws.back()
        precondition(ws.viewing && ws.dirty && ws.trimDirty)
        print("PASS: optional media, Models exits, unapplied choices, rescan, navigation history, unsaved title, notes and trim")
    }
}
