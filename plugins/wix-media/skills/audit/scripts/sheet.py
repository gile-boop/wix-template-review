"""Draw numbered contact sheets of the images on the review page, so Claude can look at each one and name it."""
import argparse
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from desk_data import desk
from review_data import build

COLUMNS, ROWS, CELL, TEXT = 5, 4, 300, 34


def picture(run, asset):
    path = run / "previews" / (asset["key"] + ".png")
    source = run / asset.get("file", "")
    return source if asset.get("format") != "SVG" and source.is_file() else path


def draw(run, entries, out):
    """One PNG per 20 images. entries: [(number, asset)]."""
    font, paths = ImageFont.load_default(20), []
    for start in range(0, len(entries), COLUMNS * ROWS):
        part = entries[start:start + COLUMNS * ROWS]
        page = Image.new("RGB", (COLUMNS * CELL, -(-len(part) // COLUMNS) * (CELL + TEXT)), "#9a9a9a")
        pen = ImageDraw.Draw(page)
        for i, (number, asset) in enumerate(part):
            x, y = i % COLUMNS * CELL, i // COLUMNS * (CELL + TEXT)
            pen.text((x + 8, y + 6), f"{number}  {asset['key'][:8]}", fill="black", font=font)
            path = picture(run, asset)
            if path.is_file():
                with Image.open(path) as opened:
                    opened.draft("RGB", (CELL * 2, CELL * 2))
                    image = ImageOps.exif_transpose(opened).convert("RGBA")
                image.thumbnail((CELL - 12, CELL - 8), Image.Resampling.LANCZOS)
                page.paste(image, (x + (CELL - image.width) // 2, y + TEXT), image)
        paths.append(out / f"sheet-{len(paths) + 1}.png")
        page.save(paths[-1])
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--all", action="store_true", help="Include images that already have a name.")
    args = parser.parse_args()
    audit, data = build(args.run)
    assets = {a["key"]: a for a in audit["assets"]}
    shown = [assets[r["key"]] for r in desk(data, audit) if r["status"] != "ui"]
    entries = [(n, a) for n, a in enumerate(shown, 1) if args.all or not a.get("label")]
    out = args.run / "names"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    for path in draw(args.run, entries, out):
        print(path)
    for number, asset in entries:
        size = "×".join(str(n) for n in asset.get("dimensions") or [])
        print(f"{number}\t{asset['key']}\t{asset['category']}\t{size}\t{asset.get('label') or 'no name yet'}")
    print(f"{len(entries)} of {len(shown)} images to name" if not args.all else f"{len(shown)} images")


if __name__ == "__main__":
    main()
