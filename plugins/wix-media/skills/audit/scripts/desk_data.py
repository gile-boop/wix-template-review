"""Review desk rows: one status, plain-language copy and a file name for every image."""
import re

from export_fixes import manual_reason
from upscale import needs_master

HIDDEN = {"Logo"}
ORDER = ["needs", "fix", "good", "ui"]
SVG_COPY = {
    "artboard": ("Wrong artboard", ["The artboard is ", "the wrong size"]),
    "art-size": ("Wrong size", ["The artwork is ", "the wrong size"]),
    "center": ("Off-center", ["The artwork is ", "off-center"]),
    "palette": ("Wrong colors", ["The colors break ", "the rules"]),
    "black": ("Pure black", ["It uses ", "pure black"]),
    "opacity": ("Opacity", ["An opacity breaks ", "the rules"]),
    "lines": ("Has lines", ["It contains ", "lines"]),
    "mask": ("Has a mask", ["It contains ", "a mask"]),
    "size": ("Too heavy", ["The file is ", "too heavy"]),
    "pixel-dimensions": ("Not pixel-perfect", ["Sizes are not ", "whole pixels"]),
    "embedded-image": ("Embedded photo", ["A photo is ", "embedded inside"]),
}
SVG_DEFAULT = ("Check this vector", ["This vector ", "needs a check"])


def _codes(asset):
    return {f["code"] for f in asset["findings"]}


def _width(asset):
    return (asset.get("dimensions") or [0])[0]


def _minimum(asset):
    return 980 if asset["category"] == "Cutout" else 1920


# Page sections, by the first problem an image has.
GROUPS = ("custom", "small", "large", "format", "dpi", "artboard")


def fix_group(asset, codes):
    if asset.get("format") == "SVG":
        return "artboard"
    return next((g for g in ("small", "large", "format") if g in codes), "dpi")


def status(card, asset, svg_fix=False):
    """'fix', 'needs', 'good' or 'ui'; None for an asset the desk does not show.
    svg_fix: preview_fixes made this SVG a fix that Wix accepted."""
    if asset["category"] in HIDDEN:
        return None
    if asset["action"] == "Interface inventory":
        return "ui"
    if svg_fix:
        return "fix"
    codes = _codes(asset) - {"editor-qa"}
    asked = asset.get("card", {}).get("question")
    if asset.get("format") == "SVG":
        codes -= {"source"}  # the copy on the page passes every check: nothing for the designer to do
    if not codes and not asked and asset["action"] not in ("Upscale", "Replace by designer"):
        return "good"
    too_far = "small" in codes and needs_master(_width(asset), _minimum(asset))
    return "fix" if manual_reason(card, asset) is None and not too_far else "needs"


def _rows(asset, codes, state):
    if state in ("ui", "good"):
        return []
    rows, width, cutout = [], _width(asset), asset["category"] == "Cutout"
    if "small" in codes and width:
        rows.append(["Width", f"{width:,} px", f"{_minimum(asset):,} px"])
    if "large" in codes:
        rows.append(["Width", f"{width:,} px", "5,000 px"])
    if "format" in codes:
        rows.append(["Format", asset.get("format") or "Unknown", "PNG" if cutout else "JPEG"])
    if "dpi" in codes:
        rows.append(["DPI", f"{asset['dpi'][0]:g}", "72"])
    if "dpi-unknown" in codes:
        rows.append(["DPI", "Not set", "72"])
    box = asset.get("viewBox")
    if box and "artboard" in codes:
        target = "1,920 × 50–300" if asset["category"] == "Divider" else "200 × 200"
        rows.append(["Artboard", f"{box[2]:g} × {box[3]:g}", target])
    ink = asset.get("inkBounds")
    if state == "fix" and asset.get("format") == "SVG" and ink and "art-size" in codes:
        rows.append(["Art size", f"{max(ink[2], ink[3]):g}", "160"])
    return rows


def _svg_fix_copy(asset, codes):
    """Copy for an SVG whose artboard, size or centering Claude rebuilt and Wix accepted."""
    code = next(c for c in ("artboard", "art-size", "center") if c in codes)
    tag, head = SVG_COPY[code]
    finding = next(f for f in asset["findings"] if f["code"] == code)
    reviewer = asset.get("card", {})
    return dict(tag=tag, head=head, why=reviewer.get("reason") or finding["evidence"],
                fix=dict(label="Fix the artboard", sub="200 × 200 with the art 160 wide and centered. Wix's upload check "
                         "accepts it. After you swap it in the editor, resize the element. Drag the slider to compare."))


def _fix_copy(asset, codes):
    cutout = asset["category"] == "Cutout"
    width, minimum = _width(asset), _minimum(asset)
    want = "PNG" if cutout else "JPEG"
    if "small" in codes:
        how = "Resized" if cutout else "AI upscale"
        return dict(tag="Too small", head=["This image is ", "too small"],
                    why=f"It's {width:,} px wide. {'Cutouts' if cutout else 'Full-width images'} need at least {minimum:,} px.",
                    fix=dict(label=f"Enlarge to {minimum:,} px", sub=f"{how}, {minimum / width:.1f}×. Drag the slider to compare."))
    if "large" in codes:
        return dict(tag="Too large", head=["Bigger than Wix ", "allows"],
                    why=f"It's {width:,} px wide. The limit is 5,000 px.",
                    fix=dict(label="Shrink to 5,000 px", sub="It looks the same."))
    if "format" in codes:
        kind = "cutout" if cutout else "photo"
        return dict(tag="Wrong file type", head=[f"A {kind} saved ", f"as {asset.get('format') or 'another type'}"],
                    why=f"{kind.capitalize()}s should be {want}.",
                    fix=dict(label=f"Save as {want}", sub="It looks the same." if cutout else "It looks the same and loads faster."))
    unknown = "dpi" not in codes
    return dict(tag="No DPI set" if unknown else "Wrong DPI", head=["The DPI isn't ", "set to 72"],
                why="The file has no DPI set. Wix asks for 72." if unknown else f"The file says {asset['dpi'][0]:g} dpi. Wix asks for 72.",
                fix=dict(label="Set to 72 dpi", sub="Only the DPI tag changes. The picture stays exactly as it is."))


def _needs_copy(card, asset, codes):
    reviewer = asset.get("card", {})
    findings = [f for f in asset["findings"] if f["code"] != "editor-qa"]
    first = findings[0] if findings else None
    svg_code = next((c for c in SVG_COPY if c in codes), None)
    if asset["action"] == "Replace by designer":
        brand = reviewer.get("reason", "").startswith("Real brand")
        seen = re.sub(r"^Real brand:?\s*", "", reviewer.get("reason", ""))
        out = dict(tag="Real brand" if brand else "Replace image",
                   head=["A real brand ", "is visible"] if brand else ["This image needs ", "replacing"],
                   why=seen[:1].upper() + seen[1:] or asset.get("note") or (first["evidence"] if first else ""),
                   cant=reviewer.get("action") or "Replace or retouch this image.")
    elif reviewer.get("question"):
        out = dict(tag=SVG_COPY[svg_code][0] if svg_code else "Your call", head=[reviewer["question"], ""],
                   why=reviewer.get("reason") or card["reason"],
                   cant=reviewer.get("action") or "Decide, then fix or replace the file yourself.")
    elif asset.get("format") == "SVG":
        tag, head = SVG_COPY.get(svg_code, SVG_DEFAULT)
        finding = next((f for f in findings if f["code"] == svg_code), first)
        why, ink = finding["evidence"] if finding else "", asset.get("inkBounds")
        if svg_code == "art-size" and ink:
            why = f"Its longer side is about {max(ink[2], ink[3]):.0f} px. It should be 160."
        where = "Claude only has the copy from the page, so" if asset["proof"] != "Wix media source" else "Claude can't fix this one safely, so"
        out = dict(tag=tag, head=head, why=reviewer.get("reason") or why,
                   cant=reviewer.get("action") or f"{where} export it again from your design file.")
    elif "small" in codes and needs_master(_width(asset), _minimum(asset)):
        out = dict(tag="Far too small", head=["Too small to ", "enlarge well"],
                   why=reviewer.get("reason") or f"It's {_width(asset):,} px wide and needs {_minimum(asset):,} px. That's more than 2× bigger.",
                   cant=reviewer.get("action") or f"Replace it with a file at least {_minimum(asset):,} px wide.")
    elif codes & {"unavailable", "source"}:
        out = dict(tag="Missing original", head=["Claude couldn't get ", "the original"],
                   why=reviewer.get("reason") or "Only the version shown on the page could be found.",
                   cant=reviewer.get("action") or "Check the uploaded file in the Media Manager.")
    else:
        out = dict(tag="Check", head=["This image ", "needs a check"],
                   why=reviewer.get("reason") or (first["evidence"] if first else ""),
                   cant=reviewer.get("action") or (first["fix"] if first else "Check this file yourself."))
    return out


def copy(card, asset, state, svg_fix=False):
    """Plain-language copy for one image."""
    codes = _codes(asset)
    out = dict(tag="", head=["", ""], why="", fix=None, cant="", rows=_rows(asset, codes, state), notes=[])
    if state == "ui":
        out.update(tag="Wix icon", head=["A Wix interface ", "icon"],
                   why="It comes with a Wix widget. It isn't one of your uploads, so there's nothing to check.")
    elif state == "good":
        out.update(tag="Good", head=["This image is ", "good"], why="It passes every check in the media guide.")
        if "source" in codes:
            out["why"] = "The copy on the page passes every check. Claude couldn't reach the original file."
        elif "editor-qa" in codes:
            out["notes"] = ["Run it through the Wix SVG QA tool before you upload it."]
    else:
        if svg_fix:
            out.update(_svg_fix_copy(asset, codes))
        else:
            out.update(_fix_copy(asset, codes) if state == "fix" else _needs_copy(card, asset, codes))
        out["notes"] = [f"{f['evidence']} {f['fix']}" for f in asset["findings"]]
        if svg_fix and asset["proof"] != "Wix media source":
            out["notes"].append("Rebuilt from the copy on the page, so its colors are the ones the page shows.")
    return out


def slug(label):
    label = re.sub(r"\.(jpe?g|png|webp|gif|avif|svg|tiff?|bmp)$", "", label.strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:80].strip("-") or "image"


def clean_name(text):
    """A designer-typed file name, reduced to a-z, 0-9 and hyphens. Mirrors ApproveLogic.cleanName."""
    return re.sub(r"[^a-z0-9-]", "", re.sub(r"\s+", "-", str(text).lower()))[:80].strip("-")


def ext(asset, state):
    if state == "fix" and asset.get("format") == "SVG":
        return "svg"
    if state == "fix":
        return "png" if asset["category"] == "Cutout" else "jpg"
    parts = (asset.get("file") or "").rsplit(".", 1)
    return parts[1].lower() if len(parts) == 2 else (asset.get("format") or "file").lower()


def unique(items):
    """[(key, name, ext)] in list order -> {key: (final name, clashed)}. Later duplicates get -2, -3."""
    seen, out = set(), {}
    for key, name, extension in items:
        final, n = name, 1
        while (final, extension) in seen:
            n += 1
            final = f"{name}-{n}"
        seen.add((final, extension))
        out[key] = (final, final != name)
    return out


def _custom_copy(asset, entry):
    """Copy for a file Claude made because the designer asked for it."""
    dims, size = asset.get("dimensions"), entry["size"]
    return dict(tag="Made on request", head=["You asked for ", "a change"], why="", cant="", notes=[],
                rows=[["Size", f"{dims[0]:,} × {dims[1]:,}", f"{size[0]:,} × {size[1]:,}"]] if dims and dims != size else [],
                fix=dict(label=entry["did"], sub="Claude made this file after your request. Drag the slider to compare."))


def desk(data, audit, svg_fixes=(), custom=None):
    """Rows the review desk shows, in list order. svg_fixes: keys of SVGs with a checked fix.
    custom: {key: index entry} of files made on request (add_fix); they replace whatever the row said."""
    custom = custom or {}
    assets = {a["key"]: a for a in audit["assets"]}
    rows = []
    for card in data["cards"]:
        asset = assets[card["key"]]
        svg_fix = card["key"] in svg_fixes
        state = status(card, asset, svg_fix)
        if state is None:
            continue
        row = dict(key=card["key"], label=card["label"], status=state, ext=ext(asset, state), group="",
                   **copy(card, asset, state, svg_fix and state == "fix"))
        if state == "fix":
            row["group"] = fix_group(asset, _codes(asset))
        if card["key"] in custom:
            entry = custom[card["key"]]
            row.update(status="fix", group="custom", ext=entry["file"].rsplit(".", 1)[1], **_custom_copy(asset, entry))
        rows.append(row)
    rows.sort(key=lambda r: ORDER.index(r["status"]))
    names = unique([(r["key"], slug(r["label"]), r["ext"]) for r in rows if r["status"] != "ui"])
    for row in rows:
        row["name"] = names[row["key"]][0] if row["key"] in names else ""
    return rows
