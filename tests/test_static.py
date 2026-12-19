"""Static checks: run without a browser. Fast, catch packaging mistakes before anything else."""
import json, os, re, shutil, subprocess
from harness import check

SAFE_NAME = re.compile(r'^[\w .\-]+$', re.UNICODE)
SKIP_DIRS = {'tests', 'test-report', '.git', '.github', '__pycache__'}


def walk(root):
    """Game files only (the repo may also hold tests/, .git/ ...)."""
    for d, ds, fs in os.walk(root):
        ds[:] = [x for x in ds if x not in SKIP_DIRS]
        for f in fs:
            if d == root and (f.startswith('.') or f.endswith('.md')):
                continue
            yield d, f


def _html(ctx):
    return open(os.path.join(ctx.build, 'index.html'), encoding='utf-8').read()


def _script(ctx):
    return '\n'.join(re.findall(r'<script>(.*?)</script>', _html(ctx), re.S))


def js_syntax(ctx):
    if not shutil.which('node'):
        ctx.warn('node not installed: JS syntax check skipped'); return
    tmp = os.path.join(ctx.report, '_game.js')
    open(tmp, 'w', encoding='utf-8').write(_script(ctx))
    r = subprocess.run(['node', '--check', tmp], capture_output=True, text=True)
    os.remove(tmp)
    check(r.returncode == 0, 'JavaScript syntax error: ' + r.stderr[-400:])


def version_labels_match(ctx):
    h = _html(ctx)
    t = re.search(r'<title>.*?(v\d+)</title>', h)
    lab = re.search(r'نسخة (v\d+)', h)
    check(t and lab, 'version missing in <title> or on screen ("نسخة vN")')
    check(t.group(1) == lab.group(1), f'title says {t.group(1)} but screen says {lab.group(1)}')


def referenced_assets_exist(ctx):
    h = _html(ctx)
    refs = set(re.findall(r"""['"(]((?:img|vid|snd|voice|fonts)/[\w\-./]+\.(?:webp|png|jpg|mp4|mp3|json|woff2))""", h))
    refs |= {'img/%s.webp' % n for n in re.findall(r"\bimg\('([\w]+)'", h)}
    # names built in code
    zcl = re.search(r"const ZCL=\[([^\]]*)\]", h)
    if zcl:
        refs |= {'vid/zico_%s.mp4' % n for n in re.findall(r"'(\w+)'", zcl.group(1))}
    for k in re.findall(r"(\w+):\{x:\d+,y:\d+,w:\d+,h:\d+,z:\d+,hit:", h):
        refs |= {f'vid/{k}_close.mp4', f'vid/{k}_open.mp4', f'img/{k}_closed.webp'}
    for c in re.findall(r"\[\['(\w+)',\d+,\d+\],\['(\w+)',\d+,\d+\]\]\.forEach\(\(\[c,x,y\]", h):
        refs |= {f'vid/bfly_{n}.mp4' for n in c}
    missing = sorted(r for r in refs if not os.path.exists(os.path.join(ctx.build, r)))
    check(not missing, 'files used by the game but missing: ' + ', '.join(missing))
    # files shipped but never used = dead weight (warning only)
    shipped = {os.path.relpath(os.path.join(d, f), ctx.build).replace(os.sep, '/')
               for d, _, fs in os.walk(ctx.build) for f in fs}
    hm = h + open(os.path.join(ctx.build, 'manifest.webmanifest'), encoding='utf-8').read()
    unused = sorted(f for f in shipped if f.split('/')[0] in ('img', 'vid', 'snd') and f not in refs
                    and not re.search(re.escape(os.path.splitext(os.path.basename(f))[0]), hm))
    if unused:
        ctx.warn('shipped but not used: ' + ', '.join(unused))


def voices_match_lines(ctx):
    h = _html(ctx)
    ids = json.load(open(os.path.join(ctx.build, 'voice', 'voices.json'), encoding='utf-8'))
    lines = set(re.findall(r"\b([A-Z]\d\d[A-C]?):'", h))
    check(lines, 'could not read LINES')
    files = {os.path.splitext(f)[0] for f in os.listdir(os.path.join(ctx.build, 'voice')) if f.endswith('.mp3')}
    check(set(ids) == files, 'voices.json and voice/*.mp3 differ: ' + str(sorted(set(ids) ^ files)))
    stray = sorted(set(ids) - lines)
    check(not stray, 'voice files with no line text: ' + ', '.join(stray))
    no_voice = sorted(lines - set(ids))
    if no_voice:
        ctx.warn('lines still without a recorded voice (TTS fallback is used): ' + ', '.join(no_voice))


def line_texts_fit(ctx):
    h = _html(ctx)
    long = [(k, len(v)) for k, v in re.findall(r"\b([A-Z]\d\d[A-C]?):'([^']*)'", h) if len(v) > 150]
    check(not long, 'lines too long for the speech bubble (>150 chars): ' + str(long))


def file_names_safe(ctx):
    bad = [f for d, f in walk(ctx.build) if not SAFE_NAME.match(f)]
    check(not bad, 'unsafe file names: ' + ', '.join(bad))


def one_webgl_context_in_code(ctx):
    n = len(re.findall(r"getContext\('webgl'", _script(ctx)))
    check(n == 1, f"found {n} places that open a WebGL context; the rule is ONE shared context (browsers kill extra ones -> blank boxes)")


def mobile_protections_in_code(ctx):
    h = _html(ctx)
    for needle, why in [("'contextmenu'", 'long-press / right-click menu not blocked'),
                        ('-webkit-touch-callout:none', 'iOS long-press image menu not blocked'),
                        ('touch-action:none', 'pinch/scroll gestures not blocked'),
                        ('user-scalable=no', 'viewport allows zoom'),
                        ("'selectstart'", 'text selection not blocked'),
                        ('visibilitychange', 'no resume after the app/tab comes back'),
                        ('unhandledrejection', 'no global error guard')]:
        check(needle in h, why)


def manifest_ok(ctx):
    m = json.load(open(os.path.join(ctx.build, 'manifest.webmanifest'), encoding='utf-8'))
    for ic in m.get('icons', []):
        check(os.path.exists(os.path.join(ctx.build, ic['src'])), 'manifest icon missing: ' + ic['src'])


def _probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_name,width,height,pix_fmt,sample_rate:format=duration',
                        '-of', 'json', path], capture_output=True, text=True)
    return json.loads(r.stdout or '{}')


def videos_ok(ctx):
    if not shutil.which('ffprobe'):
        ctx.warn('ffprobe missing: media checks skipped'); return
    d = os.path.join(ctx.build, 'vid'); problems = []
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f); info = _probe(p)
        v = [s for s in info.get('streams', []) if s.get('width')]
        if not v:
            problems.append(f + ': no video stream'); continue
        v = v[0]
        if v['codec_name'] != 'h264' or v.get('pix_fmt') != 'yuv420p':
            problems.append(f'{f}: must be h264/yuv420p (phones), is {v["codec_name"]}/{v.get("pix_fmt")}')
        if v['height'] % 2 or v['width'] % 2:
            problems.append(f'{f}: odd size {v["width"]}x{v["height"]}')
        head = open(p, 'rb').read(4096)
        if b'moov' not in head:
            problems.append(f'{f}: not faststart (moov must be at the start)')
        if os.path.getsize(p) > 3_500_000:
            problems.append(f'{f}: too big ({os.path.getsize(p)//1024} KB)')
    check(not problems, '; '.join(problems))


def audio_levels_ok(ctx):
    if not shutil.which('ffmpeg'):
        return
    d = os.path.join(ctx.build, 'voice'); bad = []
    for f in sorted(os.listdir(d)):
        if not f.endswith('.mp3'):
            continue
        r = subprocess.run(['ffmpeg', '-hide_banner', '-i', os.path.join(d, f), '-af', 'volumedetect', '-f', 'null', '-'],
                           capture_output=True, text=True).stderr
        mean = float(re.search(r'mean_volume: ([\-\d.]+)', r).group(1)); peak = float(re.search(r'max_volume: ([\-\d.]+)', r).group(1))
        if not (-26 <= mean <= -13) or peak > -0.1:
            bad.append(f'{f} mean {mean} dB peak {peak} dB')
    check(not bad, 'voices outside the loudness rule (mean -26..-13 dB, no clipping): ' + '; '.join(bad))


def build_size_ok(ctx):
    total = sum(os.path.getsize(os.path.join(d, f)) for d, f in walk(ctx.build))
    check(total < 30_000_000, f'episode is {total/1e6:.1f} MB (limit 30 MB for phones)')
    if total > 20_000_000:
        ctx.warn(f'episode size {total/1e6:.1f} MB — getting heavy for phones')


TESTS = [(f.__name__, f) for f in [js_syntax, version_labels_match, referenced_assets_exist, voices_match_lines,
                                   line_texts_fit, file_names_safe, one_webgl_context_in_code, mobile_protections_in_code,
                                   manifest_ok, videos_ok, audio_levels_ok, build_size_ok]]
