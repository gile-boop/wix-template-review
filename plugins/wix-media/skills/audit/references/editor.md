# Compare the editor and replace selected images

Use the **Editor Link** from the same workbook row as the **Template Viewer Link**, or the direct source editor supplied by the designer. The public viewer’s “Edit this site” entry can start a personal copy. Match the source site and meta-site IDs to the viewer metadata before making a draft change. Use the user's authorized editor session.

## Read-only comparison

Open the editor page switcher and inspect the active page canvas for every audited route. In Harmony the canvas is the iframe named `preview-frame`. Its rendered `[data-image-info]` elements expose `imageData.uri`, `width`, `height`, and sometimes `crop` and `focalPoint`. Record the owning component, page, original media ID and size. The media picker’s File Info is another way to verify a selected original. Record which evidence was available.

Join by component and page first and compare the canonical Wix media ID and original dimensions to the audited source. An ID change with the same size still needs investigation. For SVGs compare the source ID and artboard if available. For inline SVGs compare the rendered viewBox and artwork geometry, including paths, transforms and paints as applicable; state exactly what matched. Open a mobile-only menu or other relevant state in editor preview. Record new, missing, ambiguous and unverified items separately. Asset parity on one template applies only to that draft revision and the inspected placements. Report dimensions in original pixels. CSS component size, responsive crop and CDN delivery size are independent.

## Apply verified replacements to the draft

When the designer requests editor replacement, use the explicit selections from that review. Match each export to its old media ID, dimensions, page and component. A prior ZIP may include a fallback now labeled Too small: obtain a suitable master or replacement before using that item. Identify all selected uses and any shared section or mobile-specific override. If only one use was requested, edit that placement.

1. Immediately before changing the component, read its existing source. If it already uses the intended new asset, verify it and skip the upload. If it points elsewhere, record the mismatch and continue with independently matched items. Capture original source, normalized crop, focal point, fit, frame size, alt text, link and relevant layout settings.
2. Upload the reviewed file to Site Files once. Reuse the verified uploaded media ID for repeated placements. Select the existing image and use its change-image action. For section backgrounds use Replace Background; for galleries use Manage Media and replace the selected item. Keep vector artwork in its compatible vector element. Use the same element so its behavior and layout are preserved.
3. Confirm the new source ID and original size on the editor canvas. Reapply a prior crop using proportional coordinates if the new source has different pixel dimensions. Compare desktop and mobile preview against the original appearance, including subject framing, transparency, alt text and link. Verify autosave or Save, reopen the page and read back the source. The original file in Site Files and the recorded mapping support rollback.
4. Report changed, already applied and unresolved placements. If interrupted, reread the old/new mapping and resume from the first unresolved placement. Publish only on an explicit publishing request.
