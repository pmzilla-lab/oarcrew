"""A check of names and secrets played by a command: it records each text it receives, then gives the verdict of its mode. Invented data.

    fake_check.py <folder> <tracker folder>      (the free texts on the input)

The file `mode` of the folder holds "accept" (default), "error" (exit code 2, no verdict) or "hang" (no answer). In "accept", a text that
holds an invented name or secret of REFUSED is refused (exit code 1).
"""
import json
import sys
import time
from pathlib import Path

REFUSED = ("Zorblax Quillfeather", "tok-INVENTED-0001")

folder, tracker = Path(sys.argv[1]), Path(sys.argv[2])
text = sys.stdin.read()
writes = tracker / "writes.jsonl"
with (folder / "checked.jsonl").open("a", encoding="utf-8") as stream:
    stream.write(json.dumps({"text": text, "writes_before": len(writes.read_text().splitlines()) if writes.exists() else 0}) + "\n")
mode = (folder / "mode").read_text() if (folder / "mode").exists() else "accept"
if mode == "hang":
    time.sleep(60)
if mode == "error":
    sys.exit(2)
sys.exit(1 if any(word in text for word in REFUSED) else 0)
