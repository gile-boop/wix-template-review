"""Build the review desk page that is published as a Claude Artifact."""
import argparse
import base64
import io
import json
from collections import Counter
from html import escape
from pathlib import Path

from PIL import Image, ImageOps, ImageStat

from desk_data import desk
from preview_fixes import digest
from review_data import build
from transparency import transparent

TEMPLATE = Path(__file__).resolve().parents[1] / "assets/approve.html"
STAGE_SIZES = (2000, 1600, 1200, 900)
SOFT_LIMIT, HARD_LIMIT = 12_000_000, 15_000_000


def picture(run, asset):
    """The file the desk shows for this asset: the original, or the rendered preview for an SVG."""
    path = run / "previews" / (asset["key"] + ".png")
    source = run / asset.get("file", "")
    if asset.get("format") != "SVG" and source.is_file():
        path = source
    return path if path.is_file() else None


def fit(image, size):
    copy = image.copy()
    copy.thumbnail((size, size), Image.Resampling.LANCZOS)
    return copy


def webp(image, quality=84):
    out = io.BytesIO()
    image.save(out, "WEBP", quality=quality, method=4)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode()


def look(image):
    """(has transparency, its visible pixels are mostly light), measured on a small copy."""
    small = fit(image.convert("RGBA"), 64)
    alpha = small.getchannel("A")
    stat = ImageStat.Stat(small.convert("L"), mask=alpha.point(lambda a: 255 if a > 32 else 0))
    return transparent(small), bool(stat.count[0]) and stat.mean[0] > 170


def weight(size):
    return f"{size / 1_000_000:.1f} MB" if size >= 1_000_000 else f"{max(1, round(size / 1000))} KB"


def more(card, asset):
    """Facts for the collapsed More section."""
    dims, dpi = asset.get("dimensions"), asset.get("dpi")
    facts = []
    if dims:
        facts.append(["Original size", f"{dims[0]:,} × {dims[1]:,} px"])
    facts.append(["Format", asset.get("format") or "Unknown"])
    if asset.get("bytes"):
        facts.append(["File size", weight(asset["bytes"])])
    if asset.get("format") != "SVG":
        facts.append(["DPI", f"{dpi[0]:g}" if dpi else "Not set"])
    if asset.get("names"):
        facts.append(["Wix file name", asset["names"][0]])
    places = [" · ".join(part for part in (p["page"], p["section"]) if part) for p in card["places"]]
    return dict(places=places, facts=facts)


def svg_fixes(run, audit, previews):
    """Keys of SVGs whose checked fix was made from the file the audit has now."""
    assets = {a["key"]: a for a in audit["assets"]}
    return {key for key, entry in previews.items() if entry.get("kind") == "svg" and key in assets
            and (run / "fix-previews" / entry["file"]).is_file() and entry["source"] == digest(run / assets[key]["file"])}


def after(run, key, asset, previews):
    """The fix preview for this image as {image, size}, or None when there is no current one."""
    entry = previews.get(key)
    if not entry or entry.get("kind") == "svg" and not entry.get("preview"):
        return None
    path = run / "fix-previews" / entry.get("preview", entry["file"])
    if not path.is_file() or entry["source"] != digest(run / asset["file"]):
        return None
    with Image.open(path) as result:
        return dict(image=webp(result, 90), size=list(result.size))


def payload(run, title, data, audit, stage=STAGE_SIZES[0]):
    assets = {a["key"]: a for a in audit["assets"]}
    cards = {c["key"]: c for c in data["cards"]}
    index = run / "fix-previews" / "index.json"
    previews = json.loads(index.read_text(encoding="utf-8")) if index.is_file() else {}
    rows, fixed_svgs = [], svg_fixes(run, audit, previews)
    for row in desk(data, audit, fixed_svgs):
        key = row["key"]
        asset = assets[key]
        extra = dict(thumb="", image="", size=[0, 0], alpha=False, light=False, vector=asset.get("format") == "SVG",
                     after=None, more=more(cards[key], asset))
        path = picture(run, asset)
        if path:
            with Image.open(path) as opened:
                big = fit(ImageOps.exif_transpose(opened), stage)
            thumb = fit(big, 320)
            extra["thumb"] = webp(thumb)
            # Wix icons reuse the thumbnail: they are tiny, and it keeps the number of embedded images down.
            shown = thumb if row["status"] == "ui" else big
            extra["image"], extra["size"] = (extra["thumb"] if shown is thumb else webp(big)), list(shown.size)
            extra["alpha"], extra["light"] = look(big)
        if row["status"] == "fix" and (key in fixed_svgs or any(f["code"] == "small" for f in asset["findings"])):
            extra["after"] = after(run, key, asset, previews)
            if not extra["after"]:
                row["fix"] = {**row["fix"], "sub": row["fix"]["sub"].replace("Drag the slider to compare.", "Preview not available.")}
        rows.append({**row, **extra})
    return dict(title=title, auditId=data["id"], stage=stage, rows=rows)


def _json(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).replace("<", r"\u003c")


def render(page, data):
    return (TEMPLATE.read_text(encoding="utf-8")
            .replace("<!--PAGE_TITLE-->", escape(page["title"] + " asset audit"))
            .replace("<!--APPROVE_DATA-->", _json(page))
            .replace("<!--REVIEW_DATA-->", _json(data)))


def build_page(run, title, soft=SOFT_LIMIT):
    """(page, html), with the stage images stepped down until the page is under the soft limit."""
    audit, data = build(run, title)
    for stage in STAGE_SIZES:
        page = payload(run, title, data, audit, stage)
        html = render(page, data)
        if len(html.encode()) < soft:
            break
    return page, html


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("html", type=Path)
    parser.add_argument("--title", default="Wix template")
    args = parser.parse_args()
    page, html = build_page(args.run, args.title)
    if len(html.encode()) >= HARD_LIMIT:
        raise SystemExit("The review desk exceeds 15 MB. Deliver the standalone report instead.")
    args.html.write_text(html, encoding="utf-8")
    count = Counter(row["status"] for row in page["rows"])
    audit = json.loads((args.run / "audit.json").read_text(encoding="utf-8"))
    logos = sum(a.get("category") == "Logo" for a in audit["assets"])
    left_out = f" · {logos} logo{'' if logos == 1 else 's'} left out" if logos else ""
    print(f"{args.html} · {len(page['rows'])} images · {count['fix']} fixes · {count['needs']} need you · "
          f"stage {page['stage']} px{left_out} · audit {page['auditId']}")


if __name__ == "__main__":
    main()
