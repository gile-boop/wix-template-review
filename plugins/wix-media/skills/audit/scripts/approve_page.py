"""Build the review page that is published as a Claude Artifact.

A folder as output gives index.html with its pictures inside and the fixed files beside it, so the page can hand over
the ZIP itself. An .html file as output gives one self-contained page without the fixed files."""
import argparse
import base64
import hashlib
import io
import json
import shutil
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path

from PIL import Image, ImageOps, ImageStat

from desk_data import desk, slug
from preview_fixes import custom_fixes, digest
from review_data import build
from transparency import transparent

TEMPLATE = Path(__file__).resolve().parents[1] / "assets/approve.html"
STAGE_SIZES = (2000, 1600, 1200, 900)
SOFT_LIMIT, FOLDER_LIMIT, HARD_LIMIT = 12_000_000, 8_000_000, 15_000_000
BATCH_FILES, BATCH_BYTES = 250, 60_000_000  # below what one publish call accepts: 256 files, 64 MiB


class Embedded:
    """Pictures inside the page as data URIs. No fixed files: they would not fit."""
    files = False

    def image(self, image, quality=84):
        return "data:image/webp;base64," + base64.b64encode(webp(image, quality)).decode()

    def fixed(self, path):
        return ""


class Folder(Embedded):
    """Fixed files beside the page. The page also shows them, so nothing is uploaded twice and the publish list stays
    short. Their names are a content hash, so a changed file is a new file."""
    files = True

    def __init__(self, root):
        self.root = root
        page = root / "index.html"
        ours = page.is_file() and 'id="approve-data"' in page.read_text(encoding="utf-8")
        if (root / "files").exists() and not ours:
            raise SystemExit(f"{root} already has a files folder that this script did not make. Use an empty folder.")
        shutil.rmtree(root / "files", ignore_errors=True)
        (root / "files").mkdir(parents=True)

    def fixed(self, path):
        data = path.read_bytes()
        name = f"files/{hashlib.sha256(data).hexdigest()[:12]}{path.suffix}"
        (self.root / name).write_bytes(data)
        return name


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
    return out.getvalue()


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


def current(run, asset, entry):
    """The path of a fixed file that was made from the source the audit has now, or None."""
    if not entry:
        return None
    path, source = run / "fix-previews" / entry["file"], run / (asset.get("file") or "")
    now = digest(source) if asset.get("file") and source.is_file() else ""
    if not path.is_file() or entry["source"] != now or entry.get("fixed", "") not in ("", digest(path)):
        return None
    return path


def after(run, entry, store, file=""):
    """The picture of the fixed file as {image, size}, or None when it could not be drawn. A photo beside the page is its
    own picture."""
    path = run / "fix-previews" / (entry.get("preview", "") if entry["file"].endswith(".svg") else entry["file"])
    if not path.is_file():
        return None
    with Image.open(path) as result:
        own = file if not entry["file"].endswith(".svg") else ""
        return dict(image=own or store.image(result, 90), size=list(result.size))


def alike(image):
    """A fingerprint that is equal only for pictures that look the same at a small size."""
    return hashlib.sha256(image.convert("RGBA").resize((48, 48), Image.Resampling.LANCZOS).tobytes()).hexdigest()


def payload(run, title, data, audit, stage=STAGE_SIZES[0], store=None):
    store = store or Embedded()
    compared = ("small", "artboard", "custom")
    assets = {a["key"]: a for a in audit["assets"]}
    cards = {c["key"]: c for c in data["cards"]}
    index = run / "fix-previews" / "index.json"
    previews = json.loads(index.read_text(encoding="utf-8")) if index.is_file() else {}
    custom = {key: entry for key, entry in custom_fixes(run).items() if key in assets and current(run, assets[key], entry)}
    desk_rows = desk(data, audit, svg_fixes(run, audit, previews), custom)

    def build_row(row):
        key = row["key"]
        asset = assets[key]
        extra = dict(thumb="", image="", size=[0, 0], alpha=False, light=False, vector=asset.get("format") == "SVG", same="",
                     after=None, file="", bytes=[asset.get("bytes") or 0, 0], more=more(cards[key], asset))
        path = picture(run, asset)
        entry = previews.get(key)
        made = current(run, asset, entry) if row["status"] == "fix" else None
        if made:
            extra["file"], extra["bytes"][1] = store.fixed(made), made.stat().st_size
        if path:
            with Image.open(path) as opened:
                big = fit(ImageOps.exif_transpose(opened), stage)
            thumb = fit(big, 640 if store.files else 320)
            extra["thumb"] = store.image(thumb, 80)
            # Wix icons reuse the thumbnail: they are tiny, and it keeps the number of embedded images down.
            shown = thumb if row["status"] == "ui" else big
            # A fix that looks the same needs no second picture: the fixed file is shown.
            extra["image"] = extra["thumb"] if shown is thumb else (row["group"] not in compared and extra["file"]) or store.image(big)
            extra["size"] = list(shown.size)
            extra["alpha"], extra["light"] = look(big)
            if row["status"] == "needs" and extra["vector"]:
                extra["same"] = alike(big)
        if row["status"] == "fix" and row["group"] in compared:
            extra["after"] = after(run, entry, store, extra["file"]) if made else None
            if not extra["after"]:
                row["fix"] = {**row["fix"], "sub": row["fix"]["sub"].replace("Drag the slider to compare.", "Preview not available.")}
        return {**row, **extra}

    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(build_row, desk_rows))
    logos = json.loads((run / "audit.json").read_text(encoding="utf-8"))["assets"]
    return dict(title=title, auditId=data["id"], stage=stage, files=store.files, zip=slug(title) + "-fixes.zip",
                logos=sum(a.get("category") == "Logo" for a in logos), rows=rows)


def unnamed(page, audit):
    """How many images on the page still carry a file name instead of a name Claude gave them."""
    labels = {a["key"]: a.get("label") for a in audit["assets"]}
    return sum(row["status"] != "ui" and not labels[row["key"]] for row in page["rows"])


def _json(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).replace("<", r"\u003c")


def render(page, data):
    return (TEMPLATE.read_text(encoding="utf-8")
            .replace("<!--PAGE_TITLE-->", escape(page["title"] + " asset audit"))
            .replace("<!--APPROVE_DATA-->", _json(page))
            .replace("<!--REVIEW_DATA-->", _json(data)))


def build_page(run, title, soft=SOFT_LIMIT, make_store=Embedded):
    """(page, html), with the stage images stepped down until the page is under the soft limit."""
    audit, data = build(run, title)
    for stage in STAGE_SIZES:
        page = payload(run, title, data, audit, stage, make_store())
        html = render(page, data)
        if len(html.encode()) < soft:
            break
    return page, html


def build_folder(run, title, folder):
    """(page, publish batches). Writes the page with its fixed files, and the batches next to the folder."""
    folder.mkdir(parents=True, exist_ok=True)
    page, html = build_page(run, title, FOLDER_LIMIT, lambda: Folder(folder))
    if len(html.encode()) >= HARD_LIMIT:
        raise SystemExit("The review page exceeds 15 MB. Deliver the standalone report instead.")
    (folder / "index.html").write_text(html, encoding="utf-8")
    batches, room = [], (0, 0)
    for path in [folder / "index.html", *sorted(folder.glob("files/*"))]:
        size = path.stat().st_size
        if room[0] < 1 or size > room[1]:
            batches.append([])
            room = (BATCH_FILES, BATCH_BYTES)
        batches[-1].append({"as": path.relative_to(folder).as_posix(), "path": str(path.resolve())})
        room = (room[0] - 1, room[1] - size)
    folder.with_name(folder.name + ".publish.json").write_text(json.dumps(batches, indent=1), encoding="utf-8")
    return page, batches


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path, help="A folder, or an .html file for one self-contained page.")
    parser.add_argument("--title", default="Wix template")
    args = parser.parse_args()
    if args.out.suffix == ".html":
        page, html = build_page(args.run, args.title)
        if len(html.encode()) >= HARD_LIMIT:
            raise SystemExit("The review page exceeds 15 MB. Deliver the standalone report instead.")
        args.out.write_text(html, encoding="utf-8")
        where = f"stage {page['stage']} px"
    else:
        page, batches = build_folder(args.run, args.title, args.out)
        where = f"{sum(map(len, batches))} files in {len(batches)} publish batch{'' if len(batches) == 1 else 'es'}"
    count = Counter(row["status"] for row in page["rows"])
    logos = page["logos"]
    left_out = f" · {logos} logo{'' if logos == 1 else 's'} left out" if logos else ""
    unmade = [row["label"] for row in page["rows"] if row["status"] == "fix" and page["files"] and not row["file"]]
    names = unnamed(page, json.loads((args.run / "audit.json").read_text(encoding="utf-8")))
    if unmade:
        print(f"warning: {len(unmade)} fixes have no file, run preview_fixes: {', '.join(unmade)}", file=sys.stderr)
    if names:
        print(f"warning: {names} images have no name yet, run sheet and add a label for each to the review file", file=sys.stderr)
    print(f"{args.out} · {len(page['rows'])} images · {count['fix']} fixes · {count['needs']} need you · "
          f"{where}{left_out} · audit {page['auditId']}")


if __name__ == "__main__":
    main()
