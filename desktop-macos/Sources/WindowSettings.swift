import AppKit
import Foundation

final class WindowSettings: Codable {
    var x: Double?
    var y: Double?
    var width: Double = 1280
    var height: Double = 840
    var zoomed: Bool = false
    var uncleanShutdown: Bool = false

    static func load(home: URL) -> WindowSettings {
        let file = home.appendingPathComponent("window-settings.json")
        guard let data = try? Data(contentsOf: file),
              let decoded = try? JSONDecoder().decode(WindowSettings.self, from: data) else {
            return WindowSettings()
        }
        decoded.width = max(760, decoded.width)
        decoded.height = max(560, decoded.height)
        return decoded
    }

    func save(home: URL) {
        let file = home.appendingPathComponent("window-settings.json")
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        if let data = try? encoder.encode(self) {
            try? data.write(to: file, options: .atomic)
        }
    }

    func apply(to window: NSWindow) {
        let screens = NSScreen.screens
        let primary = NSScreen.main?.visibleFrame ?? screens.first?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let clampedW = min(max(760, width), max(760, primary.width * 0.96))
        let clampedH = min(max(560, height), max(560, primary.height * 0.94))

        if let sx = x, let sy = y {
            let candidate = NSRect(x: sx, y: sy, width: clampedW, height: clampedH)
            let onScreen = screens.contains { screen in
                let inter = screen.visibleFrame.intersection(candidate)
                return !inter.isNull && inter.width >= 200 && inter.height >= 160
            }
            if onScreen {
                window.setFrame(candidate, display: false)
                if zoomed { window.zoom(nil) }
                return
            }
        }

        let originX = primary.origin.x + (primary.width - clampedW) / 2.0
        let originY = primary.origin.y + (primary.height - clampedH) / 2.0
        window.setFrame(NSRect(x: originX, y: originY, width: clampedW, height: clampedH), display: false)
        if zoomed { window.zoom(nil) }
    }

    func capture(from window: NSWindow) {
        zoomed = window.isZoomed
        if !zoomed {
            let f = window.frame
            x = Double(f.origin.x)
            y = Double(f.origin.y)
            width = max(760, Double(f.size.width))
            height = max(560, Double(f.size.height))
        }
    }
}
