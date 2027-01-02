import Foundation

/// Pictures in the HTML an app copies next to the plain text. Read byte by
/// byte: with a picture in it, that's easily megabytes.
enum WebPicture {
    static func isIn(_ html: Data) -> Bool {
        html.withUnsafeBytes { bytes in
            var rest = bytes[...]
            while let start = find(UInt8(ascii: "<"), in: rest) {
                rest = rest[(start + 1)...]
                if rest.prefix(3).elementsEqual("!--".utf8) {
                    rest = rest.dropFirst(3)
                    guard let end = findCommentEnd(in: rest) else { return false }
                    rest = rest[end...]
                    continue
                }
                guard rest.prefix(3).elementsEqual("img".utf8, by: { $0 | 0x20 == $1 }),
                      let next = rest.dropFirst(3).first, isSpace(next) || next == UInt8(ascii: "/") else { continue }
                rest = rest.dropFirst(3)
                guard let attributes = attributes(&rest) else { return false } // cut off
                if isPicture(attributes) { return true }
            }
            return false
        }
    }

    /// Index right after `-->` (or HTML5 abruptly closed `<!-->` / `<!--->`), or nil if unclosed.
    private static func findCommentEnd(in rest: Slice<UnsafeRawBufferPointer>) -> Int? {
        if rest.first == UInt8(ascii: ">") { return rest.startIndex + 1 }
        if rest.prefix(2).elementsEqual("->".utf8) { return rest.startIndex + 2 }
        var scan = rest
        while let dash = find(UInt8(ascii: "-"), in: scan) {
            let after = scan[(dash + 1)...]
            if after.prefix(2).elementsEqual("->".utf8) { return dash + 3 }
            scan = after
        }
        return nil
    }

    /// Much faster than `firstIndex` in a build that isn't optimized.
    private static func find(_ byte: UInt8, in rest: Slice<UnsafeRawBufferPointer>) -> Int? {
        guard !rest.isEmpty, let base = rest.base.baseAddress,
              let found = memchr(base + rest.startIndex, Int32(byte), rest.count) else { return nil }
        return UnsafeRawPointer(found) - base
    }

    private static func isSpace(_ byte: UInt8) -> Bool { byte == 0x20 || (0x09...0x0D).contains(byte) }

    /// Those up to the tag's end, or nil if it has none. A picture's own data
    /// is left out: it may spell anything.
    private static func attributes(_ rest: inout Slice<UnsafeRawBufferPointer>) -> [String: String]? {
        var found: [String: String] = [:]
        while true {
            rest = rest.drop { isSpace($0) || $0 == UInt8(ascii: "/") }
            guard let first = rest.first else { return nil }
            if first == UInt8(ascii: ">") {
                rest = rest.dropFirst()
                return found
            }
            let name = rest.prefix { !isSpace($0) && !"=>/".utf8.contains($0) }
            rest = rest.dropFirst(max(1, name.count)).drop(while: isSpace)
            var value = rest.prefix(0)
            if rest.first == UInt8(ascii: "=") {
                rest = rest.dropFirst().drop(while: isSpace)
                if let quote = rest.first, "\"'".utf8.contains(quote) {
                    rest = rest.dropFirst()
                    guard let end = find(quote, in: rest) else { return nil }
                    value = rest[..<end]
                    rest = rest[(end + 1)...]
                } else {
                    value = rest.prefix { !isSpace($0) && $0 != UInt8(ascii: ">") }
                    rest = rest[value.endIndex...]
                }
            }
            let isData = value.prefix(5).elementsEqual("data:".utf8, by: { $0 | 0x20 == $1 | 0x20 })
            found[String(decoding: name, as: UTF8.self).lowercased()] = isData ? "" : String(decoding: value, as: UTF8.self)
        }
    }

    /// Not an emoji, a list's checkbox or something that isn't shown.
    private static func isPicture(_ attributes: [String: String]) -> Bool {
        func says(_ word: String, in names: [String]) -> Bool {
            names.contains { attributes[$0]?.range(of: word, options: .caseInsensitive) != nil }
        }
        if says("emoji", in: Array(attributes.keys)) || attributes.keys.contains(where: { $0.contains("emoji") }) { return false }
        if says("checkbox", in: ["role", "aria-roledescription"]) { return false }
        // The single pixel that tells a sender their mail was opened.
        let sizes = ["width", "height"]
        if sizes.contains(where: {
            guard let raw = attributes[$0] else { return false }
            let val = raw.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
            return ["0", "1", "0px", "1px"].contains(val)
        }) { return false }
        let style = (attributes["style"] ?? "").lowercased().filter { !$0.isWhitespace }.split(separator: ";").map { part -> String in
            let s = String(part)
            return s.hasSuffix("!important") ? String(s.dropLast("!important".count)) : s
        }
        if style.contains("display:none") || style.contains("visibility:hidden") || style.contains(where: { part in
            sizes.contains { ["\($0):0", "\($0):0px", "\($0):1px"].contains(part) }
        }) { return false }
        let alt = attributes["alt"] ?? ""
        if alt.count > 2, alt.hasPrefix(":"), alt.hasSuffix(":") { return false } // ":smile:"
        return alt.isEmpty || alt.contains { !$0.isEmoji && ($0.isLetter || $0.isNumber || $0.isWhitespace) }
    }
}

private extension Character {
    /// Also 1️⃣ and ℹ️, which count as a number and a letter.
    var isEmoji: Bool {
        unicodeScalars.contains { $0 == "\u{FE0F}" || $0 == "\u{20E3}" || $0.properties.isEmoji && !$0.isASCII }
    }
}
