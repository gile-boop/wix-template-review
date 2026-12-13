"""Turn the choices saved by the review desk into the selections JSON export_fixes reads."""
import argparse
import json
import re
import sys
from pathlib import Path

from desk_data import clean_name, unique

FIX, KEEP = "Use suggested fix", "Approve asset as is"
CONFIRM = "confirm"
UNCONFIRMED = 3


def load_docs(raw):
    if isinstance(raw, dict) and isinstance(raw.get("docs"), list):
        raw = raw["docs"]
    if isinstance(raw, dict):
        raw = [{"id": k, "data": v} for k, v in raw.items()]
    out = []
    for d in raw if isinstance(raw, list) else []:
        if not isinstance(d, dict) or not isinstance(d.get("id"), str):
            continue
        data = d["data"] if "data" in d else {k: v for k, v in d.items() if k != "id"}
        if isinstance(data, dict):
            out.append({"id": d["id"].split("/")[-1], "data": data})
    return out


def read_docs(path):
    """A JSON file of docs, or the folder ArtifactData `list` writes with `out_dir` (one <id>.json per doc).
    A missing path means no docs: a designer who changed nothing saved nothing."""
    if not path.exists():
        return []
    if path.is_dir():
        return load_docs({f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(path.rglob("*.json"))})
    return load_docs(json.loads(path.read_text(encoding="utf-8")))


def to_selections(page, docs):
    """(selections, summary). No doc for an image means its defaults: fix selected, starting name."""
    mine = {d["id"]: d["data"] for d in docs if d["data"].get("auditId") == page["auditId"]}
    rows = [r for r in page["rows"] if r["status"] != "ui"]
    saved = {r["key"]: mine.get(r["key"], {}).get("name") for r in rows}
    saved = {key: clean_name(name) if isinstance(name, str) else "" for key, name in saved.items()}
    typed = {r["key"]: saved[r["key"]] or r["name"] for r in rows}
    final = unique([(r["key"], typed[r["key"]], r["ext"]) for r in rows])
    names = {key: name for key, (name, _) in final.items()}
    answers = {r["key"]: KEEP if mine.get(r["key"], {}).get("fix") is False else FIX for r in rows if r["status"] == "fix"}
    # A good image becomes a copy only when the designer typed a new name for it, not when it was merely renumbered.
    copies = [r["key"] for r in rows if r["status"] == "good" and saved[r["key"]] not in ("", r["name"])]
    file = {r["key"]: f"{names[r['key']]}.{r['ext']}" for r in rows}
    summary = dict(
        export=[[r["label"], file[r["key"]]] for r in rows if answers.get(r["key"]) == FIX],
        kept=[r["label"] for r in rows if answers.get(r["key"]) == KEEP],
        needs=[[r["label"], r["cant"]] for r in rows if r["status"] == "needs"],
        copies=[[r["label"], file[r["key"]]] for r in rows if r["key"] in copies],
        changed=[])
    confirm = mine.get(CONFIRM)
    if confirm and not (isinstance(confirm.get("fixes"), list) and isinstance(confirm.get("names"), dict)):
        confirm = None
    fixes = sorted(k for k, answer in answers.items() if answer == FIX)
    if not confirm:
        summary["confirmed"] = "no"
    elif sorted(confirm.get("fixes", [])) == fixes and confirm.get("names", {}) == names:
        summary["confirmed"] = "yes"
    else:
        summary["confirmed"] = "changed"
        before = set(confirm.get("fixes", []))
        for r in rows:
            key = r["key"]
            if r["status"] == "fix" and (key in before) != (key in fixes):
                summary["changed"].append(f"{r['label']}: fix {'selected' if key in fixes else 'unticked'}")
            if confirm.get("names", {}).get(key, names[key]) != names[key]:
                summary["changed"].append(f"{r['label']}: renamed to {file[key]}")
    return {"id": page["auditId"], "answers": answers, "names": names, "copies": copies}, summary


def report(summary):
    lines = ["confirmed: " + summary["confirmed"]]
    for name in ("export", "kept", "needs", "copies", "changed"):
        lines.append(f"{name}: {len(summary[name])}")
        lines += ["  - " + (" → ".join(item) if isinstance(item, list) else item) for item in summary[name]]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("page", type=Path)
    parser.add_argument("docs", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    match = re.search(r'id="approve-data">(.*?)</script>', args.page.read_text(encoding="utf-8"), re.S)
    page = json.loads(match.group(1)) if match else {}
    if "rows" not in page:
        raise SystemExit("This file is not a review desk page.")
    docs = read_docs(args.docs)
    if docs and not any(d["data"].get("auditId") == page.get("auditId") for d in docs):
        print(f"warning: {len(docs)} saved choices belong to another version of this page and were ignored", file=sys.stderr)
    selections, summary = to_selections(page, docs)
    print(report(summary))
    args.out.write_text(json.dumps(selections, indent=1, ensure_ascii=False), encoding="utf-8")
    if summary["confirmed"] == "no":
        raise SystemExit(UNCONFIRMED)


if __name__ == "__main__":
    main()
