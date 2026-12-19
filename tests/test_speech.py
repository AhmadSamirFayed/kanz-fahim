"""Talking: skip, double-tap skip, bubble controls, text toggle, sound ducking."""
from harness import Game, check

EMPTY = (700, 760)  # grass, nothing interactive here


async def _talking(g):
    for _ in range(40):
        if await g.js('!!CUR'):
            return await g.js('LAST')
        await g.pg.wait_for_timeout(200)
    raise AssertionError('nobody is talking')


async def double_tap_skips(ctx):
    g = await Game.open(ctx); await g.start()
    first = await _talking(g)
    await g.dbl(*EMPTY); await g.pg.wait_for_timeout(250)
    now = await g.js('[!!CUR,LAST]')
    check((not now[0]) or now[1] != first, f'double tap did not skip {first}')


async def single_tap_does_not_skip(ctx):
    g = await Game.open(ctx); await g.start()
    first = await _talking(g)
    await g.tap(*EMPTY); await g.pg.wait_for_timeout(300)
    check(await g.js('!!CUR&&LAST===%r' % first), 'a single tap on the grass interrupted the talk (only double tap / skip button should)')


async def bubble_buttons_work(ctx):
    g = await Game.open(ctx); await g.start()
    first = await _talking(g)
    await g.js('document.querySelector("#bx").dispatchEvent(new PointerEvent("pointerdown",{bubbles:true}));0')
    await g.pg.wait_for_timeout(300)
    check(await g.js('TXTOFF&&!!CUR'), '✕ must hide the text while the voice continues')
    check(await g.js('getComputedStyle(document.querySelector("#mini")).display!=="none"'), 'small bar not shown after ✕')
    await g.js('document.querySelector("#mshow").dispatchEvent(new PointerEvent("pointerdown",{bubbles:true}));0')
    await g.pg.wait_for_timeout(200)
    check(await g.js('!TXTOFF'), 'text could not be shown again')
    cur = await g.js('LAST')
    await g.js('document.querySelector("#skip").dispatchEvent(new PointerEvent("pointerdown",{bubbles:true}));0')
    await g.pg.wait_for_timeout(250)
    check(await g.js('!CUR||LAST!==%r' % cur), 'skip button did not skip')


async def bubble_body_lets_taps_through(ctx):
    g = await Game.open(ctx); await g.start()
    await _talking(g)
    check(await g.js('getComputedStyle(document.querySelector("#bub")).pointerEvents') == 'none', 'the bubble body catches taps (only its buttons may)')


async def grandpa_double_tap(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.js('hideBub();window.__v=verse("حديث","G01","البخاري");0')
    for _ in range(40):
        if await g.js('!document.querySelector("#vskip").classList.contains("hid")'):
            break
        await g.pg.wait_for_timeout(200)
    await g.pg.wait_for_timeout(400)
    check(await g.js('!!CUR'), 'grandpa is not reading')
    await g.dbl(800, 450); await g.pg.wait_for_timeout(300)
    check(await g.js('!CUR'), 'double tap did not stop grandpa')
    check(await g.js('!document.querySelector("#vbtn").classList.contains("hid")'), 'close button not shown after skipping grandpa')


async def ducking(ctx):
    g = await Game.open(ctx); await g.start()
    await _talking(g); await g.pg.wait_for_timeout(500)
    bg_talk = await g.js('BUS.bg.gain.value')
    await g.wait_idle(); await g.pg.wait_for_timeout(1500)
    bg_quiet = await g.js('BUS.bg.gain.value')
    check(bg_talk < bg_quiet * 0.7, f'background not lowered while Zico talks ({bg_talk:.2f} vs {bg_quiet:.2f})')


async def skip_stops_voice(ctx):
    g = await Game.open(ctx); await g.start()
    await _talking(g)
    await g.js('skipSpeech();0'); await g.pg.wait_for_timeout(150)
    check(await g.js('!(window.speechSynthesis&&speechSynthesis.speaking)'), 'speech synthesis still speaking after skip')


TESTS = [('speech_double_tap_skips', double_tap_skips), ('speech_single_tap_keeps_talking', single_tap_does_not_skip),
         ('speech_bubble_buttons', bubble_buttons_work), ('speech_bubble_lets_taps_through', bubble_body_lets_taps_through),
         ('speech_grandpa_double_tap', grandpa_double_tap), ('sound_ducking_while_talking', ducking),
         ('speech_skip_stops_voice', skip_stops_voice)]
