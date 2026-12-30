import AppKit

// An open book drawn from two facing groups of sound levels, over an evening sky set in pixels.
// `emblem` in app/sky.blood draws the same picture for the sidebar.
let folder=URL(fileURLWithPath:"build/Studio.iconset")
try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
let cells=52,sky=[0x15132E,0x2B2A78,0x5B3CC0,0xA948CC,0xF07FC6,0xFFC08A],page=0xFFF6EA
/// The four levels of a page, from the spine out: how tall each is and how far it lifts.
let levels:[(tall:Int,lift:Int)]=[(20,0),(27,3),(25,5),(22,6)]

func color(_ hex:Int)->NSColor {
    NSColor(srgbRed:CGFloat(hex>>16&255)/255,green:CGFloat(hex>>8&255)/255,blue:CGFloat(hex&255)/255,alpha:1)
}
/// The place of a cell in an 8 by 8 ordered dither, between 0 and 1.
func threshold(_ x:Int,_ y:Int)->Double {
    var n=0
    for i in 0..<3 { let p=x>>i&1,q=y>>i&1; n=n*4+(p^q)*2+q }
    return (Double(n)+0.5)/64
}
func shade(_ x:Int,_ y:Int)->Int {
    let spine=(x>=26 ? x-26:25-x)-1
    if spine>=0&&spine<20&&spine%5<3 {
        let level=levels[spine/5],foot=39-level.lift
        if y>=foot-level.tall&&y<foot { return page }
    }
    let at=pow((Double(y)+0.5)/Double(cells),1.15)*5.3+(threshold(x,y)-0.5)*0.9+0.5
    return sky[Int(min(max(at,0),5))]
}

for size in [16,32,128,256,512] {
    for scale in [1,2] {
        let pixels=size*scale
        let rep=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:pixels,pixelsHigh:pixels,
            bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,
            bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current=NSGraphicsContext(bitmapImageRep:rep)!
        NSGraphicsContext.current!.cgContext.scaleBy(x:CGFloat(pixels)/1024,y:CGFloat(pixels)/1024)
        NSBezierPath(roundedRect:NSRect(x:100,y:100,width:824,height:824),xRadius:188,yRadius:188).addClip()
        let cell=824/CGFloat(cells)
        for y in 0..<cells {
            for x in 0..<cells {
                color(shade(x,y)).setFill()
                // A little overlap, so no seams show between cells.
                NSRect(x:100+CGFloat(x)*cell,y:924-CGFloat(y+1)*cell,width:cell+1,height:cell+1).fill()
            }
        }
        NSGraphicsContext.restoreGraphicsState()
        let suffix=scale==1 ? "":"@2x"
        let name="icon_\(size)x\(size)\(suffix).png"
        try rep.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(name))
    }
}
