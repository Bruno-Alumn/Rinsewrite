import Foundation

/// What Rinsewrite is doing, in the words the menu's first line and the
/// settings window both use, so they always agree.
enum Status: Equatable {
    case needsAccess
    case notInstalled
    case loading
    /// `isProblem`: the note says why the last rinse failed.
    case ready(note: String?, isProblem: Bool = false)
    case rinsing
    case unloaded
    case failed(String)

    var title: String {
        switch self {
        case .needsAccess: "Needs Accessibility access"
        case .notInstalled: EngineClient.isOutdated ? "Engine needs an update" : "Engine not installed"
        case .loading: "Loading the language model…"
        case .ready(let note?, isProblem: true): note
        case .ready(let note, _): note ?? "Ready"
        case .rinsing: "Rinsing…"
        case .unloaded: "Ready, memory freed"
        case .failed: "The engine stopped"
        }
    }

    /// "Rinsed in 0.4 s"
    static func rinsed(in time: TimeInterval) -> String {
        "Rinsed in \(max(time, 0.1).formatted(.number.precision(.fractionLength(1)))) s"
    }

    var detail: String? {
        switch self {
        case .needsAccess:
            "Rinsewrite copies your text and pastes the rinsed version back, which macOS allows only with Accessibility access."
        case .notInstalled where EngineClient.isOutdated:
            "This version of Rinsewrite needs newer Python packages. Choose Install Engine… to update them in Terminal; the model isn't downloaded again."
        case .notInstalled:
            "Choose Install Engine… to set up Python with MLX and download the model, about 1 GB, once. It runs in Terminal so you can follow along."
        case .unloaded:
            "The next rinse takes a moment longer while the model loads again."
        case .failed(let message):
            "\(message)\n\nTry Again starts the engine again. If it keeps stopping, Reinstall Engine… sets up its Python packages again and keeps the model."
        default: nil
        }
    }

    var symbol: String {
        switch self {
        case .needsAccess: "lock.fill"
        case .notInstalled, .failed: "exclamationmark.triangle.fill"
        case .loading, .rinsing: "hourglass"
        case .ready, .unloaded: "checkmark.circle.fill"
        }
    }

    /// Settings shows a banner only for these.
    var needsAttention: Bool {
        switch self {
        case .needsAccess, .notInstalled, .failed: true
        default: false
        }
    }

    var canRinse: Bool {
        switch self {
        case .ready, .unloaded: true
        default: false
        }
    }
}

/// The slider steps and their names. The engine maps each 0…1 value to
/// the nearest step.
enum Levels {
    static let grammar = ["Minimal", "Light", "Standard", "Polished", "Formal"]
    static let humanize = ["Off", "Natural", "Casual"]

    /// What each step does, under the sliders.
    static let grammarDetails = [
        "Minimal fixes only garbled words and leaves small, natural mistakes.",
        "Light fixes spelling, apostrophes and wrong words, and keeps your lowercase and slang.",
        "Standard fixes spelling, grammar, punctuation and capitals, and keeps slang like u and lol.",
        "Polished also writes out abbreviations and smooths awkward phrasing.",
        "Formal turns it into complete, correct sentences without slang.",
    ]
    static let humanizeDetails = [
        "Off keeps your wording.",
        "Natural makes AI-sounding text read like you wrote it.",
        "Casual makes AI-sounding text short and chatty, the way people text.",
    ]

    static func name(_ value: Double, in names: [String]) -> String {
        names[index(value, count: names.count)]
    }

    static func index(_ value: Double, count: Int) -> Int {
        min(max(Int((min(max(value, 0), 1) * Double(count - 1)).rounded()), 0), count - 1)
    }

    static func value(_ index: Int, count: Int) -> Double {
        Double(index) / Double(count - 1)
    }
}
