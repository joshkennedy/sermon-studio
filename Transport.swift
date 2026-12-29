import SwiftUI
import AVFoundation

@MainActor
final class Transport:ObservableObject {
    @Published var position=0
    @Published var duration=0
    @Published var playing=false
    @Published var offset=0
    @Published var zoom=1.0
    @Published var handle=0
    @Published var problem=""
    var onPlay:()->Void = {}
    private var player:AVAudioPlayer?
    private var timer:Timer?
    private var limit:Int?
    var span:Int { min(duration,max(10000,Int(Double(duration)/zoom))) }

    func pause() {
        timer?.invalidate(); timer=nil; limit=nil
        player?.pause(); playing=false
    }
    func clear() {
        pause(); player=nil; position=0; duration=0; problem=""; resetZoom()
    }
    func load(_ url:URL,duration:Int,autoplay:Bool) {
        clear()
        self.duration=duration
        do {
            let audio=try AVAudioPlayer(contentsOf:url)
            player=audio
            if duration==0 {self.duration=Int(audio.duration*1000)}
            if autoplay {toggle()}
        } catch { problem="Couldn’t play \(url.lastPathComponent). Check the file in Finder." }
    }
    func resetZoom() { zoom=1; offset=0; handle=0 }
    func center(_ time:Int) { offset=max(0,min(duration-span,time-span/2)) }
    func magnify(_ amount:Double,around time:Int) {
        zoom=min(max(1,amount),max(1,Double(duration)/10000))
        center(time)
    }
    func seek(_ time:Int) {
        limit=nil
        position=max(0,min(duration,time))
        player?.currentTime=Double(position)/1000
        if position<offset || position>offset+span { center(position) }
    }
    func sample(_ time:Int,until end:Int) {
        pause(); seek(time); toggle(); limit=end
    }
    func toggle() {
        if playing { pause(); return }
        guard let player else {return}
        onPlay()
        if position>=duration-10 {seek(0)}
        if !player.play() {problem="Check your audio output and try again.";return}
        playing=true; problem=""
        let tick=Timer(timeInterval:1/30,repeats:true) { [weak self] _ in
            MainActor.assumeIsolated { self?.update() }
        }
        timer=tick
        RunLoop.main.add(tick,forMode:.common)
    }
    private func update() {
        guard let player,playing else {return}
        if !player.isPlaying { pause(); position=duration; return }
        position=min(duration,Int(player.currentTime*1000))
        if let limit,position>=limit {pause();seek(limit)}
        if position>offset+span {center(position)}
    }
}

extension Color {
    static let ink=Color(nsColor:NSColor(name:nil) { appearance in
        appearance.bestMatch(from:[.darkAqua,.aqua]) == .darkAqua ?
            NSColor(srgbRed:0.40,green:0.83,blue:0.75,alpha:1) :
            NSColor(srgbRed:0.05,green:0.38,blue:0.35,alpha:1)
    })
}

struct Envelope:View,Equatable {
    let data:[UInt8]
    var from:Double=0, to:Double=1
    var left:CGFloat=0, right:CGFloat=1
    var body:some View {
        Canvas { ctx,size in
            guard !data.isEmpty,size.width>1 else {return}
            let n=min(16000,max(1,Int(size.width/3)))
            let lo=min(data.count-1,max(0,Int(Double(data.count)*from)))
            let hi=min(data.count,max(lo+1,Int(Double(data.count)*to)))
            var bars=[UInt8](repeating:0,count:n)
            let ok=data.withUnsafeBufferPointer { src in
                sermon_wave(src.baseAddress!+lo,hi-lo,&bars,n)
            }
            guard ok==1 else {return}
            var inside=Path(),outside=Path()
            // Scale the display to the visible speech, including quiet archival recordings.
            let reference=max(1,CGFloat(bars.sorted()[Int(Double(n-1)*0.85)]))
            let stride=size.width/CGFloat(n)
            for (i,value) in bars.enumerated() {
                let x=(CGFloat(i)+0.5)*stride
                let h=max(1.5,(size.height-2)*min(1,CGFloat(value)/(reference*1.24)))
                let rect=CGRect(x:x-1,y:(size.height-h)/2,width:2,height:h)
                if x>=left*size.width && x<=right*size.width {inside.addRoundedRect(in:rect,cornerSize:CGSize(width:1,height:1))}
                else {outside.addRect(rect)}
            }
            ctx.fill(inside,with:.color(.ink))
            ctx.fill(outside,with:.color(.secondary.opacity(0.5)))
        }.accessibilityHidden(true)
    }
}

struct Wave:View {
    @ObservedObject var t:Transport
    let data:[UInt8]
    var cut:Workspace?
    var overview=false
    @State private var drag:Int?
    @State private var anchor=0
    @State private var hover:CGFloat?
    @FocusState private var focused:Bool
    var body:some View {
        GeometryReader { g in
            let width=max(1,g.size.width)
            let duration=max(t.duration,1)
            let span=overview ? duration : max(t.span,1)
            let base=overview ? 0 : t.offset
            let left=CGFloat((cut?.start ?? 0)-base)/CGFloat(span)
            let right=CGFloat((cut?.end ?? duration)-base)/CGFloat(span)
            let x=width*CGFloat(t.position-base)/CGFloat(span)
            ZStack(alignment:.leading) {
                Rectangle().fill(.primary.opacity(0.04))
                if cut != nil {
                    Rectangle().fill(Color.ink.opacity(0.09))
                        .frame(width:max(0,min(1,right)-max(0,left))*width).offset(x:max(0,left)*width)
                }
                Envelope(data:data,from:Double(base)/Double(duration),to:Double(base+span)/Double(duration),left:left,right:right)
                    .equatable().padding(.vertical,overview ? 2:8)
                if overview {
                    Rectangle().strokeBorder(Color.ink,lineWidth:2)
                        .frame(width:max(3,width*CGFloat(t.span)/CGFloat(duration)))
                        .offset(x:width*CGFloat(t.offset)/CGFloat(duration))
                } else if cut != nil {
                    marker(left*width,1,width)
                    marker(right*width,2,width)
                }
                if let hover {
                    Rectangle().fill(.secondary).frame(width:1).offset(x:hover)
                    if !overview {
                        Text(clock(base+Int(hover/width*CGFloat(span)))).monospacedDigit().font(.caption)
                            .padding(3).background(.regularMaterial,in:RoundedRectangle(cornerRadius:4))
                            .position(x:min(width-36,max(36,hover)),y:13)
                    }
                }
                if x>=0 && x<=width {
                    Rectangle().fill(Color.orange).frame(width:2).offset(x:min(width-2,max(0,x-1)))
                }
            }
            .clipShape(RoundedRectangle(cornerRadius:7))
            .contentShape(Rectangle())
            .onContinuousHover { phase in
                if case let .active(point)=phase {hover=point.x} else {hover=nil}
            }
            .gesture(DragGesture(minimumDistance:0).onChanged { value in
                if drag==nil {
                    focused=true
                    let a=abs(value.startLocation.x-left*width), b=abs(value.startLocation.x-right*width)
                    let role=(!overview && cut != nil && min(a,b)<13) ? (a<=b ? 1:2) : 0
                    drag=role; t.handle=role
                    anchor=(role==1 ? cut?.start : cut?.end) ?? 0
                }
                if let drag,drag != 0,let cut {
                    cut.trim(anchor+Int(value.translation.width/width*CGFloat(span)),isEnd:drag==2)
                } else {
                    let time=base+Int(min(1,max(0,value.location.x/width))*CGFloat(span))
                    t.seek(time)
                    if overview {t.center(time)}
                }
            }.onEnded { _ in drag=nil })
            .focusable().focused($focused)
            .accessibilityElement(children:.ignore)
            .accessibilityLabel(overview ? "Recording overview" : "Audio position")
            .accessibilityValue(clock(t.position))
            .accessibilityAdjustableAction { t.seek(t.position+($0 == .increment ? 5000 : -5000)) }
        }
    }
    @ViewBuilder func marker(_ x:CGFloat,_ role:Int,_ w:CGFloat)->some View {
        if x>=0 && x<=w {
            RoundedRectangle(cornerRadius:4).fill(t.handle==role ? Color.primary:Color.ink)
                .frame(width:10)
                .overlay { Capsule().fill(Color(nsColor:.windowBackgroundColor)).frame(width:2,height:16) }
                .offset(x:max(0,min(w-10,x-5)))
        }
    }
}

struct Player:View {
    @ObservedObject var t:Transport
    let data:[UInt8]
    var cut:Workspace?
    var compact=false
    var body:some View {
        VStack(spacing:10) {
            if !t.problem.isEmpty { Text(t.problem).foregroundStyle(.red) }
            if cut != nil && t.zoom>1 {
                Wave(t:t,data:data,cut:cut,overview:true).frame(height:30)
            }
            if cut != nil {
                GeometryReader { g in
                    let divisions=max(2,Int(g.size.width/108))
                    HStack(spacing:0) {
                        ForEach(0...divisions,id:\.self) { i in
                            if i>0 {Spacer()}
                            Text(clock(t.offset+i*t.span/divisions))
                        }
                    }.font(.caption.monospacedDigit()).foregroundStyle(.secondary)
                }.frame(height:14)
            }
            Wave(t:t,data:data,cut:cut).frame(height:compact ? 45 : cut==nil ? 94:142)
            HStack(spacing:12) {
                Button {t.toggle()} label:{Image(systemName:t.playing ? "pause.fill":"play.fill").frame(width:24,height:26)}
                    .help(t.playing ? "Pause" : "Play").accessibilityLabel(t.playing ? "Pause":"Play")
                if !compact {
                    Button { t.seek(t.position-5000) } label:{Image(systemName:"gobackward.5")}.help("Back 5 seconds")
                    Button { t.seek(t.position+5000) } label:{Image(systemName:"goforward.5")}.help("Forward 5 seconds")
                }
                Text(clock(t.position)).monospacedDigit()
                Text("/ "+clock(t.duration)).monospacedDigit().foregroundStyle(.secondary)
                Spacer()
                if cut != nil {
                    Button {t.magnify(t.zoom/2,around:t.position)} label:{Image(systemName:"minus.magnifyingglass")}.disabled(t.zoom<=1).help("Zoom out")
                    Button("Fit"){t.resetZoom()}.disabled(t.zoom<=1)
                    Button {t.magnify(t.zoom*2,around:t.position)} label:{Image(systemName:"plus.magnifyingglass")}.disabled(t.span<=10000).help("Zoom in")
                }
            }.buttonStyle(.borderless).font(.body)
        }
    }
}

// Keep each cut in view during a drag. Only recenter after the pointer lifts.
struct CutDetail:View {
    @ObservedObject var ws:Workspace
    @ObservedObject var t:Transport
    let end:Bool
    @State private var anchor:Int?
    @FocusState private var focused:Bool
    var body:some View {
        let edge=end ? ws.end:ws.start
        let span=min(20000,t.duration)
        let base=max(0,min(t.duration-span,(anchor ?? edge)-span/2))
        let scale=Double(max(1,t.duration))
        let side=end ? "end":"start"
        let cue=end ? ws.captions.last(where:{$0.start<edge}) : ws.captions.first(where:{$0.finish>edge})
        VStack(alignment:.leading,spacing:7) {
            GeometryReader { geo in
                let w=max(1,geo.size.width)
                let fraction=CGFloat(edge-base)/CGFloat(max(1,span))
                let cursor=CGFloat(t.position-base)/CGFloat(max(1,span))
                ZStack(alignment:.leading) {
                    Rectangle().fill(.primary.opacity(0.035))
                    Rectangle().fill(Color.ink.opacity(0.09))
                        .frame(width:w*(end ? fraction:1-fraction))
                        .offset(x:end ? 0:fraction*w)
                    Envelope(data:ws.peaks,from:Double(base)/scale,to:Double(base+span)/scale,
                             left:end ? 0:fraction,right:end ? fraction:1)
                        .equatable().padding(.vertical,6)
                    RoundedRectangle(cornerRadius:3).fill(Color.ink).frame(width:7)
                        .offset(x:max(0,min(w-7,w*fraction-3.5)))
                    if cursor>=0 && cursor<=1 {
                        Rectangle().fill(Color.orange).frame(width:2).offset(x:max(0,min(w-2,cursor*w-1)))
                    }
                }.clipShape(RoundedRectangle(cornerRadius:7)).contentShape(Rectangle())
                .gesture(DragGesture(minimumDistance:0).onChanged { value in
                    focused=true
                    if anchor==nil {anchor=edge;t.pause()}
                    t.handle=end ? 2:1
                    let time=base+Int(min(1,max(0,value.location.x/w))*CGFloat(span))
                    ws.trim(time,isEnd:end)
                }.onEnded {_ in anchor=nil})
                .focusable().focused($focused)
                .accessibilityElement(children:.ignore)
                .accessibilityLabel("Fine tune "+side).accessibilityValue(clock(edge,precise:true))
                .accessibilityAdjustableAction { ws.trim(edge+($0 == .increment ? 100 : -100),isEnd:end) }
                .help("Click or drag to move the "+side+" within this 20-second view.")
            }.frame(height:58)
            HStack(spacing:14) {
                Text(clock(base)).monospacedDigit()
                if let cue {
                    Text(cue.text).lineLimit(2).multilineTextAlignment(.center).frame(maxWidth:.infinity).help(cue.text)
                } else {Spacer()}
                Text(clock(base+span)).monospacedDigit()
            }.font(.callout).foregroundStyle(.secondary)
        }
    }
}
