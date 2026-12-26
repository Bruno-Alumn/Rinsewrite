import AppKit
import ApplicationServices
import Carbon.HIToolbox

/// Copies the text you're working on with ⌘C and puts the rinsed version
/// back with ⌘V, then restores whatever was on your clipboard before.
enum TextReplacer {
    /// The tests use one of their own.
    static var pasteboard = NSPasteboard.general { didSet { cached = nil } }
    /// So do these: the tests have no app in front to press keys in.
    static var pressCommand = postCommand
    static var focusedField = systemFocusedField
    static var frontID = { NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? "" }
    static var pressRight = postRight
    static var select = systemSelect
    /// How often a key or a mouse button was pressed since you logged in.
    static var presses = {
        [CGEventType.keyDown, .leftMouseDown, .rightMouseDown, .otherMouseDown]
            .map { CGEventSource.counterForEventType(.combinedSessionState, eventType: $0) }
    }

    /// Every item and type on the clipboard, so it can be put back as it was.
    /// In order: an app lists its best type first, and some apps take the first.
    struct ClipboardSnapshot {
        let items: [[(type: NSPasteboard.PasteboardType, data: Data)]]
        let changeCount: Int

        static func take() -> ClipboardSnapshot {
            let changeCount = pasteboard.changeCount
            let items = (pasteboard.pasteboardItems ?? []).map { item in
                item.types.compactMap { type in item.data(forType: type).map { (type, $0) } }
            }
            return ClipboardSnapshot(items: items, changeCount: changeCount)
        }

        /// False if the app that copied it didn't hand over the data, or was
        /// still writing it: putting this back would empty the clipboard.
        var isWhole: Bool {
            items.isEmpty ? (pasteboard.types ?? []).isEmpty : !items.contains(where: \.isEmpty)
        }

        func restore() {
            guard pasteboard.changeCount != changeCount else { return } // nothing was copied
            pasteboard.clearContents()
            let objects: [NSPasteboardItem] = items.map { types in
                let item = NSPasteboardItem()
                for (type, data) in types { item.setData(data, forType: type) }
                return item
            }
            if !objects.isEmpty, !pasteboard.writeObjects(objects) { rlog.error("couldn't put the clipboard back") }
            // The clipboard now holds this again, so the next rinse needn't read it.
            cached = ClipboardSnapshot(items: items, changeCount: pasteboard.changeCount)
        }
    }

    /// The clipboard as last read, for a few minutes: reading a big picture
    /// or a spreadsheet range again before every rinse can take seconds.
    private static var cached: ClipboardSnapshot? {
        didSet {
            forget?.cancel()
            guard cached != nil else { return }
            let work = DispatchWorkItem { cached = nil }
            forget = work
            DispatchQueue.main.asyncAfter(deadline: .now() + 300, execute: work)
        }
    }
    private static var forget: DispatchWorkItem?
    /// The change count of the clipboard being read.
    private static var reading: Int?
    private static var waiting: ((ClipboardSnapshot?) -> Void)?

    /// The app that gets the keys Rinsewrite presses.
    static var frontApp: pid_t? { NSWorkspace.shared.frontmostApplication?.processIdentifier }

    /// A terminal has no text field to replace: ⌘A selects the whole
    /// scrollback, and ⌘V types at the prompt, where a new line runs a command.
    static var frontIsTerminal: Bool {
        ["com.apple.Terminal", "com.googlecode.iterm2", "net.kovidgoyal.kitty", "org.alacritty",
         "com.github.wez.wezterm", "com.mitchellh.ghostty", "co.zeit.hyper", "dev.warp.Warp-Stable",
         "org.tabby", "com.raphaelamorim.rio", "io.appmakes.otty"]
            .contains(frontID())
            || focusedField().map { attribute("AXDOMClassList", of: $0) as? [String] ?? [] }?
                .contains { $0.hasPrefix("xterm") } == true // the terminal inside VS Code, for one
    }

    /// Whether this was copied from a terminal: its last line is a prompt.
    static func isFromTerminal(_ text: String) -> Bool {
        let last = text.split(whereSeparator: \.isNewline).last { $0.contains { !$0.isWhitespace } } ?? ""
        // Not "➜ buy milk", "ana@acme.com 50 % off" or "note: 5$ each".
        let prompts = [#"\S+@[^\s.]+( (?!\d+ )\S+)? %( |$)"#, #"\S+@\S+ [~/]\S* %( |$)"#, #"\S+@[^\s:]+:\S*[$#]( |$)"#, #"\[\S+@\S+ \S+\][$#]( |$)"#,
                       #"\S+:\S+ [a-z_][\w.-]*[$#]( |$)"#, #"(ba|z)?sh-\d+\.\d+[$#]( |$)"#, #"\S+@\S+ [~/]\S*( \(\S+\))?>( |$)"#,
                       #"[❯➜]\s*$"#, #"➜  (~( |$)|\S+ git:\()"#]
        return last.range(of: #"^\s*("# + prompts.joined(separator: "|") + ")", options: .regularExpression) != nil
    }

    /// Where ⌘A would select every file, or a whole file of code, or a
    /// terminal's scrollback, and the app doesn't say which.
    private static var frontIsNoPlaceForSelectAll: Bool {
        let id = frontID()
        return ["com.apple.finder", "com.apple.dt.Xcode", "com.sublimetext.3", "com.sublimetext.4", "com.microsoft.VSCode", "com.microsoft.VSCodeInsiders", "com.vscodium",
                "com.todesktop.230313mzl4w4u92", "com.exafunction.windsurf", "com.google.antigravity",
                "com.google.android.studio", "dev.zed.Zed", "com.panic.Nova"].contains(id)
            || id.hasPrefix("com.jetbrains.")
    }

    /// Code editors copy the whole line when nothing is selected, and ⌘V would
    /// add the rinsed one to it. VS Code, and what's built on it, says so on
    /// the clipboard. In the others, a line selected to its end looks the same.
    private static func unselectedLine(_ text: String) -> Copied? {
        if let data = pasteboard.data(forType: NSPasteboard.PasteboardType("org.chromium.web-custom-data")),
           let name = "vscode-editor-data".data(using: .utf16LittleEndian), data.range(of: name) != nil,
           let unselected = #""isFromEmptySelection":true"#.data(using: .utf16LittleEndian) {
            return data.range(of: unselected) != nil ? .selectFirst : nil
        }
        let isLine = text.last?.isNewline == true && !text.dropLast().contains(where: \.isNewline)
        return frontIsNoPlaceForSelectAll && isLine ? .oneLine : nil
    }

    // A private event source, so the shortcut's own held keys (⌥) don't
    // leak into the ⌘C and ⌘V Rinsewrite presses.
    private static let source = CGEventSource(stateID: .privateState)

    private static func postCommand(_ letter: String, _ usual: Int) {
        let key = keyCode(typing: letter, usually: usual)
        let down = CGEvent(keyboardEventSource: source, virtualKey: key, keyDown: true)
        let up = CGEvent(keyboardEventSource: source, virtualKey: key, keyDown: false)
        down?.flags = .maskCommand
        up?.flags = .maskCommand
        down?.post(tap: .cghidEventTap)
        up?.post(tap: .cghidEventTap)
    }

    private static func postRight() {
        for isDown in [true, false] {
            CGEvent(keyboardEventSource: source, virtualKey: CGKeyCode(kVK_RightArrow), keyDown: isDown)?
                .post(tap: .cghidEventTap)
        }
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
    /// `list`: files, messages or table cells, where ⌘A selects them all.
    enum Selection { case text, nothing, unknown, secure, list }

    static func selection() -> Selection {
        let selection = focusedField().map(selection(in:)) ?? .unknown
        return selection == .unknown && frontHasSecureInput ? .secure : selection
    }

    /// Apps that don't say what's in use do turn on secure input while that
    /// is a password field. macOS knows which app did; one in the background
    /// may keep it on all day.
    private static var frontHasSecureInput: Bool {
        guard IsSecureEventInputEnabled(), let front = frontApp,
              let session = CGSessionCopyCurrentDictionary() as? [String: Any] else { return false }
        return session["kCGSSessionSecureInputPID"] as? pid_t == front
    }

    private static func systemFocusedField() -> AXUIElement? {
        let system = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(system, 0.1) // don't wait for an app that's busy
        guard let focused = attribute(kAXFocusedUIElementAttribute, of: system),
              CFGetTypeID(focused) == AXUIElementGetTypeID() else { return nil }
        return (focused as! AXUIElement)
    }

    private static func selection(in field: AXUIElement) -> Selection {
        // A password field doesn't copy, so ⌘A would only leave the password selected.
        if attribute(kAXSubroleAttribute, of: field) as? String == kAXSecureTextFieldSubrole { return .secure }
        let role = role(of: field)
        guard let range = selectedRange(in: field) else { return selection(length: 0, role: role, characters: nil) }
        return selection(length: range.length,
                         role: role,
                         characters: attribute(kAXNumberOfCharactersAttribute, of: field) as? Int)
    }

    private static func role(of field: AXUIElement) -> String? {
        attribute(kAXRoleAttribute, of: field) as? String
    }

    private static func selectedRange(in field: AXUIElement) -> (value: AXValue, length: Int)? {
        guard let value = attribute(kAXSelectedTextRangeAttribute, of: field),
              CFGetTypeID(value) == AXValueGetTypeID() else { return nil }
        var range = CFRange()
        guard AXValueGetValue(value as! AXValue, .cfRange, &range) else { return nil }
        return (value as! AXValue, range.length)
    }

    /// "Nothing selected" counts only from a text field with text in it. Some
    /// web editors, like Google Docs, keep an empty hidden field focused
    /// whatever is selected in the document.
    static func selection(length: Int, role: String?, characters: Int?) -> Selection {
        if length > 0 { return .text }
        if [kAXListRole, kAXOutlineRole, kAXTableRole, kAXBrowserRole].contains(role) { return .list }
        let isField = [kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole].contains(role)
        return isField && (characters ?? 0) > 0 ? .nothing : .unknown
    }

    private static func attribute(_ name: String, of element: AXUIElement) -> CFTypeRef? {
        var value: CFTypeRef?
        return AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success ? value : nil
    }

    // MARK: Copy

    /// Whether the text just copied has a picture in it, which plain text
    /// would lose. Apps put a character in its place; web pages leave it out
    /// of the text, but not out of the HTML. Emoji may be pictures there.
    static func hasPicture(in text: String) -> Bool {
        if text.unicodeScalars.contains("\u{FFFC}") { return true }
        guard let html = pasteboard.string(forType: .html) else { return false }
        return html.parts(matching: #"<img\b(?:[^>"']|"[^"]*"|'[^']*')*>"#).contains { tag in
            if tag.range(of: "emoji", options: .caseInsensitive) != nil { return false }
            let alt = tag.parts(matching: #"\balt\s*=\s*(?:"[^"]*"|'[^']*')"#).first?.drop { $0 != "\"" && $0 != "'" }.dropFirst().dropLast() ?? ""
            let isName = alt.count > 2 && alt.hasPrefix(":") && alt.hasSuffix(":") // ":smile:"
            return !isName && (alt.isEmpty || alt.contains { $0.isLetter || $0.isNumber || $0.isWhitespace })
        }
    }

    /// False once you've told macOS not to let Rinsewrite read what other apps copy.
    static var mayReadClipboard: Bool {
        if #available(macOS 15.4, *) { return pasteboard.accessBehavior != .alwaysDeny }
        return true
    }

    enum Copied: Equatable {
        case text(String), nothing
        /// Nothing is selected, and ⌘A could select more than a text field.
        case selectFirst
        /// One line of a code editor, selected or not.
        case oneLine
        /// The app answered a ⌘C too late to tell what it copied.
        case late
        /// Another app came to the front.
        case switchedApps
        /// The clipboard couldn't be read, or not in time, so nothing was pressed.
        case clipboardBusy
    }

    /// How long the app took to answer the last ⌘C.
    private static var answerTime: TimeInterval = 0
    /// When ⌘C was last pressed, and how long after the ⌘C before it.
    private static var lastPress = Date.distantPast, pressGap: TimeInterval = 0
    /// The last ⌘C has no answer yet.
    private static var isUnanswered = false
    /// Where the copied text is selected, if the app says.
    private static var copiedFrom: (field: AXUIElement, place: Place, text: String)?
    struct Place { var location, length, characters: Int }
    /// Tests ask made-up fields.
    static var place: (AXUIElement) -> Place? = systemPlace
    static var written: (AXUIElement, NSRange) -> String? = systemWritten

    /// Copies the selection. With nothing selected and `wholeField` on, it
    /// presses ⌘A first, so the whole text field gets rinsed. Calls back on
    /// the main queue.
    static func copy(wholeField: Bool, completion: @escaping (Copied) -> Void) {
        selectedAll = nil
        unconfirmed = nil
        copiedFrom = nil
        answerTime = 0
        isUnanswered = false
        lateAnswer?.cancel()
        let front = frontID()
        takeSnapshot { snapshot in
            guard let snapshot else { return completion(.clipboardBusy) }
            guard frontID() == front else { return completion(.switchedApps) }
            // From here on, quitting puts it back.
            unrestored = (snapshot, nil, nil)
            copy(wholeField: wholeField, app: frontApp) { copied in
                noticeCopies()
                if case .text(let text) = copied, let field = focusedField(), let place = place(field), place.length > 0 {
                    copiedFrom = (field, place, text)
                }
                completion(copied)
            }
        }
    }

    private static func copy(wholeField: Bool, app: pid_t?, completion: @escaping (Copied) -> Void) {
        let start = pasteboard.changeCount, front = frontID()

        // `isOther`: it copied something without words, like a picture.
        func copyOnce(timeout: TimeInterval, then: @escaping (_ text: String?, _ isOther: Bool) -> Void) {
            let before = pasteboard.changeCount
            let pressed = Date()
            pressGap = pressed.timeIntervalSince(lastPress)
            lastPress = pressed
            isUnanswered = true
            pressCommand("c", kVK_ANSI_C)
            wait(upTo: timeout, until: { pasteboard.changeCount != before }) { copied in
                guard copied else { return then(nil, false) }
                isUnanswered = false
                answerTime = Date().timeIntervalSince(pressed)
                // An app clears the clipboard, then writes to it: read in
                // between, there's no text yet.
                wait(upTo: 0.1, until: { pasteboard.string(forType: .string) != nil }) { _ in
                    // Files have a name to copy, but it isn't what you're writing.
                    let isFile = pasteboard.types?.contains(.fileURL) == true
                    let text = isFile ? nil : pasteboard.string(forType: .string)
                    then(text.flatMap { $0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? nil : $0 },
                         // Spaces are a selection. An empty line may be what the app copies without one.
                         text?.contains { $0.isWhitespace && !$0.isNewline } ?? true)
                }
            }
        }

        func copyAll(cursor: (field: AXUIElement, range: AXValue)?) {
            guard frontID() == front else { return completion(.switchedApps) }
            let before = pasteboard.changeCount // the first ⌘C may have copied an empty line
            pressCommand("a", kVK_ANSI_A)
            selectedAll = (cursor, false)
            // ⌘C too soon after ⌘A copies nothing, so give the app a moment,
            // or less if it says the text is selected.
            wait(upTo: 0.03, until: { cursor != nil && selection() == .text }) { isSelected in
                // The first ⌘C was answered after all: something was selected,
                // and ⌘A has taken the selection away.
                guard pasteboard.changeCount == before else { return isLate() }
                copyOnce(timeout: isSelected ? 1.5 : 0.35) { text, _ in
                    guard let text else { return completion(.nothing) }
                    selectedAll?.isText = true
                    // Without the app's word for it, this may still be that first ⌘C.
                    if cursor == nil { unconfirmed = (text, pasteboard.changeCount, Date(), app) }
                    completion(.text(text))
                }
            }
        }

        func isLate() {
            selectedAll?.isText = true
            if let app { slowApps.insert(app) }
            completion(.late)
        }

        let field = focusedField()
        let selected = selection()
        switch selected {
        case .text:
            // There is something to copy, so a slow app gets the time. Its
            // answer after that would stay on your clipboard.
            copyOnce(timeout: 1.5) { text, _ in completion(text.map(Copied.text) ?? (pasteboard.changeCount != start ? .nothing : .late)) }
        case .nothing where wholeField && frontIsNoPlaceForSelectAll && field.flatMap(role(of:)) == kAXTextAreaRole:
            completion(.selectFirst) // a file of code
        case .nothing where wholeField:
            copyAll(cursor: field.flatMap { field in selectedRange(in: field).map { (field, $0.value) } })
        case .nothing, .secure:
            completion(.nothing)
        case .unknown, .list:
            // Apps update the clipboard within a few tens of milliseconds, so
            // with whole-field rinsing on, a short wait means nothing was
            // selected. An app that has answered late before gets longer.
            let isSlow = app.map(slowApps.contains) ?? false
            let mayTakeAll = wholeField && selected == .unknown && !frontIsNoPlaceForSelectAll
            copyOnce(timeout: mayTakeAll && !isSlow ? 0.15 : 0.35) { text, isOther in
                if let text { return completion(unselectedLine(text) ?? .text(text)) }
                // A selected picture is a selection too: ⌘A would rinse over it.
                if isOther { return completion(.nothing) }
                if mayTakeAll { return copyAll(cursor: nil) }
                completion(wholeField ? .selectFirst : .nothing)
            }
        }
    }

    /// The text copied after ⌘A in an app that doesn't say what's selected.
    static var unconfirmed: (text: String, changeCount: Int, at: Date, app: pid_t?)?
    /// The apps that have answered a ⌘C late, and those that have answered
    /// one after ⌘A at once.
    static var slowApps: Set<pid_t> = [], quickApps: Set<pid_t> = []

    /// Whether the copied text is what's selected now, checked before pasting
    /// over it. In an app that doesn't say, a ⌘C answered late looks like the
    /// answer to the ⌘A, ⌘C after it: the copied text is the old selection,
    /// and the paste would replace the whole field with it. The real answer
    /// follows as long after it as one ⌘C came after the other, so by then
    /// the clipboard holds other text. An app known to be quick gets less.
    static func confirmCopy(then: @escaping (Bool) -> Void) {
        guard let copied = unconfirmed else { return then(true) }
        unconfirmed = nil
        let isQuick = copied.app.map(quickApps.contains) ?? false
        let limit = isQuick ? 0.1 : max(0.1, pressGap + 0.05)
        // The engine usually takes about as long anyway.
        let delay = max(0, limit - Date().timeIntervalSince(copied.at))
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) {
            let isSame = pasteboard.changeCount == copied.changeCount
                || pasteboard.string(forType: .string) == copied.text // rewritten by a clipboard tool
            if let app = copied.app {
                if !isSame {
                    slowApps.insert(app)
                    quickApps.remove(app)
                } else if answerTime < 0.1 {
                    quickApps.insert(app)
                }
            }
            then(isSame)
        }
    }

    /// The last copy's ⌘A: where the cursor was, if the app says, and
    /// whether it selected text.
    private static var selectedAll: (cursor: (field: AXUIElement, range: AXValue)?, isText: Bool)?

    /// After ⌘A with nothing pasted over it, the cursor goes back where it
    /// was, or to the end with →; left selected, the whole field would go
    /// with the next key you type. Not → when no text was copied: that may
    /// be a canvas or a file list, where it moves what ⌘A selected. Nor
    /// without `pressingKey`: something else may be in use by now.
    static func deselect(pressingKey: Bool) {
        guard let all = selectedAll else { return }
        selectedAll = nil
        if let cursor = all.cursor {
            // You clicked or typed there: it's no longer all selected.
            if let copied = copiedFrom, let now = place(copied.field),
               now.location != copied.place.location || now.length != copied.place.length { return }
            if select(cursor.field, cursor.range) { return }
        }
        if all.isText, pressingKey { pressRight() }
    }

    /// For the tests, which have no real field for ⌘A.
    static func setCursor(_ cursor: (field: AXUIElement, range: AXValue)?) { selectedAll?.cursor = cursor }

    private static func systemSelect(in field: AXUIElement, range: AXValue) -> Bool {
        AXUIElementSetAttributeValue(field, kAXSelectedTextRangeAttribute as CFString, range) == .success
            && selectedRange(in: field)?.length == 0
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

    /// What became of the selection during the rinse, if the app says.
    /// `typedOver`: the next key you pressed replaced the text, and only the
    /// paste brings it back. `changed`: you clicked, selected something else
    /// or sent the message, and ⌘V would land in the wrong place.
    enum Since { case same, typedOver, changed }

    static var sinceCopy: Since {
        guard let (was, before, text) = copiedFrom, let field = focusedField() else { return .same }
        guard CFEqual(field, was) else { return .changed }
        guard let now = place(field) else { return .same } // too busy to say
        if now.location == before.location, now.length == before.length { return .same }
        let typed = now.characters - (before.characters - before.length)
        let isOver = typed > 0 && now.location == before.location + typed
        guard now.length == 0, isOver else { return .changed }
        // →, a click at its end, a few words more or some letters deleted: the message is still there.
        guard let new = written(field, NSRange(location: before.location, length: typed)) else { return .changed }
        return isPart(of: text, in: new) ? .changed : .typedOver
    }

    /// Whether new begins or ends with some of text. Spaces and line breaks
    /// don't count: apps copy them differently.
    private static func isPart(of text: String, in new: String) -> Bool {
        let a = text.filter { !$0.isWhitespace }, b = new.filter { !$0.isWhitespace }
        let start = zip(a, b).prefix { $0 == $1 }.count, end = zip(a.reversed(), b.reversed()).prefix { $0 == $1 }.count
        return max(start, end) >= min(3, a.count)
    }

    /// Nothing you typed is kept after a rinse.
    static func forgetCopy() {
        copiedFrom = nil
        unconfirmed = nil
    }

    /// The key you typed replaced the whole field, which ⌘A had selected.
    static var hasTypedOverAll: Bool { selectedAll != nil && sinceCopy == .typedOver }

    /// Some apps give out only the whole text of a field.
    private static func systemWritten(in field: AXUIElement, range: NSRange) -> String? {
        var place = CFRange(location: range.location, length: range.length), text: CFTypeRef?
        if let value = AXValueCreate(.cfRange, &place),
           AXUIElementCopyParameterizedAttributeValue(field, kAXStringForRangeParameterizedAttribute as CFString, value, &text) == .success,
           let text = text as? String, !text.isEmpty { return text }
        guard let all = attribute(kAXValueAttribute, of: field) as? NSString, NSMaxRange(range) <= all.length else { return nil }
        return all.substring(with: range)
    }

    private static func systemPlace(in field: AXUIElement) -> Place? {
        guard let value = selectedRange(in: field)?.value,
              let characters = attribute(kAXNumberOfCharactersAttribute, of: field) as? Int else { return nil }
        var range = CFRange()
        AXValueGetValue(value, .cfRange, &range)
        return Place(location: range.location, length: range.length, characters: characters)
    }

    /// When to put the clipboard back after a paste. An app that was slow to
    /// copy is slow to paste too, and would paste the old clipboard. Many get
    /// 0.35 seconds at most to copy, so even that counts as slow.
    static var pasteTime: TimeInterval { min(max(1, answerTime * 10), 5) }

    /// The clipboard from before the rinse, until it's put back. Something
    /// you copy after `changeCount` stays. `later` sets that count during a
    /// long rinse, and puts the clipboard back after the paste.
    static var unrestored: (snapshot: ClipboardSnapshot, changeCount: Int?, later: DispatchWorkItem?)?

    /// A long rinse leaves you time to copy something else. Before that, a
    /// new clipboard is a clipboard tool's work, or a ⌘C answered late.
    static func noticeCopies(after delay: TimeInterval = 1) {
        let work = DispatchWorkItem { unrestored?.changeCount = pasteboard.changeCount }
        unrestored?.later = work
        DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
    }

    /// You copied something else during the rinse, so what's selected now
    /// may not be the text that was rinsed.
    static var hasNewCopy: Bool {
        guard let changeCount = unrestored?.changeCount else { return false }
        return pasteboard.changeCount != changeCount
    }

    /// The text to paste, handed over when an app asks for it.
    private final class Offer: NSObject, NSPasteboardItemDataProvider {
        let text: String
        private(set) var readAt: Date?

        init(_ text: String) { self.text = text }

        func pasteboard(_ pasteboard: NSPasteboard?, item: NSPasteboardItem, provideDataForType type: NSPasteboard.PasteboardType) {
            item.setString(text, forType: type)
            readAt = Date()
        }
    }

    /// How long an app may take to read it.
    static var readTime: TimeInterval = 5

    /// Pastes over the selection that's still active. The clipboard is put
    /// back a little later, once the app has read the text from it: a busy
    /// app may take seconds, and would paste the old clipboard.
    static func paste(_ text: String) {
        guard let pending = unrestored else { return }
        pending.later?.cancel()
        // Something you copied during the rinse is what goes back.
        let snapshot = hasNewCopy ? ClipboardSnapshot.take() : pending.snapshot
        let offer = Offer(text), item = NSPasteboardItem()
        item.setDataProvider(offer, forTypes: [.string])
        // Transient, so clipboard managers don't keep it.
        item.setData(Data(), forType: NSPasteboard.PasteboardType("org.nspasteboard.TransientType"))
        pasteboard.clearContents()
        pasteboard.writeObjects([item])
        let pressed = Date()
        pressCommand("v", kVK_ANSI_V)
        restoreLater(snapshot, after: pasteTime) {
            guard let readAt = offer.readAt else { return Date().timeIntervalSince(pressed) > readTime }
            return Date().timeIntervalSince(readAt) > 0.2 // it may read it more than once
        }
    }

    /// Puts the clipboard back without the wait: when there's nothing to
    /// paste, and when quitting, which would leave your text on it.
    static func restoreNow() {
        guard let pending = unrestored else { return }
        pending.later?.cancel()
        unrestored = nil
        guard pending.changeCount == nil || pasteboard.changeCount == pending.changeCount else { return }
        pending.snapshot.restore()
        if isUnanswered { undoLateAnswer(pending.snapshot) }
    }

    private static var lateAnswer: DispatchWorkItem?

    /// An app may still answer a ⌘C that Rinsewrite has stopped waiting for,
    /// and what was on your clipboard would be gone. For two seconds, a new
    /// clipboard is taken for that answer, unless a key or a mouse button was
    /// pressed: then you may have copied it.
    private static func undoLateAnswer(_ snapshot: ClipboardSnapshot) {
        isUnanswered = false
        let changeCount = pasteboard.changeCount, before = presses(), end = Date().addingTimeInterval(2)
        func check() {
            guard Date() < end, presses() == before else { return }
            if pasteboard.changeCount != changeCount { return snapshot.restore() }
            let next = DispatchWorkItem(block: check)
            lateAnswer = next
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.05, execute: next)
        }
        check()
    }

    /// `isRead`: whether what's on the clipboard now is no longer needed.
    static func restoreLater(_ snapshot: ClipboardSnapshot, after delay: TimeInterval = 1, once isRead: @escaping () -> Bool = { true }) {
        let changeCount = pasteboard.changeCount
        func restore(after delay: TimeInterval) {
            let work = DispatchWorkItem {
                // Unless you copied something else in the meantime.
                let isOurs = pasteboard.changeCount == changeCount
                if isOurs, !isRead() { return restore(after: 0.1) }
                unrestored = nil
                if isOurs { snapshot.restore() }
            }
            unrestored = (snapshot, changeCount, work)
            DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
        }
        restore(after: delay)
    }

    /// The clipboard as it was before Rinsewrite touched it, if that's
    /// known without reading it: the next rinse may start before the last
    /// one has put it back.
    private static func knownSnapshot() -> ClipboardSnapshot? {
        let pending = unrestored
        pending?.later?.cancel()
        unrestored = nil
        let now = pasteboard.changeCount
        if let pending, pending.changeCount == now { return pending.snapshot }
        // An app clears the clipboard, then writes to it without a new count:
        // read in between, it's empty.
        guard let cached, cached.changeCount == now, !cached.items.isEmpty else { return nil }
        return cached
    }

    static func takeSnapshot() -> ClipboardSnapshot {
        if let known = knownSnapshot() { return known }
        cached = .take()
        return cached!
    }

    /// The same, read off the main thread. Calls back with nil if that takes
    /// longer than `limit`: keys pressed that late would land in whatever
    /// you're doing by then. The reading goes on, so the next try finds it done.
    static func takeSnapshot(within limit: TimeInterval = 0.5, then: @escaping (ClipboardSnapshot?) -> Void) {
        if let known = knownSnapshot() { return then(known) }
        var then = Optional(then)
        func answer(_ snapshot: ClipboardSnapshot?) {
            then?(snapshot)
            then = nil
        }
        waiting = answer
        DispatchQueue.main.asyncAfter(deadline: .now() + limit) { answer(nil) }
        // One that hangs doesn't hold up reading what you copied after it.
        let count = pasteboard.changeCount
        guard reading != count else { return }
        reading = count
        DispatchQueue.global(qos: .userInteractive).async {
            let snapshot = ClipboardSnapshot.take()
            DispatchQueue.main.async {
                guard reading == count else { return } // a newer one is being read
                reading = nil
                // Not if the clipboard changed while it was read.
                let isGood = snapshot.changeCount == pasteboard.changeCount && snapshot.isWhole
                if isGood { cached = snapshot }
                waiting?(isGood ? snapshot : nil)
                waiting = nil
            }
        }
    }
}

private extension StringProtocol {
    func parts(matching pattern: String) -> [SubSequence] {
        var found: [SubSequence] = [], rest = startIndex..<endIndex
        while let range = range(of: pattern, options: [.regularExpression, .caseInsensitive], range: rest) {
            found.append(self[range])
            rest = range.upperBound..<endIndex
        }
        return found
    }
}
