"""Stability: bad network, coming back from the background, long play, many replays."""
import json
from harness import Game, check


async def broken_and_flaky_files(ctx):
    n = {'img': 0}

    async def flaky(route):
        n['img'] += 1
        await (route.abort() if n['img'] <= 2 else route.continue_())

    routes = [('**/vid/win_close.mp4', lambda r: r.abort()), ('**/vid/bfly_blue.mp4', lambda r: r.abort()),
              ('**/img/football.webp*', flaky)]
    g = await Game.open(ctx, routes=routes)
    secs = await g.start()
    check(secs < 40, f'a broken file delayed the start by {secs:.0f}s')
    await g.wait_idle()
    check(await g.js('EL.ball.complete&&EL.ball.naturalWidth>0'), 'image did not recover after failed downloads (retry)')
    await g.tap(1010, 400); await g.pg.wait_for_function('!TOYS_ON.winBusy', timeout=8000)
    check(await g.js('TOYS_ON.win===false&&EL.winClosed.style.display==="block"'), 'window must still close (still image) when its video is missing')
    g.errs.clear()  # aborted requests are expected here


async def resume_after_background(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.js('BF.forEach(b=>b.cl.vd.pause());Z.cur&&Z.cur.pause();document.dispatchEvent(new Event("visibilitychange"));0')
    await g.pg.wait_for_timeout(500)
    check(await g.js('BF.every(b=>!b.cl.ok||!b.cl.vd.paused)'), 'butterflies stay frozen after coming back to the game')
    check(await g.js('!Z.cur||!Z.cur.loop||!Z.cur.paused'), 'Zico stays frozen after coming back')


async def clip_paused_from_outside_never_hangs(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.tap(1195, 450); await g.pg.wait_for_timeout(250)
    await g.js('TOYC.doorC.vd.pause();0')  # e.g. warm-up code or the OS pausing media
    await g.pg.wait_for_function('!TOYS_ON.doorBusy', timeout=5000)
    check(await g.js('TOYS_ON.door===false'), 'door stuck after its video was paused from outside')
    await g.tap(1195, 450); await g.pg.wait_for_function('!TOYS_ON.doorBusy', timeout=5000)
    check(await g.js('TOYS_ON.door===true'), 'door no longer responds after an outside pause')


async def many_replays_stay_healthy(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    for r in range(5):
        await g.js('hideBub();0')
        await g.tap(1010, 400); await g.tap(1195, 450)
        await g.pg.wait_for_function('!TOYS_ON.winBusy&&!TOYS_ON.doorBusy', timeout=10000)
        await g.js('reset();0'); await g.pg.wait_for_timeout(2500)
    st = json.loads(await g.js('''JSON.stringify({lost:GLR.lost||GLR.gl.isContextLost(),clips:ALLCLIPS.size,
        blank:[...document.querySelectorAll("canvas.vclip")].filter(c=>getComputedStyle(c).display!=="none"&&getComputedStyle(c).visibility!=="hidden").filter(c=>{const d=c.getContext("2d").getImageData(0,0,c.width,c.height).data;for(let i=3;i<d.length;i+=40)if(d[i]>10)return false;return true}).length})'''))
    check(not st['lost'], 'WebGL context lost after replays')
    check(st['clips'] <= 12, f"clips pile up after replays ({st['clips']}) — old ones are not released")
    check(st['blank'] == 0, f"{st['blank']} visible video boxes are blank after replays")


async def no_errors_long_idle(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.pg.wait_for_timeout(20000)  # idle reminders, meows, butterflies, ambience
    check(await g.js('!!S&&!S.busy'), 'game state broke while idle')


TESTS = [('robust_broken_and_flaky_files', broken_and_flaky_files), ('robust_resume_after_background', resume_after_background),
         ('robust_clip_outside_pause', clip_paused_from_outside_never_hangs),
         ('robust_many_replays', many_replays_stay_healthy, {'slow': True}), ('robust_long_idle', no_errors_long_idle, {'slow': True})]
