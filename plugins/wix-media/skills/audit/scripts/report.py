"""Render the designer review as a standalone HTML file and optional chat fragment."""
import argparse
import json
from html import escape
from pathlib import Path

from review_data import build, preview

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("run", type=Path)
parser.add_argument("html", type=Path)
parser.add_argument("--title", default="Wix template")
parser.add_argument("--selection", default="")
parser.add_argument("--inline", type=Path, help="Also write an inline review under 1 MB")
parser.add_argument("--prior-state", type=Path, help="Explicit designer answers from this same audit")
args = parser.parse_args()
audit, data = build(args.run, args.title, args.selection)
cards, signature = data["cards"], data["id"]
template = (Path(__file__).resolve().parents[1] / "assets/review.html").read_text()

if args.prior_state:
    prior = json.loads(args.prior_state.read_text())
    if prior.get("id") != signature:
        raise SystemExit("The prior decisions belong to a different audit.")
    data["prior"] = {name: prior.get(name, {}) for name in ("answers","requests")}
    data["prior"]["revision"] = prior.get("revision", 0)


def fragment(size):
    for ui, asset in zip(cards, audit["assets"]):
        ui["image"] = preview(args.run, asset, size)
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("<",r"\u003c")
    return template.replace("<!--AUDIT_DATA-->",payload)


full = fragment(1200)
args.html.write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'
                     +escape(args.title)+' · Asset review</title><style>body{margin:0;background:#f5f6f7}</style></head><body>'+full+'</body></html>')
if args.inline:
    for size in (960, 640, 420, 260, 150):
        content = full if len(full.encode()) < 1_000_000 else fragment(size)
        if len(content.encode()) < 1_000_000:
            args.inline.write_text(content)
            break
    else:
        raise SystemExit("Standalone report ready. This audit exceeds the inline size budget.")
