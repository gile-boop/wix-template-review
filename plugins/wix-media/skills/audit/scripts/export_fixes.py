"""Export selected standard raster fixes from an existing Wix asset review."""
import argparse
import hashlib
import io
import json
import re
import struct
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageOps
import dpi_tag
from transparency import transparent
from upscale import needs_master, upscale_photo


class ReviewData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.payload = []
        self.reading = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.reading = dict(attrs).get("id") == "wix-review-data"

    def handle_data(self, data):
        if self.reading:
            self.payload.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.reading = False


AUTO_CODES = {"small", "large", "format", "dpi", "dpi-unknown"}


def manual_reason(card, asset):
    """Why this card can't go through the bundled raster export, or None when it can."""
    if asset.get("card", {}).get("question"):
        return "verify the original and its decision"
    codes = {f["code"] for f in asset["findings"]}
    dpi_only = codes == {"dpi-unknown"}
    if card["source"] != asset["source"] or card["proof"] != "Wix media source" or (card["group"] != "fix" and not dpi_only):
        return "verify the original and its decision"
    actions = {"Fix", "Recover or re-export", "Upscale"} | ({"Needs review"} if dpi_only else set())
    if (asset["category"] not in {"Cutout", "Photo / full-background illustration"}
            or asset["action"] not in actions or not codes or codes - AUTO_CODES):
        return "the selection needs a manual export"
    return None


def tag_only(path, cutout):
    """The same file with its DPI tag set to 72, when nothing else needs to change. None when it needs a real export."""
    data = Path(path).read_bytes()
    with Image.open(io.BytesIO(data)) as source:
        low, fmt = (980, "PNG") if cutout else (1920, "JPEG")
        turned = source.getexif().get(274, 1) != 1
        if source.format != fmt or not low <= source.width <= 5000 or turned or getattr(source, "is_animated", False):
            return None
        try:
            tagged = (dpi_tag.png if cutout else dpi_tag.jpeg)(data)
        except (ValueError, IndexError, struct.error):
            return None
        with Image.open(io.BytesIO(tagged)) as check:
            same = (check.mode, check.size) == (source.mode, source.size) and check.tobytes() == source.tobytes()
            if not same or any(abs(v - 72) > .1 for v in check.info.get("dpi", (0, 0))):
                return None
            return tagged, check.size


def render(path, cutout, allow_upscale, method="lanczos"):
    with Image.open(path) as source:
        if getattr(source, "is_animated", False) or source.mode not in {"RGB", "RGBA", "L", "LA", "P"}:
            raise ValueError("source needs a format-aware manual export")
        profile = source.info.get("icc_profile")
        if profile and source.mode in {"L", "LA"}:
            raise ValueError("preserve the grayscale color profile in a manual export")
        image = ImageOps.exif_transpose(source).convert("RGBA")
    if cutout != transparent(image):
        raise ValueError("source transparency and reviewed category disagree")
    tagged = tag_only(path, cutout)
    if tagged:
        return *tagged, False
    if not cutout:
        image = image.convert("RGB")  # drops a near-opaque alpha before resizing, so it can't tint the pixels
    minimum = 980 if cutout else 1920
    width = min(max(image.width, minimum), 5000)
    upscale = width > image.width
    if upscale and needs_master(image.width, width):
        raise ValueError(f"Too small: {image.width} px to {width} px exceeds 2×. Supply a larger master or replacement.")
    if upscale and not allow_upscale:
        raise ValueError("undersized original: look for a larger master or use --allow-upscale for a reviewed fallback")
    size = (width, max(1, round(image.height * width / image.width)))
    if upscale and method == "fsrcnn":
        if cutout:
            raise ValueError("FSRCNN supports opaque photos. Use an alpha-preserving resize for reviewed cutouts.")
        image = upscale_photo(image, size)
    elif size != image.size:
        image = image.resize(size, Image.Resampling.LANCZOS)
    fmt = "PNG" if cutout else "JPEG"
    options = {"optimize": True} if cutout else {"quality": 95, "subsampling": 0, "optimize": True}
    if profile:
        options["icc_profile"] = profile
    encoded = io.BytesIO()
    image.save(encoded, format=fmt, dpi=(72, 72), **options)
    encoded.seek(0)
    with Image.open(encoded) as check:
        check.load()
        if check.size != size or check.format != fmt or any(abs(v-72) > .1 for v in check.info["dpi"]):
            raise ValueError("export failed its dimensions, format or density check")
        if cutout and check.getchannel("A").getextrema()[0] == 255:
            raise ValueError("export lost its transparency")
    return encoded.getvalue(), size, upscale


def file_name(names, key, fallback):
    """The designer's name for this image, or the fallback. Refuses anything that is not a plain file name."""
    name = names.get(key) or fallback
    if not re.fullmatch(r"[a-z0-9-]{1,120}", name):
        raise ValueError(f"{key}: '{name}' is not a usable file name")
    return name


def preview_blob(run, key, asset):
    """The fix preview the designer saw, rendered earlier from this exact source, as (bytes, size, method), or None."""
    index = run / "fix-previews" / "index.json"
    if not index.is_file():
        return None
    entry = json.loads(index.read_text()).get(key)
    if not entry or entry.get("kind"):
        return None
    if entry["source"] != hashlib.sha256((run / asset["file"]).read_bytes()).hexdigest():
        return None
    blob = run / "fix-previews" / entry["file"]
    return (blob.read_bytes(), tuple(entry["size"]), entry["method"]) if blob.is_file() else None


def made_blob(run, key, asset):
    """A file that needs no render here: an SVG fix Wix accepted, or a file Claude made on request (add_fix).
    (bytes, suffix, what it is) while it still matches this source and is untouched since, or None."""
    index = run / "fix-previews" / "index.json"
    if not index.is_file():
        return None
    entry = json.loads(index.read_text()).get(key)
    if not entry or entry.get("kind") not in ("svg", "custom"):
        return None
    path = run / "fix-previews" / entry["file"]
    source = run / (asset.get("file") or "")
    now = hashlib.sha256(source.read_bytes()).hexdigest() if source.is_file() else ""
    if not path.is_file() or entry["source"] != now:
        return None
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["fixed"]:
        return None
    what = "SVG fix (accepted by Wix's upload check)" if entry["kind"] == "svg" else f"made on request: {entry['did']}"
    return data, path.suffix, what


REFUSED = 4  # exit status when some selected files could not be exported


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("run", "report", "decisions", "zip"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--allow-upscale", action="store_true")
    parser.add_argument("--upscaler", choices=("lanczos", "fsrcnn"), default="lanczos")
    args = parser.parse_args()
    html = ReviewData()
    html.feed(args.report.read_text())
    review = json.loads("".join(html.payload))
    decisions = json.loads(args.decisions.read_text())
    if not review["id"] or decisions["id"] != review["id"]:
        raise ValueError("decisions belong to a different review")
    audit = json.loads((args.run / "audit.json").read_text())
    if audit["viewer"] != review["viewer"]:
        raise ValueError("source files belong to a different template")
    cards = {a["key"]: a for a in review["cards"]}
    sources = {a["key"]: a for a in audit["assets"]}
    keys = [k for k, answer in decisions["answers"].items() if answer == "Use suggested fix"]
    names = decisions.get("names", {})
    copies = decisions.get("copies", [])
    if not keys and not copies:
        raise ValueError("no suggested fixes selected")
    allowed = [(args.run / folder).resolve() for folder in ("assets", "inline")]
    refused = []
    with tempfile.TemporaryDirectory(dir=args.zip.parent) as folder:
        tmp = Path(folder) / "selected.zip"
        with ZipFile(tmp, "w") as archive:
            for key in keys:
                card, asset = cards[key], sources[key]
                label = re.sub(r"[^a-z0-9]+", "-", card["label"].lower()).strip("-")[:60] or "asset"
                made = made_blob(args.run, key, asset)
                if made:
                    name = file_name(names, key, f"{label}-{key}") + made[1]
                    archive.writestr(name, made[0])
                    print(name, made[2])
                    continue
                reason = manual_reason(card, asset)
                if reason:
                    raise ValueError(f"{key}: {reason}")
                path = (args.run / asset["file"]).resolve()
                if not path.is_relative_to(allowed[0]):
                    raise ValueError(f"{key}: source outside downloaded assets")
                cutout = asset["category"] == "Cutout"
                method = "lanczos" if cutout else args.upscaler
                name = file_name(names, key, f"{label}-{key}") + (".png" if cutout else ".jpg")
                try:
                    reused = preview_blob(args.run, key, asset) if args.allow_upscale else None
                    if reused:
                        data, size, used = reused
                        done = f"preview reused ({used})"
                    else:
                        data, size, upscale = render(path, cutout, args.allow_upscale, method)
                        done = "upscaled" if upscale else "exported"
                except ValueError as exc:
                    refused.append(key)
                    print(f"not exported: {name}: {exc}")
                    continue
                archive.writestr(name, data)
                print(name, size, done)
            for key in copies:
                path = (args.run / sources[key]["file"]).resolve()
                if not any(path.is_relative_to(root) for root in allowed):
                    raise ValueError(f"{key}: source outside downloaded assets")
                name = file_name(names, key, key) + path.suffix.lower()
                archive.write(path, name)
                print(name, "copied unchanged")
        if len(refused) == len(keys) and not copies:
            return REFUSED
        with ZipFile(tmp) as archive:
            if len(set(archive.namelist())) != len(keys) - len(refused) + len(copies) or archive.testzip():
                raise ValueError("archive failed verification")
        tmp.replace(args.zip)
    return REFUSED if refused else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(str(exc))
