"""Interrupção de restauração/undo entre bancos, fixtures privadas fictícias."""
import os,json,http.server,threading
from pathlib import Path
from functools import partial
from playwright.sync_api import sync_playwright,expect
ROOT=Path(os.environ.get('FIN_TEST_ROOT',Path(__file__).resolve().parents[1]))
BASELINE=os.environ.get('FIN_BASELINE')=='1'
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_address[1]}/index.html'
row={'id':'fake-id','name':'Novo fictício','amount':10,'month':'2026-12','date':'2026-12-03','status':'paid','account':'pj','category':'Teste','receipt':{'name':'novo.png'}}
fixture={'version':4,'items':[row],'bankSeed':[],'receipts':[{'id':'fake-id','name':'novo.png','dataUrl':'data:image/png;base64,bm92bw=='}]}
def start(browser,w):
 ctx=browser.new_context(viewport={'width':w,'height':800})
 pg=ctx.new_page();errors=[];pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('dialog',lambda d:d.accept())
 pg.goto(url,wait_until='load');pg.wait_for_function('idbLoaded && !document.body.inert')
 pg.evaluate("""async()=>{data=[{id:'fake-id',name:'Original fictício',amount:5,month:'2026-12',date:'2026-12-02',status:'paid',account:'pj',category:'Teste',receipt:{name:'antigo.png'}}];await receiptPut({id:'fake-id',name:'antigo.png',blob:new Blob(['antigo'],{type:'image/png'})});save();}""")
 pg.wait_for_function('!idbWriting')
 return ctx,pg,errors
def restore(pg):
 pg.locator('#importFile').set_input_files({'name':'ficticio.json','mimeType':'application/json','buffer':json.dumps(fixture).encode()})
def interrupt(pg,after):
 pg.evaluate("""after=>{const original=persistRestoreState;window.reachedCrash=false;
  persistRestoreState=async(...args)=>{if(after)await original(...args);window.reachedCrash=true;await new Promise(()=>{})}}""",after)
def reload(pg):
 pg.wait_for_function('window.reachedCrash')
 pg.reload(wait_until='load');pg.wait_for_function('idbLoaded && !document.body.inert')
def photo(pg):
 return pg.evaluate("async()=> (await receiptGet('fake-id')).name")
with sync_playwright() as p:
 browser=p.chromium.launch()
 for w in ((360,) if BASELINE else (360,400)):
  for after in ((False,) if BASELINE else (False,True)):
   ctx,pg,errors=start(browser,w)
   interrupt(pg,after);restore(pg);reload(pg)
   assert pg.evaluate('data[0].name')==('Novo fictício' if after else 'Original fictício')
   if BASELINE:
    assert photo(pg)=='novo.png'
    print('BASELINE: interrupção da restauração antes do commit deixou lançamento antigo com foto nova.')
   else:
    assert photo(pg)==('novo.png' if after else 'antigo.png')
    assert pg.evaluate("async()=>!(await dataOp('snapshots','readonly','get','pending-restore-photos'))")
   expect(pg.locator('#undoStrip')).to_be_visible()
   assert not errors,errors
   ctx.close()
   ctx,pg,errors=start(browser,w)
   restore(pg);pg.wait_for_function("!restoreBusy && data[0].name==='Novo fictício'")
   interrupt(pg,after);pg.locator('#undoRestore').click();reload(pg)
   assert pg.evaluate('data[0].name')==('Original fictício' if after else 'Novo fictício')
   if BASELINE:
    assert photo(pg)=='antigo.png'
    print('BASELINE: interrupção do undo antes do commit deixou lançamento novo com foto antiga.')
   else:
    assert photo(pg)==('antigo.png' if after else 'novo.png')
    assert pg.evaluate("async()=>!(await dataOp('snapshots','readonly','get','pending-restore-photos'))")
    if after:expect(pg.locator('#undoStrip')).not_to_be_visible()
    else:
     expect(pg.locator('#undoStrip')).to_be_visible()
     pg.locator('#undoRestore').click();pg.wait_for_function("!restoreBusy && data[0].name==='Original fictício'")
     assert photo(pg)=='antigo.png'
   assert not errors,errors
   ctx.close()
  if not BASELINE:print(f'OK {w}px: interrupção restauração/undo antes/depois do commit reconciliada na reabertura.')
 browser.close()
server.shutdown()
