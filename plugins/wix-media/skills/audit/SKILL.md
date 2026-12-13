---
name: audit
description: Audit images and SVGs in a public Wix template against the Wix Media Assets Guide. Use for designer-facing asset review, comparing source editor assets, exporting and replacing selected images in an editor draft, or selecting live templates with outstanding image uploads from a Harmony workbook.
---

# Wix template asset audit

Deliver an interactive image-card review and the collected source files. Show a responsive gallery of uncropped previews with per-image fix selection, an issue tag and a click-to-enlarge detail view. Preserve separate cards for assets that share a fix. The report recommends changes. Editing a site, uploading to Drive, or changing a workbook status requires a separate request.

## Select and collect

Use a supplied viewer URL directly. For a Harmony XLSX export, use the runner’s `select` command and read its CSV. It locates the **Live** section, uses its own column headers and includes every named row whose **Images to Drive** value is **Ready for Upload**, ignoring case and surrounding whitespace. Rows that are blank, **Stuck**, **Uploading in Progress** or **Uploading Done** are left out. The workbook is an export of the Monday board [Harmony templates (Site Creation)](https://wix.monday.com/boards/18403041980). A row without a viewer link remains eligible but cannot start a run. For a single pilot, choose the first eligible row with an accessible **Template Viewer Link** unless the user names a row. Preserve the workbook row and upload status in the report.

Run the plugin tools from the designer’s project folder. Locate `scripts/run.sh` relative to this SKILL.md. Use its absolute path as RUNNER. The project-local runtime uses Node 22+ with npm, curl, Bash and either uv or Python 3.10+ with venv and pip. Run setup on first use and retry setup after a dependency failure. The runner uses Chrome on macOS or installs Playwright Chromium. For another installed browser, set CHROME_PATH to its Chromium executable. Use the same project directory or set WIX_AUDIT_RUNTIME to the same absolute directory on later turns.

```sh
bash "$RUNNER" setup
bash "$RUNNER" select "/path/to/export.xlsx" > eligible.csv
bash "$RUNNER" collect "$VIEWER" "$RUN"
bash "$RUNNER" audit "$RUN"
bash "$RUNNER" report "$RUN" "$RUN/report.html" --title "$TEMPLATE" --selection "$SELECTION"
```

Use the select step only for workbook input. Keep each audit in a fresh writable run directory in the project. Pass a meaningful title to the report even for direct viewer links.

The collector opens the viewer's demo iframe, follows site links within the demo path, scrolls desktop and mobile layouts, and records original Wix media IDs, CSS assets, network images and inline SVG placements. Catalogued inline shapes may expose a Wix shape ID. Failed source retrieval requires review. The optional third collector argument sets a page budget (default 60). Check the pending routes, failed viewport checks, embedded frames and scrolling limits. If inspected routes do not cover a visible gallery or a meaningful interaction, inspect that state separately or state the gap in the report. A public crawl does not establish the contents of Media Manager.

## Evaluate and review

Use the [Wix Media Assets Guide](https://docs.google.com/presentation/d/1Q13TRkecTYTmXJYbW1bZZ069cmLjpkzfpCc0uDRLLWo/edit) as the production specification. Judge width, format and density on the retrieved original. A resized delivery file supports a placement observation only. Keep missing density metadata distinct from confirmed non-72 dpi. Confirm whether a PNG is a full-frame photo, cutout, logo or component graphic by looking at it.

| Source category | Production checks |
|---|---|
| Photo or full-background illustration | JPEG, width 1920–5000 px, 72 dpi. Preserve the original for editing. |
| Cutout photo or illustration | Transparent PNG, width 980–5000 px, 72 dpi. Inspect edges on both light and dark backgrounds when relevant. |
| Vector art / illustrated icon | 200 × 200 artboard. Center the artwork with its longer side at 160. Pixel-perfect element dimensions. Up to eight colors, under 250 KB, no lines or masks. Pure black is reserved for translucent shadows. Other partial-opacity colors must also occur at full opacity. The guide’s near-black hex examples are ambiguous. Use the team's verified swatch. |
| Basic shape, arrow or action icon | Same 200/160 geometry. One full-black color. No lines or masks. Confirm the role of a monochrome asset before applying this category. |
| Divider | Artboard 1920 × 50–300. One full-black color, one opacity level, pixel-perfect dimensions, no lines or masks. Matching edge heights for a seamless repeat are recommended. |

Inspect the thumbnails, affected page context and any suspect originals at placement size. A packaged designer asset, a site wordmark and a Wix widget control may need different treatment. Classify component controls separately and label uncertain sources. For SVGs, the scripts check simple fills and estimate visible bounds. Complex styles, per-element alignment, black shadow layering, divider repeats and CMS editability can need manual review. The audit sends each original SVG file (proof `Wix media source`) to `svg-sanity`, the Wix upload sanitizer behind the [Wix SVG QA tool](https://wix-private.github.io/vector-image-lab/), and records its verdict as `wixSanity` in `audit.json`: `accepted` (with Wix's `type`, art `bbox` and recolorable `colors`), `rejected` (Wix's `message` and `code`, also an issue finding), `unavailable` or `skipped` (over 250 KB; both a review finding). So the QA tool's check is already done for original files. Inline page copies are not sent: they have no width and height, so Wix always rejects them (code 1205). Use the QA tool for those when accessible and state whether it was run. `--no-wix-check` turns the check off. The guide calls for an Illustrator post-export step for Figma vector art.

**Real brands.** Templates may not show real brand names or logos. The scripts cannot detect this, so look at every photo, cutout and vector art at full size, not only the thumbnail. Check clothing, packaging, devices, vehicles, signage, screens, jerseys and printed text. The template's own fictional brand is allowed, and so are social media icons used as social links. For a likely real brand, set the action to **Replace by designer** and give the card a `reason` that starts with "Real brand:" and names what you saw and where in the image. When you are not sure it is a real brand, add a `question` with choices such as **Replace image**, **Retouch to remove** and **Not a real brand** (the choices appear only in the standalone report). Never export a fix for it automatically.

For human-reviewed labels or changes, supply a small JSON object keyed by the asset's `key` in `audit.json`. Each entry may set `label`, `category`, `note`, or `action`. Use the script's exact categories: `Photo / full-background illustration`, `Cutout`, `Logo`, `Basic shape`, `Vector art`, `Divider`, `Interface graphic`, `Widget map`. Label the template's own wordmarks and logo files `Logo`: the guide has no rules for them, so they are not checked and not shown to the designer. The script decides `Logo` from the file name, so open every asset it categorised `Logo`. Keep the category only for the template's own wordmark or logo; otherwise set the real category in the review file so the asset is checked and shown. Flag a real company's logo like any other real-brand asset. `approve_page` prints how many logos were left out (`N logos left out`); tell the designer that number. Record evidence when overriding a category or recommending replacement. Run `bash "$RUNNER" audit "$RUN" --review review.json`, then rebuild the HTML. For clearer copy, an entry may include a `card` object with `reason` (one observed fact) and `action` (one short recommendation). For assets needing a decision, optionally provide `question` and an array of at least two short `choices` inside `card`. The choices appear only in the standalone report; the review desk shows the question but not the choices. Ask something the designer can actually decide. Keep secondary findings under Asset details. Prefer source-specific copy when a suggested fix depends on a measured dimension or classification.

Recommend **Fix** for a precise correction, **Recover or re-export** for a deficient source, **Upscale** only after a higher-quality original has been sought and the result checked at placement size, or **Replace by designer** when a repair would lose essential detail. For replacement, describe the subject, crop, position or transparency to preserve. Keep judgments about aesthetics distinct from confirmed guide failures. Mark unavailable sources and checks needing human input explicitly.

## Deliver

**Review desk (default when the Artifact tool is available).** After the review JSON is applied, render the fix previews, build the review desk and publish it as an Artifact:

```sh
bash "$RUNNER" preview_fixes "$RUN"
bash "$RUNNER" approve_page "$RUN" "$RUN/approve.html" --title "$TEMPLATE"
```

`preview_fixes` renders every enlargement up front (FSRCNN for photos, run through uv; Lanczos for cutouts) so the designer compares the real result with the original. An image it reports as `no preview` still gets its fix; the desk says the preview is not available. It also fixes SVGs, but only where that is certain: shapes and vector art whose only findings are artboard, art size or centering (plus a clip or mask that is a plain rectangle around all the art, and review notes), drawn only with straight edges and no transforms or styles. It rescales the art to 160 on its longer side, centers it on 200 × 200 and rounds every point to a whole pixel, then sends the result to Wix's upload check. Wix must accept it, measure the art at 160 and centered, keep every recolorable color and leave no pure black fixed. Those SVGs become **Claude will fix** with a before and after; every other SVG prints `SVG left for the designer: <reason>` and stays **Needs you**. Tell the designer that a fixed SVG's element must be resized in the editor after the swap, because the art now has its 20 px border. An SVG rebuilt from a page copy keeps the colors the page shows. `--no-svg` skips SVG fixes (they need the network). Without uv the fallback Python has no OpenCV, so run `bash "$RUNNER" preview_fixes "$RUN" --upscaler lanczos` instead; the export then reuses those Lanczos previews. The desk shows every image except logos, each with one status: **Claude will fix** (already selected), **Needs you**, **Good** or **Wix icon**. If `approve_page` stops because the page exceeds 15 MB, deliver the standalone report instead.

Publish `$RUN/approve.html` with the Artifact tool, `icon: "image"`, and capabilities exactly `{db: {rules: [{path: "decisions", read: "view", write: "admin"}]}, user: {}}`. Each audit gets a new artifact: never republish over an earlier audit's URL. Give the designer the link and one line: every fix Claude can make is already selected, so untick what you don't want, rename files if you like, press **Confirm**, then say "apply my fixes". Only the owner and Editors can change choices: anyone else the link is shared with sees it read-only, so the designer should run the skill themselves or be given edit access. Record the artifact URL and the audit ID (the value after `audit ` in the line `approve_page` prints) in `$RUN/approval.json` as `{"url": ..., "auditId": ...}`. After the first publish, run one `ArtifactData` `list` of `decisions` (expect empty) and say what you checked.

If the Artifact tool is unavailable in this session, skip the review desk and deliver the standalone report below with **Download selections**, as before. When the review desk was delivered, keep the standalone report for the archive only: don't hand the designer both.

**Standalone report (fallback).**

Use an image-first gallery with cobalt actions. Show only the image, a short issue tag and one Fix toggle on each actionable card. Omit visible image names, locations and measurements from the grid and enlarged preview. Keep descriptive accessible names. Put the recommendation and technical evidence under Asset details and keep placement information in the audit data. Keep one card per asset and use the Fixes, Questions and Other assets filters.

Tag undersized images **Scaling issue** when the required width is at most twice the original and **Too small** when the enlargement exceeds 2×. Use **Too big** for sources over the guide maximum. The 2× ceiling is a conservative workflow default, independent of Wix’s output-width rules. Inspect effective cropped detail at the actual placement size. Blur, compression, illegible lettering or face artifacts can require a better source even below the ceiling. For severe shortfalls recommend a larger matching master or a designer replacement. Compare any larger source in the workbook’s asset folder, when accessible.

**Fix** toggles the recommendation on or off in the grid and enlarged view. Show a checkmark on the selected button. **Other request** opens a free-text box on every card. Keep drafts per asset. **Save request** records the designer’s exact text, and **Edit request** reopens it. Keep all technical findings accessible after a decision. For older reports, keep explicit choices and leave “Reviewed” undecided. When rebuilding the same audit, optionally pass `--prior-state decisions.json` with its audit ID, answers and submitted requests to carry forward explicit input.

Give the designer a link or absolute path to the standalone report. Open it in their default browser when supported. To return decisions to Claude Code, use **Download selections** in the report and supply the saved JSON file in chat. Decisions and custom requests are indexed by stable asset ID. Start each new audit without prior choices.

Open the report, verify its asset counts, large previews, fix selection and deselection, per-asset custom requests, progress after reload, and mobile layout. Account for failed downloads. Include the standalone report (thumbnails embedded) and, when delivering assets, archive the report with `audit.json`, the downloaded `assets/` and the inventoried `inline/` files. Report the selected template, workbook row if applicable, coverage, consequential findings and any incomplete checks. Keep interface markup variants distinct from counts of original source files.

## Apply the designer’s selections

**From the review desk.** When the designer says "apply my fixes" (or similar), find the audit's `approval.json` (in `$RUN`, or in a new session under the project's audit folders; if there are several, ask which template). Call `ArtifactData` `list` on collection `decisions` for its URL with `query.limit` 1000 (follow `next_cursor` if one comes back) and `out_dir` set to `$RUN/decisions-raw` (one JSON file per saved choice). Then run:

```sh
bash "$RUNNER" decisions "$RUN/approve.html" "$RUN/decisions-raw" "$RUN/selections.json"
```

It always writes `$RUN/selections.json`. An image with no saved choice keeps its defaults: its fix is selected and it keeps its starting file name. Read the first line it prints:

- `confirmed: yes`: go on.
- `confirmed: changed`: the designer changed something after confirming. Go on with the current choices and tell them what changed (the `changed` list).
- `confirmed: no` (exit status 3): the designer has not pressed Confirm. Ask once: "You haven't confirmed in the page yet. Apply the N pre-selected fixes anyway?" Export only on a yes.

Report the summary in chat: what will be exported and under which file names (`export`), what the designer unticked (`kept`), each image that needs them with its instruction (`needs`), and renamed copies of good images (`copies`). When `export` or `copies` is above 0, export with the page as `REPORT_HTML` (it carries the same `wix-review-data` block):

```sh
bash "$RUNNER" export_fixes "$RUN" "$RUN/approve.html" "$RUN/selections.json" "$OUTPUT_ZIP" --allow-upscale --upscaler fsrcnn
```

The exporter names each file as the designer named it, delivers each ticked SVG fix exactly as Wix checked it (`SVG fix (accepted by Wix's upload check)`; a file changed since is refused), reuses the previews the designer saw, enlarges cutouts with Lanczos whatever `--upscaler` says, and adds each renamed good image as an unchanged copy. A file it delivers from the designer's preview prints `preview reused (<method>)` with the method that preview was made with, whatever `--upscaler` says. If a `not exported:` reason says FSRCNN needs OpenCV, that is a setup problem, not a problem with the image: a photo's preview is missing or out of date. Run `preview_fixes` again, then export again; do not ask the designer for a new source. A file the exporter refuses (CMYK, animated, 16-bit, transparency that disagrees with its category, and so on) prints `not exported: <file name>: <reason>`; the rest of the ZIP is still written and the exit status is 4 (no ZIP at all when every selected file was refused and there are no copies). Tell the designer which files were not exported and why, then export those by hand or ask for a new source. **Needs you** images are never exported automatically. Handle them per the rules below, under the designer's file name from `names`, or ask.

When the designer asks to apply fixes, use the latest explicit decisions from the same review surface and audit ID. Use the submitted answers keyed by asset ID. If a standalone report's saved choices are unavailable, ask for the choices or asset names. For the standalone report, keep approved-as-is, unanswered and legacy “Reviewed” items out of the export. On the review desk, an image with no saved choice keeps its default (fix selected); a ticked fix means “Use suggested fix” and is exported; an unticked fix means approved as is. Handle a saved custom request or a separately requested SVG re-export according to its text and the scope the designer asked for.

For standard raster corrections, match each selected card’s displayed recommendation to the audited original. The bundled exporter implements proportional width correction, JPEG for opaque photos, transparent PNG for cutouts, and 72 dpi. Use it when those operations implement the selected recommendations. Use the downloaded selections JSON (including `id`, `answers` and `requests`) and run:

```sh
# standalone report only: after the review desk, use the review-desk command above
bash "$RUNNER" export_fixes "$RUN" "$REPORT_HTML" "$DECISIONS_JSON" "$OUTPUT_ZIP"
```

Use the generated standalone report for `REPORT_HTML`. For a size shortfall, look for a larger matching master first. For eligible opaque photos, use `--allow-upscale --upscaler fsrcnn` for local learned super-resolution. The bundled FSRCNN 2× weights come from [Saafke/FSRCNN_Tensorflow](https://github.com/Saafke/FSRCNN_Tensorflow/tree/6a4812c4ef1c4f5947d79beafa32a05a6eb4a94d) under the adjacent Apache license. With uv, run `uv run --isolated --with opencv-contrib-python-headless==4.12.0.88 --with pillow python "/absolute/path/to/this/skill/scripts/export_fixes.py" ... --allow-upscale --upscaler fsrcnn`. A Python with the same packages can run it directly. Inference runs locally. The model processes overlapping tiles and the result is resized to the exact target. `--upscaler lanczos` supports conventional resizing and transparent cutouts. Inspect faces, text, edges and transparency in the export at placement size. Label the method. Over 2×, or when inspection shows lost detail, seek a better master or replacement. For mixed batches export independently eligible selections and identify each unresolved item. For a larger master, replacement, SVG, custom crop, or mixed batch, prepare those exports from the best source individually and assemble one ZIP containing exactly the requested files. Verify each file against its card, including dimensions, format, transparency and density where applicable. Before delivering any SVG, run `bash "$RUNNER" wix_check FILE.svg ...`: it sends each file to the same Wix upload check. Never deliver a file it prints as `REJECTED` (exit status 1); fix it first. Exit status 2 means the check could not run: say so and ask the designer to run the file through the Wix SVG QA tool. A `note:` line about fixed pure black means those parts won't follow theme colors; tell the designer. Identify any unresolved item. Deliver exported files locally. Publishing or applying changes to a live site requires a separate request.

## Editor comparison and replacement

For an editor comparison or a request to replace selected placements, follow [the editor workflow](references/editor.md). A request to review or export assets ends with those deliverables. Editor replacement is a separate draft operation.
