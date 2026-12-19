"""XO, the quiz (with navigation and review) and the final celebration."""
from harness import Game, check


async def _pd(g, js_el):
    await g.js(f'{js_el}.dispatchEvent(new PointerEvent("pointerdown",{{bubbles:true}}));0')


async def xo_game(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.js('skipSpeech();hideBub();startXO();0'); await g.pg.wait_for_timeout(600)
    check(await g.js('document.querySelector("#xo").classList.contains("on")'), 'XO board not shown')
    for _ in range(25):
        if await g.js('XO.over'):
            break
        if await g.js('XO.turn===1&&!XO.over'):
            i = await g.js('XO.b.findIndex(v=>!v)')
            await _pd(g, f'document.querySelectorAll("#board .cell")[{i}]')
        await g.pg.wait_for_timeout(900)
        await g.js('try{skipSpeech()}catch(e){};0')
    check(await g.js('XO.over'), 'XO game never finished')
    await g.pg.wait_for_function('document.querySelector("#xoCtl").classList.contains("on")', timeout=20000)
    check(await g.js('XO.best>=1&&XO.played>=1'), 'XO result not recorded')


async def quiz_navigation(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.js('skipSpeech();startQuiz();0'); await g.pg.wait_for_timeout(800)
    await g.js('skipSpeech();0'); await g.pg.wait_for_timeout(1500)
    check(await g.js('document.querySelectorAll("#qopts .opt").length') >= 2, 'quiz options not shown')
    check(await g.js('!document.querySelector("#bub").classList.contains("on")'), 'speech bubble covers the question card')
    ok = await g.js('QZ[QS.i].ok'); await _pd(g, f'document.querySelectorAll("#qopts .opt")[{ok}]'); await g.pg.wait_for_timeout(1500)
    await _pd(g, 'document.querySelectorAll("#qprog .qn")[2]'); await g.pg.wait_for_timeout(1200)
    check(await g.js('QS.i') == 2, 'jumping to question 3 from the progress bar failed')
    ok = await g.js('QZ[QS.i].ok'); wrong = [k for k in range(3) if k != ok]
    await _pd(g, f'document.querySelectorAll("#qopts .opt")[{wrong[0]}]'); await g.pg.wait_for_timeout(900)
    await _pd(g, f'document.querySelectorAll("#qopts .opt")[{ok}]'); await g.pg.wait_for_timeout(1500)
    await _pd(g, 'document.querySelectorAll("#qprog .qn")[0]'); await g.pg.wait_for_timeout(800)
    check(await g.js('QS.i') == 0 and await g.pg.is_visible('#qdone'), 'answered question 1 not shown in review mode')
    for _ in range(12):
        if await g.js('document.querySelector("#final").classList.contains("on")'):
            break
        await g.close_scroll(); await g.js('try{skipSpeech()}catch(e){};0')
        if await g.js('!QS.res[QS.i]&&document.querySelectorAll("#qopts .opt").length>0'):
            ok = await g.js('QZ[QS.i].ok'); await _pd(g, f'document.querySelectorAll("#qopts .opt")[{ok}]')
        await g.pg.wait_for_timeout(1500); await g.close_scroll()
        if await g.pg.is_visible('#qCtl.on'):
            await g.js('document.querySelector("#qNext").click();0')
        await g.pg.wait_for_timeout(600)
    check(await g.js('QS.res.every(r=>r)'), 'not all questions could be answered')
    check(await g.js('QS.first') == 4, f"first-try count should be 4 (one question answered wrong first), got {await g.js('QS.first')}")


async def final_celebration(ctx):
    g = await Game.open(ctx); await g.start(); await g.wait_idle()
    await g.js("skipSpeech();S.gardenStars=3;XO.best=3;QS.first=5;QS.res=QZ.map(()=>'ok');finalScreen();0")
    for _ in range(60):
        await g.close_scroll(); await g.js('try{skipSpeech()}catch(e){};0')
        if await g.js('document.querySelector("#final").classList.contains("on")&&document.querySelectorAll("#ftab tr .sx").length>0'):
            break
        await g.pg.wait_for_timeout(300)
    check(await g.js('document.querySelector("#final").classList.contains("on")'), 'final screen not shown')
    for _ in range(80):
        await g.close_scroll()
        if (await g.js('document.querySelector("#ftot").textContent')).strip() == '9':
            break
        await g.pg.wait_for_timeout(300)
    tot = await g.js('document.querySelector("#ftot").textContent')
    check(tot.strip() == '9', f'final total should count up to 9 stars, shows "{tot}"')
    await g.shot(ctx.report + '/LOOK_final.png')


TESTS = [('xo_plays_to_the_end', xo_game), ('quiz_navigation_and_review', quiz_navigation, {'timeout': 200}),
         ('final_celebration', final_celebration)]
