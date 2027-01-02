"""Guesses the corrected text, so the model checks many tokens per pass instead of writing one.

Most of a correction can be guessed: it's the message with its likely typos fixed. The engine
sends the guess through the model along with the message and keeps the part the model agrees
with. The same pass shows what the model would write after each later token, which corrects
the rest of the guess for the next pass. The result is what the model would have written one
token at a time; a bad guess only costs time.
"""

from __future__ import annotations

import re

import prompts

# MLX multiplies quantized weights in blocks of 32 rows, so a pass over 7 tokens takes as long
# as one over 32. Milliseconds per pass by its number of tokens, on an M1 Max; only the
# proportions matter.
ROWS = 32
COST = {1: 10.0, 2: 13.5, 3: 17.0, 4: 20.0, 5: 23.5, 6: 27.0, ROWS: 42.0}
# How often the next guess is right, by how it lines up with the token before it
# (measured on about 300 messages).
SURE = {"start": 0.75, "same": 0.85, "case": 0.9, "back": 0.65, "skipped": 0.5, "extra mark": 0.45,
        "swapped": 0.4, "inside a word": 0.3, "extra word": 0.15}
FADE = 0.7  # how much the hit rate so far counts against the last pass

_WRITTEN_OUT = {
    "English": {"u": "you", "ur": "your", "r": "are", "pls": "please", "plz": "please", "thx": "thanks",
                "tmrw": "tomorrow", "cuz": "because", "idk": "I don't know"},
    "Spanish": {"q": "que", "xq": "porque", "pq": "porque", "porfa": "por favor"},
    "French": {"stp": "s'il te plaît", "svp": "s'il vous plaît"},
}


def guess(text: str, lang: str | None, grammar: int, hints: list[tuple[str, list[str]]]) -> str:
    """The text with its likely typos fixed, in the style of the grammar step (0 to 4)."""
    for typed, fixes in hints:
        text = re.sub(rf"(?<!\w){re.escape(typed)}(?!\w)", lambda m: _cased(fixes[0], m.group(0)), text)
    if grammar >= 1:
        written_out = _WRITTEN_OUT.get(lang or "", {}) if grammar >= 3 else {}

        def word(m: re.Match) -> str:
            w = m.group(0)
            low = w.lower().replace("’", "'")
            return _cased(written_out.get(low) or prompts.with_apostrophe(low, lang) or w, w)

        text = re.sub(r"[^\W\d_]+(?:['’][^\W\d_]+)?", word, text)
    if grammar >= 2:
        if lang == "English":
            text = re.sub(r"\bi\b(?!\.\w)", "I", text)
        text = re.sub(r"(^|[.!?…]\s+)([^\W\d_])", lambda m: m.group(1) + m.group(2).upper(), text)
        if text[-1:].isalnum():
            text += "."
    return text


def _cased(word: str, like: str) -> str:
    return word[:1].upper() + word[1:] if like[:1].isupper() else word


class Draft:
    """A guess as tokens, and how far the output has got in it."""

    def __init__(self, guess: list[int], end: list[int], text_of):
        self.ids = list(guess)  # the guess, corrected along the way
        self.end = end          # the closing tag, which always follows it
        self.at = 0             # ids[at] should come next
        self.text_of = text_of  # token id -> its text, with any leading space
        self.hits, self.tries = 19.0, 20.0
        self.match = "start"

    def next(self, queued: int, room: int) -> list[int]:
        """The tokens worth checking in a pass that has `queued` tokens to process anyway."""
        left = (self.ids + self.end)[self.at :][: max(0, room)]
        if queued > ROWS // 2:  # the message itself: the rest of its last block is free
            return left[: -queued % ROWS or ROWS]
        each = self.hits / self.tries
        p = min(each, SURE[self.match])
        expected, best, length = 1.0, 1.0 / COST[1], 0
        for n in range(1, min(len(left), ROWS - queued) + 1):
            expected += p  # tokens this pass would add to the output
            p *= each
            rate = expected / COST.get(queued + n, COST[ROWS])
            if rate > best:
                best, length = rate, n
        return left[:length]

    def checked(self, sent: int, kept: int, pred: list[int]) -> None:
        """The model agreed with the first `kept` of `sent` guesses. pred[kept] is the token it
        wrote instead of the next one (or after them all), and each later pred[i] is what it
        would have written in place of guess i, had the ones before it been right."""
        at, ids = self.at + kept, self.ids
        self.hits = self.hits * FADE + kept
        self.tries = self.tries * FADE + kept + (kept < sent)
        # Take the model's version of the rest, except for the line break at the end.
        first, last = at + 1, min(self.at + sent, len(ids) - 1)
        if first < last:
            better = []
            for i in range(first, last):
                new = pred[i - self.at]
                adds_mark = new != ids[i] and self._is_mark(new) and not self._is_mark(ids[i])
                better += [new, ids[i]] if adds_mark else [new]
            ids[first:last] = better
        self.at, self.match = self._after(pred[kept], at)

    def _after(self, token: int, at: int) -> tuple[int, str]:
        """Where the guess goes on once `token` was written in place of ids[at], and how the two
        line up."""
        ids = self.ids
        if at >= len(ids):
            return len(ids), "same"
        if token == ids[at]:
            return at + 1, "same"
        if self._is_mark(token) and not self._is_mark(ids[at]):
            return at, "extra mark"
        for i in range(at + 1, min(at + 8, len(ids))):
            if ids[i] == token:
                return i + 1, "skipped"
        for i in range(at - 1, max(at - 8, -1), -1):  # the guess had run ahead
            if ids[i] == token:
                return i + 1, "back"
        if self.text_of(token).strip().lower() == self.text_of(ids[at]).strip().lower():
            return at + 1, "case"
        match = "inside a word"
        if self._starts_word(token):
            if self._is_mark(ids[at]):
                return at, "extra word"
            at, match = at + 1, "swapped"
        while at < len(ids) and not self._starts_word(ids[at]) and not self._is_mark(ids[at]):
            at += 1  # the rest of the word it replaced
        return at, match

    def _starts_word(self, token: int) -> bool:
        return self.text_of(token)[:1].isspace()

    def _is_mark(self, token: int) -> bool:
        """Punctuation or a line break ("\ufffd" is part of a character, like half an emoji)."""
        return not any(c.isalnum() or c == "\ufffd" for c in self.text_of(token))
