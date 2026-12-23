"""Make the fixed file for every image Claude can fix, so the review page can show it and hand it over."""
import argparse
import hashlib
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import svg_fix
import wix_sanity
from desk_data import desk
from export_fixes import render
from review_data import build

SVG_PREVIEW = 800  # px, the same size the audit renders SVG previews at


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def targets(data, audit):
    """Keys of the photos and cutouts Claude will fix."""
    return [r["key"] for r in desk(data, audit) if r["status"] == "fix"]


def custom_fixes(run):
    """Entries for the files Claude made on request (add_fix)."""
    path = run / "fix-previews" / "index.json"
    entries = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return {key: entry for key, entry in entries.items() if entry.get("kind") == "custom"}


def svg_candidates(audit):
    """SVGs worth trying: shapes and vector art the designer was not asked about."""
    return [a for a in audit["assets"] if a.get("format") == "SVG" and a.get("category") in svg_fix.CATEGORIES
            and a.get("file") and not a.get("card", {}).get("question") and a.get("action") != "Replace by designer"]


def render_svgs(pairs):
    """Render (svg, png) pairs with the audit's own sharp. Raises OSError when it can't."""
    if not pairs:
        return
    script = Path(__file__).with_name("svg-render.cjs")
    args = ["node", str(script), str(SVG_PREVIEW)] + [str(p) for pair in pairs for p in pair]
    env = dict(os.environ)
    # run.sh sets NODE_PATH; outside it, use the project runtime run.sh would use.
    runtime = Path(env.get("WIX_AUDIT_RUNTIME") or Path.cwd() / ".wix-audit-tools")
    env.setdefault("NODE_PATH", str(runtime / "node_modules"))
    result = subprocess.run(args, capture_output=True, text=True, env=env)
    if result.returncode:
        raise OSError(result.stderr.strip() or "SVG preview failed")


def generate_svgs(run, audit, check, out):
    """Fix every SVG that can be fixed with certainty and that Wix accepts. ({key: entry}, {key: why not})."""
    index, kept, pairs = {}, {}, []
    for asset in svg_candidates(audit):
        key, source = asset["key"], run / asset["file"]
        try:
            fixed = svg_fix.fix(source.read_bytes(), asset)
            wix = svg_fix.verify(fixed, source.read_bytes(), check)
        except (svg_fix.NotFixable, OSError) as exc:
            kept[key] = str(exc)
            continue
        (out / (key + ".svg")).write_bytes(fixed)
        pairs.append((out / (key + ".svg"), out / (key + "-svg.png")))
        index[key] = dict(file=key + ".svg", preview=key + "-svg.png", kind="svg", size=[200, 200], method="svg",
                          source=digest(source), fixed=hashlib.sha256(fixed).hexdigest(), wix=wix)
    try:
        render_svgs(pairs)
    except OSError as exc:  # the fix stands without a picture; the desk says the preview is not available
        for key in index:
            index[key].pop("preview")
        print(f"SVG previews not rendered: {exc}")
    return index, kept


def generate(run, data, audit, photo_method="fsrcnn", svg_check=None, kept=None):
    """Every photo and cutout fix, and SVG fixes when svg_check (wix_sanity.check) is given.
    Files added with add_fix stay as they are.
    kept, when given, collects why each tried SVG stays with the designer."""
    out = run / "fix-previews"
    out.mkdir(exist_ok=True)
    assets = {a["key"]: a for a in audit["assets"]}
    made = custom_fixes(run)
    index, failed = {}, {}

    def one(key):
        asset = assets[key]
        cutout = asset["category"] == "Cutout"
        method = "lanczos" if cutout else photo_method
        try:
            blob, size, upscaled = render(run / asset["file"], cutout, True, method)
        except ValueError as exc:
            return key, None, str(exc)
        name = key + (".png" if cutout else ".jpg")
        (out / name).write_bytes(blob)
        return key, dict(file=name, size=list(size), method=method if upscaled else "export", source=digest(run / asset["file"])), ""

    with ThreadPoolExecutor(4) as pool:
        for key, entry, why in pool.map(one, targets(data, audit)):
            if entry:
                index[key] = entry
            else:
                failed[key] = why
    if svg_check:
        svgs, why = generate_svgs(run, audit, svg_check, out)
        index.update(svgs)
        if kept is not None:
            kept.update(why)
    index.update(made)
    (out / "index.json").write_text(json.dumps(index, indent=1))
    return index, failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--upscaler", choices=("fsrcnn", "lanczos"), default="fsrcnn",
                        help="Method for opaque photos. Cutouts always use lanczos.")
    parser.add_argument("--no-svg", action="store_true",
                        help="Skip SVG fixes. They need Wix's upload check, which is a network call.")
    args = parser.parse_args()
    audit, data = build(args.run)
    kept = {}
    index, failed = generate(args.run, data, audit, args.upscaler, None if args.no_svg else wix_sanity.check, kept)
    for key, entry in index.items():
        print(f"{key} {entry['size'][0]}x{entry['size'][1]} {entry['method']}")
    for key, why in failed.items():
        print(f"{key} no preview: {why}")
    for key, why in kept.items():
        print(f"{key} SVG left for the designer: {why}")
    svgs = sum(e.get("kind") == "svg" for e in index.values())
    made = sum(e.get("kind") == "custom" for e in index.values())
    print(f"{len(index) - svgs - made} fixed images, {len(failed)} without · {svgs} SVG fixes, {len(kept)} SVGs left for the designer"
          + (f" · {made} made on request" if made else ""))


if __name__ == "__main__":
    main()
