import AppKit

/// Calls back when one of the app's menus opens, and again once its items
/// are in. Since macOS 27, SwiftUI fills a menu bar menu only after it starts
/// tracking, so at that moment the menu is still empty.
@MainActor
final class MenuOpening: NSObject {
    private static let shared = MenuOpening()

    private struct WeakMenu {
        weak var menu: NSMenu?
    }

    private var handlers: [(NSMenu) -> Void] = []
    /// Open menus while tracking; weak so a menu that disappears without
    /// didEndTrackingNotification never wedges `isOpen`.
    private var openMenus: [WeakMenu] = []
    private var pendingNotify: [WeakMenu] = []

    static var isOpen: Bool { shared.openMenus.contains { $0.menu != nil } }

    static func observe(_ handler: @escaping (NSMenu) -> Void) {
        shared.startObserving()
        shared.handlers.append(handler)
    }

    static func startObserving() {
        shared.startObserving()
    }

    private var observing = false

    private func startObserving() {
        guard !observing else { return }
        observing = true
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(began(_:)), name: NSMenu.didBeginTrackingNotification, object: nil)
        center.addObserver(self, selector: #selector(added(_:)), name: NSMenu.didAddItemNotification, object: nil)
        center.addObserver(self, selector: #selector(ended(_:)), name: NSMenu.didEndTrackingNotification, object: nil)
    }

    @objc private func began(_ note: Notification) {
        guard let menu = note.object as? NSMenu else { return }
        openMenus.removeAll { $0.menu == nil }
        if !openMenus.contains(where: { $0.menu === menu }) {
            openMenus.append(WeakMenu(menu: menu))
        }
        notify(menu)
    }

    /// Items arrive one at a time; call back once after each batch.
    @objc private func added(_ note: Notification) {
        guard let menu = note.object as? NSMenu,
              openMenus.contains(where: { $0.menu === menu }) else { return }
        pendingNotify.removeAll { $0.menu == nil }
        if !pendingNotify.contains(where: { $0.menu === menu }) {
            pendingNotify.append(WeakMenu(menu: menu))
        }
        NSObject.cancelPreviousPerformRequests(withTarget: self, selector: #selector(flushNotify), object: nil)
        perform(#selector(flushNotify), with: nil, afterDelay: 0, inModes: [.common, .eventTracking])
    }

    @objc private func ended(_ note: Notification) {
        let ended = note.object as? NSMenu
        openMenus.removeAll { $0.menu == nil || $0.menu === ended }
        pendingNotify.removeAll { $0.menu == nil || $0.menu === ended }
    }

    @objc private func flushNotify() {
        let menus = pendingNotify.compactMap(\.menu)
        pendingNotify.removeAll()
        for menu in menus where openMenus.contains(where: { $0.menu === menu }) {
            notify(menu)
        }
    }

    private func notify(_ menu: NSMenu) {
        for handler in handlers { handler(menu) }
        Self.dimEmptySubmenus(in: menu)
    }

    /// SwiftUI disables a submenu's items but not the item that opens it, so
    /// a submenu with nothing usable looked usable and opened a list of
    /// gray choices. Gray it out too, as a Mac menu would.
    static func dimEmptySubmenus(in menu: NSMenu) {
        for item in menu.items {
            guard let submenu = item.submenu, !submenu.items.isEmpty else { continue }
            let usable = submenu.items.contains { $0.isEnabled && !$0.isSeparatorItem }
            if item.isEnabled != usable { item.isEnabled = usable }
        }
    }
}
