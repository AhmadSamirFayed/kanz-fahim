"""Things the child plays with (window, door, ball, butterflies) + where every tap area sits."""
import json, os
from PIL import Image, ImageChops, ImageStat
from harness import Game, check, overlap

WIN, DOOR, BALL = (1010, 400), (1195, 450), None


async def _state(g):
    return json.loads(await g.js('JSON.stringify(TOYS_ON)'))


async def _wait_toys_free(g, t=8000):
    await g.pg.wait_for_function('!TOYS_ON.winBusy&&!TOYS_ON.doorBusy', timeout=t)


async def tap_areas_never_collide(ctx):
    g = await Game.open(ctx); await g.start()
    await g.pg.wait_for_function('$("#bub").classList.contains("on")', timeout=20000)
    await g.pg.wait_for_timeout(700)  # bubble pop animation done
    R = {}
    for k in ('win', 'door'):
        R['toy:' + k] = await g.stage_rect(f'EL.{k}Hit')
    for k in ('pipeHit', 'plantHit', 'catHit', 'ball'):
        R['task:' + k] = await g.stage_rect('EL.' + k)
    for k in ('ladder', 'nozzle', 'wrench'):
        R['prop:' + k] = await g.stage_rect(f'document.querySelector("img.prop[data-k={k}]")')
        z = await g.js(f'P.{k}.zone'); R['zone:' + k] = {'x': z['x'], 'y': z['y'], 'w': z['w'], 'h': z['h']}
    for s in ('#help', '#zico', '#hud', '#sound'):
        R['ui:' + s] = await g.stage_rect(s)
    btn = {s: await g.stage_rect(s) for s in ('#bx', '#rep', '#skip')}
    R = {k: v for k, v in R.items() if v}
    bad = []
    toys = [k for k in R if k.startswith('toy:')]
    for t in toys:
        for k, r in R.items():
            # drop zones may overlap: dragging uses pointer capture + coordinates (covered by toys_drop_in_overlap_area)
            if k != t and not k.startswith(('toy:', 'zone:')) and overlap(R[t], r):
                bad.append(f'{t} overlaps {k}')
    for s, b in btn.items():
        check(b, f'bubble button {s} not found')
        for k, r in R.items():
            if (k.startswith('toy:') or k.startswith('task:') or k.startswith('prop:') or k == 'ui:#help') and overlap(b, r):
                bad.append(f'bubble button {s} sits on {k}')
    check(not bad, '; '.join(bad))


async def window_and_door_toggle(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    calls = await g.js('window.__snd=[];const o=playBuf;playBuf=function(b,o2){__snd.push(Object.keys(BUF).find(k=>BUF[k]===b));return o(b,o2)};0')
    for k, xy in (('win', WIN), ('door', DOOR)):
        check((await _state(g))[k] is True, f'{k} should start open')
        await g.tap(*xy); await g.pg.wait_for_timeout(200)
        check(await g.js(f'TOYS_ON.{k}Busy'), f'{k} did not react to a tap')
        await _wait_toys_free(g)
        st = await _state(g)
        check(st[k] is False and await g.js(f'EL.{k}Closed.style.display') == 'block', f'{k} not closed after tap')
        await g.tap(*xy); await _wait_toys_free(g); await g.pg.wait_for_timeout(100)
        st = await _state(g)
        check(st[k] is True and await g.js(f'EL.{k}Closed.style.display') == 'none', f'{k} not open after 2nd tap')
    snd = await g.js('__snd')
    for s in ('winClose', 'winOpen', 'doorClose', 'doorOpen'):
        check(s in snd, 'sound not played: ' + s)


async def toys_work_while_talking_and_at_start(ctx):
    g = await Game.open(ctx)
    await g.js('document.querySelector("#gateNo").click();0'); await g.pg.wait_for_timeout(300)
    await g.js('document.querySelector("#go").click();0'); await g.pg.wait_for_timeout(150)
    await g.tap(*DOOR)  # the exact moment the game warms up its videos
    await g.pg.wait_for_function('!!(S&&S.started)', timeout=30000)
    await _wait_toys_free(g, 10000)
    check((await _state(g))['door'] is False, 'door tap at game start was lost')
    for _ in range(30):
        if await g.js('!!CUR'):
            break
        await g.pg.wait_for_timeout(200)
    check(await g.js('!!CUR'), 'expected Zico to be talking')
    await g.tap(*DOOR); await g.tap(*WIN); await g.pg.wait_for_timeout(200)
    check(await g.js('TOYS_ON.doorBusy&&TOYS_ON.winBusy'), 'window/door ignored taps while Zico talks')
    await _wait_toys_free(g)
    st = await _state(g)
    check(st['door'] is True and st['win'] is False, f'unexpected state after taps while talking: {st}')


async def tap_during_motion_is_kept(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.tap(*DOOR); await g.pg.wait_for_timeout(250); await g.tap(*DOOR)  # second tap while moving
    await _wait_toys_free(g); await g.pg.wait_for_timeout(300); await _wait_toys_free(g)
    check((await _state(g))['door'] is True, 'tap during motion was not carried out afterwards (should end open again)')
    await g.tap(*WIN); await g.pg.wait_for_timeout(250); await g.tap(*WIN); await g.pg.wait_for_timeout(100); await g.tap(*WIN)
    await _wait_toys_free(g); await g.pg.wait_for_timeout(300); await _wait_toys_free(g)
    check((await _state(g))['win'] is False, 'odd number of taps must leave the window closed')


async def toys_work_while_task_busy(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.js('S.busy=true;0')
    await g.tap(*DOOR); await g.pg.wait_for_timeout(200)
    check(await g.js('TOYS_ON.doorBusy'), 'door ignored a tap while a task animation runs')
    await g.js('S.busy=false;0'); await _wait_toys_free(g)


async def window_clean_after_pipe_fix(ctx):
    """The fixed-pipe patch sits right under the window: closing/opening the window
    after the repair must look exactly like before the repair (no ghost shutter)."""
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    box = (900, 340, 230, 145)  # window + the strip above the pipe
    await g.tap(*WIN); await _wait_toys_free(g); await g.pg.wait_for_timeout(300)
    a = os.path.join(ctx.report, '_win_closed_before.png'); await g.shot(a, box)
    await g.tap(*WIN); await _wait_toys_free(g)
    await g.js('EL.pipeFix.getAnimations().forEach(x=>x.cancel());EL.pipeFix.style.opacity=1;0')
    await g.tap(*WIN); await _wait_toys_free(g); await g.pg.wait_for_timeout(300)
    b = os.path.join(ctx.report, '_win_closed_after.png'); await g.shot(b, box)
    A, B = Image.open(a).convert('RGB'), Image.open(b).convert('RGB')
    w, h = A.size
    top = (0, 0, w, int(h * 0.88))  # above the pipe line (the pipe itself is allowed to change: it got fixed)
    d = ImageStat.Stat(ImageChops.difference(A.crop(top), B.crop(top))).mean
    check(max(d) < 6, f'window looks different after the pipe repair (diff {max(d):.1f}) — ghost shutter?')
    # a frame-by-frame sheet of opening for a human look
    await g.tap(*WIN); frames = []
    for i in range(6):
        p = os.path.join(ctx.report, f'_open{i}.png'); await g.shot(p, box); frames.append(Image.open(p)); await g.pg.wait_for_timeout(250)
    sheet = Image.new('RGB', (frames[0].width * 6, frames[0].height))
    for i, f in enumerate(frames):
        sheet.paste(f, (i * f.width, 0))
    sheet.save(os.path.join(ctx.report, 'LOOK_window_opening_after_pipe_fix.png'))
    for f in os.listdir(ctx.report):
        if f.startswith('_'):
            os.remove(os.path.join(ctx.report, f))


async def ball_and_butterflies(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    r = await g.stage_rect('EL.ball'); x0 = r['x']
    await g.tap(r['x'] + r['w'] / 2, r['y'] + r['h'] / 2); await g.pg.wait_for_timeout(1500)
    r2 = await g.stage_rect('EL.ball')
    check(abs(r2['x'] - x0) > 60, 'ball did not move when tapped')
    await g.pg.wait_for_timeout(600)
    check(await g.js('TOYS_ON.ballJoke'), 'Zico ball joke did not trigger the first time')
    await g.wait_idle()
    for i in range(2):
        pos = await g.js(f'[parseFloat(BF[{i}].d.style.left)+38,parseFloat(BF[{i}].d.style.top)+30]')
        await g.tap(*pos); await g.pg.wait_for_timeout(150)
        check(await g.js(f'BF[{i}].tx!=null'), f'butterfly {i} did not react to a tap')


async def drops_on_toy_area_do_not_toggle(ctx):
    """The wrench zone reaches under the window and the plant zone under the door:
    dropping there must do the task and must NOT open/close the window or door."""
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.drag('img.prop[data-k=wrench]', 960, 452); await g.pg.wait_for_timeout(500)
    check(await g.js('S.busy||S.pipe'), 'dropping the wrench at the bottom of the window did not start the repair')
    check(await g.js('TOYS_ON.win===true&&!TOYS_ON.winBusy'), 'dropping the wrench toggled the window')
    await g.wait_idle(60)
    await g.drag('img.prop[data-k=nozzle]', 1196, 560); await g.pg.wait_for_timeout(500)
    check(await g.js('S.busy||S.waterOn||S.plant'), 'dropping the hose at the bottom of the door did not water the plant')
    check(await g.js('TOYS_ON.door===true&&!TOYS_ON.doorBusy'), 'dropping the hose toggled the door')


TESTS = [('toys_drop_in_overlap_area', drops_on_toy_area_do_not_toggle), ('toys_tap_areas_never_collide', tap_areas_never_collide), ('toys_window_door_toggle', window_and_door_toggle),
         ('toys_respond_while_talking_and_at_start', toys_work_while_talking_and_at_start),
         ('toys_tap_during_motion_kept', tap_during_motion_is_kept), ('toys_respond_while_task_busy', toys_work_while_task_busy),
         ('toys_window_clean_after_pipe_fix', window_clean_after_pipe_fix), ('toys_ball_and_butterflies', ball_and_butterflies)]
