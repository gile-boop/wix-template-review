"""Put a file Claude made on request into the review page and the export, in place of what the page had for that image."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from PIL import Image

import wix_sanity
from preview_fixes import digest, render_svgs

SUFFIXES = {".svg": "SVG", ".jpg": "JPEG", ".png": "PNG"}


def add(run, key, file, did, check=wix_sanity.check):
    """Check the file, copy it into fix-previews and record it. Raises ValueError when it can't be used."""
    asset = next((a for a in json.loads((run / "audit.json").read_text(encoding="utf-8"))["assets"] if a["key"] == key), None)
    if not asset:
        raise ValueError(f"{key} is not an image in this audit")
    suffix = file.suffix.lower().replace(".jpeg", ".jpg")
    if suffix not in SUFFIXES:
        raise ValueError("use an SVG, JPEG or PNG file")
    data = file.read_bytes()
    out = run / "fix-previews"
    out.mkdir(exist_ok=True)
    name = f"{key}-custom{suffix}"
    entry = dict(file=name, kind="custom", did=did, method="custom", fixed=hashlib.sha256(data).hexdigest())
    source = run / (asset.get("file") or "")
    entry["source"] = digest(source) if asset.get("file") and source.is_file() else ""
    if suffix == ".svg":
        wix = check(data)
        if wix["status"] != "accepted":
            raise ValueError(f"Wix's upload check did not accept this SVG ({wix['status']}): {wix.get('message', '')}")
        box = re.search(rb'viewBox="([^"]+)"', data)
        entry.update(wix=wix, size=[round(float(n)) for n in box.group(1).split()[2:]] if box else [200, 200])
    else:
        with Image.open(file) as image:
            image.load()
            if image.format != SUFFIXES[suffix]:
                raise ValueError(f"{file.name} is really a {image.format} file")
            entry["size"] = list(image.size)
    (out / name).write_bytes(data)
    if suffix == ".svg":
        entry["preview"] = f"{key}-custom-svg.png"
        render_svgs([(out / name, out / entry["preview"])])
    index = out / "index.json"
    entries = json.loads(index.read_text(encoding="utf-8")) if index.is_file() else {}
    entries[key] = entry
    index.write_text(json.dumps(entries, indent=1), encoding="utf-8")
    return entry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("key")
    parser.add_argument("file", type=Path)
    parser.add_argument("--did", required=True, help='What you did, in a few words: "Resized to 160 px tall"')
    args = parser.parse_args()
    try:
        entry = add(args.run, args.key, args.file, args.did)
    except (ValueError, OSError) as exc:
        raise SystemExit(f"Not added: {exc}")
    print(f"{args.key} {entry['file']} added: {args.did}")


if __name__ == "__main__":
    main()
