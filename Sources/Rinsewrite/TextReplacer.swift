import AppKit
import ApplicationServices
import Carbon.HIToolbox

/// Copies the text you're working on with ⌘C and puts the rinsed version
/// back with ⌘V, then restores whatever was on your clipboard before.
enum TextReplacer {
    /// The tests use one of their own.
    static var pasteboard = NSPasteboard.general

    /// Every item and type on the clipboard, so it can be put back as it was.
    struct ClipboardSnapshot {
        let items: [[NSPasteboard.PasteboardType: Data]]
        let changeCount: Int

        static func take() -> ClipboardSnapshot {
            let changeCount = pasteboard.changeCount
            let items = (pasteboard.pasteboardItems ?? []).map { item in
                var types: [NSPasteboard.PasteboardType: Data] = [:]
                for type in item.types { if let data = item.data(forType: type) { types[type] = data } }
                return types
            }
            return ClipboardSnapshot(items: items, changeCount: changeCount)
        }

        func restore() {
            guard pasteboard.changeCount != changeCount else { return } // nothing was copied
            pasteboard.clearContents()
            let objects: [NSPasteboardItem] = items.map { types in
                let item = NSPasteboardItem()
                for (type, data) in types { item.setData(data, forType: type) }
                return item
            }
            if !objects.isEmpty { pasteboard.writeObjects(objects) }
        }
    }

    /// The app that gets the keys Rinsewrite presses.
    static var frontApp: pid_t? { NSWorkspace.shared.frontmostApplication?.processIdentifier }

    // A private event source, so the shortcut's own held keys (⌥) don't
    // leak into the ⌘C and ⌘V Rinsewrite presses.
    private static let source = CGEventSource(stateID: .privateState)

    private static func pressCommand(_ letter: String, _ usual: Int) {
        let key = keyCode(typing: letter, usually: usual)
        let down = CGEvent(keyboardEventSource: source, virtualKey: key, keyDown: true)
        let up = CGEvent(keyboardEventSource: source, virtualKey: key, keyDown: false)
        down?.flags = .maskCommand
        up?.flags = .maskCommand
        down?.post(tap: .cghidEventTap)
        up?.post(tap: .cghidEventTap)
    }

    /// The key that types `letter` with ⌘ on the keyboard layout in use,
    /// which isn't always where a US keyboard has it: AZERTY has Q in A's
    /// place, and ⌘Q would quit the app in front.
    private static func keyCode(typing letter: String, usually usual: Int) -> CGKeyCode {
        guard let layout = TISCopyCurrentKeyboardLayoutInputSource()?.takeRetainedValue(),
              let property = TISGetInputSourceProperty(layout, kTISPropertyUnicodeKeyLayoutData) else {
            return CGKeyCode(usual)
        }
        let data = Unmanaged<CFData>.fromOpaque(property).takeUnretainedValue() as Data
        return data.withUnsafeBytes { (bytes: UnsafeRawBufferPointer) -> CGKeyCode in
            guard let keys = bytes.baseAddress?.assumingMemoryBound(to: UCKeyboardLayout.self) else {
                return CGKeyCode(usual)
            }
            func types(_ key: Int) -> Bool {
                var deadKeys: UInt32 = 0
                var length = 0
                var characters = [UniChar](repeating: 0, count: 4)
                let status = UCKeyTranslate(keys, UInt16(key), UInt16(kUCKeyActionDown), UInt32(cmdKey >> 8),
                                            UInt32(LMGetKbdType()), OptionBits(kUCKeyTranslateNoDeadKeysMask),
                                            &deadKeys, characters.count, &length, &characters)
                return status == noErr && String(utf16CodeUnits: characters, count: length).lowercased() == letter
            }
            // The usual key first, so a layout that has the letter there keeps it.
            return CGKeyCode(([usual] + Array(0..<128)).first(where: types) ?? usual)
        }
    }

    // MARK: Selection

    /// What the app in front says about the text field in use.
    enum Selection { case text, nothing, unknown, secure }

    static func selection() -> Selection {
        let system = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(system, 0.1) // don't wait for an app that's busy
        guard let focused = attribute(kAXFocusedUIElementAttribute, of: system),
              CFGetTypeID(focused) == AXUIElementGetTypeID() else { return .unknown }
        let field = focused as! AXUIElement
        // A password field doesn't copy, so ⌘A would only leave the password selected.
        if attribute(kAXSubroleAttribute, of: field) as? String == kAXSecureTextFieldSubrole { return .secure }
        guard let value = attribute(kAXSelectedTextRangeAttribute, of: field),
              CFGetTypeID(value) == AXValueGetTypeID() else { return .unknown }
        var range = CFRange()
        guard AXValueGetValue(value as! AXValue, .cfRange, &range) else { return .unknown }
        return selection(length: range.length,
                         role: attribute(kAXRoleAttribute, of: field) as? String,
                         characters: attribute(kAXNumberOfCharactersAttribute, of: field) as? Int)
    }

    /// "Nothing selected" counts only from a text field with text in it. Some
    /// web editors, like Google Docs, keep an empty hidden field focused
    /// whatever is selected in the document.
    static func selection(length: Int, role: String?, characters: Int?) -> Selection {
        if length > 0 { return .text }
        let isField = [kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole].contains(role)
        return isField && (characters ?? 0) > 0 ? .nothing : .unknown
    }

    private static func attribute(_ name: String, of element: AXUIElement) -> CFTypeRef? {
        var value: CFTypeRef?
        return AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success ? value : nil
    }

    // MARK: Copy

    /// Copies the selection. With nothing selected and `wholeField` on, it
    /// presses ⌘A first, so the whole text field gets rinsed. Calls back on
    /// the main queue with the text, or nil if there was nothing to copy.
    static func copy(wholeField: Bool, completion: @escaping (String?, ClipboardSnapshot) -> Void) {
        let snapshot = takeSnapshot()
        selectedAll = false

        func copyOnce(timeout: TimeInterval, then: @escaping (String?) -> Void) {
            let before = pasteboard.changeCount
            pressCommand("c", kVK_ANSI_C)
            wait(upTo: timeout, until: { pasteboard.changeCount != before }) { copied in
                let text = copied ? pasteboard.string(forType: .string) : nil
                then(text.flatMap { $0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? nil : $0 })
            }
        }

        func copyAll(isReported: Bool) {
            pressCommand("a", kVK_ANSI_A)
            selectedAll = true
            // ⌘C too soon after ⌘A copies nothing, so give the app a moment,
            // or less if it says the text is selected.
            wait(upTo: 0.03, until: { isReported && selection() == .text }) { _ in
                copyOnce(timeout: 0.35) { completion($0, snapshot) }
            }
        }

        switch selection() {
        case .text:
            copyOnce(timeout: 0.5) { completion($0, snapshot) }
        case .nothing where wholeField:
            copyAll(isReported: true)
        case .nothing, .secure:
            completion(nil, snapshot)
        case .unknown:
            // Apps update the clipboard within a few tens of milliseconds, so
            // with whole-field rinsing on, a short wait means nothing was selected.
            copyOnce(timeout: wholeField ? 0.15 : 0.35) { text in
                if text == nil, wholeField { copyAll(isReported: false) } else { completion(text, snapshot) }
            }
        }
    }

    /// Whether the last copy selected the whole field itself.
    private static var selectedAll = false

    /// After ⌘A with nothing pasted over it, → puts the cursor at the end;
    /// left selected, the whole field would go with the next key you type.
    static func deselect() {
        guard selectedAll else { return }
        selectedAll = false
        for isDown in [true, false] {
            CGEvent(keyboardEventSource: source, virtualKey: CGKeyCode(kVK_RightArrow), keyDown: isDown)?
                .post(tap: .cghidEventTap)
        }
    }

    /// Checks every few milliseconds, and calls back with whether it came true in time.
    private static func wait(upTo timeout: TimeInterval, until isDone: @escaping () -> Bool,
                             then: @escaping (Bool) -> Void) {
        let deadline = Date().addingTimeInterval(timeout)
        func poll() {
            if isDone() {
                then(true)
            } else if Date() > deadline {
                then(false)
            } else {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.005, execute: poll)
            }
        }
        poll()
    }

    // MARK: Paste

    /// The clipboard from before the last rinse, until it's put back.
    private static var unrestored: (snapshot: ClipboardSnapshot, changeCount: Int, restore: DispatchWorkItem)?

    /// Pastes over the selection that's still active. The clipboard is put
    /// back a little later, once the app has read the text from it.
    static func paste(_ text: String, restoring snapshot: ClipboardSnapshot) {
        pasteboard.clearContents()
        pasteboard.setString(text, forType: .string)
        // Transient, so clipboard managers don't keep it.
        pasteboard.setData(Data(), forType: NSPasteboard.PasteboardType("org.nspasteboard.TransientType"))
        pressCommand("v", kVK_ANSI_V)
        restoreLater(snapshot)
    }

    /// Puts the clipboard back without the wait: quitting before then would
    /// leave the rinsed text on it.
    static func restoreNow() {
        guard let pending = unrestored else { return }
        pending.restore.cancel()
        unrestored = nil
        if pasteboard.changeCount == pending.changeCount { pending.snapshot.restore() }
    }

    static func restoreLater(_ snapshot: ClipboardSnapshot, after delay: TimeInterval = 1) {
        let changeCount = pasteboard.changeCount
        let restore = DispatchWorkItem {
            unrestored = nil
            // Unless you copied something else in the meantime.
            if pasteboard.changeCount == changeCount { snapshot.restore() }
        }
        unrestored = (snapshot, changeCount, restore)
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: restore)
    }

    /// The clipboard as it was before Rinsewrite touched it, also when the
    /// next rinse starts before the last one has put it back.
    static func takeSnapshot() -> ClipboardSnapshot {
        defer { unrestored = nil }
        unrestored?.restore.cancel()
        if let unrestored, unrestored.changeCount == pasteboard.changeCount { return unrestored.snapshot }
        return .take()
    }
}
