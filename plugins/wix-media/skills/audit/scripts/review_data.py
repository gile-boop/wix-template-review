"""Shared review data for the standalone report and the approval page."""
import base64
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import unquote

from PIL import Image, ImageOps
from upscale import needs_master


def preview(run, asset, size):
    path = run / "previews" / (asset["key"] + ".png")
    source = run / asset.get("file", "")
    if asset.get("format") != "SVG" and source.is_file():
        path = source
    if not path.is_file():
        return ""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        im.thumbnail((size, size), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        im.save(out, "WEBP", quality=84, method=4)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode()


def summary(asset, codes):
    category = asset["category"]
    width = asset.get("dimensions", [0])[0]
    if asset["action"] in ("Replace by designer", "Upscale"):
        evidence = asset["findings"][0]["evidence"] if asset["findings"] else ""
        return asset["action"], asset.get("note") or evidence
    if "small" in codes:
        target = 980 if category == "Cutout" else 1920
        return f"Re-export at {target:,} px or wider", f"The original is {width:,} px wide."
    if "large" in codes:
        return "Resize to 5,000 px wide", f"The original is {width:,} px wide."
    if "format" in codes:
        return ("Export as PNG" if category == "Cutout" else "Export as JPEG"), f"This {asset.get('format','file')} is a {'cutout' if category == 'Cutout' else 'full-frame image'}."
    if "dpi" in codes:
        return "Set the metadata to 72 dpi", "Keep the existing pixel dimensions."
    if category == "Logo":  # logos are not in the report, but their cards still feed the audit ID
        return "Confirm the wordmark", "The guide leaves logo artboard sizes open."
    if "unavailable" in codes or "source" in codes:
        return "Check the original", "The uploaded source still needs verification."
    if "dpi-unknown" in codes:
        return "Check the export settings", "The file has no readable DPI tag."
    if asset["findings"]:
        primary = next((f for f in asset["findings"] if f["level"] == "issue"), asset["findings"][0])
        return primary["fix"].split(". ")[0].rstrip("."), primary["evidence"]
    return asset["action"], ""


def decision(asset, codes):
    if asset["category"] == "Logo":  # see summary(): kept so the audit ID does not change
        return "Does this match the approved wordmark?", ["Keep this version", "Ask the brand designer"]
    if "source" in codes or "unavailable" in codes:
        return "Can you verify the original asset?", ["Source meets the guide", "Needs re-export", "Request the source"]
    if "dpi-unknown" in codes:
        return "Can you confirm the 72 dpi export setting?", ["Confirmed at 72 dpi", "Update the metadata", "Ask the designer"]
    if "editor-qa" in codes:
        return "Has the SVG passed source and editor QA?", ["Checks passed", "Needs a correction", "Request QA"]
    return "How should this asset be handled?", ["Keep after review", "Re-export", "Ask the designer"]


def page_name(root, url):
    slug = unquote(url.removeprefix(root.rstrip("/")).strip("/"))
    return " / ".join(s.replace("-", " ").title() for s in slug.split("/")) if slug else "Home"


def card(asset, root):
    findings = asset["findings"]
    codes = {f["code"] for f in findings}
    group = "inventory"
    if asset["action"] != "Interface inventory":
        if any(f["level"] == "issue" for f in findings) or asset["action"] in ("Upscale", "Replace by designer"):
            group = "fix"
        elif findings:
            group = "decision"
    copy = asset.get("card", {})
    action, reason = summary(asset, codes)
    question, choices = decision(asset, codes) if group == "decision" else ("", [])
    if group == "decision" and copy.get("question") and len(copy.get("choices", [])) >= 2:
        question, choices = copy["question"], copy["choices"]
    locations = {}
    for p in asset["placements"]:
        names = locations.setdefault(p["url"], [])
        detail = p.get("alt") or p.get("section")
        if detail and detail.lower() not in {"section","header","footer","article","main","homepage"} and detail not in names:
            names.append(detail)
    places = [{"url":u, "page":page_name(root, u), "section":" · ".join(names)} for u,names in locations.items()]
    label = asset.get("label") or next(iter(asset.get("names", [])), None) or asset["category"]+" · "+asset["key"][:6]
    return dict(key=asset["key"], group=group, label=label, category=asset["category"], format=asset.get("format",""),
                dimensions=asset.get("dimensions") or [], source=asset.get("source",""), proof=asset["proof"],
                action=copy.get("action") or action, reason=copy.get("reason") or reason,
                question=question, choices=choices, places=places, findings=findings, note=asset.get("note",""))


def comparisons(asset):
    codes = {f["code"] for f in asset["findings"]}
    dims = asset.get("dimensions") or []
    rules = []
    if dims and codes & {"small","large"}:
        width_limit = "At least 980 px wide" if asset["category"] == "Cutout" else "At least 1,920 px wide"
        if "large" in codes:
            width_limit = "Up to 5,000 px wide"
        rules.append(["Width", f"{dims[0]:,} px", width_limit])
    if "format" in codes:
        expected = "PNG" if asset["category"] == "Cutout" else "JPEG"
        rules.append(["Format", asset.get("format", "Unknown"), expected])
    if codes & {"dpi","dpi-unknown"}:
        density = asset.get("dpi")
        value = "No DPI tag" if not density else " × ".join(f"{n:g}" for n in dict.fromkeys(density)) + " dpi"
        rules.append(["Density", value, "72 dpi"])
    box = asset.get("viewBox")
    if box and "artboard" in codes:
        target = "1,920 × 50–300 px" if asset["category"] == "Divider" else "200 × 200 px"
        rules.append(["Rendered viewBox" if asset["proof"] == "rendered inline" else "Artboard",
                      f"{box[2]:g} × {box[3]:g}", target])
    return rules


def apply_tag(ui, asset):
    codes = {finding["code"] for finding in asset["findings"]}
    width = (asset.get("dimensions") or [0])[0]
    minimum = 980 if asset["category"] == "Cutout" else 1920
    if "small" in codes and width:
        severe = needs_master(width, minimum)
        ui["tag"] = "Too small" if severe else "Scaling issue"
        scale = minimum / width
        ui["sizeHint"] = f"{width:,} → {minimum:,} px · {scale:.2f}×"
        if asset["action"] == "Replace by designer":
            ui["tag"] = "Replace image"
        elif severe:
            ui["findings"] = [{**f, "fix":"Find a larger original or a replacement."} if f["code"] == "small" else f for f in ui["findings"]]
            ui["action"] = f"Find a larger master or replace this image. Reaching {minimum:,} px requires {scale:.2f}× enlargement."
    else:
        tags = [("large","Too big"), ("spelling","Spelling"), ("format","File format"), ("dpi","Resolution"),
                ("artboard","Artboard size"), ("art-size","Artwork size"), ("pixel-dimensions","Pixel alignment"),
                ("dpi-unknown","Check DPI"), ("unavailable","Missing source")]
        ui["tag"] = next((tag for code,tag in tags if code in codes),
                         "Check source" if ui["group"] == "decision" else "Review fix" if ui["group"] == "fix" else "")


def build(run, title="Wix template", selection=""):
    audit = json.loads((run / "audit.json").read_text())
    cards = [card(a, audit["root"]) for a in audit["assets"]]
    # The audit ID hashes the cards before comparisons and tags are added, as report.py always did.
    # It includes the logo cards, so leaving logos out below does not change the ID of an existing audit.
    signature = hashlib.sha256(json.dumps([audit["viewer"], cards], sort_keys=True).encode()).hexdigest()[:18]
    # Logos have no rules and are shown nowhere: leave them out of the report data and of the returned
    # assets, which report.py pairs with the cards one to one.
    kept = [i for i, a in enumerate(audit["assets"]) if a["category"] != "Logo"]
    cards = [cards[i] for i in kept]
    audit["assets"] = [audit["assets"][i] for i in kept]
    data = dict(title=title, selection=selection, viewer=audit["viewer"], id=signature, cards=cards,
                pages=[dict(page=page_name(audit["root"], p["url"]), url=p["url"], mode=p["mode"], error=p.get("error",""),
                            limited=bool(p.get("scrollLimit")), frames=len(p.get("frames",[]))) for p in audit["pages"]],
                pending=audit.get("pending",[]), qa=audit.get("cmsValidation",{}).get("summary","Hosted Wix SVG validation was not run."))
    for ui, asset in zip(cards, audit["assets"]):
        ui["comparisons"] = comparisons(asset)
        apply_tag(ui, asset)
    return audit, data
