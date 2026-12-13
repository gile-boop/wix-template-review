"""List Live Harmony templates whose Images to Drive status is Ready for Upload, from a Monday XLSX export."""
import argparse
import csv
import sys
from openpyxl import load_workbook

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("workbook")
args = p.parse_args()
book = load_workbook(args.workbook, data_only=True)
out = csv.writer(sys.stdout)
out.writerow(["sheet", "row", "template", "images_to_drive", "viewer", "editor"])
found = False
for sheet in book:
    group = None
    columns = {}
    for cells in sheet:
        values = [str(c.value or "").strip() for c in cells]
        if values[0] and not any(values[1:]):
            group = values[0].casefold()
            columns = {}
            continue
        if group != "live":
            continue
        if "Images to Drive" in values and "Template Viewer Link" in values:
            columns = {name: values.index(name) for name in ("Name", "Images to Drive", "Template Viewer Link")}
            if "Editor Link" in values:
                columns["Editor Link"] = values.index("Editor Link")
            found = True
            continue
        if not columns or not values[columns["Name"]]:
            continue
        status = values[columns["Images to Drive"]]
        if status.casefold() != "ready for upload":
            continue
        link = cells[columns["Template Viewer Link"]]
        url = link.hyperlink.target if link.hyperlink else link.value
        editor = cells[columns["Editor Link"]] if "Editor Link" in columns else None
        editor_url = (editor.hyperlink.target if editor.hyperlink else editor.value) if editor else ""
        out.writerow([sheet.title, cells[0].row, values[columns["Name"]], status, url, editor_url])
if not found:
    raise SystemExit("Missing the Live group or its required column headers.")
