import AppKit

// A book drawn from two facing groups of sound levels, at each Finder scale.
let folder=URL(fileURLWithPath:"build/Studio.iconset")
try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
for size in [16,32,128,256,512] {
    for scale in [1,2] {
        let pixels=size*scale
        let rep=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:pixels,pixelsHigh:pixels,
            bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,
            bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current=NSGraphicsContext(bitmapImageRep:rep)!
        NSGraphicsContext.current!.cgContext.scaleBy(x:CGFloat(pixels)/1024,y:CGFloat(pixels)/1024)
        let square=NSBezierPath(roundedRect:NSRect(x:100,y:100,width:824,height:824),xRadius:188,yRadius:188)
        NSGradient(starting:NSColor(srgbRed:0.095,green:0.43,blue:0.38,alpha:1),
                   ending:NSColor(srgbRed:0.028,green:0.17,blue:0.17,alpha:1))!.draw(in:square,angle:-75)
        for direction in [-1.0,1.0] {
            let count=pixels<=32 ? 3:5
            for i in 0..<count {
                let f=Double(i)/Double(count-1)
                let width=count==3 ? 68.0:40.0
                let x=512+direction*(width*0.85+f*(276-width*0.8))
                let y=279+93*f*(2-f)
                let h=350-182*f+166*sin(f*Double.pi)
                NSColor(srgbRed:0.96-0.27*f,green:1,blue:0.98-0.06*f,alpha:1).setFill()
                NSBezierPath(roundedRect:NSRect(x:x-width/2,y:y,width:width,height:h),
                             xRadius:width/2,yRadius:width/2).fill()
            }
        }
        NSGraphicsContext.restoreGraphicsState()
        let suffix=scale==1 ? "":"@2x"
        let name="icon_\(size)x\(size)\(suffix).png"
        try rep.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(name))
    }
}
