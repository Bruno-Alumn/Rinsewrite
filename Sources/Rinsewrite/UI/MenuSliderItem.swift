import AppKit

/// A stepped slider in the menu bar menu, like the volume slider in the
/// system Sound menu. SwiftUI menus can't hold a slider, so it's an AppKit
/// item put under its SwiftUI heading ("Grammar", "Humanize") each time the
/// menu opens.
///
/// Dragging updates the step name beside it right away but saves only when
/// the menu closes: saving publishes a change, and any change while the
/// menu is open makes SwiftUI rebuild the menu, which closes it.
@MainActor
final class MenuSliderItem: NSObject {
    static let grammar = MenuSliderItem(heading: "Grammar", names: Levels.grammar,
                                        get: { AppState.shared.grammar }, set: { AppState.shared.grammar = $0 })
    static let humanize = MenuSliderItem(heading: "Humanize", names: Levels.humanize,
                                         get: { AppState.shared.humanize }, set: { AppState.shared.humanize = $0 })

    let heading: String
    private let names: [String]
    private let get: () -> Double
    private let set: (Double) -> Void
    private let haptic: () -> Void

    private var item = NSMenuItem()
    private var slider = NSSlider()
    private var label = NSTextField(labelWithString: "")
    private var isFresh = false
    private var unsaved: Double?
    private weak var openMenu: NSMenu?

    init(heading: String, names: [String], get: @escaping () -> Double, set: @escaping (Double) -> Void,
         haptic: @escaping () -> Void = { NSHapticFeedbackManager.defaultPerformer.perform(.alignment, performanceTime: .now) }) {
        self.heading = heading
        self.names = names
        self.get = get
        self.set = set
        self.haptic = haptic
    }

    func install() {
        MenuOpening.observe { [weak self] menu in self?.opened(menu) }
        NotificationCenter.default.addObserver(self, selector: #selector(menuClosed(_:)), name: NSMenu.didEndTrackingNotification, object: nil)
    }

    @objc private func menuClosed(_ note: Notification) {
        closed(note.object as? NSMenu)
    }

    private func opened(_ menu: NSMenu) {
        guard menu.items.contains(where: { $0.title == heading && $0 !== item }) else { return }
        guard item.menu !== menu || !isFresh else { return sync() }
        isFresh = true
        item.menu?.removeItem(item)
        // Added a moment after the menu is on screen: a slider already in
        // the menu when it appears draws in its inactive gray.
        openMenu = menu
        perform(#selector(addSlider), with: nil, afterDelay: 0, inModes: [.common, .eventTracking])
    }

    @objc private func addSlider() {
        guard let menu = openMenu, isFresh,
              let index = menu.items.firstIndex(where: { $0.title == heading }) else { return }
        item.menu?.removeItem(item)
        makeItem()
        menu.insertItem(item, at: index + 1)
        sync()
    }

    private func sync() {
        if unsaved == nil { slider.doubleValue = get() }
        label.stringValue = Levels.name(slider.doubleValue, in: names)
        slider.setAccessibilityValueDescription(label.stringValue)
    }

    private func makeItem() {
        slider = NSSlider(value: unsaved ?? get(), minValue: 0, maxValue: 1, target: self, action: #selector(slid(_:)))
        slider.numberOfTickMarks = names.count
        slider.allowsTickMarkValuesOnly = true
        slider.isContinuous = true
        slider.controlSize = .small
        slider.setAccessibilityLabel(heading)
        label = NSTextField(labelWithString: "")
        label.font = .menuFont(ofSize: NSFont.smallSystemFontSize)
        label.textColor = .secondaryLabelColor
        label.alignment = .right
        label.setAccessibilityElement(false)
        // From where the item titles start to where their shortcuts end. The
        // menu widens the view to its own width.
        var start: CGFloat = 18
        if #available(macOS 26, *) { start = 30 }
        let view = NSView(frame: NSRect(x: 0, y: 0, width: 250, height: 28))
        view.autoresizingMask = .width
        label.frame = NSRect(x: 171, y: 7, width: 64, height: 16)
        label.autoresizingMask = .minXMargin
        slider.frame = NSRect(x: start, y: 2, width: 163 - start, height: 24)
        slider.autoresizingMask = .width
        view.addSubview(slider)
        view.addSubview(label)
        item = NSMenuItem()
        item.view = view
    }

    /// Builds the slider view and syncs its accessibility state without opening an NSMenu.
    func buildControlsForTesting() -> (slider: NSSlider, label: NSTextField) {
        makeItem()
        sync()
        return (slider, label)
    }

    @objc func slid(_ sender: NSSlider) {
        if (unsaved ?? get()) != sender.doubleValue {
            haptic()
        }
        unsaved = sender.doubleValue
        label.stringValue = Levels.name(sender.doubleValue, in: names)
        sender.setAccessibilityValueDescription(label.stringValue)
    }

    func closed(_ menu: NSMenu?) {
        guard let menu, item.menu === menu || openMenu === menu || menu.items.contains(where: { $0.title == heading }) else { return }
        NSObject.cancelPreviousPerformRequests(withTarget: self, selector: #selector(addSlider), object: nil)
        openMenu = nil
        isFresh = false
        guard let value = unsaved else { return }
        unsaved = nil
        if value != get() { set(value) }
    }
}
