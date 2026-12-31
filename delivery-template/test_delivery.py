#!/usr/bin/env python3
"""Real checks of the delivery tool with two products. Needs Playwright; ffprobe for video."""
import functools, http.server, io, json, shutil, subprocess, sys, tempfile, threading, zipfile
from pathlib import Path
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
import make_delivery as md

fails = []
def check(name, ok, extra=''):
    print(('PASS ' if ok else 'FAIL ') + name + (f'  [{extra}]' if extra else ''))
    if not ok:
        fails.append(name)

def serve(folder):
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(folder))
    h.log_message = lambda *a: None
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{s.server_port}'

def changed(a, b):
    d = ImageChops.difference(Image.open(io.BytesIO(a)).convert('RGB'), Image.open(io.BytesIO(b)).convert('RGB'))
    return sum(d.convert('L').histogram()[13:])

EDGE = '''()=>{const c=document.querySelector('#view');DELIVERY.set({});const t=document.createElement('canvas');
t.width=c.width;t.height=c.height;const g=t.getContext('2d');g.drawImage(c,0,0);const d=g.getImageData(0,0,t.width,t.height).data;
let n=0;for(let y=0;y<t.height;y++)for(let x=0;x<t.width;x++)if((x<2||y<2||x>t.width-3||y>t.height-3)&&d[(y*t.width+x)*4+3])n++;return n}'''

full = '--no-media' not in sys.argv
out = md.REPO / 'client-delivery'
for test in ('organizer', 'lamp'):
    folder, archive, status = md.build_package(md.HERE / f'tests/{test}.json', out, media=full)
    print('---', test, status)
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        text = b''.join(z.read(n) for n in names if n.endswith(('.html', '.txt')))
    need = ['interactive-viewer/index.html', 'embed/embed-code.html', 'customer-guide/guide.html',
            'project-info/info.txt', 'project-info/SAQL-LICENSE.txt', 'qr/NOT-PRODUCED.txt']
    check('zip has required files', all(f'{folder.name}/{n}' in names for n in need), f'{len(names)} files')
    check('zip has no source files', not any(n.endswith(('.cpp', '.hpp', '.py', '.json', '.sh', '.js')) for n in names))
    check('no source markers or local paths inside', not any(m in text for m in (b'saql.hpp', b'product.cpp', b'/home/', b'/tmp/')))
    embed = (folder / 'embed/embed-code.html').read_text('utf8')
    check('embed uses clear placeholder, no fake link', md.PLACEHOLDER in embed and 'http' not in embed)
    if full:
        sm = folder / 'social-media'
        check('5 angle pictures and color sheet', len(list(sm.glob('angle-*.png'))) == 5 and (sm / 'color-options.png').is_file())
        for video, size in (('video-vertical-1080x1920.mp4', '1080,1920'), ('video-horizontal-1920x1080.mp4', '1920,1080')):
            got = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries',
                                  'stream=codec_name,width,height:format=duration', '-of', 'csv=p=0', str(sm / video)],
                                 capture_output=True, text=True).stdout.split()
            check(video, got[:1] == [f'h264,{size}'] and abs(float(got[1]) - 10) < .2, ' '.join(got))

    # embed test: viewer and "store page" on two different origins, using the delivered snippet
    store = Path(tempfile.mkdtemp())
    viewer_url = serve(folder / 'interactive-viewer') + '/index.html'
    (store / 'index.html').write_text('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">'
                                      '<h1>store test page</h1>' + embed.replace(md.PLACEHOLDER, viewer_url), 'utf8')
    store_url = serve(store) + '/index.html'
    with sync_playwright() as p:
        b = p.chromium.launch()
        for device, kw in (('phone', dict(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)),
                           ('desktop', dict(viewport={'width': 1440, 'height': 900}))):
            errors = []
            pg = b.new_page(**kw)
            pg.on('pageerror', lambda e: errors.append(str(e)))
            external = []
            pg.on('request', lambda r: external.append(r.url) if r.url.startswith('http') else None)
            pg.goto((folder / 'interactive-viewer/index.html').as_uri())
            pg.wait_for_timeout(600)
            check(f'{device}: opens from a file, no network', pg.evaluate('DELIVERY.ok()') and not external)
            worst = 0
            for yaw in (0, .8, 1.6, 2.4, 3.14, 4, 4.8, 5.6):
                pg.evaluate(f'DELIVERY.set({{yaw:{yaw},zoom:1}})')
                worst = max(worst, pg.evaluate(EDGE))
            check(f'{device}: nothing cut off at 8 angles', worst == 0, str(worst))

            pg.goto(store_url)
            pg.wait_for_timeout(900)
            fr = pg.frame_locator('iframe')
            canvas, stage = fr.locator('#view'), fr.locator('.stage')
            stage.scroll_into_view_if_needed()
            def act(name, action):
                before = stage.screenshot()
                action()
                pg.wait_for_timeout(350)
                n = changed(before, stage.screenshot())
                check(f'{device} in iframe: {name}', n > 300, f'{n} px')
            box = canvas.bounding_box()
            x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            if kw.get('has_touch'):
                cdp = pg.context.new_cdp_session(pg)
                def touch(steps):
                    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': steps[0]})
                    for s in steps[1:]:
                        cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': s})
                    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
                act('touch rotate', lambda: touch([[{'x': x + i * 12, 'y': y}] for i in range(11)]))
                act('pinch zoom', lambda: touch([[{'x': x - 25 - i * 6, 'y': y, 'id': 1}, {'x': x + 25 + i * 6, 'y': y, 'id': 2}] for i in range(11)]))
            else:
                def drag():
                    pg.mouse.move(x, y); pg.mouse.down(); pg.mouse.move(x + 140, y + 40, steps=8); pg.mouse.up()
                act('mouse rotate', drag)
                act('wheel zoom', lambda: (pg.mouse.move(x, y), pg.mouse.wheel(0, -300)))
            act('reset', lambda: fr.locator('#reset').click())
            for g in range(fr.locator('#groups .row').count()):
                row = fr.locator(f'#groups .row[data-group="{g}"] button')
                for j in range(1, row.count()):
                    act(f'color group {g + 1} choice {j + 1}', lambda: row.nth(j).click())
            check(f'{device}: no JavaScript errors', not errors, '; '.join(errors))
            pg.close()
        b.close()
    shutil.rmtree(store)

# QR and safety rules
tmp = Path(tempfile.mkdtemp())
reason = md.make_qr('https://shop.saql-check.dev/item', tmp / 'q.png')
check('QR code is generated and reads back', reason == '', reason)
base = json.loads((md.HERE / 'tests/lamp.json').read_text('utf8'))
for label, extra in (('fake link refused', {'public_url': 'https://example.com/x'}),
                     ('logo without permission refused', {'logo': 'a.png'}),
                     ('wrong part name refused', {'groups': [{'label': 'x', 'parts': ['nothing'], 'choices': []}]}),
                     ('misspelled field refused', {'clint_name': 'x'})):
    (tmp / 'c.json').write_text(json.dumps({**base, **extra}), 'utf8')
    try:
        md.build_package(tmp / 'c.json', tmp / 'out', media=False)
        check(label, False)
    except md.Stop:
        check(label, True)
(tmp / 'out/lamp-demo').mkdir(parents=True)
(tmp / 'out/lamp-demo/keep.txt').write_text('mine')
(tmp / 'c.json').write_text(json.dumps(base), 'utf8')
try:
    md.build_package(tmp / 'c.json', tmp / 'out', media=False)
    check('other folder with same name is not replaced', False)
except md.Stop:
    check('other folder with same name is not replaced', (tmp / 'out/lamp-demo/keep.txt').is_file())
shutil.rmtree(tmp)
print('\nFAILED: ' + ', '.join(fails) if fails else '\nALL CHECKS PASSED')
sys.exit(bool(fails))
