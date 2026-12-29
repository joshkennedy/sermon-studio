import SwiftUI

struct Sidebar:View {
    @ObservedObject var ws:Workspace
    @State private var query=""
    var body:some View {
        VStack(spacing:8) {
            TextField("Search recordings",text:$query).textFieldStyle(.roundedBorder)
                .padding(.horizontal,12).padding(.top,8)
            List(selection:Binding<String?>(get:{ws.page},set:{if let key=$0 { ws.navigate(key) }})) {
                Label("New Episode",systemImage:"square.and.pencil").tag("home")
                Label("Bumpers and Artwork",systemImage:"waveform.badge.plus").tag("assets")
#if PACKAGED
                Label("Models",systemImage:"cpu").tag("models")
#endif
                Section("Recordings") {
                    ForEach(ws.items.filter { query.isEmpty || ($0.label+" "+$0.name+" "+$0.day).localizedCaseInsensitiveContains(query) }) { item in
                        VStack(alignment:.leading,spacing:4) {
                            Text(item.label).lineLimit(2).fontWeight(.medium)
                            Text([item.day,item.status].filter{!$0.isEmpty}.joined(separator:" · ")).font(.callout).foregroundStyle(.secondary)
                        }.padding(.vertical,5).tag(item.id)
                            .contextMenu { Button("Open"){ws.navigate(item.id)} }
                    }
                    if !query.isEmpty {Button("Clear Search"){query=""}.buttonStyle(.link)}
                }
            }.listStyle(.sidebar).tint(.ink).disabled(!ws.canNavigate)
            HStack {
                Button {ws.settings()} label:{Label("Settings",systemImage:"gearshape")}.disabled(ws.assets.root==nil)
                Spacer()
                Button("⌘K"){ws.commandSearch=true}.help("Quick Actions").disabled(!ws.canNavigate)
            }.buttonStyle(.borderless).padding(.horizontal,17).padding(.bottom,14)
        }
    }
}

struct WorkspaceView:View {
    @ObservedObject var ws:Workspace
    var body:some View {
        GeometryReader { geo in
            VStack(spacing:0) {
                if !ws.message.isEmpty {
                    HStack {
                        Image(systemName:"exclamationmark.triangle")
                        Text(ws.message).textSelection(.enabled)
                        Spacer()
                        Button("Dismiss"){ws.message=""}
                    }.padding(14).background(.orange.opacity(0.12))
                }
                if ws.working && ws.stage != "Saving" {
                    VStack(spacing:16) {
                        ProgressView()
                        Text(ws.stage).font(.title3.weight(.medium))
                        if ws.canStop { Button("Stop and Go Back"){ws.requestedStop=true;ws.canStop=false;ws.stage="Stopping…"} }
                    }.frame(maxWidth:.infinity,maxHeight:.infinity)
                } else if ws.page=="models" {
                    ModelPicker(ws:ws)
                } else if ws.page=="assets" {
                    PreferencesView(model:ws.assets){ws.back()}
                } else {
                    HStack(spacing:0) {
                        let narrow=geo.size.width<=815
                        let show=ws.inspector && ws.selected != nil && (ws.viewing || ws.page=="home")
                        if !show || !narrow {
                            Group {
                                if ws.page=="home" { Home(ws:ws,assets:ws.assets) }
                                else if ws.viewing,let d=ws.episode {
                                    if ws.editing { CutEditor(ws:ws,d:d) }
                                    else if d.built { Review(ws:ws,d:d,height:geo.size.height) }
                                    else { Button("Scan Recording"){ws.act("scan")} }
                                } else { ProgressView() }
                            }.frame(maxWidth:.infinity,maxHeight:.infinity)
                        }
                        if show,let d=ws.selected {
                            Inspector(ws:ws,d:d,narrow:narrow)
                                .frame(width:narrow ? geo.size.width:min(340,max(274,geo.size.width*0.31)))
                                .background(.quaternary.opacity(0.42))
                        }
                    }.disabled(ws.working)
                }
            }
            .frame(maxWidth:.infinity,maxHeight:.infinity)
            .onChange(of:geo.size.width,initial:true) { _,w in
                if (ws.panelWidth>815) != (w>815) { ws.inspector=w>815 && ws.wantsInspector }
                ws.panelWidth=w
            }
        }
        .onReceive(ws.assets.$pending) { _ in DispatchQueue.main.async { ws.refreshTools(); ws.objectWillChange.send() } }
        .onChange(of:ws.inspector){if !ws.inspector { ws.stopPreview() }}
        .onChange(of:ws.tab){ws.stopPreview()}
        .onChange(of:ws.approval) {ws.refreshTools()}
        .onChange(of:ws.commandSearch) {ws.refreshTools()}
        .sheet(isPresented:$ws.approval) { PublishReview(ws:ws) }
        .sheet(isPresented:$ws.commandSearch) { QuickActions(ws:ws) }
        .tint(.ink)
    }
}

extension Color {
    static let studioPanel = Color(red:0.055,green:0.215,blue:0.20)
}

struct Home:View {
    @ObservedObject var ws:Workspace
    @ObservedObject var assets:Preferences
    @State private var targeted=false
    @FocusState private var linkFocus:Bool
    var body:some View {
        ScrollView {
            VStack(alignment:.leading,spacing:22) {
                Button {ws.openFile()} label:{
                    VStack(spacing:12) {
                        if let cover=assets.cover {
                            Image(nsImage:cover).resizable().scaledToFit().frame(height:86).clipShape(RoundedRectangle(cornerRadius:9))
                        } else {
                            Image(systemName:"waveform").font(.system(size:43,weight:.medium)).foregroundStyle(.white.opacity(0.9)).accessibilityHidden(true)
                        }
                        Text(targeted ? "Release to import":"Drop a service recording here").font(.title2.weight(.semibold))
                        Text("MP3, M4A, WAV or FLAC").foregroundStyle(.white.opacity(0.86))
                        Label("Choose Recording…",systemImage:"folder").fontWeight(.medium).padding(.top,9)
                    }.foregroundStyle(.white).padding(.vertical,32).frame(maxWidth:.infinity)
                        .background(targeted ? Color.ink:Color.studioPanel)
                        .clipShape(RoundedRectangle(cornerRadius:15))
                        .contentShape(Rectangle())
                }.buttonStyle(.plain).help("Open Recording (⌘O)")
                HStack {
                    Image(systemName:"link").foregroundStyle(.secondary)
                    TextField("Paste a YouTube link",text:$ws.link).focused($linkFocus)
                        .textFieldStyle(.plain).onSubmit{ws.youtube()}
                    Button("Import"){ws.youtube()}.disabled(ws.link.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty)
                }.padding(11).background(.primary.opacity(0.045),in:RoundedRectangle(cornerRadius:10))
                if let d=ws.recent {
                    Text(ws.recent?.locked==true ? "Recent episode":"Continue editing").font(.title3.bold()).padding(.top,8)
                    Button {ws.navigate(d.id)} label:{
                        HStack(spacing:14) {
                            if let image=ws.recentArtwork {Image(nsImage:image).resizable().frame(width:52,height:52).clipShape(RoundedRectangle(cornerRadius:7))}
                            VStack(alignment:.leading,spacing:6) {
                                Text(d.title.isEmpty ? d.name:d.title).font(.headline).lineLimit(2)
                                Text([d.day,ws.items.first?.status ?? ""].filter{!$0.isEmpty}.joined(separator:" · ")).foregroundStyle(.secondary)
                            }
                            Spacer()
                            Image(systemName:"chevron.right").foregroundStyle(.secondary)
                        }.padding(.vertical,6).contentShape(Rectangle())
                    }.buttonStyle(.plain)
                }
                if let player=assets.players["intro"], let wave=assets.waves["intro"] {
                    HStack {
                        Text(assets.items["intro"]?.name ?? "Intro").font(.headline)
                        Spacer()
                        Button("Edit Bumpers"){ws.navigate("assets")}.buttonStyle(.link)
                    }.padding(.top,8)
                    ClipWave(model:assets,key:"intro",player:player,samples:wave)
                        .onChange(of:assets.playing){if !assets.playing.isEmpty {ws.transport.pause();ws.stopPreview()} }
                }
            }.frame(maxWidth:710).padding(30).frame(maxWidth:.infinity)
        }.dropDestination(for:URL.self) { urls,_ in
            guard urls.count==1,let url=urls.first,url.isFileURL else {ws.message="Drop one local recording at a time.";return false}
            ws.ingest(url);return true
        } isTargeted:{targeted=$0}
        .onChange(of:ws.focus,initial:true) {_,v in if v=="url" {linkFocus=true;ws.focus=""} }
    }
}

struct ModelPicker:View {
    @ObservedObject var ws:Workspace
    var body:some View {
        ScrollView {
            VStack(alignment:.leading,spacing:20) {
                Text("Transcription and notes").font(.largeTitle.bold())
                if let m=ws.models, m.choosing || m.phase=="ready" {
                    Text(ws.ready ? "Your current models stay active until you apply a new selection." : "Choose how to transcribe each sermon and prepare the episode notes.").foregroundStyle(.secondary)
                    options("Transcription",m.voices ?? [:],$ws.voice)
                    options("Episode notes",m.writers ?? [:],$ws.writer)
                    if m.ollamaStopped==true { Text("Open Ollama and check again to use its models.") }
                    HStack {
                        Button("Check Again"){ws.setup("models")}
                        if ws.ready {Button("Back"){ws.back()}}
                        Spacer()
                        Button([ws.voice,ws.writer].contains("download") ? (m.phase=="paused" ? "Resume Download":"Download and Continue"):"Use Selection"){ws.setup("download")}
                            .buttonStyle(.borderedProminent).disabled(ws.voice.isEmpty || ws.writer.isEmpty)
                    }
                } else if !ws.message.isEmpty {
                    Button("Try Again"){ws.setup(ws.ready ? "models":"setup")}
                } else if let m=ws.models,["speech","notes"].contains(m.phase) {
                    let bytes=(m.phase=="speech" ? m.speech:m.notes) ?? 0
                    let total=(m.phase=="speech" ? m.speechSize:m.notesSize) ?? 1
                    ProgressView(value:bytes,total:max(1,total)) {
                        Text(m.phase=="speech" ? "Downloading transcription model":"Downloading writing model")
                    }
                    Text("\(Int(bytes/1000000)) of \(Int(total/1000000)) MB").monospacedDigit()
                    Button("Pause"){ws.setup("pause")}
                } else { HStack {ProgressView().controlSize(.small);Text(ws.models?.phase=="installing" ? "Installing transcription model…":ws.stage)} }
            }.frame(maxWidth:550).padding(38).frame(maxWidth:.infinity)
        }
    }
    func options(_ label:String,_ values:[String:String],_ binding:Binding<String>)->some View {
        Picker(label,selection:binding) {
            ForEach(values.keys.sorted(),id:\.self) {k in Text(values[k] ?? k).tag(k)}
        }
    }
}

struct CutEditor:View {
    @ObservedObject var ws:Workspace
    let d:Episode
    var body:some View {
        VStack(spacing:0) {
            ScrollView {
                VStack(alignment:.leading,spacing:20) {
                    Text(d.name).font(.title2.bold()).lineLimit(2)
                    HStack {
                        Button("Find Sermon"){if ws.proposed.count==2 {ws.setCut(ws.proposed[0],ws.proposed[1])}}.disabled(ws.proposed.isEmpty)
                        Button("Full Recording"){ws.setCut(0,d.duration)}
                        Spacer()
                        Button("Reset Selection"){ws.setCut(d.start,d.end)}.disabled(!ws.trimDirty)
                    }
                    Player(t:ws.transport,data:ws.peaks,cut:ws)
                    HStack {
                        Text("Sermon").font(.headline)
                        Text(clock(ws.end-ws.start)).monospacedDigit().foregroundStyle(.secondary)
                        Spacer()
                        Text("Drag the handles to trim").foregroundStyle(.secondary)
                    }
                    Text("Click or drag in either close-up to fine-tune the cut.").foregroundStyle(.secondary)
                    VStack(spacing:10) {
                        boundary(false)
                        CutDetail(ws:ws,t:ws.transport,end:false)
                    }
                    VStack(spacing:10) {
                        boundary(true)
                        CutDetail(ws:ws,t:ws.transport,end:true)
                    }
                    HStack(spacing:18) {
                        Toggle("Intro",isOn:$ws.intro).disabled(ws.assets.items["intro"]?.available != true)
                        Toggle("Outro",isOn:$ws.outro).disabled(ws.assets.items["outro"]?.available != true)
                        Spacer()
                        Button("Bumpers and Artwork…"){ws.navigate("assets")}.buttonStyle(.link)
                    }
                }.padding(24)
            }
            HStack {
                Button("Cancel"){ws.back()}
                Spacer()
                Button(d.built ? "Rebuild Episode…":"Build Episode"){ws.act("edit")}
                    .buttonStyle(.borderedProminent).disabled(ws.end-ws.start<60000)
            }.padding(20).background(.bar)
        }
    }
    func boundary(_ end:Bool)->some View {
        let name=end ? "End":"Start"
        let time=end ? ws.end:ws.start
        let t=ws.transport
        return HStack(spacing:10) {
            Text(name).frame(width:33,alignment:.leading)
            Button(clock(time,precise:true)) {t.seek(time);t.handle=end ? 2:1}.monospacedDigit().help("Go to "+name.lowercased())
            Stepper(name,onIncrement:{ws.trim(time+100,isEnd:end)},onDecrement:{ws.trim(time-100,isEnd:end)}).labelsHidden()
            Spacer()
            Button(end ? "Set End (O)":"Set Start (I)"){ws.trim(t.position,isEnd:end)}
            Button { t.seek(time); t.magnify(Double(d.duration)/30000,around:time);t.handle=end ? 2:1 }
                label:{ Image(systemName:"plus.magnifyingglass") }.help("Zoom to "+name.lowercased())
            Button {t.sample(end ? max(ws.start,ws.end-10000):ws.start,until:end ? ws.end:min(ws.end,ws.start+10000))}
                label:{Label("Preview",systemImage:"play.fill")}.help("Preview "+name.lowercased())
                .disabled(ws.end<=ws.start)
        }
    }
}

struct Review:View {
    @ObservedObject var ws:Workspace
    let d:Episode
    let height:CGFloat
    var body:some View {
        VStack(spacing:0) {
            ScrollView {
                VStack(alignment:.leading,spacing:17) {
                    TextField("Episode title",text:$ws.title,axis:.vertical).textFieldStyle(.plain)
                        .font(.system(size:26,weight:.bold)).disabled(d.locked)
                    HStack(spacing:10) {
                        Label("Service date",systemImage:"calendar").foregroundStyle(.secondary)
                        TextField("YYYY-MM-DD",text:$ws.day).frame(width:108).disabled(d.locked)
                        Spacer()
                        if let loud=d.loudness,let peak=d.truePeak {
                            Text(String(format:"%.1f LUFS  ·  %.1f dBTP",loud,peak)).font(.callout.monospacedDigit()).foregroundStyle(.secondary)
                        }
                    }
                    Player(t:ws.transport,data:d.mix)
                    HStack {
                        if d.intro {
                            Button("Intro Transition") {
                                let pos=d.introDelay ?? 0
                                ws.transport.sample(max(0,pos-5000),until:pos+8000)
                            }
                        }
                        Button("Listen to End"){ws.transport.sample(max(0,ws.transport.duration-15000),until:ws.transport.duration)}
                        Spacer()
                        if !d.locked {Button("Adjust the Cut"){ws.loadCut()}}
                    }
                    HStack {
                        Text("Episode notes").font(.title3.bold())
                        Spacer()
                        if !d.manual && !d.locked { Button("Regenerate…"){ws.act("draft")}.buttonStyle(.link) }
                        Button(action:ws.settings){Image(systemName:"slider.horizontal.3")}.help("Note Preferences").buttonStyle(.borderless)
                    }.padding(.top,9)
                    if d.locked { Text(ws.notes).textSelection(.enabled).lineSpacing(4) }
                    else {
                        TextEditor(text:$ws.notes).font(.body).lineSpacing(4).scrollContentBackground(.hidden)
                            .padding(9).frame(minHeight:max(235,height-490)).background(.primary.opacity(0.035),in:RoundedRectangle(cornerRadius:8))
                        Text("\(ws.notes.count) of 4,000 characters").foregroundStyle(ws.notes.count>4000 ? Color.red:Color.secondary)
                    }
                }.padding(25)
            }
            HStack {
                if !d.link.isEmpty {
                    Text("Published").font(.headline);Spacer()
                    if let url=URL(string:d.link),url.scheme=="https" {Link("Open Episode",destination:url)}
                } else if d.pending {
                    Text("Submission pending");Spacer()
                    Button("Check Public Feed"){ws.act("verify")}
                } else {
                    Text(ws.dirty ? "Unsaved changes":ws.notice).foregroundStyle(.secondary)
                    Spacer()
                    Button("Save"){ws.save()}.disabled(!ws.dirty)
                    Button("Review for Castos…"){ws.save(review:true)}.buttonStyle(.borderedProminent)
                }
            }.padding(20).background(.bar)
        }
    }
}

struct Inspector:View {
    @ObservedObject var ws:Workspace
    let d:Episode
    let narrow:Bool
    @FocusState var searching:Bool
    @State private var notesExpanded=false
    @State private var current:Int?
    @State private var follow=true
    func followPosition(_ time:Int,_ reader:ScrollViewProxy) {
        guard ws.editing,ws.find.isEmpty,follow,!ws.captions.isEmpty else {return}
        let previous=ws.captions.last(where:{$0.start<=time})
        var i=previous?.id ?? 0
        if let previous,previous.finish<time,i+1<ws.captions.count,
           ws.captions[i+1].start-time<time-previous.finish { i+=1 }
        guard current != i else {return}
        current=i
        reader.scrollTo(i,anchor:.center)
    }
    var body:some View {
        VStack(alignment:.leading,spacing:16) {
            HStack {
                Picker("Inspector",selection:$ws.tab) {
                    Text("Files").tag("Files")
                    Text("Transcript").tag("Transcript")
                }.pickerStyle(.segmented).labelsHidden()
                if narrow { Button("Done"){ws.inspector=false} }
            }
            if ws.tab=="Transcript" {
                TextField("Search transcript",text:$ws.find).textFieldStyle(.roundedBorder).focused($searching)
                    .onChange(of:ws.focus,initial:true){_,v in if v=="find" {searching=true;ws.focus=""}}
                if ws.viewing && ws.editing && ws.find.isEmpty {
                    Toggle("Follow playhead",isOn:$follow).toggleStyle(.switch).controlSize(.small)
                }
                ScrollViewReader { reader in
                ScrollView {
                    LazyVStack(alignment:.leading,spacing:9) {
                        if ws.editing && ws.viewing {
                            let results=ws.captions.filter{ws.find.isEmpty || $0.text.localizedCaseInsensitiveContains(ws.find)}
                            if results.isEmpty {Text(ws.captions.isEmpty ? "No timed transcript available.":"No matches.").foregroundStyle(.secondary)}
                            ForEach(results){ cue in
                                Button {ws.transport.seek(cue.start);ws.transport.center(cue.start);if narrow {ws.inspector=false}} label:{
                                    VStack(alignment:.leading,spacing:4) {
                                        Text(clock(cue.start)).font(.callout.monospacedDigit().weight(.medium)).foregroundStyle(Color.ink)
                                        Text(cue.text).lineSpacing(3).multilineTextAlignment(.leading)
                                    }.padding(8).frame(maxWidth:.infinity,alignment:.leading)
                                        .background(current==cue.id && follow && ws.find.isEmpty ? Color.ink.opacity(0.13):.clear,in:RoundedRectangle(cornerRadius:8))
                                        .contentShape(Rectangle())
                                }.buttonStyle(.plain).help("Go to "+clock(cue.start)).id(cue.id)
                            }
                        } else if ws.find.isEmpty {
                            Text(ws.transcript.isEmpty ? "No transcript available.":ws.transcript).textSelection(.enabled).lineSpacing(4)
                        } else {
                            let lines=ws.transcript.components(separatedBy:CharacterSet(charactersIn:".?!\n")).filter{$0.localizedCaseInsensitiveContains(ws.find)}
                            Text("\(lines.count) matching passages").foregroundStyle(.secondary)
                            ForEach(lines.indices,id:\.self) {i in Text(lines[i].trimmingCharacters(in:.whitespaces)).textSelection(.enabled)}
                        }
                    }.frame(maxWidth:.infinity,alignment:.leading)
                }
                .onReceive(ws.transport.$position) {time in followPosition(time,reader)}
                .onChange(of:ws.captions.count,initial:true) {current=nil;followPosition(ws.transport.position,reader)}
                .onChange(of:ws.find) {current=nil;followPosition(ws.transport.position,reader)}
                .onChange(of:follow) {current=nil;followPosition(ws.transport.position,reader)}
                }
            } else {
                ScrollView {
                    VStack(alignment:.leading,spacing:19) {
                        if !ws.viewing { Text("Most recent recording").font(.headline) }
                        if let art=ws.viewing ? ws.artwork:ws.recentArtwork {
                            Image(nsImage:art).resizable().scaledToFit().frame(maxWidth:140).clipShape(RoundedRectangle(cornerRadius:8))
                        }
                        if d.built { file(false) }
                        if d.duration>0 { file(true) }
                        if d.built {
                            DisclosureGroup("Episode notes",isExpanded:$notesExpanded){
                                Text(ws.viewing ? ws.notes:d.description).textSelection(.enabled).lineSpacing(3).padding(.top,6)
                            }.font(.body)
                            Button {ws.tab="Transcript"} label:{
                                Label("Transcript · \(ws.transcript.split(whereSeparator:\.isWhitespace).count) words",systemImage:"text.alignleft")
                            }.buttonStyle(.link)
                        }
                    }.frame(maxWidth:.infinity,alignment:.leading)
                }
                Button { ws.reveal(d) } label:{Label("Show in Finder",systemImage:"folder")}.buttonStyle(.borderless)
            }
        }.padding(17)
    }
    func file(_ source:Bool)->some View {
        let key=source ? "service":"episode"
        let data=source ? d.peaks ?? []:d.mix
        let selected=ws.viewing && source==ws.editing
        return VStack(alignment:.leading,spacing:8) {
            Button {
                if selected {ws.transport.toggle()}
                else if ws.preview==key { ws.preview="";ws.stopPreview() }
                else {
                    ws.stop();ws.preview=key
                    ws.audition.load(d.folder.appendingPathComponent(source ? d.file:"sermon.mp3"),duration:source ? d.duration:d.length ?? 0,autoplay:true)
                }
            } label:{
                VStack(alignment:.leading,spacing:7) {
                    HStack {
                        Text(source ? "Full service":"Episode audio").font(.headline)
                        Spacer()
                        Text(clock(source ? d.duration:d.length ?? 0)).monospacedDigit().foregroundStyle(.secondary)
                        Image(systemName:ws.preview==key ? "xmark":selected ? "playpause.fill":"play.fill")
                    }
                    Text(source ? d.name:"sermon.mp3").foregroundStyle(.secondary).lineLimit(2)
                    if ws.preview != key {Envelope(data:data).frame(height:42)}
                }.contentShape(Rectangle())
            }.buttonStyle(.plain)
            if ws.preview==key { Player(t:ws.audition,data:data,compact:true) }
        }
    }
}

struct PublishReview:View {
    @ObservedObject var ws:Workspace
    @State private var confirmation=""
    var body:some View {
        VStack(alignment:.leading,spacing:16) {
            Text("Publish to Castos?").font(.title2.bold())
            Text(ws.assets.feed).foregroundStyle(.secondary).textSelection(.enabled)
            Text(ws.title).font(.headline)
            Text(ws.day+" · "+clock(ws.episode?.length ?? 0))
            ScrollView {Text(ws.notes).lineSpacing(4).frame(maxWidth:.infinity,alignment:.leading)}.frame(height:180)
            Text("This will make the episode public on Castos. Type PUBLISH to confirm.")
            TextField("PUBLISH",text:$confirmation)
            HStack {
                Button("Cancel"){ws.approval=false}.keyboardShortcut(.cancelAction)
                Spacer()
                Button("Publish Episode"){ws.act("publish",confirmation:confirmation)}.disabled(confirmation != "PUBLISH")
            }
        }.padding(24).frame(width:510)
    }
}

struct QuickActions:View {
    @ObservedObject var ws:Workspace
    @State private var query=""
    @State private var selection:String?
    @FocusState private var focused:Bool
    var actions:[(String,String)] {
        var rows=[("open","Open Recording…"),("youtube","Import from YouTube"),("home","New Episode"),("assets","Bumpers and Artwork"),("notes","Note Preferences")]
#if PACKAGED
        rows.append(("models","Models"))
#endif
        if ws.selected?.built==true && (ws.viewing || ws.page=="home") {rows.append(("find","Find in Transcript"))}
        rows += ws.items.map{($0.id,$0.label)}
        return rows.filter{query.isEmpty || $0.1.localizedCaseInsensitiveContains(query)}
    }
    func run(_ key:String) {
        ws.commandSearch=false
        DispatchQueue.main.async {
            switch key {
            case "open":ws.openFile()
            case "notes":ws.settings()
            case "find":ws.findText()
            case "youtube":ws.navigate("home");if ws.page=="home" {ws.focus="url"}
            default:ws.navigate(key)
            }
        }
    }
    var body:some View {
        VStack {
            HStack {
                Image(systemName:"magnifyingglass")
                TextField("Search actions and recordings",text:$query).font(.title3).textFieldStyle(.plain).focused($focused)
                    .onSubmit {if let key=selection ?? actions.first?.0 {run(key)}}
                    .onChange(of:query){selection=actions.first?.0}
                    .onKeyPress(keys:[.upArrow,.downArrow]) { key in
                        guard !actions.isEmpty else {return .handled}
                        let i=actions.firstIndex{$0.0==selection} ?? 0
                        selection=actions[max(0,min(actions.count-1,i+(key.key == .upArrow ? -1:1)))].0
                        return .handled
                    }
                Button("Cancel"){ws.commandSearch=false}.keyboardShortcut(.cancelAction)
            }.padding(13)
            ScrollViewReader {reader in
                ScrollView {
                    if actions.isEmpty {Text("No matching actions or recordings.").foregroundStyle(.secondary)}
                    ForEach(actions,id:\.0) { key,name in
                        Button {run(key)} label:{
                            Text(name).frame(maxWidth:.infinity,alignment:.leading).padding(9).contentShape(Rectangle())
                        }.buttonStyle(.plain).background(selection==key ? Color.ink.opacity(0.13):.clear,in:RoundedRectangle(cornerRadius:7)).id(key)
                    }
                }.onChange(of:selection){ if let selection {reader.scrollTo(selection)} }
            }
        }.padding(10).frame(width:480,height:345).onAppear{focused=true;selection=actions.first?.0}
    }
}
