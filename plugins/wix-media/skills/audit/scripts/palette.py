"""Resolve SVG fills and strokes for the ways design tools usually write them.

Resolved: presentation attributes, inline `style` attributes, and `<style>` rules whose selectors are
a tag, `.class`, `#id`, `*`, a compound of those (`rect.a.b`) or a comma list. Illustrator's default
SVG export writes fills as classes, Inkscape as inline styles, Figma as attributes.

Deferred to editor QA (complex_paint): gradients and patterns (`url(#id)`), `currentColor`, CSS
variables, `<use>`, embedded images, filters, at-rules other than `@font-face`, and paint set through
selectors with combinators, pseudo-classes or attribute tests. For an SVG copied out of a rendered page
(page_css), a class with no rule in the file is deferred too, because the page's own CSS may paint it.
"""
import re
from PIL import ImageColor

PAINT = ('fill', 'fill-opacity', 'opacity', 'stroke', 'display', 'visibility')
NOT_DRAWN = ('defs', 'mask', 'clipPath', 'metadata', 'title', 'desc', 'style')
UNRESOLVED = ('use', 'image', 'filter', 'pattern', 'symbol', 'foreignObject')
# A <line> has no interior, so it never shows a fill. Its stroke is reported by the lines check.
FILLED = ('path', 'rect', 'circle', 'ellipse', 'polygon', 'polyline', 'text')
RULE = re.compile(r'([^{}]+)\{([^{}]*)\}')
SELECTOR = re.compile(r'(\*|[A-Za-z][\w-]*)?((?:[.#][\w-]+)*)')


def local(el):
    return el.tag.split('}')[-1]


def declarations(text):
    """Paint properties in a CSS declaration block: {property: (value, important)}."""
    found = {}
    for part in text.split(';'):
        name, colon, value = part.partition(':')
        name, value = name.strip().lower(), value.strip().lower()
        important = value.endswith('!important')
        if important: value = value[:-len('!important')].strip()
        if colon and name in PAINT and value and value != 'inherit':
            found[name] = (value, important)
    return found


class Styles:
    """The cascade for paint properties: attribute, then stylesheet rule, then inline style."""

    def __init__(self, root):
        self.rules = []  # (specificity, order, tag, id, classes, declarations)
        self.unresolved = False  # some paint could not be attributed to elements
        self.unresolved_stroke = False  # a stroke is declared by a selector that was not resolved
        self.unmatched_class = False  # an element has a class that no rule in this file styles
        self.cache = {}
        for el in root.iter():
            if local(el) == 'style' and 'css' in el.get('type', 'text/css').lower():
                self.read(''.join(el.itertext()))
        self.rules.sort(key=lambda rule: rule[:2])
        self.styled_classes = {name for rule in self.rules for name in rule[4]}

    def read(self, css):
        css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
        if RULE.sub('', css).strip(): self.unresolved = True  # nested blocks, @import and the like
        for selectors, block in RULE.findall(css):
            found = declarations(block)
            if not found or selectors.strip().lower().startswith('@font-face'): continue
            for selector in selectors.split(','):
                match = SELECTOR.fullmatch(selector.strip())
                if not match or not match.group(0):
                    self.unresolved = True
                    if found.get('stroke', ('none',))[0] not in ('none', 'transparent'): self.unresolved_stroke = True
                    continue
                parts = re.findall(r'([.#])([\w-]+)', match.group(2))
                ids = [name for kind, name in parts if kind == '#']
                classes = {name for kind, name in parts if kind == '.'}
                tag = match.group(1) if match.group(1) != '*' else None
                self.rules.append(((len(ids), len(classes), bool(tag)), len(self.rules), tag, ids, classes, found))

    def of(self, el):
        """Declared paint properties of one element after the cascade (not inherited ones)."""
        if el in self.cache: return self.cache[el]
        normal = {name: el.get(name).strip().lower() for name in PAINT if el.get(name) and el.get(name).strip().lower() != 'inherit'}
        important = {}
        tag, classes = local(el), set(el.get('class', '').split())
        if classes - self.styled_classes: self.unmatched_class = True
        for _, _, rule_tag, ids, rule_classes, found in self.rules:
            if rule_tag in (None, tag) and all(i == el.get('id') for i in ids) and rule_classes <= classes:
                for name, (value, flag) in found.items(): (important if flag else normal)[name] = value
        for name, (value, flag) in declarations(el.get('style', '')).items(): (important if flag else normal)[name] = value
        normal.update(important)
        self.cache[el] = normal
        return normal


def number(value):
    """An opacity as 0-1. Accepts numbers and percentages."""
    if isinstance(value, str) and value.endswith('%'): return min(max(float(value[:-1]) / 100, 0), 1)
    return min(max(float(value), 0), 1)


def has_stroke(root, styles=None):
    """True when any element declares a stroke by attribute, class or inline style."""
    styles = styles or Styles(root)
    return styles.unresolved_stroke or any(styles.of(el).get('stroke', 'none') not in ('none', 'transparent') for el in root.iter())


def paint_usage(root, styles=None, page_css=False):
    """Visible fill colors with the opacity levels each is used at, and whether some paint was deferred.

    Set page_css for markup taken from a rendered page, where classes can be styled outside the file.
    """
    styles = styles or Styles(root)
    colors = {}
    complex_paint = styles.unresolved
    def visit(el, color, fill_alpha, group_alpha):
        nonlocal complex_paint
        tag = local(el)
        if tag in NOT_DRAWN: return
        if tag in UNRESOLVED: complex_paint = True
        own = styles.of(el)
        if own.get('display') == 'none' or own.get('visibility') == 'hidden': return
        color = own.get('fill', color)
        try:
            fill_alpha = number(own.get('fill-opacity', fill_alpha))
            group_alpha *= number(own.get('opacity', 1))
            if tag in FILLED and color not in ('none', 'transparent') and fill_alpha * group_alpha > 0:
                r, g, b, alpha = ImageColor.getcolor(color, 'RGBA')
                rgb = '#%02x%02x%02x' % (r, g, b)
                colors.setdefault(rgb, set()).add(round(group_alpha * fill_alpha * alpha / 255, 5))
        except (TypeError, ValueError):
            complex_paint = True
        for child in el: visit(child, color, fill_alpha, group_alpha)
    visit(root, 'black', 1, 1)
    return colors, complex_paint or page_css and styles.unmatched_class
