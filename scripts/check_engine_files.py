#!/usr/bin/env python3
"""Fails when the app bundle lacks a file the engine needs: a module that
main.py imports, directly or through another module, or a word list. The
bundle gets only the files in the Makefile's ENGINE_FILES, and an engine
with one missing can't start.

    scripts/check_engine_files.py <the bundle's engine folder>
"""
import ast
import glob
import os
import sys

source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine")
bundled = sys.argv[1]

needed, queue = set(), ["main"]
while queue:
    name = queue.pop()
    path = os.path.join(source, name + ".py")
    # Anything that isn't a file in engine/ comes from Python or the venv.
    if name in needed or not os.path.exists(path):
        continue
    needed.add(name)
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    # ast.walk, not the top level only: main.py imports the engine inside a function.
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            queue += [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            queue.append(node.module.split(".")[0])

files = [name + ".py" for name in needed] + ["requirements.txt"]
files += [os.path.basename(path) for path in glob.glob(os.path.join(source, "words_*.tsv"))]
missing = sorted(name for name in files if not os.path.exists(os.path.join(bundled, name)))
if missing:
    sys.exit("error: the engine needs these files and the app doesn't have them; "
             "add them to ENGINE_FILES in the Makefile: " + ", ".join("engine/" + name for name in missing))
print(f"engine: all {len(files)} files it needs are in the app")
