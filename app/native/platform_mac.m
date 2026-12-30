#import <AVFoundation/AVFoundation.h>
#import <AppKit/AppKit.h>
#import <fcntl.h>
#import <objc/runtime.h>
#import <unistd.h>

#include "studio.h"

static int wake_pipe[2] = {-1, -1};
static NSString *dropped;
static BOOL hovering;
static AVAudioPlayer *player;

static void wake(void) {
    if (wake_pipe[1] >= 0) (void)!write(wake_pipe[1], "!", 1);
}

@interface StudioPlatform : NSObject <AVAudioPlayerDelegate>
@end

@implementation StudioPlatform
- (void)audioPlayerDidFinishPlaying:(AVAudioPlayer *)finished successfully:(BOOL)flag {
    (void)finished; (void)flag;
    wake();
}
- (void)observeValueForKeyPath:(NSString *)path ofObject:(id)object
                        change:(NSDictionary *)change context:(void *)context {
    (void)path; (void)object; (void)change; (void)context;
    wake();
}
@end

static StudioPlatform *platform;

int32_t studio_platform_start(void) {
    if (wake_pipe[0] >= 0) return wake_pipe[0];
    if (pipe(wake_pipe) != 0) return -1;
    for (int i = 0; i < 2; i++) {
        fcntl(wake_pipe[i], F_SETFL, O_NONBLOCK);
        fcntl(wake_pipe[i], F_SETFD, FD_CLOEXEC);
    }
    platform = [StudioPlatform new];
    [NSApplication.sharedApplication addObserver:platform forKeyPath:@"effectiveAppearance" options:0 context:NULL];
    return wake_pipe[0];
}

void studio_platform_drain(int32_t fd) {
    char bytes[64];
    while (read(fd, bytes, sizeof bytes) > 0) {}
}

// A dragged file, or a dragged link such as a YouTube address.
static NSString *dragged(id<NSDraggingInfo> info) {
    NSPasteboard *board = info.draggingPasteboard;
    NSArray<NSURL *> *files = [board readObjectsForClasses:@[ NSURL.class ]
                                                   options:@{NSPasteboardURLReadingFileURLsOnlyKey : @YES}];
    if (files.count) return files.firstObject.path;
    NSArray<NSURL *> *links = [board readObjectsForClasses:@[ NSURL.class ] options:nil];
    return links.firstObject.absoluteString;
}

static NSDragOperation drag_entered(id self, SEL cmd, id<NSDraggingInfo> info) {
    (void)self; (void)cmd;
    if (!dragged(info)) return NSDragOperationNone;
    if (!hovering) { hovering = YES; wake(); }
    return NSDragOperationCopy;
}

static void drag_exited(id self, SEL cmd, id<NSDraggingInfo> info) {
    (void)self; (void)cmd; (void)info;
    if (hovering) { hovering = NO; wake(); }
}

static BOOL drag_perform(id self, SEL cmd, id<NSDraggingInfo> info) {
    (void)self; (void)cmd;
    dropped = dragged(info);
    hovering = NO;
    wake();
    return dropped != nil;
}

// A window forwards drag messages to its delegate, so the drop target can be
// added without replacing the view that the ui package draws into.
void studio_drop_attach(void) {
    for (NSWindow *window in NSApp.windows) {
        id delegate = window.delegate;
        if (!delegate || !(window.styleMask & NSWindowStyleMaskTitled)) continue;
        Class kind = object_getClass(delegate);
        if (class_addMethod(kind, @selector(performDragOperation:), (IMP)drag_perform, "c@:@")) {
            class_addMethod(kind, @selector(draggingEntered:), (IMP)drag_entered, "Q@:@");
            class_addMethod(kind, @selector(draggingUpdated:), (IMP)drag_entered, "Q@:@");
            class_addMethod(kind, @selector(draggingExited:), (IMP)drag_exited, "v@:@");
            // The window caches what its delegate responds to.
            window.delegate = nil;
            window.delegate = delegate;
        }
        [window registerForDraggedTypes:@[ NSPasteboardTypeFileURL, NSPasteboardTypeURL ]];
    }
}

int32_t studio_drop_hovering(void) { return hovering; }

int64_t studio_drop_take(uint8_t *out, size_t cap) {
    if (!dropped) return 0;
    NSData *bytes = [dropped dataUsingEncoding:NSUTF8StringEncoding];
    dropped = nil;
    if (bytes.length > cap) return 0;
    memcpy(out, bytes.bytes, bytes.length);
    return (int64_t)bytes.length;
}

int32_t studio_prefers_dark(void) {
    NSAppearanceName match = [NSApplication.sharedApplication.effectiveAppearance
        bestMatchFromAppearancesWithNames:@[ NSAppearanceNameAqua, NSAppearanceNameDarkAqua ]];
    return [match isEqualToString:NSAppearanceNameDarkAqua];
}

int32_t studio_reduces_motion(void) {
    return NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
}

int32_t studio_audio_load(const uint8_t *path, size_t len) {
    [player stop];
    player = nil;
    if (!len) return 0;
    NSString *name = [[NSString alloc] initWithBytes:path length:len encoding:NSUTF8StringEncoding];
    if (!name) return -1;
    player = [[AVAudioPlayer alloc] initWithContentsOfURL:[NSURL fileURLWithPath:name] error:nil];
    player.delegate = platform;
    return player ? 0 : -1;
}

void studio_audio_play(void) { [player play]; }
void studio_audio_pause(void) { [player pause]; }
void studio_audio_seek(int64_t ms) { player.currentTime = (double)ms / 1000.0; }
int64_t studio_audio_position(void) { return (int64_t)(player.currentTime * 1000.0); }
int32_t studio_audio_playing(void) { return player.playing; }

// The outline macOS gives an icon, which an icon set while running has to bring itself.
static NSBezierPath *icon_outline(NSRect box) {
    NSBezierPath *path = [NSBezierPath bezierPath];
    CGFloat r = box.size.width / 2;
    for (int i = 0; i < 720; i++) {
        double t = i * M_PI / 360, c = cos(t), s = sin(t);
        NSPoint at = NSMakePoint(NSMidX(box) + r * copysign(pow(fabs(c), 0.4), c), NSMidY(box) + r * copysign(pow(fabs(s), 0.4), s));
        if (i) [path lineToPoint:at]; else [path moveToPoint:at];
    }
    [path closePath];
    return path;
}

static NSImage *icon_image(const uint8_t *rgba, size_t len) {
    NSInteger cells = (NSInteger)sqrt((double)len / 4);
    if (cells < 1 || (size_t)(cells * cells * 4) != len) return nil;
    NSBitmapImageRep *small = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:cells pixelsHigh:cells
        bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:cells * 4 bitsPerPixel:32];
    NSBitmapImageRep *large = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:NULL pixelsWide:1024 pixelsHigh:1024
        bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:0 bitsPerPixel:0];
    if (!small || !large) return nil;
    memcpy(small.bitmapData, rgba, len);
    NSRect box = NSMakeRect(100, 100, 824, 824);
    [NSGraphicsContext saveGraphicsState];
    NSGraphicsContext.currentContext = [NSGraphicsContext graphicsContextWithBitmapImageRep:large];
    [icon_outline(box) addClip];
    [small drawInRect:box fromRect:NSZeroRect operation:NSCompositingOperationSourceOver fraction:1 respectFlipped:NO
                hints:@{NSImageHintInterpolation : @(NSImageInterpolationNone)}];
    [NSGraphicsContext restoreGraphicsState];
    NSImage *image = [[NSImage alloc] initWithSize:NSMakeSize(1024, 1024)];
    [image addRepresentation:large];
    return image;
}

void studio_icon_show(const uint8_t *rgba, size_t len, int32_t changed) {
    NSImage *image = len ? icon_image(rgba, len) : nil;
    NSString *app = NSBundle.mainBundle.bundleIdentifier ? NSBundle.mainBundle.bundlePath : nil;
    if (app) {
        // The Finder keeps a chosen icon in a file of this name. An update to the app removes it.
        BOOL has = [NSFileManager.defaultManager fileExistsAtPath:[app stringByAppendingPathComponent:@"Icon\r"]];
        // This fails for an app that cannot be written to. The Dock still shows the choice while it runs.
        if (changed || has != (image != nil)) [NSWorkspace.sharedWorkspace setIcon:image forFile:app options:0];
    }
    if (image || changed) NSApp.applicationIconImage = image;
}

int64_t studio_resources(uint8_t *out, size_t cap) {
    if (!NSBundle.mainBundle.bundleIdentifier) return 0;
    NSData *bytes = [NSBundle.mainBundle.resourcePath dataUsingEncoding:NSUTF8StringEncoding];
    if (!bytes || bytes.length > cap) return 0;
    memcpy(out, bytes.bytes, bytes.length);
    return (int64_t)bytes.length;
}
