import Foundation

/// What Rinsewrite is doing, in the words the menu's first line and the
/// settings window both use, so they always agree.
enum Status: Equatable {
    case needsAccess
    case notInstalled
    /// The note says why a rinse can't start even once it's loaded.
    case loading(note: String? = nil)
    /// `isProblem`: the note says why the last rinse failed.
    case ready(note: String?, isProblem: Bool = false)
    case rinsing
    case unloaded
    case failed(String)

    var title: String {
        switch self {
        case .needsAccess: "Needs Accessibility access"
        case .notInstalled: EngineClient.isOutdated ? "Engine needs an update" : "Engine not installed"
        case .loading(let note): note ?? "Loading the language model…"
        case .ready(let note?, isProblem: true): note
        case .ready(let note, _): note ?? "Ready"
        case .rinsing: "Rinsing…"
        case .unloaded: "Ready, memory freed"
        case .failed: "The engine stopped"
        }
    }

    /// The action button label for installing or updating the Python engine.
    static var installActionTitle: String {
        EngineClient.isOutdated ? "Update Engine…" : "Install Engine…"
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
            "This version of Rinsewrite needs newer Python packages. The update runs in Terminal and keeps the model."
        case .notInstalled:
            "Installing sets up Python and downloads the language model, about 1 GB. It runs in Terminal."
        case .unloaded:
            "The next rinse takes a moment longer while the model loads again."
        case .failed(let message):
            "\(message)\nIf it keeps stopping, reinstall it. The model is kept."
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
