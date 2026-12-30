import AppKit

// The icon the app comes with: a church window over an evening sky set in pixels.
// app/badge.blood draws the same picture inside the app, and the others someone can choose.
//
// It is written twice. Studio.icon fills its whole square, and macOS 26 and later cut the shape.
// Studio.iconset has the shape and margin drawn in, for earlier systems. A later system would
// set that one on a gray plate.
let iconset=URL(fileURLWithPath:"build/Studio.iconset"),icon=URL(fileURLWithPath:"build/Studio.icon")
let assets=icon.appendingPathComponent("Assets")
for folder in [iconset,assets] { try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true) }
let cells=52,sky=[0x15132E,0x2B2A78,0x5B3CC0,0xA948CC,0xF07FC6,0xFFC08A],page=0xFFF6EA

func color(_ hex:Int)->NSColor {
    NSColor(srgbRed:CGFloat(hex>>16&255)/255,green:CGFloat(hex>>8&255)/255,blue:CGFloat(hex&255)/255,alpha:1)
}
/// The place of a cell in an 8 by 8 ordered dither, between 0 and 1.
func threshold(_ x:Int,_ y:Int)->Double {
    var n=0
    for i in 0..<3 { let p=x>>i&1,q=y>>i&1; n=n*4+(p^q)*2+q }
    return (Double(n)+0.5)/64
}
/// Inside a pointed arch `w` to each side of the middle, from `top` to `foot`.
func arched(_ x:Double,_ y:Double,_ w:Double,_ top:Double,_ foot:Double)->Bool {
    let spring=24.0
    if y>=foot { return false }
    if y>=spring { return x<w }
    let r=(w*w+(spring-top)*(spring-top))/(2*w)
    return hypot(x+r-w,y-spring)<r
}
func shade(_ column:Int,_ row:Int)->Int {
    let x=abs(Double(column)-25.5),y=Double(row)+0.5
    func step(_ at:Double)->Int { sky[Int(min(max(at+(threshold(column,row)-0.5)*0.9+0.5,0),5))] }
    if arched(x,y,14,6,45) {
        if !arched(x,y,11,10.5,42)||x<1.5||(y>=25&&y<28) { return page }
        // The light inside runs the other way, brightest at the top.
        return step(5.4-(y-10)*0.081)
    }
    return step(pow(y/Double(cells),1.15)*5.3)
}

/// The picture on a canvas 1024 units wide, `inset` from each edge, as a PNG `pixels` wide.
func picture(_ pixels:Int,inset:CGFloat,radius:CGFloat)->Data {
    let rep=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:pixels,pixelsHigh:pixels,
        bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,
        bytesPerRow:0,bitsPerPixel:0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current=NSGraphicsContext(bitmapImageRep:rep)!
    NSGraphicsContext.current!.cgContext.scaleBy(x:CGFloat(pixels)/1024,y:CGFloat(pixels)/1024)
    let side=1024-2*inset,cell=side/CGFloat(cells)
    NSBezierPath(roundedRect:NSRect(x:inset,y:inset,width:side,height:side),xRadius:radius,yRadius:radius).addClip()
    for y in 0..<cells {
        for x in 0..<cells {
            color(shade(x,y)).setFill()
            // A little overlap, so no seams show between cells.
            NSRect(x:inset+CGFloat(x)*cell,y:1024-inset-CGFloat(y+1)*cell,width:cell+1,height:cell+1).fill()
        }
    }
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using:.png,properties:[:])!
}

for size in [16,32,128,256,512] {
    for (scale,suffix) in [(1,""),(2,"@2x")] {
        try picture(size*scale,inset:100,radius:188)
            .write(to:iconset.appendingPathComponent("icon_\(size)x\(size)\(suffix).png"))
    }
}
try picture(1024,inset:0,radius:0).write(to:assets.appendingPathComponent("Picture.png"))
try Data("""
{
  "fill": {"solid": "srgb:0.08235,0.07451,0.18039,1.00000"},
  "groups": [{
    "layers": [{"image-name": "Picture.png", "name": "Picture", "glass": false}],
    "shadow": {"kind": "none", "opacity": 0.5},
    "specular": false,
    "translucency": {"enabled": false, "value": 0.5}
  }],
  "supported-platforms": {"squares": ["macOS"]}
}
""".utf8).write(to:icon.appendingPathComponent("icon.json"))
