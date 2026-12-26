"""Rinsewrite inference server: JSON lines over stdin/stdout, model kept warm.

Request:  {"id": 1, "text": "...", "grammar": 0.5, "humanize": 0.5}   (both 0…1)
          with "words": ["Siobhan", ...] for words that must stay exactly like that
Commands: {"cmd": "warm", "grammar": g, "humanize": h}  pre-fill that mode (loads model if needed)
          {"cmd": "unload"}                             free the model; next request reloads it
Response: {"id": 1, "text": "...", "ms": 210, ...}   or   {"id": 1, "error": "..."}
          with "other": "Catalan" when the text is in a language Rinsewrite doesn't correct
Events:   {"event": "ready", "load_ms": ...}
"""

import json
import os
import sys
import time
import traceback

# Keep fd 1 private for the protocol; anything libraries print goes to stderr.
_proto = os.fdopen(os.dup(1), "w", buffering=1)
os.dup2(2, 1)
sys.stdout = sys.stderr

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def send(obj):
    _proto.write(json.dumps(obj, ensure_ascii=False) + "\n")
    _proto.flush()


def outdated():
    """Whether a package pinned in requirements.txt (name==version) is installed
    in another version or not at all: the app was updated, its packages weren't."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        with open(os.path.join(HERE, "requirements.txt")) as f:
            pins = [line.split("#")[0].strip().split("==") for line in f if "==" in line]
        return any(version(name) != pinned for name, pinned in pins)
    except PackageNotFoundError:
        return True
    except (OSError, ValueError):
        return False


def log_error(e):
    """Where an error happened and its type, without its message: a library's
    message can quote the text being rinsed, and that is never kept."""
    while e is not None:
        traceback.print_tb(e.__traceback__)
        print(type(e).__name__, file=sys.stderr)
        e = e.__cause__ or e.__context__


def main():
    t = time.time()
    if outdated():
        # The app offers the installer, which brings the packages up to date.
        send({"event": "fatal", "error": "The engine's packages are out of date", "unfinished": True, "outdated": True})
        return 1
    try:
        import prompts
        from engine import Engine

        engine = Engine()
        g, h = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) == 3 else (0.5, 0.5)
        engine.warm(g, h)
        engine.correct("warm up", g, h)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()  # nothing typed has been read yet, so the message can stay
        # A missing package or model means the install never finished; the app offers it again.
        send({"event": "fatal", "error": f"{type(e).__name__}: {e}",
              "unfinished": isinstance(e, ImportError) or type(e).__name__ == "ModelMissing"})
        return 1
    send({"event": "ready", "load_ms": round((time.time() - t) * 1000)})

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            rid = req.get("id")
            cmd = req.get("cmd", "correct")
            g, h = float(req.get("grammar", 0.5)), float(req.get("humanize", 0.5))
            if cmd == "warm":
                t = time.time()
                engine.warm(g, h)
                send({"event": "warmed", "ms": round((time.time() - t) * 1000)})
            elif cmd == "unload":
                engine.unload()
                send({"event": "unloaded"})
            else:
                was_loaded = engine.loaded
                r = engine.correct(req["text"], g, h, req.get("words") or ())
                r["id"] = rid
                r["reloaded"] = not was_loaded
                send(r)
        except Exception as e:  # noqa: BLE001
            log_error(e)
            send({"id": rid, "error": "The engine couldn't rinse this text"})  # the log has the rest
        finally:
            prompts.forget()
    return 0


if __name__ == "__main__":
    sys.exit(main())
