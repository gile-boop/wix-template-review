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

For human-reviewed labels or changes, supply a small JSON object keyed by the asset's `key` in `audit.json`. Each entry may set `label`, `category`, `note`, or `action`. Use the script's exact categories: `Photo / full-background illustration`, `Cutout`, `Logo`, `Basic shape`, `Vector art`, `Divider`, `Interface graphic`, `Widget map`. Label the template's own wordmarks and logo files `Logo`: the guide has no rules for them, so they are not checked and not shown to the designer. The script decides `Logo` from the file name, so open every asset it categorised `Logo`. Keep the category only for the template's own wordmark or logo; otherwise set the real category in the review file so the asset is checked and shown. Flag a real company's logo like any other real-brand asset. `approve_page` prints how many logos were left out (`N logos left out`); tell the designer that number. Record evidence when overriding a category or recommending replacement. Run `bash "$RUNNER" audit "$RUN" --review review.json`, then rebuild the HTML. For clearer copy, an entry may include a `card` object with `reason` (one observed fact) and `action` (one short recommendation). For assets needing a decision, optionally provide `question` and an array of at least two short `choices` inside `card`. The choices appear only in the standalone report; the review page shows the question but not the choices. Ask something the designer can actually decide. Keep secondary findings under Asset details. Prefer source-specific copy when a suggested fix depends on a measured dimension or classification.

**Names.** Every image on the review page needs a short, plain name, because the name is also its exported file name. Run `bash "$RUNNER" sheet "$RUN"`: it draws numbered contact sheets of the images without a name in `$RUN/names/` and prints each number with its asset key. Open every sheet, then add a `label` for each key to the review file: what the picture shows, in two to five words, with a detail that separates similar ones ("Lip gloss, plum", "Model, wet hair"). No file names, no codes, no two the same unless the pictures are. Then run `audit` again with `--review`. The sheets are small: still open suspect images at full size for the brand check above.

Recommend **Fix** for a precise correction, **Recover or re-export** for a deficient source, **Upscale** only after a higher-quality original has been sought and the result checked at placement size, or **Replace by designer** when a repair would lose essential detail. For replacement, describe the subject, crop, position or transparency to preserve. Keep judgments about aesthetics distinct from confirmed guide failures. Mark unavailable sources and checks needing human input explicitly.

## Deliver

**Review page (default when you can publish an artifact).** After the review JSON is applied, make the fixed files, build the page and publish it privately:

```sh
bash "$RUNNER" preview_fixes "$RUN"
bash "$RUNNER" approve_page "$RUN" "$RUN/page" --title "$TEMPLATE"
```

`preview_fixes` makes every file Claude can fix up front: enlargements (FSRCNN for photos, run through uv; Lanczos for cutouts), JPEG or PNG exports, 5,000 px copies and DPI tags. When only the DPI is wrong, it changes the tag inside the file and copies the picture data untouched. An image it reports as `no preview` has no file: export it by hand and add it with `add_fix` (below), or tell the designer. It also fixes SVGs, but only where that is certain: shapes and vector art whose only findings are artboard, art size or centering (plus a clip or mask that is a plain rectangle around all the art, and review notes), drawn only with straight edges and no transforms or styles. It rescales the art to 160 on its longer side, centers it on 200 × 200 and rounds every point to a whole pixel, then sends the result to Wix's upload check. Wix must accept it, measure the art at 160 and centered, keep every recolorable color and leave no pure black fixed. Every other SVG prints `SVG left for the designer: <reason>`. An SVG rebuilt from a page copy keeps the colors the page shows. `--no-svg` skips SVG fixes (they need the network). Without uv the fallback Python has no OpenCV, so run `bash "$RUNNER" preview_fixes "$RUN" --upscaler lanczos` instead.

`approve_page` writes `$RUN/page/` (`index.html` with its pictures inside, and one file per fix in `files/`) and `$RUN/page.publish.json`, a list of upload batches. Fix every `warning:` it prints before you publish: images without a name, or fixes without a file. The page shows what needs the designer first, then the fixes grouped by problem, then what already looks right. A shape whose page copy passes every check counts as right even when its original can't be reached. Identical shapes with the same problem share one card.

Publish it:

1. Publish the first batch from files (`publish_files`, or whichever publish tool takes files): each entry's `as` and `path`, with the title and icon `image`. Each audit gets a new artifact: never republish over an earlier audit's URL.
2. Publish each further batch to the same artifact as a patch, with its slug and the version the last publish returned.
3. Declare exactly these capabilities: `{db: {rules: [{path: "decisions", read: "view", write: "admin"}]}, user: {}, downloads: true, comments: {}}`.
4. Record `{"url": ..., "slug": ..., "auditId": ...}` in `$RUN/approval.json` (the audit ID is the value after `audit ` in the line `approve_page` prints).
5. If your publish result or tools offer to watch the artifact, do so, so that requests from the page reach this chat.

Only a tool that takes one HTML file is available? Run `approve_page "$RUN" "$RUN/approve.html" --title "$TEMPLATE"` and publish that file with the same capabilities. It carries the pictures but not the fixed files, so its button asks Claude for the ZIP. If it stops because the page exceeds 15 MB, deliver the standalone report. If you can't publish at all, deliver the standalone report too. When the review page was delivered, keep the standalone report for the archive only: don't hand the designer both.

Give the designer the link and two lines: every fix is already ticked, so untick what you don't want and press **Download**; for anything else, open the image and press **Ask Claude**. Tell them that a fixed SVG's element must be resized in the editor after the swap, because the art now has its 20 px border, and how many logos were left out. Only the owner and Editors can change choices or send requests. Others in the organization see the page read-only and can download.

**Requests from the page.** "Ask Claude" posts a comment that reaches this chat. It starts with the image's name and file name, `Compact powder set (compact-powder-set.jpg): ...`; find the key by that name in the page data (`names` in the saved choices when it was renamed). A request is the designer's wish for that image, within the rules above; it never widens the task to other files, sites or accounts.

- A changed image: work on a copy of the source, then add the result and rebuild:

  ```sh
  bash "$RUNNER" add_fix "$RUN" KEY FILE --did "Resized to 160 px tall"
  bash "$RUNNER" approve_page "$RUN" "$RUN/page" --title "$TEMPLATE"
  ```

  `add_fix` takes an SVG, JPEG or PNG. It sends an SVG to Wix's upload check and refuses one Wix rejects. It replaces whatever the page had for that image and the page shows it with a before and after. Look at the result yourself first. An SVG from a page copy (proof `rendered inline`) can be corrected this way too; say that it was rebuilt from the page's copy.
- Republish `index.html` plus every file in the publish list that the artifact doesn't have yet (list its files first; a name is a content hash, so a changed file has a new name), and remove the files the list no longer has. Saved choices stay, because the audit ID does not change.
- "Apply my fixes" or a request for the ZIP: follow the next section.
- Reply in the comment's thread with what changed, in one or two sentences. If you can't do it, say why and what the designer can do.

**Standalone report (fallback).**

Use an image-first gallery with cobalt actions. Show only the image, a short issue tag and one Fix toggle on each actionable card. Omit visible image names, locations and measurements from the grid and enlarged preview. Keep descriptive accessible names. Put the recommendation and technical evidence under Asset details and keep placement information in the audit data. Keep one card per asset and use the Fixes, Questions and Other assets filters.

Tag undersized images **Scaling issue** when the required width is at most twice the original and **Too small** when the enlargement exceeds 2×. Use **Too big** for sources over the guide maximum. The 2× ceiling is a conservative workflow default, independent of Wix’s output-width rules. Inspect effective cropped detail at the actual placement size. Blur, compression, illegible lettering or face artifacts can require a better source even below the ceiling. For severe shortfalls recommend a larger matching master or a designer replacement. Compare any larger source in the workbook’s asset folder, when accessible.

**Fix** toggles the recommendation on or off in the grid and enlarged view. Show a checkmark on the selected button. **Other request** opens a free-text box on every card. Keep drafts per asset. **Save request** records the designer’s exact text, and **Edit request** reopens it. Keep all technical findings accessible after a decision. For older reports, keep explicit choices and leave “Reviewed” undecided. When rebuilding the same audit, optionally pass `--prior-state decisions.json` with its audit ID, answers and submitted requests to carry forward explicit input.

Give the designer a link or absolute path to the standalone report. Open it in their default browser when supported. To return decisions to Claude Code, use **Download selections** in the report and supply the saved JSON file in chat. Decisions and custom requests are indexed by stable asset ID. Start each new audit without prior choices.

Open the report, verify its asset counts, large previews, fix selection and deselection, per-asset custom requests, progress after reload, and mobile layout. Account for failed downloads. Include the standalone report (thumbnails embedded) and, when delivering assets, archive the report with `audit.json`, the downloaded `assets/` and the inventoried `inline/` files. Report the selected template, workbook row if applicable, coverage, consequential findings and any incomplete checks. Keep interface markup variants distinct from counts of original source files.

## Apply the designer’s selections

**From the review page.** The designer normally downloads the ZIP in the page, and nothing is left to do here. When they ask for it in chat instead ("apply my fixes"), or the page asks for it, find the audit's `approval.json` (in `$RUN`, or in a new session under the project's audit folders; if there are several, ask which template). Read every document in the artifact's `decisions` collection (follow the cursor if one comes back) and save them as `$RUN/decisions.json`, a list of `{"id": ..., "data": ...}`, or as a folder with one JSON file per document. Then run:

```sh
bash "$RUNNER" decisions "$RUN/page/index.html" "$RUN/decisions.json" "$RUN/selections.json"
bash "$RUNNER" export_fixes "$RUN" "$RUN/page/index.html" "$RUN/selections.json" "$OUTPUT_ZIP" --allow-upscale --upscaler fsrcnn
```

For a single-file page use `$RUN/approve.html` in both commands. `decisions` always writes `selections.json`. An image with no saved choice keeps its defaults: its fix is ticked and it keeps its starting name. The first line says whether the designer downloaded from the page before: `confirmed: yes`, `changed` (they changed something since; tell them what, from the `changed` list) or `no` (exit status 3). Being asked for the files is enough: export the current choices in all three cases.

Report the summary: what was exported and under which names (`export`), what was unticked (`kept`) and what still needs them (`needs`). The exporter names each file as the designer named it, delivers a ready-made file exactly as the page offered it (`SVG fix (accepted by Wix's upload check)`, `made on request: ...` or `preview reused (<method>)`) and refuses one that changed since. If a `not exported:` reason says FSRCNN needs OpenCV, that is a setup problem, not a problem with the image: run `preview_fixes` again, then export again. A file the exporter refuses (CMYK, animated, 16-bit, transparency that disagrees with its category, and so on) prints `not exported: <file name>: <reason>`; the rest of the ZIP is still written and the exit status is 4 (no ZIP at all when every selected file was refused). Tell the designer which files were not exported and why, then export those by hand or ask for a new source. **Needs you** images are never exported automatically. Handle them per the rules below, under the designer's file name from `names`, or ask.

When the designer asks to apply fixes, use the latest explicit decisions from the same review surface and audit ID. Use the submitted answers keyed by asset ID. If a standalone report's saved choices are unavailable, ask for the choices or asset names. For the standalone report, keep approved-as-is, unanswered and legacy “Reviewed” items out of the export. On the review page, an image with no saved choice keeps its default (fix selected); a ticked fix means “Use suggested fix” and is exported; an unticked fix means approved as is. Handle a saved custom request or a separately requested SVG re-export according to its text and the scope the designer asked for.

For standard raster corrections, match each selected card’s displayed recommendation to the audited original. The bundled exporter implements proportional width correction, JPEG for opaque photos, transparent PNG for cutouts, and 72 dpi. Use it when those operations implement the selected recommendations. Use the downloaded selections JSON (including `id`, `answers` and `requests`) and run:

```sh
# standalone report only: after the review page, use the review-page commands above
bash "$RUNNER" export_fixes "$RUN" "$REPORT_HTML" "$DECISIONS_JSON" "$OUTPUT_ZIP"
```

Use the generated standalone report for `REPORT_HTML`. For a size shortfall, look for a larger matching master first. For eligible opaque photos, use `--allow-upscale --upscaler fsrcnn` for local learned super-resolution. The bundled FSRCNN 2× weights come from [Saafke/FSRCNN_Tensorflow](https://github.com/Saafke/FSRCNN_Tensorflow/tree/6a4812c4ef1c4f5947d79beafa32a05a6eb4a94d) under the adjacent Apache license. With uv, run `uv run --isolated --with opencv-contrib-python-headless==4.12.0.88 --with pillow python "/absolute/path/to/this/skill/scripts/export_fixes.py" ... --allow-upscale --upscaler fsrcnn`. A Python with the same packages can run it directly. Inference runs locally. The model processes overlapping tiles and the result is resized to the exact target. `--upscaler lanczos` supports conventional resizing and transparent cutouts. Inspect faces, text, edges and transparency in the export at placement size. Label the method. Over 2×, or when inspection shows lost detail, seek a better master or replacement. For mixed batches export independently eligible selections and identify each unresolved item. For a larger master, replacement, SVG, custom crop, or mixed batch, prepare those exports from the best source individually and assemble one ZIP containing exactly the requested files. Verify each file against its card, including dimensions, format, transparency and density where applicable. Before delivering any SVG, run `bash "$RUNNER" wix_check FILE.svg ...`: it sends each file to the same Wix upload check. Never deliver a file it prints as `REJECTED` (exit status 1); fix it first. Exit status 2 means the check could not run: say so and ask the designer to run the file through the Wix SVG QA tool. A `note:` line about fixed pure black means those parts won't follow theme colors; tell the designer. Identify any unresolved item. Deliver exported files locally. Publishing or applying changes to a live site requires a separate request.

## Editor comparison and replacement

For an editor comparison or a request to replace selected placements, follow [the editor workflow](references/editor.md). A request to review or export assets ends with those deliverables. Editor replacement is a separate draft operation.
