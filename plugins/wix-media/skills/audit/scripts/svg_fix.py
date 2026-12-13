"""Fix an SVG's artboard, art size and centering, and only when that is certain to be safe.

The guide puts shapes and vector art on a 200 × 200 artboard with the art 160 on its longer side, centered.
This module rebuilds such a file from its own geometry and refuses everything it can't do exactly:

- Only `Basic shape` and `Vector art`, and only when every finding is one of artboard, art size, centering,
  a clip or mask that hides nothing, or a review note about the source. Any other finding (colors, lines,
  black, opacity, pixel sizes...) is a design decision and stays with the designer.
- Only straight-edged art (paths of M/L/H/V/Z, polygons, square-cornered rects) with no transforms or
  styles, so every point can be scaled and rounded to a whole pixel. Curves would distort when rounded.
- A clip or mask is dropped only when it is a plain rectangle (white, for a mask) around all the art it covers.

`verify` then sends the result to Wix's upload check: Wix must accept it, measure the art at 160 and
centered, keep every recolorable color, and leave no pure black fixed.
"""
import re
from xml.etree import ElementTree as ET
from xml.sax.saxutils import quoteattr

from palette import local

SVG_NS = 'http://www.w3.org/2000/svg'
ARTBOARD, ART = 200, 160
CATEGORIES = ('Basic shape', 'Vector art')
GEOMETRY = {'artboard', 'art-size', 'center'}
# 'source' and 'editor-qa' are review notes; 'dimensions' is fixed by writing width and height; 'mask' is
# checked below. 'pixel-dimensions' is not here: rounding would change the design's own element sizes.
SAFE = GEOMETRY | {'source', 'editor-qa', 'dimensions', 'mask'}
DRAWN = ('path', 'polygon', 'rect')
SKIPPED = ('defs', 'clipPath', 'mask', 'title', 'desc', 'metadata')
KEPT = ('fill', 'fill-rule', 'clip-rule', 'fill-opacity', 'opacity', 'data-color')
GROUP_OK = ('class', 'clip-path', 'mask', 'fill', 'role', 'id')
NUMBER = r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?'
WHITE = ('#fff', '#ffffff', 'white')


class NotFixable(ValueError):
    """Why this SVG stays with the designer."""


def subpaths(d):
    """[(points, closed)] in absolute coordinates for a straight-edged path."""
    if re.search('[CcSsQqTtAa]', d):
        raise NotFixable('the art has curves, which would distort if rounded to whole pixels')
    out, current, closed = [], [], False
    x = y = sx = sy = 0.0
    for command, values in re.findall('([MmLlHhVvZz])([^MmLlHhVvZz]*)', d):
        if command in 'Zz':
            if current:
                out.append((current, True))
            current, x, y = [], sx, sy
            continue
        v = [float(n) for n in re.findall(NUMBER, values)]
        step = 1 if command in 'HhVv' else 2
        if not v or len(v) % step:
            raise NotFixable('a path could not be read')
        for i in range(0, len(v), step):
            if command == 'H': x = v[i]
            elif command == 'h': x += v[i]
            elif command == 'V': y = v[i]
            elif command == 'v': y += v[i]
            elif command in 'ML': x, y = v[i], v[i + 1]
            else: x, y = x + v[i], y + v[i + 1]
            if command in 'Mm' and i == 0:
                if current:
                    out.append((current, False))
                current, sx, sy = [], x, y
            current.append((x, y))
    if current:
        out.append((current, False))
    return out


def shape_points(el):
    """[(points, closed)] for one drawn element."""
    tag = local(el)
    if tag == 'path':
        return subpaths(el.get('d', ''))
    if tag == 'polygon':
        flat = [float(n) for n in re.findall(NUMBER, el.get('points', ''))]
        return [(list(zip(flat[0::2], flat[1::2])), True)]
    if el.get('rx') or el.get('ry'):
        raise NotFixable('a rect has rounded corners, which are curves')
    x, y, w, h = (float(el.get(n, '0').removesuffix('px')) for n in ('x', 'y', 'width', 'height'))
    return [([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], True)]


def bounds(pieces):
    xs = [p[0] for pts, _ in pieces for p in pts]
    ys = [p[1] for pts, _ in pieces for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def ref(value):
    match = re.fullmatch(r'\s*url\(\s*#([^)\s]+)\s*\)\s*', value or '')
    return match and match.group(1)


def rectangle(el):
    """(x0, y0, x1, y1) when a clip or mask child is an axis-aligned rectangle, else None."""
    if local(el) not in ('rect', 'path') or el.get('transform'):
        return None
    try:
        pieces = shape_points(el)
    except NotFixable:
        return None
    if len(pieces) != 1:
        return None
    x0, y0, x1, y1 = bounds(pieces)
    corners = {(x0, y0), (x1, y0), (x1, y1), (x0, y1)}
    return (x0, y0, x1, y1) if set(pieces[0][0]) <= corners and len(set(pieces[0][0])) == 4 else None


def inside(art, region):
    return region[0] <= art[0] + 1e-6 and region[1] <= art[1] + 1e-6 and art[2] <= region[2] + 1e-6 and art[3] <= region[3] + 1e-6


def harmless(kind, target, art):
    """Raise unless a clipPath or mask is a plain rectangle around all the art it covers."""
    if target is None:
        raise NotFixable(f'a {kind} points to nothing in the file')
    word = 'clip' if kind == 'clipPath' else 'mask'
    if target.get('transform') or target.get('clipPathUnits') == 'objectBoundingBox' or target.get('maskContentUnits') == 'objectBoundingBox':
        raise NotFixable(f'a {word} uses a transform or relative units')
    children = [c for c in target if local(c) not in ('title', 'desc')]
    regions = [rectangle(c) for c in children]
    if len(children) != 1 or not regions[0]:
        raise NotFixable(f'a {word} is not a plain rectangle, so it may change the art')
    if kind == 'mask':
        child = children[0]
        if (child.get('fill') or '').lower() not in WHITE or float(child.get('fill-opacity', 1)) < 1 or float(child.get('opacity', 1)) < 1:
            raise NotFixable('a mask is not plain white, so it changes the art')
        if target.get('width') and target.get('maskUnits') == 'userSpaceOnUse':
            x, y, w, h = (float(target.get(n, '0')) for n in ('x', 'y', 'width', 'height'))
            if not inside(art, (x, y, x + w, y + h)):
                raise NotFixable('a mask hides part of the art')
    if not inside(art, regions[0]):
        raise NotFixable(f'a {word} hides part of the art')


def check_findings(asset):
    if asset.get('category') not in CATEGORIES:
        raise NotFixable(f"{asset.get('category')} is not fixed automatically")
    codes = {f['code'] for f in asset.get('findings', [])}
    other = codes - SAFE
    if other:
        raise NotFixable('needs the designer: ' + ', '.join(sorted(other)))
    if not codes & GEOMETRY:
        raise NotFixable('nothing to fix: the artboard, size and centering are already right')


def collect(doc):
    """[(element, inherited fill, [clip/mask refs above it])] for every drawn element. Refuses what it can't redraw."""
    found = []

    def visit(el, fill, refs):
        tag = local(el)
        if tag == 'style':
            raise NotFixable('the file has a style sheet')
        if tag in SKIPPED:
            return
        if el.get('style'):
            raise NotFixable('an element has an inline style')
        if el.get('transform'):
            raise NotFixable('an element has a transform')
        if any(name.startswith('stroke') for name in el.attrib):
            raise NotFixable('an element has a stroke')
        refs = refs + [(n, ref(el.get(a))) for a, n in (('clip-path', 'clipPath'), ('mask', 'mask')) if el.get(a)]
        if tag in DRAWN:
            if el.get('class'):
                raise NotFixable('a drawn element has a style class')
            paint = el.get('fill', fill)
            if paint and paint.strip().lower() == 'none':
                raise NotFixable('a drawn element has no fill')
            found.append((el, paint, refs))
            return
        if tag not in ('svg', 'g'):
            raise NotFixable(f'the file has a <{tag}> element')
        if el is not doc and any(name not in GROUP_OK and not name.startswith(('data-', 'aria-')) for name in el.attrib):
            raise NotFixable('a group carries settings that would be lost')
        for child in el:
            visit(child, el.get('fill', fill), refs)

    visit(doc, None, [])
    if not found:
        raise NotFixable('no drawn shapes were found')
    return found


def fix(svg, asset):
    """The fixed SVG as bytes. Raises NotFixable with the reason when it can't be done with certainty."""
    check_findings(asset)
    try:
        doc = ET.fromstring(svg)
    except ET.ParseError as err:
        raise NotFixable(f'the file could not be read ({err})')
    if local(doc) != 'svg':
        raise NotFixable('the file is not an SVG')
    drawn = collect(doc)
    by_id = {el.get('id'): el for el in doc.iter() if el.get('id')}
    pieces = {id(el): shape_points(el) for el, _, _ in drawn}
    # Every clip or mask must cover all the art below the element that uses it.
    for kind_id in {r for _, _, refs in drawn for r in refs}:
        kind, target = kind_id
        covered = [p for el, _, refs in drawn if kind_id in refs for p in pieces[id(el)]]
        harmless(kind, by_id.get(target), bounds(covered))
    x0, y0, x1, y1 = bounds([p for el, _, _ in drawn for p in pieces[id(el)]])
    width, height = x1 - x0, y1 - y0
    if min(width, height) <= 0:
        raise NotFixable('the art has no area')
    scale = ART / max(width, height)
    dx, dy = ARTBOARD / 2 - (x0 + width / 2) * scale, ARTBOARD / 2 - (y0 + height / 2) * scale
    out = []
    for el, fill, _ in drawn:
        d = ''.join('M' + 'L'.join(f'{round(x * scale + dx)} {round(y * scale + dy)}' for x, y in pts) + ('Z' if closed else '')
                    for pts, closed in pieces[id(el)])
        attrs = {'d': d}
        if fill and el.get('fill') is None:
            attrs['fill'] = fill
        attrs.update({k: el.get(k) for k in KEPT if el.get(k) is not None})
        out.append('<path' + ''.join(f' {k}={quoteattr(v)}' for k, v in attrs.items()) + '/>')
    return (f'<svg xmlns="{SVG_NS}" viewBox="0 0 {ARTBOARD} {ARTBOARD}" width="{ARTBOARD}" height="{ARTBOARD}">'
            + ''.join(out) + '</svg>\n').encode()


def verify(fixed, source, check):
    """Wix's record for the fixed file, or NotFixable. `check` is wix_sanity.check (a fake in tests)."""
    result = check(fixed)
    if result.get('status') != 'accepted':
        raise NotFixable(f"Wix check {result.get('status')}: {result.get('message', '')}".strip())
    box = result.get('bbox') or []
    if len(box) != 4 or abs(max(box[2], box[3]) - ART) > 1 or \
            max(abs(box[0] + box[2] / 2 - ARTBOARD / 2), abs(box[1] + box[3] / 2 - ARTBOARD / 2)) > 1:
        raise NotFixable(f'Wix does not measure the art at {ART} wide and centered: {box}')
    if result.get('fixedBlack'):
        raise NotFixable('pure black would stay fixed black and stop following theme colors')
    slots = {el.get('data-color') for el in ET.fromstring(source).iter() if el.get('data-color')}
    if result.get('type') == 'color' and len(result.get('colors') or {}) < len(slots):
        raise NotFixable('Wix would drop a recolorable color')
    return result
