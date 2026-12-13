"""Download discovered media, generate previews, and evaluate Wix source rules."""
import argparse
import concurrent.futures
import io
import json
import math
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
from PIL import Image, ImageOps
from palette import Styles, has_stroke, local, paint_usage
from transparency import transparent
from upscale import needs_master
from wix_sanity import check as wix_check

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('run', type=Path)
p.add_argument('--review', type=Path, help='JSON keyed by asset id. Optional category, note, action.')
p.add_argument('--no-wix-check', action='store_true', help="Don't send original SVG files to Wix's upload sanitizer.")
args = p.parse_args()
root = args.run
assets_dir = root / 'assets'
previews = root / 'previews'
assets_dir.mkdir(exist_ok=True)
previews.mkdir(exist_ok=True)
inventory = json.loads((root / 'inventory.json').read_text())
review = json.loads(args.review.read_text()) if args.review else {}


def add(a, code, evidence, fix, level='issue'):
    a['findings'].append(dict(code=code, evidence=evidence, fix=fix, level=level))


def classify(a, default):
    return review.get(a['key'], {}).get('category', default)


def raster(a, data):
    with Image.open(io.BytesIO(data)) as im:
        fmt = im.format
        a['file'] = 'assets/' + a['key'] + '.' + ('jpg' if fmt == 'JPEG' else fmt.lower())
        (root / a['file']).write_bytes(data)
        density = None
        if fmt == 'JPEG':
            exif=im.getexif()
            if exif.get(282) and exif.get(283) and exif.get(296,2) in (2,3):
                factor=2.54 if exif.get(296)==3 else 1
                density=[float(exif[tag])*factor for tag in (282,283)]
            elif im.info.get('jfif_unit') in (1,2) and im.info.get('jfif_density'):
                factor=2.54 if im.info['jfif_unit']==2 else 1
                density=[float(v)*factor for v in im.info['jfif_density']]
        elif im.info.get('dpi'):
            density=[float(v) for v in im.info['dpi']]
        oriented = ImageOps.exif_transpose(im)
        width, height = oriented.size
        a['format'] = fmt
        a['dimensions'] = [width, height]
        a['dpi'] = density
        thumb = oriented.convert('RGBA')
        alpha = transparent(thumb)
        thumb.thumbnail((320, 220))
        thumb.save(previews / (a['key'] + '.png'))
        default = 'Cutout' if alpha else 'Photo / full-background illustration'
        if any('logo' in n.lower() for n in a['names']):
            default = 'Logo'
        category = classify(a, default)
        a['category'] = category
        if category == 'Logo': return  # the guide has no logo rules
        if a['proof'] != 'Wix media source':
            add(a,'source','Only a displayed file could be identified.','Locate the uploaded original before judging export settings.','review')
            return
        if category not in ('Photo / full-background illustration', 'Cutout'):
            add(a,'category',category + ' has no explicit raster specification in the guide.','Confirm which production specification applies.','review')
            return
        expected, minimum = ('PNG', 980) if category == 'Cutout' else ('JPEG', 1920)
        if fmt != expected:
            add(a,'format',f'{fmt} file. Expected {expected}.',f'Re-export the design source as {expected}.')
        if width < minimum:
            advice = f'Recover or re-export a source at least {minimum:,} px wide.'
            if needs_master(width, minimum):
                advice += ' This requires over 2× enlargement. Find a larger master or choose a replacement.'
            else:
                advice += ' If a larger master is unavailable, review an upscale at placement size.'
            add(a,'small',f'Original width is {width:,} px. Minimum is {minimum:,} px.',advice)
        elif width > 5000:
            add(a,'large',f'Original width is {width:,} px. Maximum is 5,000 px.','Export a 5,000 px wide copy with the aspect ratio preserved.')
        if not density or len(density) != 2:
            add(a,'dpi-unknown','The file has no readable DPI tag. The guide specifies 72 dpi.',
                'Verify the export settings or write 72 dpi metadata without resampling.','review')
        elif any(abs(float(v)-72) > 0.1 for v in density):
            add(a,'dpi',f'Density metadata is {density[0]:g} × {density[1]:g} dpi. Expected 72 dpi.',
                'Set both density values to 72 dpi with resampling disabled. Preserve pixel dimensions.')


def download(a):
    a['findings'] = []
    try:
        if not a['source'] and a.get('inlinePath'):
            a['file'] = a['inlinePath']
            data = (root / a['file']).read_bytes()
        else:
            if urlparse(a['source']).scheme not in ('http','https'):
                raise ValueError('Unsupported media URL')
            result = subprocess.run(['curl','--silent','--show-error','--fail','--location','--proto','=https,http',
                                      '--retry','2','--max-time','45','--max-filesize','125829120',a['source']],capture_output=True)
            if result.returncode:
                raise ValueError(result.stderr.decode(errors='replace').strip())
            data = result.stdout
        a['bytes'] = len(data)
        if re.search(rb'<(?:[\w.-]+:)?svg[\s>]',data[:8192],re.I):
            ET.fromstring(data)
            a['format'] = 'SVG'
            a.setdefault('svgType',ET.fromstring(data).get('data-type',''))
            if not a.get('file'):
                a['file'] = 'assets/' + a['key'] + '.svg'
                (root / a['file']).write_bytes(data)
        else:
            raster(a,data)
    except Exception as err:
        add(a,'unavailable',str(err),'Retrieve the original file and rerun the check.','review')
        a.setdefault('category','Unverified media')
    return a


NUMBER = r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?'
UNMEASURED = ('defs', 'mask', 'clipPath', 'symbol', 'pattern', 'marker', 'metadata', 'title', 'desc', 'style', 'svg')


def compose(matrix, transform):
    """Apply a transform attribute to the 2x2 part (a, b, c, d) of a matrix. None if it has a skew."""
    for name, values in re.findall(r'(\w+)\s*\(([^)]*)\)', transform or ''):
        v = [float(n) for n in re.findall(NUMBER, values)]
        if name == 'translate': continue
        if name == 'scale' and v: step = (v[0], 0, 0, v[-1])
        elif name == 'rotate' and v: step = (math.cos(math.radians(v[0])), math.sin(math.radians(v[0])), -math.sin(math.radians(v[0])), math.cos(math.radians(v[0])))
        elif name == 'matrix' and len(v) == 6: step = v[:4]
        else: return None
        a, b, c, d = matrix
        e, f, g, h = step
        matrix = (a*e + c*f, b*e + d*f, a*g + c*h, b*g + d*h)
    return matrix


def straight_points(d):
    """Vertices of a path that has only straight segments. None when it has curves or arcs."""
    if re.search('[CcSsQqTtAa]', d): return None
    points = []
    x = y = start_x = start_y = 0.0
    for command, values in re.findall('([MmLlHhVvZz])([^MmLlHhVvZz]*)', d):
        if command in 'Zz':
            x, y = start_x, start_y
            continue
        v = [float(n) for n in re.findall(NUMBER, values)]
        step = 1 if command in 'HhVv' else 2
        for i in range(0, len(v) - step + 1, step):
            if command == 'H': x = v[i]
            elif command == 'h': x += v[i]
            elif command == 'V': y = v[i]
            elif command == 'v': y += v[i]
            elif command in 'ML': x, y = v[i], v[i+1]
            else: x, y = x + v[i], y + v[i+1]
            if command in 'Mm' and i == 0: start_x, start_y = x, y
            points.append((x, y))
    return points


def own_size(el, tag):
    """Width and height of an element in its own coordinates. None when the script does not measure it."""
    value = lambda name: float(el.get(name, '0').removesuffix('px'))
    if tag == 'rect': return value('width'), value('height')
    if tag == 'circle': return 2 * value('r'), 2 * value('r')
    if tag == 'ellipse': return 2 * value('rx'), 2 * value('ry')
    if tag in ('polygon', 'polyline'):
        flat = [float(n) for n in re.findall(NUMBER, el.get('points', ''))]
        points = list(zip(flat[0::2], flat[1::2]))
    elif tag == 'path': points = straight_points(el.get('d', ''))
    else: return None
    if not points: return None
    xs, ys = zip(*points)
    return max(xs) - min(xs), max(ys) - min(ys)


def fractional_sizes(doc, styles):
    """Visible elements whose width or height is not a whole pixel, as (tag, width, height).

    The guide asks for pixel-perfect element dimensions. Measured: rect, circle, ellipse, polygon,
    polyline, and paths made only of straight segments (M, L, H, V, Z), since those are polygons with
    exact sizes. Scale and quarter-turn transforms are applied. Not measured: paths with curves or
    arcs (their extent needs the editor QA tool and organic curves rarely land on whole pixels),
    elements under other rotations or a skew, and positions. Editor QA covers those.
    """
    found = []
    def visit(el, matrix):
        tag = local(el)
        own = styles.of(el)
        if tag in UNMEASURED and el is not doc or own.get('display') == 'none' or own.get('visibility') == 'hidden': return
        try:
            matrix = compose(matrix, el.get('transform'))
            if matrix is None: return
            size = own_size(el, tag)
        except ValueError:
            return
        a, b, c, d = matrix
        if size and max(abs(b), abs(c)) < 1e-6: size = abs(a) * size[0], abs(d) * size[1]
        elif size and max(abs(a), abs(d)) < 1e-6: size = abs(c) * size[1], abs(b) * size[0]
        else: size = None
        if size and any(abs(n - round(n)) > 0.01 for n in size): found.append((tag, *size))
        for child in el: visit(child, matrix)
    visit(doc, (1, 0, 0, 1))
    return found


def artboard_clip(doc, box):
    """True when every clipPath only crops to the artboard, as a Figma frame with Clip content exports."""
    clips = [el for el in doc.iter() if local(el) == 'clipPath']
    def full(clip):
        if len(clip) != 1 or local(clip[0]) != 'rect' or clip.get('transform') or clip[0].get('transform'): return False
        try: rect = [float(clip[0].get(name, '0')) for name in ('x', 'y', 'width', 'height')]
        except ValueError: return False
        return rect == box
    return bool(box) and all(full(clip) for clip in clips)


def svg(a, bounds):
    doc = ET.fromstring((root / a['file']).read_bytes())
    default = 'SVG category unconfirmed'
    if a.get('svgType') == 'shape': default = 'Basic shape'
    if a.get('svgType') == 'color': default = 'Vector art'
    if 'interface graphic' in a['types'] and 'inline artwork' not in a['types']: default = 'Interface graphic'
    cat = classify(a, default)
    a['category'] = cat
    if cat in ('Interface graphic', 'Logo'): return  # the guide has no logo rules
    level = 'review' if a['proof'] != 'Wix media source' else 'issue'
    def finding(code, evidence, fix): add(a,code,evidence,fix,level)
    if cat not in ('Divider','Basic shape','Vector art'):
        add(a,'category','SVG category is unconfirmed.','Choose vector art, basic shape, divider, or interface graphic.','review')
        return
    if a['proof'] != 'Wix media source':
        add(a,'source','Only rendered SVG markup is available.','Check the design source before applying export changes.','review')
    try:
        box = [float(x) for x in re.split(r'[\s,]+',doc.get('viewBox','').strip())]
        if len(box)!=4 or min(box[2:])<=0: raise ValueError()
    except ValueError:
        box = []
    measured = False
    target = '1920 px wide and 50–300 px high' if cat == 'Divider' else '200 × 200 px'
    if not box:
        add(a,'artboard','Missing or unreadable viewBox.','Verify the artboard in the source.','review')
    else:
        a['viewBox'] = box
        w,h = box[2:]
        root_size=[doc.get('width'),doc.get('height')]
        a['svgSize']=root_size
        if cat=='Divider': good = w == 1920 and 50 <= h <= 300
        else: good = w == h == 200
        if good: measured = True
        else: finding('artboard',f'viewBox is {w:g} × {h:g}.','Check the design artboard and export at '+target+'.')
        for value,expected in zip(root_size,(w,h)):
            if value and re.fullmatch(r'[0-9.]+(?:px)?',value) and float(value.removesuffix('px')) != expected:
                add(a,'dimensions','Export dimensions and viewBox use different scales.','Verify the design artboard and exported dimensions.','review')
                break
        if bounds and cat != 'Divider':
            x,y,bw,bh = [n*k for n,k in zip(bounds,(w,h,w,h))]
            a['inkBounds']=[round(v,2) for v in (x,y,bw,bh)]
            if abs(max(bw,bh)-160)>1: finding('art-size',f'Visible artwork spans about {max(bw,bh):g} units on its longer side. Target is 160.','Scale the artwork proportionally to 160 on the target artboard.')
            if max(abs(x+bw/2-w/2),abs(y+bh/2-h/2))>1: finding('center','Visible artwork is off-center.','Center the artwork horizontally and vertically.')
    styles = Styles(doc)
    if measured:
        odd = fractional_sizes(doc, styles)
        if odd:
            tag, ow, oh = odd[0]
            finding('pixel-dimensions',f"{len(odd)} element{'s have' if len(odd) > 1 else ' has'} a fractional size, for example a {tag} of {round(ow,2):g} × {round(oh,2):g}.",
                    'Snap each element to a whole-pixel width and height in the design source, then re-export.')
    tags = {local(el) for el in doc.iter()}
    if 'mask' in tags: finding('mask','SVG contains a mask definition.','Review mask usage and expand visible geometry in the source.')
    elif 'clipPath' in tags:
        # The guide only says "no masks". A clipping path is close enough to ask, not to fail.
        if artboard_clip(doc, box): add(a,'mask','SVG contains a clipping path that only crops to the artboard.','Confirm it is not needed, then turn off Clip content on the frame and re-export.','review')
        else: add(a,'mask','SVG contains a clipping path. The guide allows no masks.','Confirm whether the clip counts as a mask. If so, expand it into visible geometry in the source.','review')
    if 'image' in tags: finding('embedded-image','SVG embeds a raster image.','Redraw the embedded image as vector shapes, or deliver the asset as a raster file.')
    if 'line' in tags or has_stroke(doc, styles):
        finding('lines','SVG contains a line element or explicit stroke.','Outline the strokes and compare the result against the source.')
    colors, complex_paint = paint_usage(doc, styles, page_css=a['proof'] != 'Wix media source')
    a['fills']={k:sorted(v) for k,v in colors.items()}
    if not complex_paint:
        if cat in ('Basic shape','Divider') and set(colors)!={'#000000'}:
            finding('palette','Visible fills are '+(', '.join(colors) or 'unresolved')+'.','Export the shape in full black.')
        if cat=='Basic shape' and any(v < 1 for v in colors.get('#000000',())):
            finding('opacity','The shape uses black at partial opacity.','Export the shape in full black at 100% opacity.')
        if cat=='Divider' and len({v for levels in colors.values() for v in levels})>1:
            finding('opacity','The divider has multiple fill opacities.','Use one consistent opacity throughout.')
        if cat=='Vector art':
            if len(colors)>8: finding('palette',f'{len(colors)} distinct fills. Maximum is eight.','Consolidate colors in the design source.')
            if 1 in colors.get('#000000',set()): finding('black','A visible element uses opaque pure black.','Use the approved near-black for solid artwork. Reserve pure black for translucent shadows.')
            for color,levels in colors.items():
                if color!='#000000' and 1 not in levels: finding('opacity',f'{color} appears only with partial opacity.','Include the same color at full opacity or revise the fill.')
    if cat=='Vector art' and a['bytes']>=250000:
        finding('size',f"File weighs {a['bytes']:,} bytes.",'Optimize the vector export below 250 KB and compare appearance.')
    add(a,'editor-qa','Editor QA is pending.','Verify pixel alignment and CMS behavior with the Wix SVG QA tool.' + (' Resolve styles and referenced paints.' if complex_paint else '') + (' Check black shadow layering.' if cat=='Vector art' else '') + (' Check seamless edges.' if cat=='Divider' else ''),'review')


def wix_sanity(a):
    """Wix's own upload verdict for an original SVG file. Inline page copies are never sent: they have no
    width and height, so Wix always rejects them (code 1205) and that proves nothing about the original."""
    a['wixSanity'] = wix_check((root / a['file']).read_bytes())


def wix_findings(a):
    """Findings from Wix's verdict, for the categories the guide covers."""
    result = a.get('wixSanity')
    if not result or a['category'] in ('Interface graphic', 'Logo'): return
    if result['status'] == 'rejected':
        add(a,'wix-rejected',f"Wix's upload check rejects this file: {result['message']} (code {result['code']}).",
            'Fix the file so Wix accepts it, then re-export and check it again with the Wix SVG QA tool.')
    elif result['status'] in ('unavailable', 'skipped'):
        add(a,'wix-check',"Wix's upload check did not run: "+result['message'],'Run the file through the Wix SVG QA tool.','review')
    elif result.get('fixedBlack') and a['category'] == 'Vector art' and 'black' not in {f['code'] for f in a['findings']}:
        n = result['fixedBlack']
        add(a,'black',f"Wix keeps {n} opaque pure-black element{'s' if n > 1 else ''} as fixed black, so {'they' if n > 1 else 'it'} won't follow theme colors.",
            'Use the approved near-black for solid artwork. Reserve pure black for translucent shadows.')


with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    assets = list(pool.map(download, inventory['assets']))
    if not args.no_wix_check:
        list(pool.map(wix_sanity, [a for a in assets if a.get('format')=='SVG' and a['proof']=='Wix media source' and a.get('file','').startswith('assets/')]))
jobs = {a['key']:a['file'] for a in assets if a.get('format')=='SVG'}
(root/'svg-jobs.json').write_text(json.dumps(jobs))
subprocess.run(['node',str(Path(__file__).with_name('svg-preview.cjs')),str(root)],check=True)
bounds = json.loads((root/'svg-bounds.json').read_text())
for a in assets:
    if a.get('format')=='SVG':
        svg(a,bounds.get(a['key']))
        wix_findings(a)
    entry=review.get(a['key'],{})
    a['card']=entry.get('card',{})
    a['note']=entry.get('note','')
    a['label']=entry.get('label','')
    codes={f['code'] for f in a['findings']}
    if a['category'] in ('Interface graphic','Widget map'): action='Interface inventory'
    elif a['category'] == 'Logo': action='Not checked'
    elif codes & {'unavailable','source'}: action='Original needed'
    elif 'small' in codes: action='Recover or re-export'
    elif any(f['level']=='issue' for f in a['findings']): action='Fix'
    elif a['findings']: action='Needs review'
    else: action='Meets measured checks'
    a['action']=entry.get('action',action)
(root/'audit.json').write_text(json.dumps(inventory,indent=2))
