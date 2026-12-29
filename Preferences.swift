import SwiftUI
import AVFoundation
import UniformTypeIdentifiers

struct NoteStyle: Codable, Equatable {
    var length, scripture, guidance: String
}

struct StyleResponse: Decodable {
    let values, defaults: NoteStyle
}

struct MediaItem: Decodable {
    let available, custom, enabled: Bool
    let name, version: String
}

struct StudioError: LocalizedError, Decodable {
    let error: String
    var errorDescription: String? { error }
}

@MainActor
final class Preferences: ObservableObject {
    @Published var page = ""
    @Published var pending = false
    @Published var status = ""
    @Published var problem = ""
    @Published var style = NoteStyle(length:"", scripture:"", guidance:"")
    @Published var saved: StyleResponse?
    @Published var items: [String:MediaItem] = [:]
    @Published var cover: NSImage?
    @Published var approval = ""
    @Published var confirming = false
    @Published var feed = ""
    @Published var waves: [String:[Double]] = [:]
    @Published var playing = ""
    var players: [String:AVAudioPlayer] = [:]
    var root: URL!
    var notify: (String) -> Void = { _ in }
    var dirty: Bool { saved != nil && saved?.values != style }
    var valid: Bool { style.guidance.unicodeScalars.count <= 1200 }

    func request(_ route:String, post:Data? = nil, file:URL? = nil) async throws -> Data {
        var request = URLRequest(url:root.appendingPathComponent(route))
        if post != nil || file != nil {
            request.httpMethod = "POST"
            request.setValue("1",forHTTPHeaderField:"X-Studio")
            request.setValue("http://127.0.0.1:\(root.port!)",forHTTPHeaderField:"Origin")
        }
        request.timeoutInterval = 700
        let response:(Data,URLResponse)
        if let file {
            let size = try file.resourceValues(forKeys:[.fileSizeKey]).fileSize ?? 0
            let cover = route.contains("/cover/")
            if route=="import" && !(1...2147483648).contains(size) { throw StudioError(error:"Choose a recording up to 2 GB.") }
            guard route=="import" || size > 0 && size <= (cover ? 25000000 : 100000000) else {
                throw StudioError(error:cover ? "Choose a JPG or PNG up to 25 MB." : "Choose an audio file up to 100 MB.")
            }
            request.setValue(file.lastPathComponent.addingPercentEncoding(withAllowedCharacters:.alphanumerics),forHTTPHeaderField:"X-Name")
            response = try await URLSession.shared.upload(for:request,fromFile:file)
        } else {
            request.httpBody = post
            response = try await URLSession.shared.data(for:request)
        }
        guard (response.1 as? HTTPURLResponse)?.statusCode == 200 else {
            throw (try? JSONDecoder().decode(StudioError.self,from:response.0)) ?? StudioError(error:"Couldn’t load this file.")
        }
        return response.0
    }

    private func perform(_ task:@escaping () async throws -> Void) {
        guard !pending else { return }
        status = ""; problem = ""; pending = true
        Task {
            defer { pending = false }
            do { try await task() }
            catch { problem = error.localizedDescription }
        }
    }

    func open(_ name:String) {
        stop()
        confirming = false
        page = name
        if name == "notes" {
            perform { [self] in
                let result = try JSONDecoder().decode(StyleResponse.self,from:await request("preferences"))
                style = result.values
                saved = result
            }
        } else {
            perform { [self] in try await loadMedia() }
        }
    }

    func saveStyle() {
        guard dirty && valid && !pending else { return }
        perform { [self] in
            let data = try await request("preferences", post:JSONEncoder().encode(style))
            saved = try JSONDecoder().decode(StyleResponse.self,from:data)
            status = "Saved for future drafts."
        }
    }

    func stop() {
        players[playing]?.pause()
        playing = ""
    }

    func toggle(_ key:String) {
        guard let player = players[key] else { return }
        let pause = player.isPlaying
        stop()
        if !pause {
            if player.currentTime >= player.duration - 0.01 { player.currentTime = 0 }
            if player.play() { playing = key } else { problem = "Couldn’t play this clip." }
        }
    }

    func loadMedia() async throws {
        let result = try JSONDecoder().decode([String:MediaItem].self,from:await request("media"))
        for key in ["intro","outro","cover"] {
            guard let item = result[key] else { continue }
            if items[key]?.version == item.version { continue }
            if key == "cover" {
                cover = nil
                if item.available { cover = NSImage(data:try await request("media/cover")) }
            } else {
                players[key] = nil
                waves[key] = nil
                if item.available {
                    let player = try AVAudioPlayer(data:await request("media/"+key))
                    waves[key] = try JSONDecoder().decode([Double].self,from:await request("media/"+key+"/wave"))
                    players[key] = player
                }
            }
        }
        items = result
    }

    func change(_ key:String, _ action:String, file:URL? = nil) {
        stop()
        confirming = false
        perform { [self] in
            let granted = file?.startAccessingSecurityScopedResource() ?? false
            defer { if granted { file?.stopAccessingSecurityScopedResource() } }
            _ = try await request("media/"+key+"/"+action,post:Data("{}".utf8),file:file)
            try await loadMedia()
            notify(key)
            status = "Saved for new episodes."
        }
    }

    func choose(_ key:String) {
        stop()
        let panel = NSOpenPanel()
        panel.allowedContentTypes = key == "cover" ? [.jpeg,.png] :
            ["mp3","m4a","wav","flac","aiff","aac"].compactMap { UTType(filenameExtension:$0) }
        guard let window = NSApp.keyWindow else { return }
        panel.beginSheetModal(for:window) { [weak self] result in
            if result == .OK, let url = panel.url { self?.change(key,"upload",file:url) }
        }
    }

    func publishCover() {
        guard approval == "UPDATE COVER", let item = items["cover"], item.available else { return }
        stop()
        confirming = false
        perform { [self] in
            status = "Updating the public cover…"
            let body = try JSONEncoder().encode(["confirm":approval,"version":item.version])
            let response = try await request("publishcover",post:body)
            status = try JSONDecoder().decode([String:String].self,from:response)["message"] ?? ""
        }
    }
}

struct ClipWave: View {
    @ObservedObject var model:Preferences
    let key:String
    let player:AVAudioPlayer
    let samples:[Double]
    @State private var position = 0.0
    @State private var hover:CGFloat?
    @State private var dragging = false
    @FocusState private var focused:Bool

    private func clock(_ value:Double) -> String {
        String(format:"%d:%02d",Int(value)/60,Int(value)%60)
    }
    private func seek(_ fraction:Double) {
        position = min(1,max(0,fraction))*player.duration
        player.currentTime = position
    }
    var body: some View {
        let active = model.playing == key
        HStack(spacing:18) {
            Button { model.toggle(key) } label: {
                Image(systemName:active ? "pause.fill" : "play.fill")
                    .font(.system(size:23,weight:.medium)).frame(width:34,height:44)
            }.buttonStyle(.plain).accessibilityLabel((active ? "Pause " : "Play ")+key)
            VStack(spacing:5) {
                GeometryReader { geo in
                    let w = max(1,geo.size.width)
                    Canvas { context,size in
                        let count = max(1,Int(w/3.6))
                        let step = w/CGFloat(count)
                        let progress = w*position/player.duration
                        for i in 0..<count {
                            let start = i*samples.count/count
                            let end = max(start+1,(i+1)*samples.count/count)
                            let peak = samples[start..<end].max() ?? 0
                            let h = max(3,peak*(size.height-5)/100)
                            let x = (CGFloat(i)+0.5)*step
                            let bar = CGRect(x:x-1.1,y:(size.height-h)/2,width:2.2,height:h)
                            context.fill(Path(roundedRect:bar,cornerRadius:1.1),with:.color(x<progress ? Color(red:0.58,green:0.91,blue:0.85) : .white.opacity(0.82)))
                        }
                        let markers:[CGFloat?] = [hover,position>0 ? CGFloat(progress):nil]
                        for x in markers.compactMap({$0}) {
                            context.fill(Path(roundedRect:CGRect(x:x-0.8,y:0,width:1.6,height:size.height),cornerRadius:0.8),with:.color(.white))
                        }
                    }
                    .contentShape(Rectangle())
                    .onContinuousHover { phase in
                        if case .active(let p) = phase { hover = p.x } else { hover = nil }
                    }
                    .gesture(DragGesture(minimumDistance:0).onChanged { value in
                        if !dragging { dragging = true; focused = true; player.pause() }
                        seek(value.location.x/w)
                    }.onEnded { _ in
                        dragging = false
                        if active { player.play() }
                    })
                    .focusable().focused($focused)
                    .onKeyPress(.leftArrow) { seek((position-1)/player.duration); return .handled }
                    .onKeyPress(.rightArrow) { seek((position+1)/player.duration); return .handled }
                    .onKeyPress(.space) { model.toggle(key); return .handled }
                    .accessibilityElement().accessibilityLabel("Seek "+key)
                    .accessibilityValue(clock(position)+" of "+clock(player.duration))
                    .accessibilityAdjustableAction { dir in seek((position + (dir == .increment ? 1 : -1))/player.duration) }
                }.frame(height:51)
                HStack {
                    Text(clock(position))
                    Spacer()
                    Text(clock(player.duration))
                }.font(.caption.monospacedDigit()).foregroundStyle(.white.opacity(0.88))
            }
        }
        .padding(.horizontal,18).padding(.vertical,14)
        .foregroundStyle(.white)
        .background(Color.studioPanel)
        .clipShape(RoundedRectangle(cornerRadius:14,style:.continuous))
        .task(id:active) {
            repeat {
                if !dragging {
                    position = player.currentTime
                    if active && !player.isPlaying { model.stop(); position = 0; return }
                }
                try? await Task.sleep(for:.milliseconds(33))
            } while active && !Task.isCancelled
        }
    }
}

private struct MediaRow: View {
    @ObservedObject var model:Preferences
    let key:String
    @State private var targeted = false
    private var isCover:Bool { key == "cover" }
    private var title:String { isCover ? "Podcast artwork" : key.capitalized }
    var body: some View {
        if let item = model.items[key] {
            VStack(alignment:.leading,spacing:10) {
                HStack(spacing:12) {
                    Text(title).font(.title3.weight(.semibold))
                    Spacer()
                    if !isCover && item.available {
                        Toggle("Use by default",isOn:Binding(get:{item.enabled},set:{model.change(key,$0 ? "enable":"disable")}))
                            .toggleStyle(.switch).controlSize(.small).accessibilityLabel("Use "+key+" by default")
                    }
                    if item.available {
                        Button("Replace…") { model.choose(key) }.accessibilityLabel("Replace "+title)
                    }
                    if item.custom {
                        Menu {
                            Button("Remove "+title,role:.destructive) { model.change(key,"remove") }
                        } label: { Image(systemName:"ellipsis") }
                        .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().accessibilityLabel(title+" options")
                    }
                }
                if isCover {
                    HStack(spacing:20) {
                        Button { model.choose(key) } label: {
                            if let cover = model.cover {
                                Image(nsImage:cover).resizable().scaledToFit()
                            } else {
                                ZStack {
                                    Color.secondary.opacity(0.085)
                                    Image(systemName:"photo.badge.plus").font(.system(size:30)).foregroundStyle(.secondary)
                                }
                            }
                        }.buttonStyle(.plain).frame(width:108,height:108)
                            .clipShape(RoundedRectangle(cornerRadius:12,style:.continuous)).accessibilityLabel("Select cover image")
                        VStack(alignment:.leading,spacing:7) {
                            if item.available { Text(item.name).lineLimit(2).truncationMode(.middle).fontWeight(.medium) }
                            Text("Drop a square JPG or PNG here, 1400 to 3000 pixels per side.").foregroundStyle(.secondary)
                            if item.available {
                                Text("Embedded in new MP3s.").foregroundStyle(.secondary)
                                if !model.confirming && !model.feed.isEmpty {
                                    Button("Update public cover on Castos…") { model.approval = ""; model.confirming = true }
                                        .buttonStyle(.link)
                                }
                            } else {
                                Button("Choose artwork…") { model.choose(key) }
                            }
                        }
                    }
                    if model.confirming {
                        Text("This replaces the cover for \(model.feed). Type UPDATE COVER to confirm.").fixedSize(horizontal:false,vertical:true)
                        HStack {
                            TextField("UPDATE COVER",text:$model.approval)
                            Button("Cancel") { model.confirming = false }
                            Button("Update cover") { model.publishCover() }.disabled(model.approval != "UPDATE COVER")
                        }
                    }
                } else if let player = model.players[key],let wave = model.waves[key], !wave.isEmpty {
                    ClipWave(model:model,key:key,player:player,samples:wave).id(item.version)
                    Text(item.name).lineLimit(1).truncationMode(.middle).foregroundStyle(.secondary).font(.callout)
                } else {
                    Button { model.choose(key) } label: {
                        HStack(spacing:11) {
                            Image(systemName:"waveform.badge.plus").font(.title2)
                            Text("Drop audio here or choose a file…").fontWeight(.medium)
                            Spacer()
                            Text("Up to 2 min").foregroundStyle(.secondary)
                        }.padding(18).background(.quaternary.opacity(0.6),in:RoundedRectangle(cornerRadius:12))
                    }.buttonStyle(.plain).accessibilityLabel("Choose "+title)
                }
            }
            .padding(6)
            .background(targeted ? Color.accentColor.opacity(0.14) : .clear,in:RoundedRectangle(cornerRadius:16))
            .dropDestination(for:URL.self) { urls,_ in
                guard urls.count==1,let file=urls.first,file.isFileURL,!model.pending else { return false }
                model.change(key,"upload",file:file)
                return true
            } isTargeted: { targeted=$0 }
        }
    }
}

struct PreferencesView:View {
    @ObservedObject var model:Preferences
    let back:()->Void

    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:model.page=="notes" ? 15 : 20) {
                HStack {
                    Text(model.page=="notes" ? "Episode notes":"Bumpers and artwork").font(.largeTitle.bold())
                    Spacer()
                    if model.page != "notes" { Button("Done",action:back) }
                }
                if model.page=="notes" {
                    Text("Applies to new drafts and regenerated notes.").foregroundStyle(.secondary)
                    if let saved = model.saved {
                        VStack(alignment:.leading,spacing:9) {
                            HStack { Text("Description length").font(.headline); Spacer()
                            Picker("Description length",selection:$model.style.length) {
                                Text("Brief").tag("brief")
                                Text("Standard").tag("standard")
                                Text("Detailed").tag("detailed")
                            }.pickerStyle(.segmented).labelsHidden().frame(width:265) }
                            Text(["brief":"2 short paragraphs","standard":"4 paragraphs","detailed":"6 paragraphs"][model.style.length] ?? "").foregroundStyle(.secondary)
                        }
                        VStack(alignment:.leading,spacing:9) {
                            HStack { Text("Scripture references").font(.headline); Spacer()
                            Picker("Scripture references",selection:$model.style.scripture) {
                                Text("None").tag("none")
                                Text("Chapters").tag("chapters")
                                Text("Verses").tag("verses")
                            }.pickerStyle(.segmented).labelsHidden().frame(width:265) }
                            Text(["none":"Skip the reference list.","chapters":"List books and chapters mentioned in the sermon.","verses":"Use verse numbers when the transcript confirms them. Otherwise list the chapter."][model.style.scripture] ?? "").foregroundStyle(.secondary)
                        }
                        VStack(alignment:.leading,spacing:9) {
                            HStack {
                                Text("Writing prompt").font(.headline)
                                Spacer()
                                Text("\(model.style.guidance.unicodeScalars.count) / 1,200").font(.callout.monospacedDigit())
                                    .foregroundStyle(model.valid ? Color.secondary : Color.red)
                            }
                            TextEditor(text:$model.style.guidance).font(.body).lineSpacing(4)
                                .scrollContentBackground(.hidden).padding(12).frame(minHeight:166)
                                .background(Color.secondary.opacity(0.085),in:RoundedRectangle(cornerRadius:12))
                                .accessibilityLabel("Writing prompt")
                            Text("Describe the tone, opening or emphasis. Leave blank for a neutral summary.").foregroundStyle(.secondary)
                        }
                        HStack {
                            Button("Restore defaults") { model.style = saved.defaults }.disabled(model.style==saved.defaults)
                            Spacer()
                            Button("Revert") { model.style = saved.values }.disabled(!model.dirty)
                            Button("Save preferences") { model.saveStyle() }.buttonStyle(.borderedProminent).disabled(!model.dirty || !model.valid)
                        }
                    }
                } else {
                    Text("Choose what plays before and after the sermon. Changes apply to new episodes. Rebuild a draft to update its audio or cover.").foregroundStyle(.secondary)
                    ForEach(["intro","outro","cover"],id:\.self) { key in
                        MediaRow(model:model,key:key).padding(.horizontal,-6)
                    }
                }
                HStack {
                    if model.pending { ProgressView().controlSize(.small) }
                    if !model.problem.isEmpty { Text(model.problem).foregroundStyle(.red) }
                    else if !model.valid { Text("Shorten the writing prompt to 1,200 characters.").foregroundStyle(.red) }
                    else if !model.dirty { Text(model.status).foregroundStyle(.secondary) }
                }
            }
            .disabled(model.pending)
            .padding(.horizontal,32).padding(.vertical,model.page=="notes" ? 22 : 30)
            .frame(maxWidth:738,alignment:.leading).frame(maxWidth:.infinity)
        }
        .background(Color(nsColor:.windowBackgroundColor))

    }
}
