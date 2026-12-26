"""Dev-only: write engine/others.tsv, the common words of languages Rinsewrite doesn't correct, for
others.py to recognize them by, and rare_ca.txt and the like, less common ones that English, Spanish
and French don't have. The nearest languages have their accented words as they're written, too.

  uv run --no-project --with wordfreq python engine/build_others.py"""
import os

from wordfreq import top_n_list, zipf_frequency

from others import plain

HERE = os.path.dirname(os.path.abspath(__file__))
# The languages closest to English, Spanish and French, or spoken next to them, need more words.
NEAR = ("ca", "pt", "it", "de", "nl")
HOW_MANY = {**dict.fromkeys(NEAR, 12000), **dict.fromkeys(("sv", "da", "nb", "pl", "ro", "tr", "cs", "fi", "hu", "id"), 2500)}
COMMON, RARE = 3.6, 2.4  # how common a word must be for each list

if __name__ == "__main__":
    ours = {plain(w).replace("'", "") for code in ("en", "es", "fr") for w in top_n_list(code, 60000)}
    with open(os.path.join(HERE, "others.tsv"), "w", encoding="utf-8") as f:
        for code, many in HOW_MANY.items():
            words: dict[str, float] = {}
            for w in top_n_list(code, many):
                k = plain(w)
                if k.isalpha() and k.isascii() and (z := zipf_frequency(w, code)) >= COMMON:
                    words[k] = max(z, words.get(k, 0.0))
            top = top_n_list(code, 60000) if code in NEAR else []
            accented = {w: z for w in top if w != plain(w) and w.isalpha() and (z := zipf_frequency(w, code)) >= COMMON}
            for k, z in [*sorted(words.items()), *sorted(accented.items())]:
                f.write(f"{code}\t{k}\t{z:.1f}\n")
            rare = {k for w in top if len(k := plain(w)) > 3 and k.isalpha() and k.isascii() and zipf_frequency(w, code) >= RARE} - words.keys() - ours
            if rare:
                with open(os.path.join(HERE, f"rare_{code}.txt"), "w", encoding="utf-8") as g:
                    g.write("\n".join(sorted(rare)) + "\n")
            print(code, len(words), len(accented), len(rare))
