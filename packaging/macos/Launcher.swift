import AppKit

final class Launcher: NSObject, NSApplicationDelegate {
    let backend = Process()
    let status = NSTextField(wrappingLabelWithString: "正在準備播放器。首次啟動需連網下載元件，完成後會開啟瀏覽器。")
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 430, height: 100),
                          styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
    let log = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Logs/PetsKTV/launcher.log")
    var quitting = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        let item = menu.addItem(withTitle: "PetsKTV", action: nil, keyEquivalent: "")
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "結束 PetsKTV", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.submenu = appMenu
        NSApp.mainMenu = menu
        window.title = "PetsKTV"
        window.isReleasedWhenClosed = false
        status.frame = NSRect(x: 20, y: 20, width: 390, height: 60)
        window.contentView?.addSubview(status)
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        do {
            guard FileManager.default.isExecutableFile(atPath: "/opt/homebrew/bin/brew") else {
                status.stringValue = "請先從 brew.sh 安裝 Apple Silicon 版 Homebrew，再重新開啟 PetsKTV。"
                return
            }
            try FileManager.default.createDirectory(at: log.deletingLastPathComponent(), withIntermediateDirectories: true)
            try Data().write(to: log)
            let output = try FileHandle(forWritingTo: log)
            backend.standardOutput = output
            backend.standardError = output
            backend.executableURL = Bundle.main.url(forResource: "start", withExtension: "sh")!
            backend.terminationHandler = { process in
                DispatchQueue.main.async {
                    if !self.quitting {
                        self.status.stringValue = "播放器已停止（代碼 \(process.terminationStatus)）。記錄：\(self.log.path)"
                        self.window.makeKeyAndOrderFront(nil)
                    }
                }
            }
            try backend.run()
            try output.close()
            status.stringValue = "首次啟動會下載元件，完成後自動開啟瀏覽器。唱完請按 ⌘Q 結束 PetsKTV。"
        } catch {
            status.stringValue = "無法啟動播放器：\(error.localizedDescription)"
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ notification: Notification) {
        quitting = true
        if backend.isRunning { backend.terminate() }
    }
}

let app = NSApplication.shared
let launcher = Launcher()
app.delegate = launcher
app.setActivationPolicy(.regular)
app.run()
