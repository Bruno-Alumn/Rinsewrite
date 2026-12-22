import AppKit
import SwiftUI

/// The blue of the app icon's mark (#001BC4). Everything else uses system colors.
extension Color {
    static let rinseBlue = Color(red: 0, green: 0.106, blue: 0.769)
}

/// The menu bar icon: the app icon's mark (a round stroke curling up into a
/// tail), drawn as a template image so macOS tints it for light and dark menu
/// bars. While Rinsewrite can't rinse (no access, model loading) it's drawn
/// fainter; during a rinse its body is a ring, and after one that failed the
/// body carries a "!".
enum MenuBarIcon {
    static let ready = make()
    static let waiting = make(alpha: 0.45, label: "Rinsewrite, not ready")
    static let rinsing = make(label: "Rinsewrite, rinsing") { body in
        NSBezierPath(ovalIn: body.insetBy(dx: 2, dy: 2)).fill()
    }
    static let problem = make(label: "Rinsewrite, couldn't rinse") { body in
        NSBezierPath(roundedRect: NSRect(x: body.midX - 0.8, y: body.midY - 0.8, width: 1.6, height: 4.2),
                     xRadius: 0.8, yRadius: 0.8).fill()
        NSBezierPath(ovalIn: NSRect(x: body.midX - 0.9, y: body.midY - 3.5, width: 1.8, height: 1.8)).fill()
    }

    /// `cutout` draws the part of the round body that's left clear.
    private static func make(alpha: CGFloat = 1, label: String = "Rinsewrite",
                             cutout: ((NSRect) -> Void)? = nil) -> NSImage {
        let image = NSImage(size: NSSize(width: 18, height: 18), flipped: false) { _ in
            // One layer, so the body and tail don't add up where they overlap.
            let context = NSGraphicsContext.current?.cgContext
            context?.setAlpha(alpha)
            context?.beginTransparencyLayer(auxiliaryInfo: nil)
            defer { context?.endTransparencyLayer() }
            NSColor.black.set()
            // The round body; its left edge runs on into the tail.
            let body = NSRect(x: 4, y: 0.99, width: 9.86, height: 9.86)
            NSBezierPath(ovalIn: body).fill()
            let tail = NSBezierPath()
            tail.move(to: NSPoint(x: 5.3, y: 5.9))
            tail.curve(to: NSPoint(x: 11.3, y: 15.1),
                       controlPoint1: NSPoint(x: 5.3, y: 10.6),
                       controlPoint2: NSPoint(x: 8.6, y: 13.6))
            tail.lineWidth = 2.6
            tail.lineCapStyle = .round
            tail.stroke()
            if let cutout {
                NSGraphicsContext.current?.compositingOperation = .destinationOut
                cutout(body)
            }
            return true
        }
        image.isTemplate = true
        image.accessibilityDescription = label
        return image
    }
}
