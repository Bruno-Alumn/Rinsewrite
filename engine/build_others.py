"""Dev-only: write engine/others.tsv, the common words of languages Rinsewrite doesn't correct, for
others.py to recognize them by.

  uv run --no-project --with wordfreq python engine/build_others.py"""
import os

from wordfreq import top_n_list, zipf_frequency

from others import plain

HERE = os.path.dirname(os.path.abspath(__file__))
# The languages closest to English, Spanish and French, or spoken next to them, need more words.
HOW_MANY = {**dict.fromkeys(("ca", "pt", "it", "de", "nl"), 12000), **dict.fromkeys(("sv", "da", "nb", "pl", "ro", "tr", "cs", "fi", "hu", "id"), 2500)}

if __name__ == "__main__":
    with open(os.path.join(HERE, "others.tsv"), "w", encoding="utf-8") as f:
        for code, many in HOW_MANY.items():
            words: dict[str, float] = {}
            for w in top_n_list(code, many):
                k = plain(w)
                if k.isalpha() and k.isascii() and (z := zipf_frequency(w, code)) >= 3.6:
                    words[k] = max(z, words.get(k, 0.0))
            for k, z in sorted(words.items()):
                f.write(f"{code}\t{k}\t{z:.1f}\n")
            print(code, len(words))
