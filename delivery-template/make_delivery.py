#!/usr/bin/env python3
"""Turn one SAQL product folder into a client delivery package.

    python3 delivery-template/make_delivery.py delivery-template/clients/NAME.json
"""
import argparse, base64, datetime, fnmatch, html, json, re, shutil, subprocess, sys, tempfile
import urllib.parse, urllib.request, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PLACEHOLDER = '__VIEWER_URL__'
CONTACT = {'phone': 'الهاتف', 'whatsapp': 'واتساب', 'email': 'البريد',
           'website': 'الموقع', 'instagram': 'إنستغرام'}
KEYS = {'slug', 'product_dir', 'client_name', 'product_name', 'description', 'main_image', 'groups',
        'public_url', 'contact', 'logo', 'logo_permission', 'front_yaw', 'exposure', 'motion_label'}


class Stop(Exception):
    pass


def data_uri(path):
    kind = {'.png': 'png', '.jpg': 'jpeg', '.jpeg': 'jpeg', '.webp': 'webp'}.get(path.suffix.lower())
    if not kind or not path.is_file():
        raise Stop(f'image must be an existing PNG, JPG or WebP file: {path}')
    return f'data:image/{kind};base64,' + base64.b64encode(path.read_bytes()).decode()


def load_config(path):
    cfg = json.loads(path.read_text('utf8'))
    unknown = set(cfg) - KEYS
    if unknown:
        raise Stop(f'unknown field(s) in config: {", ".join(sorted(unknown))}')
    for key in ('slug', 'product_dir', 'product_name'):
        if not str(cfg.get(key, '')).strip():
            raise Stop(f'"{key}" is required')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,50}', cfg['slug']):
        raise Stop('"slug" may only use a-z, 0-9 and -')
    bad = set(cfg.get('contact', {})) - set(CONTACT)
    if bad:
        raise Stop(f'unknown contact field(s): {", ".join(bad)}')
    url = cfg.get('public_url', '').strip()
    if url:
        u = urllib.parse.urlparse(url)
        if u.scheme != 'https' or not u.hostname or u.hostname == 'localhost' \
                or re.search(r'(^|\.)(example|test|invalid|local)(\.|$)', u.hostname):
            raise Stop('"public_url" must be a real https address, or empty')
    if cfg.get('logo') and cfg.get('logo_permission') is not True:
        raise Stop('a logo needs "logo_permission": true')
    return cfg


def build_scene(product, work):
    """The original SAQL build: engine + product sources in one temporary folder."""
    for name in ('product.cpp', 'views.json'):
        if not (product / name).is_file():
            raise Stop(f'{product / name} not found')
    (work / 'engine').mkdir()
    for name in ('saql.hpp', 'render.cpp', 'viewer.js'):
        shutil.copy(REPO / 'skill/engine' / name, work / 'engine')
    for name in ('build.py', 'native.py', 'audit.py'):
        shutil.copy(REPO / 'skill' / name, work)
    for name in ('product.cpp', 'views.json'):
        shutil.copy(product / name, work)
    for script in ('build.py', 'audit.py'):
        r = subprocess.run([sys.executable, '-B', script], cwd=work, capture_output=True, text=True)
        if r.returncode:
            raise Stop(f'{script} failed:\n{(r.stderr or r.stdout)[-2000:]}')
    text = (work / 'generated/scene.js').read_text('utf8')
    scene = json.loads(text[text.index('=') + 1:].rstrip().rstrip(';'))
    return text, scene, (work / 'engine/viewer.js').read_text('utf8')


def resolve_groups(cfg, scene):
    ids, used, groups = [p['id'] for p in scene['parts']], set(), []
    for g in cfg.get('groups', []):
        found = [i for i in ids if any(fnmatch.fnmatchcase(i, pat) for pat in g['parts'])]
        if not found:
            raise Stop(f'group "{g["label"]}" matches no part. Parts are: {", ".join(ids)}')
        if used & set(found):
            raise Stop(f'group "{g["label"]}" reuses parts of another group')
        used |= set(found)
        choices = []
        for c in g['choices']:
            if not re.fullmatch(r'#[0-9A-Fa-f]{6}', c['color']):
                raise Stop(f'bad color {c["color"]}')
            choices.append({'name': c['name'], 'value': int(c['color'][1:], 16)})
        if not choices:
            raise Stop(f'group "{g["label"]}" has no choices')
        groups.append({'label': g['label'], 'ids': found, 'choices': choices})
    return groups


def make_viewer(cfg, config_dir, scene_js, engine_js, groups, work, dest):
    main = config_dir / cfg['main_image'] if cfg.get('main_image') else work / 'generated/hero.png'
    contact = []
    for key, value in cfg.get('contact', {}).items():
        value = str(value).strip()
        if not value:
            continue
        href = {'phone': 'tel:' + value, 'email': 'mailto:' + value}.get(key, '')
        if key == 'website' and value.startswith('https://'):
            href = value
        contact.append([CONTACT[key], value, href])
    page = {'product_name': cfg['product_name'], 'client_name': cfg.get('client_name', ''),
            'description': cfg.get('description', ''), 'groups': groups, 'contact': contact,
            'logo': data_uri(config_dir / cfg['logo']) if cfg.get('logo') else '',
            'main_image': data_uri(main), 'front_yaw': float(cfg.get('front_yaw', 0)),
            'exposure': float(cfg.get('exposure', 1)), 'motion_label': cfg.get('motion_label', 'الحركة')}
    safe = lambda s: s.replace('</', '<\\/')
    values = {'__TITLE__': html.escape(cfg['product_name']), '__SCENE__': safe(scene_js),
              '__ENGINE__': safe(engine_js), '__CONFIG__': safe(json.dumps(page, ensure_ascii=False))}
    template = (HERE / 'viewer.html').read_text('utf8')
    dest.write_text(re.sub('|'.join(values), lambda m: values[m.group()], template), 'utf8')
    shutil.copy(main, dest.parent / ('main-image' + main.suffix.lower()))


def make_media(viewer, groups, folder):
    """PNG angles, color sheet and two MP4 files. Returns (files made, problem or '')."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [], 'Playwright غير مثبت في هذه البيئة'
    made, note = [], ''
    ffmpeg = shutil.which('ffmpeg')
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception:
            return [], 'متصفح Chromium الخاص بـ Playwright غير متوفر'

        def open_page(w, h, scale=1):
            page = browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=scale)
            page.goto(viewer.as_uri() + '#capture')
            if not page.evaluate('() => window.DELIVERY && DELIVERY.ok()'):
                raise Stop('the 3D view did not start in the capture browser')
            return page

        first = [0] * len(groups)
        page = open_page(540, 540, 2)
        for name, yaw, pitch in (('front', 0, .2), ('three-quarter', .75, .28), ('side', 1.5708, .2),
                                 ('back', 3.1416, .2), ('top', .75, .85)):
            front = page.evaluate('CFG.front_yaw')
            page.evaluate('o => DELIVERY.set(o)', {'yaw': front + yaw, 'pitch': pitch, 'pick': first})
            page.screenshot(path=folder / f'angle-{name}.png')
            made.append(f'angle-{name}.png')

        if groups:
            tiles = []
            for i, g in enumerate(groups):
                for j, c in enumerate(g['choices']):
                    chosen = first.copy()
                    chosen[i] = j
                    page.evaluate('o => DELIVERY.set(o)', {'yaw': front + .6, 'pitch': .28, 'pick': chosen})
                    shot = base64.b64encode(page.screenshot()).decode()
                    tiles.append(f'<figure><img src="data:image/png;base64,{shot}">'
                                 f'<figcaption>{html.escape(g["label"])}: {html.escape(c["name"])}</figcaption></figure>')
            name = html.escape(page.evaluate('CFG.product_name'))
            sheet = browser.new_page(viewport={'width': 1080, 'height': 200})
            sheet.set_content(
                '<html dir="rtl"><style>body{margin:0;padding:24px;background:#eceae6;font-family:system-ui,Tahoma}'
                'h1{text-align:center}div{display:flex;flex-wrap:wrap;justify-content:center;gap:16px}'
                'figure{margin:0;width:330px;text-align:center}img{width:100%;border-radius:14px}</style>'
                f'<h1>{name}</h1><div>{"".join(tiles)}</div></html>')
            sheet.screenshot(path=folder / 'color-options.png', full_page=True)
            sheet.close()
            made.append('color-options.png')
        page.close()

        if not ffmpeg:
            note = 'ffmpeg غير مثبت، فلم يُنتج الفيديو'
        else:
            fps, seconds = 24, 10
            steps = [first] + [[j if k == i else 0 for k in range(len(groups))]
                               for i, g in enumerate(groups) for j in range(1, len(g['choices']))]
            for filename, w, h in (('video-vertical-1080x1920.mp4', 540, 960),
                                   ('video-horizontal-1920x1080.mp4', 960, 540)):
                page = open_page(w, h, 2)
                front = page.evaluate('CFG.front_yaw')
                enc = subprocess.Popen(
                    [ffmpeg, '-v', 'error', '-y', '-f', 'image2pipe', '-framerate', str(fps), '-i', '-',
                     '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-movflags', '+faststart',
                     str(folder / filename)], stdin=subprocess.PIPE)
                try:
                    for n in range(fps * seconds):
                        t = n / (fps * seconds)
                        chosen = steps[int(t * len(steps))]
                        caption = ' · '.join(g['choices'][chosen[i]]['name'] for i, g in enumerate(groups))
                        page.evaluate('o => DELIVERY.set(o)', {'yaw': front + t * 6.28319, 'pitch': .26,
                                                               'pick': chosen, 'caption': caption})
                        enc.stdin.write(page.screenshot(type='jpeg', quality=92))
                finally:
                    enc.stdin.close()
                    code = enc.wait()
                page.close()
                if code:
                    (folder / filename).unlink(missing_ok=True)
                    note = 'فشل ffmpeg في ترميز الفيديو'
                else:
                    made.append(filename)
        browser.close()
    return made, note


def make_qr(url, path):
    """Write a QR PNG and read it back. Returns '' or the reason it was not made."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return 'مكتبة OpenCV غير مثبتة'
    code = cv2.QRCodeEncoder_create().encode(url)
    code = cv2.resize(code, None, fx=16, fy=16, interpolation=cv2.INTER_NEAREST)
    code = cv2.copyMakeBorder(code, 64, 64, 64, 64, cv2.BORDER_CONSTANT, value=255)
    if cv2.QRCodeDetector().detectAndDecode(code)[0] != url:
        return 'لم ينجح التحقق من قراءة الرمز'
    cv2.imwrite(str(path), code)
    return ''


def reachable(url):
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


GUIDE = '''<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>دليل الاستخدام</title>
<style>body{{font-family:system-ui,Tahoma;max-width:720px;margin:auto;padding:16px;line-height:1.8}}</style>
<h1>دليل استخدام: {name}</h1>
<h2>فتح المنتج</h2><p>{open_text}</p>
<h2>التدوير والألوان</h2><ul><li>اسحب المجسم بإصبعك أو بالماوس لتدويره.</li>
<li>قرّب بإصبعين أو بعجلة الماوس أو بزرّي التقريب والإبعاد.</li>
<li>اضغط زر اللون لتغييره، و«إعادة الضبط» للرجوع.</li></ul>
<h2>وضع العرض في موقعك</h2><ol><li>يُرفع ملف <b>interactive-viewer/index.html</b> إلى استضافة تعطي رابط https.</li>
<li>يُفتح ملف <b>embed/embed-code.html</b> كنص، ويُنسخ الكود إلى صفحة المنتج.</li>
<li>إن وجدت فيه <b dir="ltr">{placeholder}</b> فاستبدله بالرابط الحقيقي.</li></ol>
<p>بعض منصات المتاجر تمنع iframe؛ يجب تجربته في صفحتك قبل الاعتماد عليه.</p>
<h2>وسائل التواصل</h2><p>{social_text}</p>
<h2>ما يحتاج مساعدة تقنية منا</h2><ul><li>رفع العارض واستخراج رابطه.</li><li>تجربة التضمين في منصتك.</li>
<li>إضافة ألوان جديدة أو تعديل شكل المجسم.</li></ul>
<h2>ملاحظة</h2><p>الألوان على الشاشة تقريبية وقد تختلف عن المنتج الحقيقي.</p></html>
'''


def build_package(cfg_path, out, media=True, url_checked=False):
    cfg = load_config(cfg_path)
    product = (REPO / cfg['product_dir']).resolve()
    old = out / cfg['slug']
    if old.exists() and not (old / 'project-info/info.txt').is_file():
        raise Stop(f'{old} exists and is not a delivery package; nothing was changed')
    out.mkdir(parents=True, exist_ok=True)
    if not (out / '.gitignore').exists():
        (out / '.gitignore').write_text('*\n')        # client files never go to Git
    status = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        work, pkg = tmp / 'build', tmp / cfg['slug']
        work.mkdir()
        for name in ('interactive-viewer', 'social-media', 'embed', 'qr', 'customer-guide', 'project-info'):
            (pkg / name).mkdir(parents=True)
        scene_js, scene, engine_js = build_scene(product, work)
        groups = resolve_groups(cfg, scene)
        viewer = pkg / 'interactive-viewer/index.html'
        make_viewer(cfg, cfg_path.parent, scene_js, engine_js, groups, work, viewer)

        made, problem = make_media(viewer, groups, pkg / 'social-media') if media else ([], 'أُوقف بخيار --no-media')
        status['social-media'] = ', '.join(made) or 'لم يُنتج'
        if problem:
            status['social-media-problem'] = problem
            (pkg / 'social-media/NOT-PRODUCED.txt').write_text(
                problem + '\nالطريقة: شغّل أداة التسليم في بيئة فيها Playwright مع Chromium و ffmpeg.\n'
                'أو سجّل شاشة الهاتف أثناء تدوير المجسم وتبديل ألوانه.\n', 'utf8')

        url = cfg.get('public_url', '').strip()
        title = html.escape(cfg['product_name'], quote=True)
        (pkg / 'embed/embed-code.html').write_text(
            f'<!-- {title} -->\n<iframe src="{html.escape(url or PLACEHOLDER, quote=True)}" title="{title}"\n'
            '        loading="lazy" style="width:100%;height:clamp(640px,90vh,900px);border:0"></iframe>\n', 'utf8')

        if not url:
            reason = 'لا يوجد رابط منشور بعد'
        elif not (url_checked or reachable(url)):
            reason = 'تعذر الوصول إلى الرابط من هذه البيئة (إن فتحته بنفسك فأعد التشغيل مع --url-checked)'
        else:
            reason = make_qr(url, pkg / 'qr/qr.png')
        status['qr'] = reason or 'qr.png'
        if reason:
            (pkg / 'qr/NOT-PRODUCED.txt').write_text(reason + '\nأضف public_url وأعد تشغيل الأداة.\n', 'utf8')

        open_text = (f'افتح هذا الرابط: <a href="{html.escape(url)}" dir="ltr">{html.escape(url)}</a>' if url else
                     'لا يوجد رابط بعد. يمكنك فتح ملف interactive-viewer/index.html في Chrome.')
        social = ('الملفات في مجلد social-media: صور من زوايا مختلفة'
                  + ('، وصورة الألوان' if 'color-options.png' in made else '')
                  + ('، وفيديو عمودي لـ Reels وTikTok وShorts، وفيديو أفقي للموقع والمنشورات.'
                     if any(m.endswith('.mp4') for m in made) else '.')) if made else \
            'لم تُنتج صور أو فيديو في هذه الحزمة؛ راجع social-media/NOT-PRODUCED.txt.'
        (pkg / 'customer-guide/guide.html').write_text(GUIDE.format(
            name=html.escape(cfg['product_name']), open_text=open_text,
            placeholder=PLACEHOLDER, social_text=social), 'utf8')

        info = [f'المنتج: {cfg["product_name"]}', f'العميل: {cfg.get("client_name") or "-"}',
                f'تاريخ التجهيز: {datetime.date.today()}', f'الرابط: {url or "-"}']
        info += [f'{k}: {v}' for k, v in status.items()]
        (pkg / 'project-info/info.txt').write_text('\n'.join(info) + '\n', 'utf8')
        shutil.copy(REPO / 'LICENSE', pkg / 'project-info/SAQL-LICENSE.txt')

        # safety: only delivery file types may leave the building folder
        for f in pkg.rglob('*'):
            if f.is_file() and f.suffix.lower() not in {'.html', '.png', '.jpg', '.jpeg', '.webp', '.mp4', '.txt'}:
                raise Stop(f'unexpected file in package: {f.name}')
        archive = tmp / 'pkg.zip'
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
            for f in sorted(pkg.rglob('*')):
                if f.is_file():
                    z.write(f, f.relative_to(tmp))
        # replace this client's folder only after everything succeeded
        shutil.rmtree(out / cfg['slug'], ignore_errors=True)
        shutil.move(str(pkg), out / cfg['slug'])
        shutil.move(str(archive), out / f'{cfg["slug"]}.zip')
    return out / cfg['slug'], out / f'{cfg["slug"]}.zip', status


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('config', type=Path)
    a.add_argument('--out', type=Path, default=REPO / 'client-delivery')
    a.add_argument('--no-media', action='store_true', help='skip pictures and video')
    a.add_argument('--url-checked', action='store_true', help='you opened public_url yourself')
    args = a.parse_args()
    try:
        folder, archive, status = build_package(args.config.resolve(), args.out.resolve(),
                                                not args.no_media, args.url_checked)
    except (Stop, OSError, ValueError, KeyError) as e:
        sys.exit(f'ERROR: {e!r}' if isinstance(e, KeyError) else f'ERROR: {e}')
    print(f'folder: {folder}\nzip:    {archive}')
    for k, v in status.items():
        print(f'  {k}: {v}')


if __name__ == '__main__':
    main()
