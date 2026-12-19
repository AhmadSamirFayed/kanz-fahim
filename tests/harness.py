"""Kanz Fahim game test harness (Playwright + headless Chrome).

Everything here speaks in STAGE coordinates (the fixed 1600x900 game stage),
so the same test works on a desktop window or a phone screen.
"""
import asyncio, functools, http.server, json, os, shutil, socket, threading, time

CHROME = os.environ.get('CHROME') or shutil.which('google-chrome') or shutil.which('chromium') or None
ARGS = ['--autoplay-policy=no-user-gesture-required', '--use-gl=swiftshader',
        '--enable-webgl', '--ignore-gpu-blocklist', '--mute-audio']
# console lines that are environment noise, not game bugs
NOISE = ('favicon', 'GPU stall', 'GL Driver Message', 'accounts.google', 'handled ',
         'ERR_ABORTED', 'ERR_FAILED', 'Failed to load resource', 'WebGL: INVALID')


class TestFail(AssertionError):
    pass


def check(cond, msg):
    if not cond:
        raise TestFail(msg)


# ---------------------------------------------------------------- server
class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Server:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        s = socket.socket(); s.bind(('127.0.0.1', 0)); self.port = s.getsockname()[1]; s.close()
        h = functools.partial(_Quiet, directory=self.root)
        self.httpd = http.server.ThreadingHTTPServer(('127.0.0.1', self.port), h)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.port}/index.html'

    def close(self):
        self.httpd.shutdown()


# ---------------------------------------------------------------- page helpers
class Game:
    """One fresh game page. Use: g = await Game.open(ctx, phone=False)."""

    def __init__(self, page, context, phone):
        self.pg, self.context, self.phone = page, context, phone
        self.errs = []

    @classmethod
    async def open(cls, ctx, phone=False, routes=None, init_script=None, touch=True):
        if phone:
            context = await ctx.browser.new_context(viewport={'width': 844, 'height': 390}, has_touch=True,
                                                    is_mobile=True, device_scale_factor=2)
        else:
            context = await ctx.browser.new_context(viewport={'width': 1600, 'height': 900}, has_touch=touch)
        if init_script:
            await context.add_init_script(init_script)
        pg = await context.new_page()
        g = cls(pg, context, phone)
        pg.on('pageerror', lambda e: g.errs.append('pageerror: ' + str(e)))
        pg.on('console', lambda m: m.type == 'error' and g.errs.append('console: ' + m.text))
        for pat, handler in (routes or []):
            await pg.route(pat, handler)
        ctx.current = g
        await pg.goto(ctx.server.url)
        await pg.wait_for_function('typeof READY!=="undefined"', timeout=20000)
        return g

    def real_errors(self):
        return [e for e in self.errs if not any(n in e for n in NOISE)]

    async def js(self, code, arg=None):
        # ';0' style guard: never return a Promise/function by accident
        return await self.pg.evaluate(code, arg) if arg is not None else await self.pg.evaluate(code)

    async def start(self, fullscreen=False):
        """Gate -> start screen -> game. Returns seconds until the game was ready."""
        t0 = time.time()
        await self.js('document.querySelector(%r).click();0' % ('#gateFS' if fullscreen else '#gateNo'))
        await self.pg.wait_for_timeout(400)
        await self.js('document.querySelector("#go").click();0')
        await self.pg.wait_for_function('!!(S&&S.started)', timeout=30000)
        return time.time() - t0

    async def wait_idle(self, timeout=40, skip=True):
        """Skip talking until the garden is calm (no speech, no task animation, no scroll)."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            await self.close_scroll()
            calm = await self.js('!!S&&!S.busy&&!CUR&&!document.querySelector("#overlay").classList.contains("on")')
            if calm:
                await self.js('hideBub();0')  # the bubble lingers a few seconds after talking; tests want a clean view
                await self.pg.wait_for_timeout(400)
                return True
            if skip:
                await self.js('try{skipSpeech()}catch(e){};0')
            await self.pg.wait_for_timeout(300)
        raise TestFail('game never became idle: ' + await self.js('JSON.stringify({busy:S&&S.busy,cur:!!CUR,last:LAST})'))

    async def close_scroll(self):
        await self.js('''(()=>{const o=document.querySelector("#overlay");if(!o.classList.contains("on"))return;
          const sk=document.querySelector("#vskip"),b=document.querySelector("#vbtn");
          if(!sk.classList.contains("hid"))sk.click();if(!b.classList.contains("hid"))b.click()})();0''')

    async def client(self, x, y):
        r = await self.js('(()=>{const r=document.querySelector("#stage").getBoundingClientRect();return [r.left,r.top,SC]})()')
        return r[0] + x * r[2], r[1] + y * r[2]

    async def tap(self, x, y):
        cx, cy = await self.client(x, y)
        if self.phone or (await self.js('navigator.maxTouchPoints>0')):
            await self.pg.touchscreen.tap(cx, cy)
        else:
            await self.pg.mouse.click(cx, cy)

    async def dbl(self, x, y, gap=120):
        cx, cy = await self.client(x, y)
        touch = self.phone or (await self.js('navigator.maxTouchPoints>0'))
        dev = self.pg.touchscreen if touch else self.pg.mouse
        await (dev.tap(cx, cy) if touch else dev.click(cx, cy)); await self.pg.wait_for_timeout(gap)
        await (dev.tap(cx + 3, cy + 2) if touch else dev.click(cx + 3, cy + 2))

    async def drag(self, sel, tx, ty, steps=14):
        el = await self.pg.query_selector(sel)
        check(el is not None, 'drag: missing ' + sel)
        b = await el.bounding_box()
        x, y = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
        ex, ey = await self.client(tx, ty)
        await self.pg.mouse.move(x, y); await self.pg.mouse.down()
        for i in range(1, steps + 1):
            await self.pg.mouse.move(x + (ex - x) * i / steps, y + (ey - y) * i / steps)
            await self.pg.wait_for_timeout(16)
        await self.pg.mouse.up()

    async def stage_rect(self, sel_or_js):
        """Bounding rect of an element in stage coords. Accepts a CSS selector or a JS expression for an element."""
        js_like = sel_or_js.startswith(('(', 'EL', 'document', 'window', '$('))
        expr = sel_or_js if js_like else 'document.querySelector(%r)' % sel_or_js
        return await self.js('''(()=>{const e=%s;if(!e)return null;const r=e.getBoundingClientRect(),s=document.querySelector("#stage").getBoundingClientRect();
           if(!r.width&&!r.height)return null;return {x:(r.left-s.left)/SC,y:(r.top-s.top)/SC,w:r.width/SC,h:r.height/SC}})()''' % expr)

    async def shot(self, path, clip=None):
        kw = {'path': path}
        if clip:
            cx, cy = await self.client(clip[0], clip[1])
            sc = await self.js('SC')
            kw['clip'] = {'x': cx, 'y': cy, 'width': clip[2] * sc, 'height': clip[3] * sc}
        await self.pg.screenshot(**kw)

    async def close(self):
        try:
            await self.context.close()
        except Exception:
            pass


def overlap(a, b, pad=0):
    return not (a['x'] + a['w'] <= b['x'] - pad or b['x'] + b['w'] <= a['x'] - pad or
                a['y'] + a['h'] <= b['y'] - pad or b['y'] + b['h'] <= a['y'] - pad)
