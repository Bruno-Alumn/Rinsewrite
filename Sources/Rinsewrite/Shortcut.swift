import SwiftUI

/// The key combination that rinses the text you're typing.
struct Shortcut: Codable, Equatable {
    let keyCode: UInt16
    /// NSEvent.ModifierFlags raw value, limited to ⌃ ⌥ ⇧ ⌘.
    let modifiers: UInt
    /// The key as shown, e.g. "R" or "Space".
    let key: String

    /// ⌥Space: rarely bound, and one hand reaches it mid-sentence.
    static let standard = Shortcut(keyCode: 49, flags: [.option], key: "Space")
    private static let relevant: NSEvent.ModifierFlags = [.control, .option, .shift, .command]

    init(keyCode: UInt16, flags: NSEvent.ModifierFlags, key: String) {
        self.keyCode = keyCode
        self.modifiers = flags.intersection(Self.relevant).rawValue
        self.key = key
    }

    /// A recorded key press, or nil if it would get in the way.
    init?(event: NSEvent) {
        let flags = event.modifierFlags.intersection(Self.relevant)
        guard Self.isAllowed(flags, keyCode: event.keyCode) else { return nil }
        self.init(keyCode: event.keyCode, flags: flags, key: Self.name(for: event.keyCode))
    }

    /// The shortcut is owned system-wide, so it needs ⌃, or ⌘ with ⌥: plain
    /// or ⇧ keys fire while typing, and ⌘ alone is an app command. ⌥Space is
    /// the one ⌥-only exception: it types a non-breaking space, which almost
    /// no one types on purpose.
    static func isAllowed(_ flags: NSEvent.ModifierFlags, keyCode: UInt16) -> Bool {
        if flags.contains(.control) || flags.isSuperset(of: [.command, .option]) { return true }
        return keyCode == 49 && flags.contains(.option) && !flags.contains(.command)
    }

    static let requirement = "Use ⌃, ⌘ with ⌥, or ⌥Space, so it doesn't clash with typing or app commands."
    static let spokenRequirement = "Use Control, Command with Option, or Option Space, so it doesn't clash with typing or app commands."

    var flags: NSEvent.ModifierFlags { NSEvent.ModifierFlags(rawValue: modifiers) }

    /// "⌥Space", modifiers in the order macOS menus use.
    var display: String {
        let symbols: [(NSEvent.ModifierFlags, String)] = [(.control, "⌃"), (.option, "⌥"), (.shift, "⇧"), (.command, "⌘")]
        return symbols.filter { flags.contains($0.0) }.map(\.1).joined() + key
    }

    /// What VoiceOver reads: "Option Space".
    var spoken: String {
        let names: [(NSEvent.ModifierFlags, String)] = [(.control, "Control"), (.option, "Option"), (.shift, "Shift"), (.command, "Command")]
        return (names.filter { flags.contains($0.0) }.map(\.1) + [Self.spokenKeys[key] ?? key]).joined(separator: " ")
    }

    /// For VoiceOver: a message with the shortcut in it, in words.
    func spelledOut(in message: String) -> String { message.replacingOccurrences(of: display, with: spoken) }

    /// For the shortcut column of a menu, or nil for keys it has no sign for. Page Up is one:
    /// menus show it as ↑, which is the arrow key here. Home and End aren't ↖ and ↘ there either.
    var inMenus: KeyboardShortcut? {
        guard !["⇞", "⇟", "↖", "↘"].contains(key) else { return nil }
        var modifiers: EventModifiers = []
        for (flag, modifier) in [(NSEvent.ModifierFlags.control, EventModifiers.control), (.option, .option),
                                 (.shift, .shift), (.command, .command)] where flags.contains(flag) {
            modifiers.insert(modifier)
        }
        let equivalent: KeyEquivalent
        if let known = Self.menuKeys[key] {
            equivalent = known
        } else if key.count == 1, let character = key.lowercased().first, key.lowercased().count == 1 {
            equivalent = KeyEquivalent(character)
        } else if key.first == "F", let number = Int(key.dropFirst()), let scalar = Unicode.Scalar(NSF1FunctionKey + number - 1) {
            equivalent = KeyEquivalent(Character(scalar))
        } else {
            return nil
        }
        // As recorded: macOS would move some keys on other keyboards.
        return KeyboardShortcut(equivalent, modifiers: modifiers, localization: .custom)
    }

    private static let menuKeys: [String: KeyEquivalent] = [
        "Space": .space, "↩": .return, "⌤": KeyEquivalent("\u{3}"), "⇥": .tab, "⌫": .delete, "⌦": .deleteForward,
        "←": .leftArrow, "→": .rightArrow, "↓": .downArrow, "↑": .upArrow,
    ]

    private static let specialKeys: [UInt16: String] = [
        49: "Space", 36: "↩", 76: "⌤", 48: "⇥", 51: "⌫", 117: "⌦",
        115: "↖", 119: "↘", 116: "⇞", 121: "⇟",
        123: "←", 124: "→", 125: "↓", 126: "↑",
        122: "F1", 120: "F2", 99: "F3", 118: "F4", 96: "F5", 97: "F6",
        98: "F7", 100: "F8", 101: "F9", 109: "F10", 103: "F11", 111: "F12",
        105: "F13", 107: "F14", 113: "F15", 106: "F16", 64: "F17", 79: "F18", 80: "F19", 90: "F20",
    ]

    private static let spokenKeys = [
        "↩": "Return", "⌤": "Enter", "⇥": "Tab", "⌫": "Delete", "⌦": "Forward Delete",
        "↖": "Home", "↘": "End", "⇞": "Page Up", "⇟": "Page Down",
        "←": "Left Arrow", "→": "Right Arrow", "↓": "Down Arrow", "↑": "Up Arrow",
    ]

    /// The digit row: a French keyboard types them only with Shift.
    private static let digits: [UInt16: String] = [
        18: "1", 19: "2", 20: "3", 21: "4", 23: "5", 22: "6", 26: "7", 28: "8", 25: "9", 29: "0",
    ]

    /// The key as the keyboard in use has it, without Shift.
    private static func name(for keyCode: UInt16) -> String {
        if let known = specialKeys[keyCode] ?? digits[keyCode] { return known }
        let press = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: 0, windowNumber: 0,
                                     context: nil, characters: "", charactersIgnoringModifiers: "", isARepeat: false, keyCode: keyCode)
        let characters = press?.characters(byApplyingModifiers: []) ?? ""
        // Keys that type nothing have a private code, which shows as an empty box.
        let isShown = !characters.isEmpty && characters.unicodeScalars.allSatisfy {
            $0.properties.generalCategory != .privateUse && $0.properties.generalCategory != .control
        }
        return isShown ? capital(characters) : "Key \(keyCode)"
    }

    /// "ß" has no capital of one letter.
    static func capital(_ key: String) -> String {
        let capital = key.uppercased()
        return capital.count == key.count ? capital : key
    }

    /// With the key's name as it is now: up to 1.2.0, ⌃⇧1 was saved as ⌃⇧!.
    var renamed: Shortcut { Shortcut(keyCode: keyCode, flags: flags, key: Self.name(for: keyCode)) }
}
