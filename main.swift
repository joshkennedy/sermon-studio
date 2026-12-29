import Cocoa
import SwiftUI
import UniformTypeIdentifiers
import Security

@MainActor
final class Studio:NSObject,NSToolbarDelegate,NSApplicationDelegate,NSWindowDelegate,NSMenuItemValidation {
    let worker = Process()
    let pipe = Pipe()
    let output = Pipe()
    var window: NSWindow!
    var root: URL!
    lazy var ws=Workspace(prefs)
    let prefs = Preferences()
    let notePrefs = Preferences()
    var settingsWindow:NSWindow?
    let split = NSSplitViewController()
    let actions = ["search":("Quick Actions (⌘K)","magnifyingglass"), "open":("Open Recording…","folder.badge.plus"), "reveal":("Show in Finder","folder"),
                   "files":("Show or Hide Files","sidebar.right"), "back":("Back to Recordings","chevron.backward")]

    func toolbarDefaultItemIdentifiers(_ toolbar:NSToolbar) -> [NSToolbarItem.Identifier] {
        [.toggleSidebar, .sidebarTrackingSeparator, .init("back"), .flexibleSpace,
         .init("search"), .init("open"), .init("reveal"), .init("files")]
    }
    func toolbarAllowedItemIdentifiers(_ toolbar:NSToolbar) -> [NSToolbarItem.Identifier] {
        toolbarDefaultItemIdentifiers(toolbar)
    }
    func toolbar(_ toolbar:NSToolbar, itemForItemIdentifier id:NSToolbarItem.Identifier,
                 willBeInsertedIntoToolbar flag:Bool) -> NSToolbarItem? {
        guard let (name,symbol) = actions[id.rawValue] else { return nil }
        let item = NSToolbarItem(itemIdentifier:id)
        item.label = name
        item.toolTip = name
        item.image = NSImage(systemSymbolName:symbol,accessibilityDescription:name)
        item.target = self
        item.action = #selector(toolbarCommand(_:))
        item.autovalidates = false
        item.isEnabled = false
        return item
    }

    @objc func toolbarCommand(_ item:NSToolbarItem) { sendCommand(item.itemIdentifier.rawValue) }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let resources = Bundle.main.resourceURL!
        window = NSWindow(contentRect: NSRect(x:0, y:0, width:1060, height:780),
                          styleMask:[.titled,.closable,.resizable,.miniaturizable],
                          backing:.buffered, defer:false)
        let sidebar = NSSplitViewItem(sidebarWithViewController:NSHostingController(rootView:Sidebar(ws:ws)))
        sidebar.minimumThickness = 202
        sidebar.maximumThickness = 320
        sidebar.preferredThicknessFraction = 0.23
        let detail=NSHostingController(rootView:WorkspaceView(ws:ws))
        let workspace = NSSplitViewItem(viewController:detail)
        workspace.minimumThickness = 500
        split.addSplitViewItem(sidebar)
        split.addSplitViewItem(workspace)
        window.contentViewController = split
        window.setContentSize(NSSize(width:1220,height:764))
        window.toolbarStyle = .unifiedCompact
        window.titleVisibility = .visible
        window.titlebarAppearsTransparent = true
        let toolbar = NSToolbar(identifier:"Studio")
        toolbar.delegate = self
        toolbar.allowsUserCustomization = true
        toolbar.autosavesConfiguration = true
        toolbar.displayMode = .iconOnly
        window.toolbar = toolbar
        ws.refreshTools = { [weak self] in self?.updateTools() }
        ws.settings = { [weak self] in self?.showSettings() }
        window.title = "Sermon Studio"
        NSEvent.addLocalMonitorForEvents(matching:.keyDown) { [weak self] event in
            guard let self,self.window.isKeyWindow,self.window.attachedSheet==nil,
                  !(self.window.firstResponder is NSTextView),self.ws.canNavigate,
                  event.modifierFlags.intersection([.option,.command,.control]).isEmpty else {return event}
            if event.keyCode==53 && self.enabled("back") {self.ws.back();return nil}
            if event.keyCode==49 && !self.ws.preview.isEmpty {
                if !event.isARepeat { self.ws.audition.toggle() }
                return nil
            }
            guard self.ws.viewing, self.ws.episode?.duration ?? 0 > 0 else {return event}
            let t=self.ws.transport
            switch event.keyCode {
            case 49: if !event.isARepeat { t.toggle() }
            case 123,124:
                let sign=event.keyCode==123 ? -1:1
                if t.handle != 0 && self.ws.editing {
                    self.ws.trim((t.handle==1 ? self.ws.start:self.ws.end)+sign*100,isEnd:t.handle==2)
                } else {t.seek(t.position+sign*5000)}
            case 34,31:
                guard self.ws.editing else {return event}
                self.ws.trim(t.position,isEnd:event.keyCode==31)
            default:return event
            }
            return nil
        }
        window.collectionBehavior = [.fullScreenPrimary]
        window.delegate = self
        window.minSize = NSSize(width:560,height:500)
        window.isReleasedWhenClosed = false
        split.splitView.setPosition(222, ofDividerAt:0)
        window.center()
        window.setFrameAutosaveName("Studio")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        let bar = NSMenu()
        let app = bar.addItem(withTitle:"Studio", action:nil, keyEquivalent:"")
        app.submenu = NSMenu()
        let settings = app.submenu!.addItem(withTitle:"Settings…",action:#selector(commandSelected(_:)),keyEquivalent:",")
        settings.target = self
        settings.representedObject = "notes"
        app.submenu?.addItem(.separator())
        app.submenu?.addItem(withTitle:"Connect Castos…", action:#selector(connect),keyEquivalent:"").target = self
        app.submenu?.addItem(withTitle:"Disconnect Castos", action:#selector(disconnect),keyEquivalent:"").target = self
        app.submenu?.addItem(.separator())
        app.submenu?.addItem(withTitle:"Hide Sermon Studio", action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.submenu?.addItem(withTitle:"Quit Sermon Studio", action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let file = bar.addItem(withTitle:"File", action:nil, keyEquivalent:"")
        file.submenu = NSMenu(title:"File")
        for (label,key,command) in [("New Episode","n","home"),("Quick Actions…","k","search"),("Open Recording…","o","open"),("Import from YouTube…","l","youtube"),("Bumpers and Artwork…","","assets"),("Save Changes","s","save"),("Back to Recordings","[","back")] {
            let item = file.submenu!.addItem(withTitle:label,action:#selector(commandSelected(_:)),keyEquivalent:key)
            item.target = self
            item.representedObject = command
        }
        file.submenu?.addItem(.separator())
        file.submenu?.addItem(withTitle:"Close Window",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        let edit = bar.addItem(withTitle:"Edit", action:nil, keyEquivalent:"")
        edit.submenu = NSMenu(title:"Edit")
        for (title,key) in [("Undo","z"),("Redo","Z"),("Cut","x"),("Copy","c"),("Paste","v"),("Select All","a")] {
            let name = title == "Select All" ? "selectAll:" : title.lowercased() + ":"
            edit.submenu?.addItem(withTitle:title,action:Selector(name),keyEquivalent:key)
        }
        edit.submenu?.addItem(.separator())
        let find = edit.submenu!.addItem(withTitle:"Find in Transcript…",action:#selector(commandSelected(_:)),keyEquivalent:"f")
        find.target = self
        find.representedObject = "find"
        let view = bar.addItem(withTitle:"View",action:nil,keyEquivalent:"")
        view.submenu = NSMenu(title:"View")
        let toggle = view.submenu!.addItem(withTitle:"Toggle Sidebar",action:#selector(NSSplitViewController.toggleSidebar(_:)),keyEquivalent:"s")
        toggle.target = split
        toggle.keyEquivalentModifierMask = [.command,.control]
        let files = view.submenu!.addItem(withTitle:"Show or Hide Files",action:#selector(commandSelected(_:)),keyEquivalent:"i")
        files.target = self
        files.representedObject = "files"
        files.keyEquivalentModifierMask = [.command,.option]
        view.submenu?.addItem(withTitle:"Customize Toolbar…",action:#selector(NSWindow.runToolbarCustomizationPalette(_:)),keyEquivalent:"")
        let win = bar.addItem(withTitle:"Window", action:nil, keyEquivalent:"")
        win.submenu = NSMenu(title:"Window")
        win.submenu?.addItem(withTitle:"Minimize",action:#selector(NSWindow.performMiniaturize(_:)),keyEquivalent:"m")
        win.submenu?.addItem(withTitle:"Zoom",action:#selector(NSWindow.performZoom(_:)),keyEquivalent:"")
        NSApp.windowsMenu = win.submenu
        NSApp.mainMenu = bar
        worker.currentDirectoryURL = resources
        var env = ProcessInfo.processInfo.environment
#if PACKAGED
        worker.executableURL = resources.appendingPathComponent("Worker/Worker")
        env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
#else
        worker.executableURL = URL(fileURLWithPath:"/usr/bin/python3")
        worker.arguments = ["-E","-s","-B",resources.appendingPathComponent("server.py").path]
        env["PATH"] = NSHomeDirectory()+"/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
#endif
        worker.environment = env
        worker.standardInput = pipe
        worker.standardOutput = output
        worker.terminationHandler = { _ in
            DispatchQueue.main.async {
                if NSApp.isRunning {
                    let alert = NSAlert()
                    alert.messageText = "Sermon Studio stopped"
                    alert.informativeText = "If a previous recording is still processing, let it finish before reopening."
                    alert.runModal()
                    NSApp.terminate(nil)
                }
            }
        }
        DispatchQueue.global().async { [self] in
            let data = output.fileHandleForReading.availableData
            let address = String(decoding:data,as:UTF8.self).trimmingCharacters(in:.whitespacesAndNewlines)
            if let url = URL(string:address), url.host == "127.0.0.1" {
                DispatchQueue.main.async { [self] in
                    root = url
                    prefs.root = url
                    ws.setup()
                }
            }
            while !output.fileHandleForReading.availableData.isEmpty {}
        }
        do {
            try worker.run()
            var query = keychain
            query[kSecReturnData] = true
            var item: CFTypeRef?
            if SecItemCopyMatching(query as CFDictionary, &item) == errSecSuccess,
               let key = item as? Data { sendKey(key) }
        } catch {
            NSAlert(error:error).runModal()
            NSApp.terminate(nil)
        }
    }

    private var keychain: [CFString:Any] {
        [kSecClass:kSecClassGenericPassword, kSecAttrService:(Bundle.main.bundleIdentifier ?? "app.sermonstudio.development")+".castos",
         kSecAttrAccount:"podcast"]
    }

    private func sendKey(_ data:Data) {
        let record = try? JSONDecoder().decode([String:String].self, from:data)
        prefs.feed = record?["feed"] ?? ""
        prefs.confirming = false
        if worker.isRunning { try? pipe.fileHandleForWriting.write(contentsOf:data + Data([10])) }
    }

    private func notice(_ message:String) {
        let alert=NSAlert()
        alert.messageText=message
        alert.runModal()
    }

    @objc private func connect() {
        let alert=NSAlert()
        alert.messageText="Connect Castos"
        alert.informativeText="Enter the podcast ID and public RSS URL from Castos. The API token stays in your login keychain. Anyone using this login can approve publication."
        let id=NSTextField()
        id.placeholderString="Podcast ID"
        let feed=NSTextField()
        feed.placeholderString="https://feeds.castos.com/…"
        feed.stringValue=prefs.feed
        let field=NSSecureTextField()
        field.placeholderString="Castos API token"
        let stack=NSStackView(views:[id,feed,field])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing=8
        stack.frame=NSRect(x:0,y:0,width:350,height:96)
        for input in [id,feed,field] {
            input.widthAnchor.constraint(equalToConstant:350).isActive=true
            input.setAccessibilityLabel(input.placeholderString)
        }
        alert.accessoryView=stack
        alert.window.initialFirstResponder=id
        alert.addButton(withTitle:"Save Connection")
        alert.addButton(withTitle:"Cancel")
        guard alert.runModal() == .alertFirstButtonReturn else {return}
        let token=field.stringValue.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !token.isEmpty else {return}
        guard token.utf8.count <= 512 && token.utf8.allSatisfy({$0 >= 33 && $0 <= 126}) else {
            notice("Check the token for spaces or line breaks.")
            return
        }
        let ident=id.stringValue.trimmingCharacters(in:.whitespacesAndNewlines)
        let rss=feed.stringValue.trimmingCharacters(in:.whitespacesAndNewlines)
        guard ident.range(of:"^[1-9][0-9]{0,15}$",options:.regularExpression) != nil,
              rss.range(of:"^https://feeds\\.castos\\.com/[A-Za-z0-9_-]+$",options:.regularExpression) != nil,
              let data=try? JSONEncoder().encode(["id":ident,"feed":rss,"token":token]) else {
            notice("Use a numeric podcast ID and the public https://feeds.castos.com/ address.")
            return
        }
        let values=[kSecValueData:data] as CFDictionary
        var result=SecItemUpdate(keychain as CFDictionary,values)
        if result == errSecItemNotFound {
            var newItem=keychain
            newItem[kSecValueData]=data
            result=SecItemAdd(newItem as CFDictionary,nil)
        }
        guard result == errSecSuccess else {notice("Could not save the token to Keychain.");return}
        sendKey(data)
        notice("Connection saved. The selected feed will be checked before upload.")
    }

    @objc private func disconnect() {
        let alert=NSAlert()
        alert.messageText="Remove the saved Castos token from your login keychain?"
        alert.addButton(withTitle:"Cancel")
        alert.addButton(withTitle:"Disconnect")
        guard alert.runModal() == .alertSecondButtonReturn else {return}
        let result=SecItemDelete(keychain as CFDictionary)
        guard result == errSecSuccess || result == errSecItemNotFound else {
            notice("Could not remove the token from Keychain.")
            return
        }
        sendKey(Data())
    }

    @objc private func commandSelected(_ sender:NSMenuItem) {
        guard let command = sender.representedObject as? String else { return }
        sendCommand(command)
    }
    private func showSettings() {
        guard let root else {return}
        if let settingsWindow,settingsWindow.isVisible { settingsWindow.makeKeyAndOrderFront(nil); return }
        notePrefs.root = root
        notePrefs.open("notes")
        if settingsWindow == nil {
            let panel = NSWindow(contentRect:NSRect(x:0,y:0,width:566,height:568),
                styleMask:[.titled,.closable],backing:.buffered,defer:false)
            panel.title = "Sermon Studio Settings"
            panel.isReleasedWhenClosed = false
            panel.delegate = self
            panel.contentView = NSHostingView(rootView:PreferencesView(model:notePrefs) { [weak self] in
                self?.settingsWindow?.performClose(nil)
            })
            panel.center()
            settingsWindow = panel
        }
        settingsWindow?.makeKeyAndOrderFront(nil)
    }

    private func mayCloseSettings() -> Bool {
        guard !notePrefs.pending else { return false }
        guard notePrefs.dirty else { return true }
        let alert = NSAlert()
        alert.messageText = "Discard unsaved note preferences?"
        alert.addButton(withTitle:"Keep Editing")
        alert.addButton(withTitle:"Discard")
        guard alert.runModal() == .alertSecondButtonReturn else { return false }
        if let saved = notePrefs.saved { notePrefs.style = saved.values }
        return true
    }

    private func enabled(_ command:String)->Bool {
        if command=="notes" {return root != nil && !ws.approval}
        if command=="save" && settingsWindow?.isKeyWindow==true {
            return notePrefs.dirty && notePrefs.valid && !notePrefs.pending
        }
        guard ws.canNavigate, !ws.commandSearch else {return false}
        switch command {
        case "back": return ws.page != "home"
        case "save": return ws.viewing && ws.dirty && !ws.editing
        case "files","reveal": return (ws.viewing || ws.page=="home") && ws.selected != nil
        case "find": return (ws.viewing || ws.page=="home") && (ws.editing || ws.selected?.built==true)
        case "assets": return ws.page != "assets"
        default:return true
        }
    }
    func validateMenuItem(_ item:NSMenuItem)->Bool {
        if let command=item.representedObject as? String {return enabled(command)}
        return !ws.working && !ws.approval && !prefs.pending && !prefs.confirming
    }
    private func updateTools() {
        window.title = ws.page=="assets" ? "Bumpers and Artwork" : ws.page=="models" ? "Models" :
            ws.viewing ? (ws.editing ? "Edit Recording" : "Episode") : "Sermon Studio"
        for item in window.toolbar?.items ?? [] where actions[item.itemIdentifier.rawValue] != nil {
            item.isEnabled=enabled(item.itemIdentifier.rawValue)
        }
    }
    private func sendCommand(_ command:String) {
        guard enabled(command) else {return}
        if command=="notes" {showSettings();return}
        if command=="save" && settingsWindow?.isKeyWindow==true {notePrefs.saveStyle();return}
        window.makeKeyAndOrderFront(nil)
        switch command {
        case "home","assets": ws.navigate(command)
        case "search": ws.commandSearch=true
        case "open": ws.openFile()
        case "youtube": ws.navigate("home"); if ws.page=="home" {ws.focus="url"}
        case "find": ws.findText()
        case "files": ws.inspector.toggle(); ws.wantsInspector=ws.inspector
        case "save": ws.save()
        case "reveal": if let d=ws.selected {ws.reveal(d)}
        case "back": ws.back()
        default:break
        }
    }
    private var closing=false
    private func allowExit()->Bool {
        if closing {return true}
        guard !prefs.pending,!ws.approval,mayCloseSettings() else {return false}
        if ws.working {
            let alert=NSAlert()
            alert.messageText=ws.canStop ? "Stop processing before closing." : "Wait for this operation to finish."
            alert.runModal()
            return false
        }
        guard ws.discard() else {return false}
        closing=true
        return true
    }
    func windowShouldClose(_ sender:NSWindow)->Bool {
        if sender===settingsWindow {return mayCloseSettings()}
        guard allowExit() else {return false}
        settingsWindow?.close()
        return true
    }
    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply {
        allowExit() ? .terminateNow:.terminateCancel
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) {
        pipe.fileHandleForWriting.closeFile()
    }
}

MainActor.assumeIsolated {
let application = NSApplication.shared
let delegate = Studio()
application.setActivationPolicy(.regular)
application.delegate = delegate
application.run()
}
