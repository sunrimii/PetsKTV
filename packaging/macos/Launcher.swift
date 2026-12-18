import AppKit

final class Launcher: NSObject, NSApplicationDelegate {
    let backend = Process()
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

        do {
            try FileManager.default.createDirectory(at: log.deletingLastPathComponent(), withIntermediateDirectories: true)
            try Data().write(to: log)
            let output = try FileHandle(forWritingTo: log)
            backend.standardOutput = output
            backend.standardError = output
            backend.executableURL = Bundle.main.url(forResource: "start", withExtension: "sh")!
            backend.terminationHandler = { process in
                DispatchQueue.main.async {
                    if !self.quitting {
                        if process.terminationStatus != 0 {
                            NSLog("PetsKTV exited with status %d. See %@", process.terminationStatus, self.log.path)
                        }
                        NSApp.terminate(nil)
                    }
                }
            }
            try backend.run()
            try output.close()
        } catch {
            NSLog("PetsKTV startup failed: %@", error.localizedDescription)
            NSApp.terminate(nil)
        }
    }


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
