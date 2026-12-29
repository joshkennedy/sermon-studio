import Cocoa
import SwiftUI
import UniformTypeIdentifiers

struct Recording: Identifiable, Decodable {
    let id, name, title, day, link: String
    let busy, pending: Bool
    let length, duration: Int?
    let sha: String
    var label: String { title.isEmpty ? name : title }
    var status: String {
        if busy { return "Processing" }
        if !link.isEmpty { return "Published" }
        if pending { return "Check feed" }
        return sha.isEmpty ? "Needs a cut" : "Draft"
    }
}

struct Episode: Decodable, Identifiable {
    let id, name, file, directory, title, description, day, sha, link, error, stage: String
    let rev, start, end, duration: Int
    let busy, canStop, pending, manual, intro, outro, offline: Bool
    let length, introDelay: Int?
    let artwork: Bool?
    let peaks, episodePeaks:[UInt8]?
    let loudness, truePeak: Double?
    var locked:Bool { pending || !link.isEmpty }
    var built:Bool { !sha.isEmpty }
    var folder:URL { URL(fileURLWithPath:directory,isDirectory:true) }
    var mix:[UInt8] {
        if let episodePeaks { return episodePeaks }
        guard let peaks, duration>0,start>=0,end>start,end<=duration else { return [] }
        return Array(peaks[(start*peaks.count/duration)..<(end*peaks.count/duration)])
    }
}

struct Models:Decodable {
    let phase:String
    let voices,writers:[String:String]?
    let ollamaStopped:Bool?
    let voice,writer,message:String?
    let speech,notes,speechSize,notesSize:Double?
    var choosing:Bool { ["waiting","error","paused"].contains(phase) }
}

struct Cue:Identifiable {
    let id:Int, start:Int, finish:Int, text:String
}

func clock(_ ms:Int, precise:Bool=false)->String {
    let n=max(ms,0)/1000
    let prefix = n>=3600 || precise ? String(format:"%02d:",n/3600) : ""
    return prefix+String(format:"%02d:%02d",n/60%60,n%60)+(precise ? String(format:".%03d",max(0,ms)%1000) : "")
}

func ask(_ title:String,_ message:String,_ action:String)->Bool {
    let alert=NSAlert()
    alert.messageText=title
    alert.informativeText=message
    alert.addButton(withTitle:"Cancel")
    alert.addButton(withTitle:action)
    return alert.runModal() == .alertSecondButtonReturn
}

@MainActor
final class Workspace:ObservableObject {
    let assets:Preferences
    let transport=Transport(),audition=Transport()
    @Published var page="models"
    @Published var items:[Recording]=[]
    @Published var models:Models?
    @Published var voice=""
    @Published var writer=""
    @Published var episode:Episode?
    @Published var recent:Episode?
    @Published var editing=false
    @Published var title=""
    @Published var notes=""
    @Published var day=""
    @Published var start=0
    @Published var end=0
    @Published var intro=false
    @Published var outro=false
    @Published var captions:[Cue]=[]
    @Published var proposed:[Int]=[]
    @Published var transcript=""
    @Published var peaks:[UInt8]=[]
    @Published var message=""
    @Published var notice=""
    @Published var link=""
    @Published var working=false
    @Published var stage="Checking installed models…"
    @Published var canStop=false
    @Published var inspector=true
    @Published var tab="Files"
    @Published var find=""
    @Published var focus: String=""
    @Published var approval=false
    @Published var commandSearch=false
    @Published var preview=""
    @Published var artwork:NSImage?
    @Published var recentArtwork:NSImage?
    var setupTask:Task<Void,Never>?
    var task:Task<Void,Never>?
    var detailTask:Task<Void,Never>?
    var settings:()->Void = {}
    var refreshTools:()->Void = {}
    var returnPage="home"
    var viewBeforeModels="home"
    var requestedStop=false
    var panelWidth:CGFloat=1000
    var wantsInspector=true
    // Browsing available models must not take the current workspace offline.
    @Published private(set) var activeModels:Models?
    @Published private var applyingModels=false
    var ready:Bool { activeModels != nil && !applyingModels }
    var viewing:Bool { episode != nil && page == episode?.id }
    var selected:Episode? { viewing ? episode : recent }
    var canNavigate:Bool { !working && ready && !assets.pending && !approval }
    var dirty:Bool {
        guard let d=episode, !d.locked else { return false }
        return title != d.title || notes != d.description || day != d.day
    }
    var trimDirty:Bool {
        guard editing,let d=episode else {return false}
        return start != d.start || end != d.end || intro != d.intro || outro != d.outro
    }
    init(_ media:Preferences) {
        assets=media
        transport.onPlay = { [weak self] in self?.assets.stop(); self?.stopPreview() }
        audition.onPlay = { [weak self] in self?.assets.stop(); self?.transport.pause() }
        media.notify = { [weak self] key in
            guard let self, self.editing else {return}
            if key=="intro" { self.intro=self.assets.items[key]?.enabled==true }
            if key=="outro" { self.outro=self.assets.items[key]?.enabled==true }
        }
    }

    func get<T: Decodable>(_ path:String, _ data:[String:Any]?=nil,file:URL?=nil) async throws ->T {
        let body=try data.map {try JSONSerialization.data(withJSONObject:$0)}
        let result=try await assets.request(path,post:body,file:file)
        return try JSONDecoder().decode(T.self,from:result)
    }

    func setup(_ action:String="setup") {
        setupTask?.cancel()
        applyingModels = action=="download" || action=="pause"
        page="models"; models=nil; message=""; stage="Checking installed models…"; refreshTools()
        setupTask=Task {
            do {
                let data:[String:Any]? = action=="download" ? ["voice":voice,"writer":writer] : action=="setup" ? nil : [:]
                var v:Models=try await get(action,data)
                while !Task.isCancelled {
                    if v.phase=="ready" {
                        if viewBeforeModels=="home" { try await library(); loadTranscript(recent) }
                        if let d=episode { episode=try await get(d.id+"/state") }
                        try Task.checkCancellation()
                        models=v; activeModels=v; applyingModels=false
                        page=viewBeforeModels
                        refreshTools()
                        return
                    }
                    models=v
                    if v.choosing {
                        applyingModels=false
                        voice=v.voice ?? ""; writer=v.writer ?? ""; message=v.message ?? ""
                        refreshTools()
                        return
                    }
                    try await Task.sleep(for:.milliseconds(400))
                    v=try await get("setup")
                }
            } catch {
                if !Task.isCancelled {
                    applyingModels=false; message=error.localizedDescription; refreshTools()
                }
            }
        }
    }

    func library() async throws {
        let rows:[Recording]=try await get("list")
        try Task.checkCancellation()
        items=rows
        if let first=rows.first {
            recent=try await get(first.id+"/state")
            if let recent { recentArtwork=cover(recent) }
        }
        if assets.items.isEmpty {
            do { try await assets.loadMedia() } catch { message=error.localizedDescription }
        }
    }

    func cover(_ d:Episode)->NSImage? {
        guard d.artwork==true else {return nil}
        return NSImage(contentsOf:d.folder.appendingPathComponent("cover.jpg"))
    }

    func back() {
        if page=="models" { navigate(viewBeforeModels); return }
        if page=="assets" { navigate(returnPage); return }
        if editing && episode?.built==true {cancelCut(); return}
        navigate("home")
    }
    func findText() {
        stopPreview()
        inspector=true; tab="Transcript"; focus="find"
    }
    func stopPreview() {audition.clear();preview=""}
    func stop() { assets.stop(); transport.pause(); stopPreview() }
    func discard()->Bool {
        !(dirty || trimDirty) || ask("Discard unsaved changes?","Your saved draft and original audio will stay in the library.","Discard")
    }
    func navigate(_ id:String) {
        guard canNavigate else {return}
        if id==page {
            if id=="home" && panelWidth<=815 {inspector=false}
            return
        }
        if id=="models",let activeModels {
            stop(); viewBeforeModels=page; page=id; message=""
            models=activeModels; voice=activeModels.voice ?? ""; writer=activeModels.writer ?? ""
            refreshTools(); return
        }
        if id != "assets" && id != episode?.id && !discard() {return}
        if page=="models" {
            // A late Check Again response must never pull the user back here.
            setupTask?.cancel()
            message=""
        }
        if id=="assets" {
            let origin=page=="models" ? viewBeforeModels:page
            if origin != "assets" { returnPage=origin }
            stop(); page=id; assets.open("assets"); refreshTools(); return
        }
        if id==episode?.id {
            if !viewing { stop(); page=id; refreshTools() }
            return
        }
        stop(); task?.cancel(); detailTask?.cancel()
        episode=nil; editing=false; find=""; message=""; notice=""; tab="Files"
        transport.clear()
        inspector=panelWidth>815 && wantsInspector
        page=id
        refreshTools()
        if id=="home" {
            if !items.isEmpty { loadTranscript(recent) }
            return
        }
        task=Task {
            do {
                let d:Episode=try await get(id+"/state")
                try Task.checkCancellation()
                if d.busy { run(d.stage) { d } }
                else { display(d) }
            } catch { if !Task.isCancelled { message=error.localizedDescription; page="home"; refreshTools() } }
        }
    }

    func display(_ d:Episode) {
        stop()
        inspector=panelWidth>815 && wantsInspector
        tab="Files"
        episode=d; page=d.id; message=d.error; title=d.title; notes=d.description; day=d.day
        artwork=cover(d)
        start=d.start; end=d.end; intro=d.intro; outro=d.outro
        peaks=d.peaks ?? []; captions=[]; proposed=[]; find=""; transcript=""
        editing = !d.built && d.duration>0
        if editing { loadCut() } else if d.built { loadAudio(d,false); loadTranscript(d) }
        refreshTools()
    }

    func loadTranscript(_ d:Episode?) {
        detailTask?.cancel()
        transcript=""
        guard let d,d.built else {return}
        detailTask=Task {
            do {
                let doc:[String:String]=try await get(d.id+"/transcript")
                if !Task.isCancelled {transcript=doc["text"] ?? ""}
            } catch { if !Task.isCancelled {message=error.localizedDescription} }
        }
    }

    func loadAudio(_ d:Episode,_ source:Bool, play:Bool=false) {
        assets.stop()
        let url=d.folder.appendingPathComponent(source ? d.file : "sermon.mp3")
        transport.load(url, duration:source ? d.duration : d.length ?? 0, autoplay:play)
    }

    func loadCut() {
        guard let d=episode else {return}
        stop(); editing=true; notice=""; preview=""; find=""
        if assets.items["intro"]?.available != true {intro=false}
        if assets.items["outro"]?.available != true {outro=false}
        loadAudio(d,true)
        detailTask?.cancel()
        detailTask=Task {
            do {
                let data=try await assets.request(d.id+"/timeline")
                let obj=try JSONSerialization.jsonObject(with:data) as? [String:Any]
                try Task.checkCancellation()
                let rows=obj?["rows"] as? [[Any]] ?? []
                var cues=[Cue]()
                for row in rows {
                    guard row.count==3,let start=row[0] as? Int,let finish=row[1] as? Int,let text=row[2] as? String else { continue }
                    cues.append(Cue(id:cues.count,start:start,finish:finish,text:text))
                }
                captions=cues
                if let found=obj?["suggested"] as? [Any],found.count>=2,let a=found[0] as? Int,let b=found[1] as? Int,b>a {proposed=[a,b]}
                let wave=try await assets.request(d.id+"/wave")
                if !Task.isCancelled { peaks=Array(wave) }
            } catch { if !Task.isCancelled {message=error.localizedDescription} }
        }
        tab="Transcript"; inspector=panelWidth>815 && wantsInspector
        transport.seek(start)
        refreshTools()
    }
    func cancelCut() {
        guard let d=episode,d.built else {return}
        guard !trimDirty || ask("Discard trim changes?","Your saved audio will stay intact.","Discard") else { return }
        stop(); editing=false; tab="Files"; preview=""; loadAudio(d,false); loadTranscript(d); refreshTools()
    }
    func setCut(_ a:Int,_ b:Int) {
        guard let d=episode else {return}
        start=a; end=b; transport.resetZoom(); transport.seek(a)
        if a==d.start && b==d.end { intro=d.intro && assets.items["intro"]?.available==true; outro=d.outro && assets.items["outro"]?.available==true }
    }
    func trim(_ value:Int, isEnd:Bool) {
        guard let d=episode else {return}
        let other=isEnd ? start : (end==0 ? d.duration : end)
        let result=Int(sermon_trim(Int32(value),Int32(other),Int32(d.duration),isEnd ? 1:0))
        guard result>=0 else {return}
        if isEnd { end=result } else { start=result; if end==0 {end=d.duration} }
        transport.seek(result)
    }

    func run(_ label:String,_ work:@escaping () async throws ->Episode) {
        stop(); detailTask?.cancel(); task?.cancel()
        requestedStop=false; canStop=false
        working=true; stage=label; message=""; notice=""; refreshTools()
        task=Task {
            defer { working=false; canStop=false; refreshTools() }
            do {
                let d=try await work()
                try await watch(d)
            } catch {
                if requestedStop { page="home"; message="" }
                else { message=error.localizedDescription }
            }
        }
    }

    func watch(_ first:Episode) async throws {
        var d=first
        var sentStop=false
        while d.busy {
            stage=requestedStop ? "Stopping…" : d.stage
            canStop=d.canStop && !requestedStop
            if requestedStop && d.canStop && !sentStop {
                sentStop=true
                d=try await get(d.id+"/stop",[:])
                if !d.busy {break}
            }
            try await Task.sleep(for:.milliseconds(500))
            d=try await get(d.id+"/state")
        }
        try Task.checkCancellation()
        try await library()
        if requestedStop {
            episode=nil; editing=false; page="home"; message=""; loadTranscript(recent)
        } else {
            link=""
            display(d)
        }
    }

    func openFile() {
        guard canNavigate else {return}
        let panel=NSOpenPanel()
        panel.allowedContentTypes=["mp3","m4a","wav","flac"].compactMap{UTType(filenameExtension:$0)}
        if let window=NSApp.keyWindow {
            panel.beginSheetModal(for:window) { [weak self] result in
                if result == .OK, let file=panel.url {self?.ingest(file)}
            }
        }
    }
    func ingest(_ url:URL) {
        guard canNavigate,url.isFileURL,discard() else {return}
        guard ["mp3","wav","flac","m4a"].contains(url.pathExtension.lowercased()) else {
            message="Choose an MP3, WAV, FLAC or M4A recording.";return
        }
        if page=="models" { setupTask?.cancel(); models=activeModels }
        run("Importing "+url.lastPathComponent) { [self] in
            let access=url.startAccessingSecurityScopedResource()
            defer { if access { url.stopAccessingSecurityScopedResource() } }
            return try await get("import",file:url)
        }
    }
    func youtube() {
        let url=link.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !url.isEmpty, canNavigate, page=="home" else {return}
        run("Opening YouTube recording") { [self] in try await get("youtube",["url":url]) }
    }
    func act(_ action:String, confirmation:String="") {
        guard let d=episode, !working else {return}
        var data:[String:Any]=["rev":d.rev]
        switch action {
        case "edit":
            guard end-start>=60000 else {message="Select at least one minute of audio.";return}
            if d.built && !ask("Rebuild this episode?","This replaces the saved audio, title and notes using the new cut.","Rebuild"){return}
            data.merge(["start":start,"end":end,"intro":intro,"outro":outro]){$1}
        case "draft":
            if (!notes.isEmpty || !title.isEmpty) && !ask("Regenerate the title and notes?","This replaces the current text using the saved transcript. The audio stays the same.","Regenerate"){return}
        case "publish":
            guard approval && confirmation=="PUBLISH" && !dirty && !d.locked else {return}
            approval=false; data["confirm"]="PUBLISH"
        default:break
        }
        run(["draft":"Writing episode notes","verify":"Checking the public feed","publish":"Preparing for Castos","scan":"Reading the recording"][action] ?? "Preparing the cut") { [self] in
            if action=="draft" && dirty { let saved=try await saveText(d);data["rev"]=saved.rev }
            return try await get(d.id+"/"+action,data)
        }
    }
    func saveText(_ d:Episode) async throws ->Episode {
        let result:Episode=try await get(d.id+"/save",["rev":d.rev,"title":title,"description":notes,"day":day])
        episode=result
        return result
    }
    func save(review:Bool=false) {
        guard canNavigate,let d=episode,!d.locked,!editing else {return}
        guard notes.count<=4000,title.count<=240 else { message="Keep the title under 241 characters and the description under 4,001."; return }
        if review && (day.isEmpty || title.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty || notes.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty) {
            message="Enter a title, service date and description before publishing.";return
        }
        if review && assets.feed.isEmpty {
            message="Choose Connect Castos in the Sermon Studio menu to select your podcast. You can save drafts without connecting."
            return
        }
        if review {stop()}
        working=true; stage="Saving"; message="";refreshTools()
        task=Task {
            defer { working=false; refreshTools() }
            do {
                let saved=try await saveText(d)
                title=saved.title; notes=saved.description; notice="Saved"
                try await library()
                approval=review
            } catch {message=error.localizedDescription}
        }
    }

    func reveal(_ d:Episode) { NSWorkspace.shared.open(d.folder) }
}
