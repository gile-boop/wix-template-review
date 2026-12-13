"""Send an SVG to Wix's own upload sanitizer (svg-sanity, profile wix-cms) and read its verdict.

This is the service behind the Wix SVG QA tool (wix-private/vector-image-lab) and the Wix media uploader,
so its answer is what Wix accepts, and how Wix types, recolors and measures the file:
- 200 returns the SVG Wix would store, with data-type (shape/color/tint), data-color per recolorable fill
  and data-bbox (the art bounds).
- 422 returns JSON {message, code}. Codes 1201-1211 are listed in wix-private/svg-sanity's README.

Run directly to check SVG fixes before delivering them: exit status 1 when Wix rejects a file, 2 when
the check could not run.
"""
import json
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from palette import FILLED, NOT_DRAWN, local

URL = 'https://us-central1-wixprivatemedia.cloudfunctions.net/svg-sanity'
PROFILE = 'wix-cms'
LIMIT = 250 * 1024  # the Wix SVG QA tool refuses files over 250 KB (size / 1024 > 250)
TIMEOUT = 30


def post(data, timeout=TIMEOUT):
    """POST the SVG and return (HTTP status, body). Raises OSError when the service can't be reached."""
    result = subprocess.run(['curl', '--silent', '--show-error', '--max-time', str(timeout), '--proto', '=https',
                             '-X', 'POST', '-H', 'Content-Type: text/plain', '-H', 'svg-sanity-profile: ' + PROFILE,
                             '--data-binary', '@-', '--write-out', '\n%{http_code}', URL],
                            input=data, capture_output=True)
    if result.returncode:
        raise OSError(result.stderr.decode(errors='replace').strip() or f'curl exit {result.returncode}')
    body, _, code = result.stdout.rpartition(b'\n')
    return int(code), body


def fixed_black(doc):
    """Opaque elements Wix stores as pure black without a data-color, so theme colors can't change them."""
    count = 0
    def visit(el, color, alpha):
        nonlocal count
        tag = local(el)
        if tag in NOT_DRAWN: return
        color = el.get('fill', color)
        alpha *= float(el.get('fill-opacity', 1)) * float(el.get('opacity', 1))
        if tag in FILLED and not el.get('data-color') and color.lower() in ('#000000', '#000', 'black') and alpha >= 1:
            count += 1
        for child in el: visit(child, color, alpha)
    visit(doc, '#000000', 1.0)
    return count


def read(status, body):
    """Turn the service's answer into the audit's wixSanity record."""
    if status == 200:
        doc = ET.fromstring(body)
        box = doc.get('data-bbox', '')
        try: bbox = [float(n) for n in re.split(r'[\s,]+', box.strip())] if box else None
        except ValueError: bbox = None
        colors = {el.get('data-color'): el.get('fill') for el in doc.iter() if el.get('data-color')}
        out = dict(status='accepted', type=doc.get('data-type', ''), bbox=bbox,
                   colors=dict(sorted(colors.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0)))
        # Only 'color' files are recolored per data-color, so only there is a black fill without one certain to
        # stay fixed. 'shape' files recolor as a whole. 'tint' files recolor differently and aren't counted.
        if out['type'] == 'color':
            try: out['fixedBlack'] = fixed_black(doc)
            except ValueError: out['fixedBlack'] = None
        return out
    if status == 422:
        reply = json.loads(body)
        return dict(status='rejected', code=reply.get('code'), message=reply.get('message', ''))
    raise OSError(f'HTTP {status}')


def check(data, send=post):
    """The wixSanity record for one SVG. Never raises: a network or service failure is 'unavailable'."""
    if len(data) > LIMIT:
        return dict(status='skipped', message=f'{len(data):,} bytes is over the 250 KB the Wix SVG QA tool accepts.')
    try:
        return read(*send(data))
    except (OSError, ValueError, ET.ParseError) as err:
        return dict(status='unavailable', message=str(err) or type(err).__name__)


def main(paths):
    statuses = set()
    for path in paths:
        result = check(Path(path).read_bytes())
        statuses.add(result['status'])
        if result['status'] == 'accepted':
            print(f"{path}: accepted, type {result['type']}, bbox {result['bbox']}, colors {result['colors']}")
            if result.get('fixedBlack'):
                print(f"{path}: note: {result['fixedBlack']} opaque pure-black element(s) stay fixed black and won't follow theme colors")
        elif result['status'] == 'rejected':
            print(f"{path}: REJECTED by Wix: {result['message']} (code {result['code']})")
        else:
            print(f"{path}: not checked ({result['status']}): {result['message']}")
    return 1 if 'rejected' in statuses else 2 if statuses - {'accepted'} else 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit('Usage: wix_sanity.py FILE.svg [FILE.svg ...]')
    raise SystemExit(main(sys.argv[1:]))
