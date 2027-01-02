"""LFM3 correction engine: model kept warm, prompt prefix per slider mode pre-filled and cached."""

import copy
import gc
import glob
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from collections import OrderedDict
from difflib import SequenceMatcher
from pathlib import Path

import mlx.core as mx

import accents
import draft
import french
import keep
import light
import minimal
import mlx_vlm
import others
import prompts
import shorthand
import typed
import verbs
from mlx_vlm.models.cache import ArraysCache, KVCache, RotatingKVCache

REPO = "LiquidAI/LFM3-1.7B-MLX-4bit"
MODEL_FILES = ("config.json", "tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "model.safetensors")
# logit bonus for input tokens, by humanize step (off / natural / casual)
COPY_BIAS = [float(x) for x in os.environ.get("RINSEWRITE_COPY_BIAS", "0,0,0").split(",")]
HINT_BIAS = float(os.environ.get("RINSEWRITE_HINT_BIAS", "1.5"))  # logit bonus for spelling suggestions
KEEP_BIAS = float(os.environ.get("RINSEWRITE_KEEP_BIAS", "4.0"))  # retry bonus for dropped words
SHORT = 9  # with so few words around them, the model may take right words for wrong ones
GUARD_BIAS = [float(x) for x in os.environ.get("RINSEWRITE_GUARD_BIAS", "3.0,5.0").split(",")]  # retries on drift
LONG = 1000  # letters in a paragraph; a longer one is corrected a few sentences at a time
PATIENCE = 6.0  # seconds after which one attempt has to do
STEP = 512  # most tokens of a prompt per pass
# Prompts for the last few slider settings, ready to use (20 MB each). They hold Rinsewrite's own
# instructions and examples, never anything you typed. An empty RINSEWRITE_CACHE turns it off.
CACHE_DIR = os.environ.get("RINSEWRITE_CACHE", os.path.expanduser("~/Library/Caches/Rinsewrite"))
CACHED_PROMPTS = 4
NOTE = 24  # tokens a "(This seems like a typo.)" may take


class ModelMissing(Exception):
    pass


def model_path() -> str:
    usual = os.path.expanduser("~/.cache/huggingface/hub")
    for hub in (os.environ.get("HF_HUB_CACHE"), usual):
        snaps = glob.glob(os.path.join(hub, "models--" + REPO.replace("/", "--"), "snapshots", "*")) if hub else []
        # All of them: a download that was cut short leaves some.
        snaps = [s for s in snaps if all(os.path.exists(os.path.join(s, name)) for name in MODEL_FILES)]
        if snaps:
            return max(snaps, key=os.path.getmtime)
    if os.environ.get("HF_HUB_OFFLINE") == "1":  # the app: only the installer downloads
        raise ModelMissing("the model isn't on this Mac")
    from huggingface_hub import snapshot_download

    return snapshot_download(REPO, cache_dir=usual)  # where the app looks, whatever HF_HOME says in this terminal


class Engine:
    """Holds the model plus a small LRU of pre-filled prompt prefixes (one per slider mode)."""

    def __init__(self, max_modes: int = 2):
        self.model = None
        self.tok = None
        self._prefix: OrderedDict[int, list] = OrderedDict()
        self.max_modes = max_modes  # current mode + the previous one
        self.speculative = os.environ.get("RINSEWRITE_SPEC", "1") != "0"
        self.passes: list[int] = []  # tokens in each pass of the last attempt
        # MLX keeps freed buffers for reuse; cap that pool so idle memory stays near the live set.
        mx.set_cache_limit(int(os.environ.get("RINSEWRITE_MLX_CACHE_MB", "64")) * 1024 * 1024)
        self.load()

    def load(self):
        if self.model is not None:
            return
        from mlx_vlm.utils import load_model, load_processor

        t = time.time()
        path = model_path()
        model = load_model(Path(path))
        if self.tok is None:  # it stays when the model is unloaded; it takes as long to load
            # Not mlx_vlm's load(): that also prepares a detokenizer for streaming, unused here,
            # which took a third of the time.
            proc = load_processor(Path(path), add_detokenizer=False)
            self.tok = getattr(proc, "tokenizer", proc)
        # Fine-tuned LoRA adapter (finetune/train.py): it learned the task, so the prompt can
        # drop the few-shot examples. RINSEWRITE_ADAPTER=0 disables it.
        adapter = None
        ad = os.environ.get("RINSEWRITE_ADAPTER", os.path.join(os.path.dirname(os.path.abspath(__file__)), "adapter"))
        if ad != "0" and os.path.exists(os.path.join(ad, "adapters.safetensors")):
            from mlx_vlm.trainer.peft.utils import load_adapters

            load_adapters(model, ad)
            model.eval()
            adapter = ad
        ids = self.tok.convert_tokens_to_ids
        self.stop_ids = {ids("<|im_end|>"), ids("</think>"), ids("<|endoftext|>")}
        # "</text" token sequence — closing tag of the corrected text
        self.close_seq = self._encode(prompts.STOP)[:-1]
        self.bracket_ids = {i for t, i in self.tok.get_vocab().items() if "(" in t}
        self.adapter = adapter
        self.model = model
        self.lm = model.language_model.model
        embed = self.lm.embed_tokens
        self.vocab, self.dtype = embed.weight.shape[0], getattr(embed, "scales", embed.weight).dtype
        # What a saved prompt depends on besides its text.
        self.version = [os.path.basename(path), adapter and os.path.getmtime(os.path.join(ad, "adapters.safetensors")),
                        mx.__version__, mlx_vlm.__version__]
        self.load_time = time.time() - t

    def unload(self):
        """Drop weights and caches (~1.5 GB); the next request reloads them."""
        self.model = self.lm = None
        self._prefix.clear()
        gc.collect()
        mx.clear_cache()

    @property
    def loaded(self) -> bool:
        return self.model is not None

    # -- prompt / cache ---------------------------------------------------
    def _encode(self, s: str) -> list[int]:
        return self.tok.encode(s, add_special_tokens=False)

    def _prefill(self, ids: list[int], cache) -> None:
        """Run ids through the model, a chunk at a time, to fill the cache."""
        for i in range(0, len(ids), STEP):
            self.lm(mx.array(ids[i : i + STEP])[None], cache=cache)
            mx.eval([c.state for c in cache])

    def _prefix_for(self, level: int):
        self.load()
        if level in self._prefix:
            self._prefix.move_to_end(level)
        else:
            ids = self._encode(prompts.prefix(level, shots=self.adapter is None))
            name = hashlib.sha256(json.dumps([self.version, ids]).encode()).hexdigest()[:24]
            path = os.path.join(CACHE_DIR, f"prompt-{name}.safetensors")
            cache = self._load_prefix(path)
            if cache is None:
                cache = self.model.make_cache()
                self._prefill(ids, cache)
                self._save_prefix(path, cache)
            self._prefix[level] = cache
            while len(self._prefix) > self.max_modes:
                self._prefix.popitem(last=False)
            mx.clear_cache()
        return self._prefix[level]

    def _load_prefix(self, path: str):
        """A pre-filled prompt from disk: a few milliseconds instead of about a second."""
        if not CACHE_DIR:
            return None
        try:
            arrays, meta = mx.load(path, return_metadata=True)
            mx.eval(arrays)
            cache = self.model.make_cache()
            for i, c in enumerate(cache):
                c.state = [arrays[f"{i}.{j}"] for j in range(sum(k.startswith(f"{i}.") for k in arrays))]
                if f"{i}" in meta:
                    c.meta_state = json.loads(meta[f"{i}"])
            os.utime(path)  # the least recently used ones are deleted
            return cache
        except Exception:  # noqa: BLE001  missing, or cut short: fill it again
            return None

    def _save_prefix(self, path: str, cache) -> None:
        if not CACHE_DIR:
            return
        part = f"{path[: -len('.safetensors')]}.{os.getpid()}.part.safetensors"
        try:
            os.makedirs(CACHE_DIR, exist_ok=True)
            mx.save_safetensors(part, {f"{i}.{j}": a for i, c in enumerate(cache) for j, a in enumerate(c.state)},
                                {f"{i}": json.dumps(c.meta_state) for i, c in enumerate(cache) if c.meta_state})
            os.replace(part, path)
            files = sorted(glob.glob(os.path.join(CACHE_DIR, "prompt-*")), key=os.path.getmtime, reverse=True)
            for old in files[CACHED_PROMPTS:]:
                os.remove(old)
        except Exception as e:  # noqa: BLE001  it only saves time
            print(f"couldn't save the prompt: {e}", file=sys.stderr)
            try:
                os.remove(part)  # half a file, on a disk that may be full
            except OSError:
                pass

    def warm(self, grammar: float, humanize: float):
        """Load the model if needed and pre-fill the prompt for these slider values."""
        level = prompts.mode_for(grammar, humanize)
        if prompts.split_mode(level)[0] < 2 and prompts.split_mode(level)[1] > 0:  # what a person typed is read without Humanize
            self._prefix_for(prompts.without_humanize(level))
        self._prefix_for(level)

    # -- generation -------------------------------------------------------
    def correct(self, text: str, grammar: float, humanize: float, words: list[str] | tuple = ()) -> dict:
        """Correct text line by line, so line breaks, tabs, list markers and indents survive.
        Links, emails, handles, code and the writer's own `words` never reach the model (keep.py)."""
        t0 = time.time()
        level = prompts.mode_for(grammar, humanize)
        steps = dict(zip(("grammar_step", "humanize_step"), prompts.split_mode(level)))
        given, text = text, unicodedata.normalize("NFC", text)  # an accent of its own, as in file names, reads as a letter
        prose = keep.without_tokens(text)
        lang = prompts.detect_lang(prose)  # whole text: more reliable than per line
        # Natural and Casual leave what a person typed as it is, but the model rewords it then, and from Standard on
        # corrects more of its grammar too. Minimal and Light leave grammar alone.
        if steps["grammar_step"] < 2 and minimal.by_hand(prose, lang):
            level = prompts.without_humanize(level)
        parts = keep.BREAKS.split(text)  # lines at even positions, the breaks between them at odd
        r: dict = {"tokens": 0}
        in_code, in_quote, several, other, ours = False, False, len(parts) > 1, None, 0
        if not several and (name := others.name(prose)):  # Catalan would come back as Spanish
            return {**r, "text": given, "ms": round((time.time() - t0) * 1000), "lang": None, "other": name, **steps}
        for i in range(0, len(parts), 2):
            at_line_start = i == 0 or parts[i - 1] != "\t"
            if at_line_start:
                in_quote = parts[i].lstrip().startswith(">")
            fence = at_line_start and parts[i].lstrip().startswith("```")
            # Code blocks, and "> " quotes of what someone else wrote, stay as they are.
            if not (fence or in_code or in_quote):
                cell = "\t" in parts[max(i - 1, 0) : i + 2]
                line_lang = lang
                if several:
                    alone = keep.without_tokens(parts[i])
                    if name := others.name(alone):
                        other = name
                        continue
                    ours += keep.has_words(alone)
                    line_lang = others.line_language(alone, lang)
                line = self._correct_line(parts[i], level, line_lang, prose, cell, words)
                parts[i] = line["text"]
                r = {**r, **line, "tokens": r["tokens"] + line["tokens"]}
            # "```ls```" opens and closes on its own line; the lines after it aren't code
            in_code ^= fence and "```" not in parts[i].lstrip().lstrip("`")
        r.pop("ids", None)
        r.pop("note", None)
        r.pop("raw", None)
        r.pop("rows", None)
        r.pop("out", None)
        if other and not ours:
            r["other"] = other
        r["text"] = "".join(parts)
        r["ms"] = round((time.time() - t0) * 1000)
        return {**r, **steps, "lang": lang}

    def _correct_line(self, line: str, level: int, lang: str | None, prose: str, cell: bool = False,
                      words: list[str] | tuple = ()) -> dict:
        """Correct one line around the parts that must stay as typed. `prose` is the whole text,
        for telling AI writing from the writer's own; `cell` marks one column of a table."""
        marker, body = keep.split_marker(line)
        if not keep.has_words(body):
            return {"text": line, "tokens": 0}
        start, end = keep.around_faces(body, words)
        core = body[start:end].strip()
        if not keep.has_words(core):
            return {"text": line, "tokens": 0}
        start = body.index(core, start)
        lead, trail = body[:start], body[start + len(core) :]
        masked, kept = keep.mask(core, words)
        if kept and not keep.has_words(masked):  # nothing but words on the list, or in another alphabet
            return {"text": marker + lead + keep.unmask(masked, kept) + trail, "tokens": 0}
        out, r = "", {"tokens": 0}
        left = keep.portions(masked, LONG)
        while left:
            part, gap = left.pop(0)
            if not keep.has_words(part):
                out += part + gap
                continue
            pieces = others.parts(part, lang)
            if len(pieces) > 1:
                one = self._correct_pieces(pieces, level, prose, bool(marker or cell))
            else:
                one = self._correct_masked(part, level, lang, prose, bool(marker or cell))
            r["tokens"] += one["tokens"]
            if prompts.skipped(part, one["text"]) and len(smaller := keep.portions(part, len(part) // 2)) > 1:
                left = [*smaller[:-1], (smaller[-1][0], gap), *left]
                continue
            if keep.lost(part, one["text"]):  # never send a broken link; leave this alone
                one = {"text": part, "fallback": "unchanged"}
            out += one["text"] + gap
            r = {**r, **one, "tokens": r["tokens"]}
        if trail.strip():
            out = keep.before_smiley(out, masked)
        r["text"] = marker + lead + keep.restore_smileys(keep.unmask(out, kept), core) + trail
        return r

    def _correct_masked(self, masked: str, level: int, lang: str | None, prose: str, item: bool = False) -> dict:
        """Correct a line, or a part of one, that has stand-ins for its links."""
        grammar, humanize = prompts.split_mode(level)
        # "MAD BCN AGP" above other lines is a row of codes.
        shouted = keep.shouted(masked) and (keep.shouted(prose) or bool(re.search(r"[^\W\d_]{4}", masked)))
        # Standard and up correct capitals, but not one line's of a text in small letters: a heading.
        in_capitals = shouted and (grammar < 2 or not keep.shouted(prose))
        if shouted:  # the model reads "CALL ME WEHN U GET HOEM" worse than "call me wehn u get hoem"
            masked = keep.unshout(masked, lang)
        masked = as_is = minimal.unslip(masked, lang)
        masked, short = shorthand.write_out(masked, prompts._CODES.get(lang or "", ""))
        if grammar == 0 and lang in prompts._CODES and (humanize == 0 or minimal.is_typed(prose, lang)):
            r = self._correct_one(masked, 0, lang)
            out = minimal.as_written(as_is, r.pop("raw"), lang)
            r["text"] = keep.shout(out) if in_capitals else out
            return r
        r = self._correct_safe(masked, level, lang)
        # A garbled word may come back without its accent: "etsas" -> "estas".
        out = accents.settle(r["text"], lang) if grammar else r["text"]
        if humanize > 0:
            out = prompts.humanize_post(out, lang, prose)
        else:
            out = keep.apostrophes_as_typed(out, as_is)
        out = shorthand.put_back(keep.restore_emoji(keep.numbers_as_typed(out, as_is), masked), short, grammar)
        if grammar == 1:
            out = light.as_typed(accents.settle(as_is, lang), out, lang, loose=humanize > 0, raw=as_is)
        if item or in_capitals:
            out = keep.tidy_item(out, masked)
        if in_capitals:
            out = keep.shout(out)
        r["text"] = out
        return r

    def _correct_pieces(self, pieces: list[tuple[str, str | None]], level: int, prose: str, item: bool) -> dict:
        """Correct a line in two languages, each part in its own."""
        out, tokens, grammar = [], 0, prompts.split_mode(level)[0]
        for piece, lang in pieces:
            part = piece.strip()
            settled = accents.settle(part, lang) if lang and grammar else part
            count = len(part.split())
            if lang and count >= 3 and keep.has_words(part):
                r = self._correct_masked(part, level, lang, prose)
                tokens += r["tokens"]
                # A few words have too little around them: "at the latest" -> "at least".
                if not keep.lost(part, r["text"]) and (count >= 5 or prompts.same_words(settled, r["text"]) or prompts.typo_hints(part, lang)):
                    settled = r["text"]
            out.append(settled)
        text = others.join([piece for piece, _ in pieces], out)
        if grammar >= 2:
            if not keep.STAND_IN.match(text):
                text = text[:1].upper() + text[1:]
            text = re.sub(r"(?<![\w'’])i(?=['’](?:m|ll|ve|d)\b)", "I", text)
            if text[-1:].isalpha() and not item:  # the last part was too short to be corrected
                text += "."
        return {"text": text, "tokens": tokens}

    def _correct_safe(self, text: str, level: int, lang: str | None) -> dict:
        """Correct one line; never return a translation. Retries with Humanize off, then gives up."""
        if prompts.split_mode(level)[0] >= 1:  # Minimal keeps missing apostrophes
            text = accents.settle(text, lang)
        r = self._guarded(text, level, lang)
        if r.get("fallback") == "unchanged":
            return r  # the guard already tried humanize-off and rejected it
        src_lang = lang or prompts.detect(text)[0]
        if not src_lang or self._same_lang(r["text"], src_lang):
            return r
        g, h = prompts.split_mode(level)
        if h:
            r2 = self._correct_one(text, g * prompts.H, lang)
            if self._same_lang(r2["text"], src_lang):
                r2["fallback"] = "humanize_off"
                return r2
        return {"text": text, "tokens": r["tokens"], "fallback": "unchanged"}

    @staticmethod
    def _drift(src: str, out: str, lang: str | None = None) -> int:
        d = (len(prompts.novel_words(src, out)) + len(prompts.dropped_words(src, out))
             + 2 * (prompts.turned(src, out) or prompts.person_dropped(src, out))
             + len(prompts.small_dropped(src, out, lang)))
        d += sum(1 for c in "%$€£#@" if c in out and c not in src)  # "100h" -> "100%"
        d += 3 * len(set(re.findall("[฿¥\u20a0-\u20ab\u20ad-\u20c0]", src)) - set(out))  # "฿100" -> "100 rubles"
        d += 2 * len(prompts.novel_numbers(src, out) + prompts.lost_numbers(src, out)) + 3 * keep.lost(src, out)
        n_src, n_out = len(src.split()), len(out.split())
        if n_out > min(1.8 * n_src + 3, 1.3 * n_src + 10):  # runaway output, commentary, or a long text said twice
            d += 10
        if lang:
            got, conf = prompts.detect(out)
            if got and got != lang and conf >= 0.6:  # translated
                d += 10
        return d

    def _guarded(self, text: str, level: int, lang: str | None) -> dict:
        """If the result invents words, loses a "not", flips who's speaking or leaves them out,
        retry pinned to the input's words."""
        def drift(r: dict) -> int:
            # A long note means the model didn't know what it was reading. Trust nothing from
            # that attempt but capitals, accents and punctuation.
            unsure = r.get("note") and not prompts.same_words(text, r["text"])
            return self._drift(text, r["text"], lang) + 10 * bool(unsure)

        def person_off(r: dict) -> bool:
            return (prompts.turned(text, r["text"]) or prompts.person_dropped(text, r["text"])
                    or bool(prompts.small_dropped(text, r["text"], lang)))

        def missing(r: dict) -> list[str]:
            words = prompts.dropped_words(text, r["text"]) + prompts.small_dropped(text, r["text"], lang) + prompts.lost_numbers(text, r["text"])
            if prompts.negation_changed(text, r["text"]):
                words += prompts.negations(text)
            return list(dict.fromkeys(words + (prompts.person_words(text, r["text"]) if person_off(r) else [])))

        self._prefix_for(level)  # may load the model, which has nothing to do with the text
        started = time.time()
        r = self._correct_one(text, level, lang)
        d = drift(r)
        g, h = prompts.split_mode(level)
        # Casual humanize may rephrase freely and polished/formal may reword a little;
        # all modes are guarded against flipping who's speaking.
        allowed = (1 if h == 2 else 0) + (1 if g >= 3 else 0)
        # A skipped word is lost meaning even within the allowance; anything else within it is fine.
        if not person_off(r) and d <= allowed and not prompts.dropped_words(text, r["text"]):
            return self._closer(text, level, lang, r, drift) if lang and g <= 2 and len(text.split()) <= SHORT else r
        best, best_d, tokens = r, d, r["tokens"]
        # Only skipped a word or two, or a "me" or "te": ask again for those words alone, which
        # keeps the spelling fixes a blanket copy bias would undo.
        wanted = missing(r)
        if wanted and not prompts.novel_words(text, r["text"]):
            for round_ in range(2):  # a second, stronger round if a word is still missing
                if time.time() - started > PATIENCE:
                    break
                r1 = self._correct_one(text, level, lang, keep=wanted, keep_bias=KEEP_BIAS * (1 + 0.75 * round_),
                                       last=best)
                tokens += r1["tokens"]
                d1 = drift(r1)
                if d1 < best_d:
                    best, best_d = r1, d1
                    best["fallback"] = "keep_words"
                still = missing(r1)
                if not still or prompts.novel_words(text, r1["text"]):
                    break
                wanted = list(dict.fromkeys(wanted + still))
        # The wrong person can be within the allowance (Casual with Polished or Formal); it still gets a retry.
        for b in GUARD_BIAS if best_d > allowed or person_off(best) else ():
            if time.time() - started > PATIENCE:
                break
            r2 = self._correct_one(text, level, lang, bias=b, last=best)
            tokens += r2["tokens"]
            d2 = drift(r2)
            if d2 < best_d:
                best, best_d = r2, d2
                best["fallback"] = f"copy_guard_{b:g}"
            if best_d == 0:
                break
        flipped = person_off(best)
        # Still clearly wrong, or without a word that was there: try without humanizing.
        if (best_d > allowed + 3 or flipped or prompts.dropped_words(text, best["text"])) and h and time.time() - started < PATIENCE:
            r3 = self._correct_one(text, g * prompts.H, lang)
            tokens += r3["tokens"]
            d3 = drift(r3)
            if d3 < best_d:
                best, best_d = r3, d3
                best["fallback"] = "humanize_off"
        content = prompts.content_words(text)
        if (best_d >= 10 or prompts.turned(text, best["text"])
                or (content and len(prompts.dropped_words(text, best["text"])) == len(content))):
            # translated, rambling, turned around or nothing left of it every time: leave the text alone
            best = {"text": text, "fallback": "unchanged"}
        best["tokens"] = tokens
        return best

    def _closer(self, text: str, level: int, lang: str, r: dict, drift) -> dict:
        """A short text without a typo, though the model changed words for others ("nos apasiona" ->
        "no me apasiona"): ask again, nearer to what was typed. Other forms of a word are corrections."""
        code = prompts._CODES[lang]
        new = typed.reworded(text, r["text"], code)
        if not new or prompts.typo_hints(text, lang) or typed.mistaken(text, code):
            return r
        tokens = r["tokens"]
        for b in GUARD_BIAS:
            r1 = self._correct_one(text, level, lang, bias=b, last=r)
            tokens += r1["tokens"]
            new1 = typed.reworded(text, r1["text"], code)
            if drift(r1) <= drift(r) and (not new1 or new - new1 > 1):
                r, new = {**r1, "fallback": "closer"}, new1
            if not new:
                break
        return {**r, "tokens": tokens}

    @staticmethod
    def _same_lang(out: str, src_lang: str) -> bool:
        got, conf = prompts.detect(out)
        return got is None or got == src_lang or conf < 0.6

    def _correct_one(self, text: str, level: int, lang: str | None, bias: float | None = None,
                     keep: list[str] | None = None, keep_bias: float = 0.0, last: dict | None = None) -> dict:
        """One attempt. A retry passes the attempt before it, at the same level, as `last`: most of it
        comes out the same again, which makes it the best guess, or all of it, and it's done."""
        lead = text[: len(text) - len(text.lstrip())]
        trail = text[len(text.rstrip()) :]
        core = text.strip()
        if not core:
            return {"text": text, "tokens": 0}

        g, h = prompts.split_mode(level)
        hints = prompts.typo_hints(core, lang)
        self._bias = self._bias_for(core, hints, COPY_BIAS[h] if bias is None else bias, keep, keep_bias)
        guess = (last or {}).get("ids") or self._encode(draft.guess(core, lang, g, hints) + "\n")
        anchors = self._keep_anchors(core, keep) if keep else []
        known, pred = self._again(last["out"], last["rows"], anchors) if last and last.get("rows") else ([], [])
        if known == "all":
            return {**{k: v for k, v in last.items() if k != "fallback"}, "tokens": 0}
        self._rows = [mx.concatenate(last["rows"])[: len(known)]] if known else []
        out = self._decode(self._encode(prompts.suffix(core, lang, hints)), guess, copy.deepcopy(self._prefix_for(level)),
                           max_new=int(len(self._encode(core)) * 1.6) + 32, anchors=anchors,
                           stop=() if "(" in core else self.bracket_ids, known=known, pred=pred)
        written = self.tok.decode(out, skip_special_tokens=True)
        ids = out[: -len(self.close_seq)] if self._done(out) else out
        # A note still going after NOTE tokens: the model is discussing the text, not correcting it.
        raw = self._clean(written, core)
        fixed = typed.as_typed(core, raw, lang, g, h, hints)
        if g <= 2:
            fixed = shorthand.as_typed(core, fixed, prompts._CODES.get(lang or "", ""))
        if lang == "French":
            fixed = french.as_typed(core, fixed, g, h)
        fixed = typed.spelling_as_typed(core, fixed, lang)
        fixed = verbs.as_typed(core, verbs.whom_as_typed(core, fixed, lang, formal=g >= 4), lang, formal=g >= 4)
        fixed = verbs.it_as_typed(core, verbs.going_as_typed(core, fixed, lang), lang)
        return {"text": lead + fixed + trail, "tokens": len(out), "ids": ids, "raw": raw, "out": out, "rows": self._rows,
                "note": prompts.has_note(written, core) and not self._done(out)}

    def _bias_for(self, core: str, hints: list, copy_bias: float, keep: list[str] | None, keep_bias: float):
        """Nudges added to the model's scores, or None. Copy bias: toward tokens already in the
        input, so the model fixes words instead of swapping in new ones (or ones from its
        examples). Hint bias: toward the spelling suggestions, so it actually uses them. Keep
        bias: toward words an earlier attempt dropped, to pull just those back in."""
        hint_words = [c for _, cs in hints for c in cs]
        nudges = [(hint_words, HINT_BIAS), ([core], copy_bias), (keep or [], keep_bias or KEEP_BIAS)]
        nudges = [(words, by) for words, by in nudges if words and by]
        if not nudges:
            return None
        vec = mx.zeros((self.vocab,), dtype=self.dtype)
        for words, by in nudges:
            vec[mx.array(sorted(self._word_token_ids(" ".join(words))))] = by
        return vec

    def _word_token_ids(self, text: str) -> set[int]:
        """Token ids of every input word, also in capitalized and space-prefixed forms."""
        ids = set(self._encode(text))
        for w in set(re.findall(r"\S+", text)):
            for v in {w, w.lower(), w[:1].upper() + w[1:]}:
                ids.update(self._encode(v))
                ids.update(self._encode(" " + v))
        return ids

    def _done(self, out: list[int]) -> bool:
        return out[-len(self.close_seq) :] == self.close_seq

    def _predict(self, ids: list[int], count: int, cache) -> list[int]:
        """Feeds ids; returns the token the model would write after each of the last `count`."""
        hidden = self.lm(mx.array(ids)[None], cache=cache)[0, -count:]
        self._rows.append(hidden)
        return self._pick(hidden)

    def _pick(self, hidden) -> list[int]:
        """The most likely token for each row the model gave, with the nudges added."""
        logits = self.lm.embed_tokens.as_linear(hidden)
        if self._bias is not None:
            logits = logits + self._bias
        return mx.argmax(logits, axis=-1).tolist()

    def _again(self, out: list[int], rows: list, anchors: list) -> tuple:
        """(how out would begin with the nudges and anchors set now, up to the first token that changes,
        what would be written at each place), or ("all", []) if nothing changes. The model gives the
        same rows for the same tokens, so it needn't run for this."""
        pred = self._pick(mx.concatenate(rows))
        for n, y in enumerate(pred):
            y = pred[n] = self._reinsert(out[:n], y, anchors) if anchors else y
            if n == len(out) or y != out[n]:
                if y in self.stop_ids and n == len(out):
                    return "all", []
                if y in self.stop_ids or n == len(out):
                    break
                return [*out[:n], y], pred
        else:
            if self._done(out):
                return "all", []
        for a in anchors:
            a[2] = False
        return [], []

    def _decode(self, block: list[int], guess: list[int], cache, max_new: int, anchors: list, stop=(), known=(), pred=()) -> list[int]:
        """The model's most likely text after `block`, the rest of the prompt. Every pass also
        checks the next part of the guess (draft.py); what the model doesn't agree with is
        rolled back, so the result is the same as writing one token at a time. A token in
        `stop` opens a note, which gets NOTE more tokens to end; some run on for seconds.
        The text is `known` to begin with those tokens; `pred` is from _again."""
        for c in cache:
            if isinstance(c, ArraysCache):
                c._tf_record = True  # let the conv patch keep inputs for _rewind
        out = list(known)
        for n, y in enumerate(out):
            if y in stop:
                max_new, stop = min(max_new, n + 1 + NOTE), ()
        if self._done(out):
            return out
        block = block + out
        chunks = (len(block) - 1) // STEP * STEP  # a very long line: the start of it on its own
        if chunks:
            self._prefill(block[:chunks], cache)
            block = block[chunks:]
        ahead = draft.Draft(guess, self.close_seq, lambda token: self.tok.decode([token]))
        if out:
            ahead.checked(len(pred) - 1, len(out) - 1, pred)
        self.passes = []
        while True:
            sent = ahead.next(len(block), max_new - len(out) - 1) if self.speculative else []
            pred = self._predict(block + sent, len(sent) + 1, cache)
            self.passes.append(len(block) + len(sent))
            for n in range(len(sent) + 1):
                if anchors:
                    pred[n] = self._reinsert(out, pred[n], anchors)
                y = pred[n]
                if y in self.stop_ids or len(out) >= max_new:
                    self._rows[-1] = self._rows[-1][: n + 1]
                    return out
                out.append(y)
                if self._done(out):
                    self._rows[-1] = self._rows[-1][: n + 1]
                    return out
                if y in stop:
                    max_new, stop = min(max_new, len(out) + NOTE), ()
                if n == len(sent) or sent[n] != y:
                    break
            self._rows[-1] = self._rows[-1][: n + 1]
            self._rewind(cache, len(block) + len(sent), len(block) + n)
            ahead.checked(len(sent), n, pred)
            block = [y]

    @staticmethod
    def _keep_anchors(core: str, keep: list[str]) -> list[list]:
        """For each dropped word: the two input words before it, and the word itself. The
        first word of all has none before it."""
        words = re.findall(r"[\wÀ-ÿ']+", core)
        wanted = {w.lower() for w in keep}
        return [[[prompts._norm(x) for x in words[i - 2 : i]], w, False]
                for i, w in enumerate(words) if i != 1 and w.lower() in wanted]

    def _reinsert(self, out: list[int], y: int, anchors: list) -> int:
        """Put a dropped word back where it was: when the output's last two words match the
        two input words before it and the model starts a different word, start that one."""
        piece = self.tok.decode([y])
        if not out:  # the first word: "me debes una comida" came back as "Debes una comida"
            for a in anchors:
                if not a[0] and not a[2]:
                    a[2] = True
                    if not prompts._norm(a[1]).startswith(prompts._norm(piece.strip()) or " "):
                        return self._encode(a[1] if piece[:1].islower() else a[1][:1].upper() + a[1][1:])[0]
            return y
        if not piece.startswith(" "):
            return y
        tail = [prompts._norm(w) for w in re.findall(r"[\wÀ-ÿ']+", self.tok.decode(out))[-2:]]
        for a in anchors:
            before, word, used = a
            if used or not before or len(tail) < 2:
                continue
            if all(SequenceMatcher(None, t, b).ratio() >= 0.6 for t, b in zip(tail, before)):
                a[2] = True
                if prompts._norm(piece.strip()) and prompts._norm(word).startswith(prompts._norm(piece.strip())):
                    return y  # the model is already writing it
                return self._encode(" " + word)[0]
        return y

    @staticmethod
    def _rewind(cache, block: int, keep: int):
        """Drop the last (block - keep) tokens of the block just fed through the model. LFM3's
        conv and sliding-window caches can't be trimmed, so this rolls them back by hand
        (conv inputs are recorded by the patch at the bottom)."""
        drop = block - keep
        if drop <= 0:
            return
        for c in cache:
            if type(c) is KVCache:
                c.offset -= drop
            elif isinstance(c, RotatingKVCache):
                # a multi-token update leaves the buffer in temporal order, so slice it
                c.keys = c.keys[..., : c._idx - drop, :]
                c.values = c.values[..., : c._idx - drop, :]
                c.offset -= drop
                c._idx -= drop
            elif isinstance(c, ArraysCache):
                full = c._tf_full  # [conv state (L-1) | block inputs]
                width = c.cache[0].shape[1]
                c.cache[0] = full[:, keep : keep + width]

    @staticmethod
    def _clean(out: str, src: str) -> str:
        return keep.marked(prompts.clean(out.split("</text", 1)[0].replace("<think>", "").replace("</think>", ""), src), src)


def _patch_short_conv():
    """Record each conv layer's [state | inputs] on its cache so _rewind can re-slice it."""
    from mlx_vlm.models.lfm2 import language as lfm2

    orig = lfm2.ShortConv._convolve_projected
    if getattr(orig, "_rinsewrite", False):
        return

    def patched(self, BCx, mask, cache, gdn_sink):
        prev = cache[0] if cache is not None else None
        out = orig(self, BCx, mask, cache, gdn_sink)
        if cache is not None and mask is None and getattr(cache, "_tf_record", False):
            B, _, x = mx.split(BCx, 3, axis=-1)
            if prev is None:
                prev = mx.zeros((BCx.shape[0], self.L_cache - 1, x.shape[-1]), dtype=x.dtype)
            cache._tf_full = mx.concatenate([prev, B * x], axis=1)  # lazy: only built on rewind
        return out

    patched._rinsewrite = True
    lfm2.ShortConv._convolve_projected = patched


_patch_short_conv()
