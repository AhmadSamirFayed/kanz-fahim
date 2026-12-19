"""Start-up: first screen, start, everything loaded, rendering healthy."""
import json, os
from harness import Game, check

COUNT_GL = """(()=>{const o=HTMLCanvasElement.prototype.getContext;window.__gl=0;
 HTMLCanvasElement.prototype.getContext=function(t,...a){if(/webgl/.test(t))window.__gl++;return o.call(this,t,...a)}})();"""


async def gate_and_start(ctx):
    g = await Game.open(ctx)
    check(await g.js('getComputedStyle(document.querySelector("#gate")).display!=="none"'), 'first screen (gate) not shown')
    check(await g.js('(()=>{const i=document.querySelector("#gate img");return !!i&&i.complete&&i.naturalWidth>0})()'), 'game logo on the first screen did not load')
    for b in ('#gateFS', '#gateNo'):
        check(await g.js('!!document.querySelector(%r)' % b), 'missing button ' + b)
    secs = await g.start()
    check(secs < 25, f'game took {secs:.1f}s to start')
    if secs > 10:
        ctx.warn(f'start took {secs:.1f}s on the test machine')
    await g.pg.wait_for_timeout(1500)
    check(await g.js('!!CUR'), 'Zico does not start talking after "يلا نبدأ"')
    check(await g.js('$("#bub").classList.contains("on")'), 'speech bubble not shown with the first line')


async def everything_loaded(ctx):
    g = await Game.open(ctx)
    await g.start(); await g.pg.wait_for_timeout(1500)
    st = json.loads(await g.js('''JSON.stringify({imgs:[...document.images].filter(i=>i.isConnected&&getComputedStyle(i).display!=="none"&&!(i.complete&&i.naturalWidth>0)).map(i=>i.src),
      zico:Z.ok,clips:Object.entries(CLIPS).filter(([k,c])=>!c.ok).map(([k])=>k),toys:Object.entries(TOYC).filter(([k,c])=>!c.ok).map(([k])=>k),
      bf:BF.filter(b=>!b.cl.ok).length,bufs:Object.entries(BUF).filter(([k,b])=>!b).map(([k])=>k),vox:Object.keys(VOX).filter(k=>VOX[k]).length,unroll:!!UNROLL})'''))
    ids = json.load(open(os.path.join(ctx.build, 'voice', 'voices.json')))
    check(not st['imgs'], 'images not loaded: ' + ', '.join(st['imgs'][:5]))
    check(st['zico'], 'Zico videos did not load')
    check(not st['clips'] and not st['toys'] and not st['bf'], f"videos not loaded: {st['clips']} {st['toys']} butterflies:{st['bf']}")
    check(not st['bufs'], 'sounds not loaded: ' + ', '.join(st['bufs']))
    check(st['vox'] == len(ids), f"voices loaded {st['vox']} of {len(ids)}")
    check(st['unroll'], 'scroll-opening video not ready')


async def single_webgl_context(ctx):
    g = await Game.open(ctx, init_script=COUNT_GL)
    await g.start(); await g.wait_idle()
    await g.tap(1010, 400); await g.tap(1195, 450); await g.pg.wait_for_timeout(3000)
    n = await g.js('window.__gl')
    check(n == 1, f'{n} WebGL contexts were opened (must be exactly 1)')
    check(not await g.js('GLR.gl.isContextLost()'), 'the shared WebGL context was lost')


async def no_blank_or_white_boxes(ctx):
    g = await Game.open(ctx)
    await g.start(); await g.wait_idle()
    res = json.loads(await g.js('''JSON.stringify([...document.querySelectorAll("canvas")].filter(c=>c.isConnected&&c.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})&&c.id!=="fx"&&c.width).map(c=>{
       let ink=0,white=0,n=0;try{const d=c.getContext("2d").getImageData(0,0,c.width,c.height).data;for(let i=3;i<d.length;i+=4*5){n++;if(d[i]>10){ink++;if(d[i-1]>245&&d[i-2]>245&&d[i-3]>245)white++}}}catch(e){return [c.id||c.className,-1,0]}
       return [c.id||c.className+":"+c.style.left,ink/n,ink?white/ink:0]}))'''))
    for name, ink, white in res:
        check(ink >= 0, f'{name}: canvas is not a 2D canvas (each clip must copy from the shared renderer)')
        check(ink > 0.01, f'{name}: visible canvas is empty (blank box)')
        check(white < 0.35, f'{name}: canvas is mostly white ({white:.0%}) — looks like a white box')


async def scale_fits_phone(ctx):
    g = await Game.open(ctx, phone=True)
    r = await g.js('(()=>{const r=document.querySelector("#stage").getBoundingClientRect();return [r.left,r.top,r.right,r.bottom,innerWidth,innerHeight]})()')
    check(r[0] >= -1 and r[1] >= -1 and r[2] <= r[4] + 1 and r[3] <= r[5] + 1, 'stage does not fit the phone screen: %s' % r)
    await g.start(); await g.wait_idle()
    check(await g.js('(()=>{const e=new MouseEvent("contextmenu",{bubbles:true,cancelable:true});document.querySelector("#stage").dispatchEvent(e);return e.defaultPrevented})()'),
          'long-press menu is not blocked on the phone')
    check(await g.js('getComputedStyle(document.querySelector("#stage img")).webkitTouchCallout||"none"') == 'none', 'image long-press callout not blocked')


TESTS = [('boot_gate_and_start', gate_and_start), ('boot_everything_loaded', everything_loaded),
         ('render_single_webgl_context', single_webgl_context), ('render_no_blank_or_white_boxes', no_blank_or_white_boxes),
         ('mobile_fits_and_protected', scale_fits_phone)]
