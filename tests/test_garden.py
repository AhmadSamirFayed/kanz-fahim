"""The garden story: the three tasks, hints, rewards, scroll, end screen."""
import json
from harness import Game, check


async def _scroll_never_blank(g, tries=60):
    gaps = 0
    for _ in range(tries):
        v = await g.js('[document.querySelector("#overlay").classList.contains("on"),getComputedStyle(document.querySelector("#vunroll")).display!="none",document.querySelector("#vcard").classList.contains("on")]')
        if v[0] and not v[1] and not v[2]:
            gaps += 1
        if v[0] and v[2]:
            return gaps
        await g.pg.wait_for_timeout(50)
    return gaps


async def full_garden(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    s0 = json.loads(await g.js('JSON.stringify(PTS)'))
    # 1) ladder -> cat
    await g.drag('img.prop[data-k=ladder]', 460, 400); await g.pg.wait_for_timeout(1000)
    gaps = await _scroll_never_blank(g)
    check(gaps == 0, f'scroll had {gaps} blank frames while opening')
    await g.wait_idle(60)
    check(await g.js('S.cat'), 'cat task not done after placing the ladder')
    await g.pg.wait_for_function('document.querySelectorAll(".task.done").length===1', timeout=6000)
    await g.pg.wait_for_function('PTS.s>%d&&PTS.c>%d' % (s0['s'], s0['c']), timeout=8000)
    s1 = json.loads(await g.js('JSON.stringify(PTS)'))
    check(s1['s'] > s0['s'] and s1['c'] > s0['c'], 'no stars/coins for the cat')
    # 2) nozzle -> plant, then turn water off
    await g.drag('img.prop[data-k=nozzle]', 1050, 700); await g.pg.wait_for_timeout(800)
    for _ in range(150):
        await g.close_scroll()
        if await g.js("getComputedStyle(document.querySelector('#tapbtn')).display!='none'"):
            break
        await g.pg.wait_for_timeout(300)
    check(await g.js("getComputedStyle(document.querySelector('#tapbtn')).display!='none'"), 'tap (turn water off) button never appeared after watering')
    r = await g.stage_rect('#tapbtn'); await g.tap(r['x'] + r['w'] / 2, r['y'] + r['h'] / 2)
    await g.pg.wait_for_timeout(500)
    check(await g.js('!S.waterOn'), 'tapping "اقفل الحنفية" did not turn the water off')
    await g.wait_idle(60)
    await g.pg.wait_for_function('document.querySelectorAll(".task.done").length===2', timeout=6000)
    # 3) wrench -> pipe
    await g.drag('img.prop[data-k=wrench]', 945, 500); await g.pg.wait_for_timeout(700)
    duck = await g.js('[BUS.bg.gain.value,BUS.fx.gain.value]')
    check(duck[0] < 0.5, f'background not lowered during the repair ({duck[0]:.2f})')
    for _ in range(300):
        await g.close_scroll()
        if await g.js('document.querySelector("#end").classList.contains("on")'):
            break
        await g.pg.wait_for_timeout(300)
    check(await g.js('document.querySelector("#end").classList.contains("on")'), 'garden end screen never appeared')
    await g.pg.wait_for_timeout(1200)
    done = await g.js('[S.cat,S.plant,S.pipe,document.querySelectorAll(".task.done").length]')
    check(done == [True, True, True, 3], f'not all tasks done at the end screen: {done}')
    check(await g.js('EL.pipeFix&&getComputedStyle(EL.pipeFix).opacity>0.9'), 'fixed pipe not shown')
    await g.shot(ctx.report + '/LOOK_garden_end.png')


async def hints(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.tap(950, 505); await g.pg.wait_for_timeout(400)
    check(await g.js('LAST') == 'Z13', 'tapping the dripping pipe should give the pipe hint (Z13)')
    await g.wait_idle()
    await g.tap(1000, 750); await g.pg.wait_for_timeout(400)
    check(await g.js('LAST') == 'Z08', 'tapping the dry plants should give the plant hint (Z08)')
    await g.wait_idle()
    await g.tap(1310, 828); await g.pg.wait_for_timeout(500)
    check(await g.js('!!CUR'), 'lantern help said nothing')


async def busy_tap_gets_feedback(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.js('S.busy=true;window.__ng=0;const _n=nudge;nudge=function(e){__ng++;return _n(e)};0')
    r0 = await g.stage_rect('document.querySelector("img.prop[data-k=wrench]")')
    await g.drag('img.prop[data-k=wrench]', 945, 500)
    anims = await g.js('document.querySelector("img.prop[data-k=wrench]").getAnimations().length')
    r1 = await g.stage_rect('document.querySelector("img.prop[data-k=wrench]")')
    check(abs(r1['x'] - r0['x']) < 5, 'a task prop moved while another task was finishing')
    check(await g.js('__ng') >= 1, 'no "wait a second" feedback (wiggle + sound) when a task prop is touched during another task')
    await g.js('S.busy=false;0')


async def touch_drag_on_phone(ctx):
    g = await Game.open(ctx, phone=True); await g.start(); await g.wait_idle()
    cdp = await g.context.new_cdp_session(g.pg)
    b = await (await g.pg.query_selector('img.prop[data-k=ladder]')).bounding_box()
    x0, y0 = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
    x1, y1 = await g.client(460, 400)
    await cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x0, 'y': y0}]})
    for i in range(1, 15):
        await cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x0 + (x1 - x0) * i / 14, 'y': y0 + (y1 - y0) * i / 14}]})
        await g.pg.wait_for_timeout(20)
    await cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    await g.pg.wait_for_timeout(1200)
    check(await g.js('S.busy||S.cat'), 'touch drag of the ladder did not start the cat rescue on a phone')


TESTS = [('garden_full_story', full_garden, {'slow': True, 'timeout': 300}), ('garden_hints', hints),
         ('garden_busy_tap_feedback', busy_tap_gets_feedback), ('garden_touch_drag_phone', touch_drag_on_phone)]
