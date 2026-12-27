"""Restauração/undo em contexto novo, com registros e fotos inteiramente fictícios."""
from playwright.sync_api import sync_playwright,expect
from pathlib import Path
from functools import partial
import http.server,threading,json
ROOT=Path(__file__).resolve().parents[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_address[1]}/index.html'
record={'id':'fake-id','name':'Novo fictício','amount':10,'month':'2026-12','date':'2026-12-03','status':'paid','account':'pj','category':'Teste','receipt':{'name':'novo.png'}}
fixture={'version':3,'items':[record],'receipts':[{'id':'fake-id','name':'novo.png','dataUrl':'data:image/png;base64,bm92bw=='}]}
with sync_playwright() as p:
 browser=p.chromium.launch()
 for width in (360,400):
  ctx=browser.new_context(viewport={'width':width,'height':800})
  pg=ctx.new_page();errors=[];dialogs=[];pg.on('pageerror',lambda e:errors.append(str(e)));pg.on('dialog',lambda d:(dialogs.append(d.message),d.accept()))
  pg.goto(url,wait_until='load');pg.wait_for_function('idbLoaded')
  pg.evaluate("""async()=>{data=[{id:'fake-id',name:'Original fictício',amount:5,month:'2026-12',date:'2026-12-02',status:'paid',account:'pj',category:'Teste',receipt:{name:'antigo.png'}}];bankSeed=[{txid:'fake-bank',date:'2026-12-02',account:'pj',description:'Banco fictício',amount:12,category:'Teste'}];await receiptPut({id:'fake-id',name:'antigo.png',blob:new Blob(['antigo'],{type:'image/png'})});save();}""")
  pg.wait_for_function('!idbWriting')
  pg.reload(wait_until='load');pg.wait_for_function('idbLoaded')
  pg.locator('#importFile').set_input_files({'name':'sintetico.json','mimeType':'application/json','buffer':json.dumps(fixture).encode()})
  pg.wait_for_function("!restoreBusy && data[0].name==='Novo fictício'")
  assert pg.evaluate('bankSeed.length')==0
  assert pg.evaluate("async()=>{let r=await receiptGet('fake-id');return await r.blob.text()}")=='novo'
  assert any('extrato bancário' in d for d in dialogs)
  pg.reload(wait_until='load');pg.wait_for_function('idbLoaded')
  expect(pg.locator('#undoStrip')).to_be_visible()
  pg.locator('#undoRestore').click();pg.wait_for_function("!restoreBusy && data[0].name==='Original fictício'")
  assert pg.evaluate('bankSeed[0].txid')=='fake-bank'
  assert pg.evaluate("async()=>{let r=await receiptGet('fake-id');return await r.blob.text()}")=='antigo'
  pg.reload(wait_until='load');pg.wait_for_function('idbLoaded')
  assert pg.evaluate('data[0].name')=='Original fictício'
  expect(pg.locator('#undoStrip')).not_to_be_visible()
  # Falha deliberada de gravação do estado em fixture: a foto antiga volta, snapshot fica.
  pg.evaluate("""()=>{const original=dataOp;dataOp=async(...args)=>{if(args[0]==='kv'&&args[2]==='put')throw Error('falha sintética');return original(...args)}}""")
  pg.locator('#importFile').set_input_files({'name':'sintetico.json','mimeType':'application/json','buffer':json.dumps(fixture).encode()})
  pg.wait_for_function("!restoreBusy")
  assert pg.evaluate('data[0].name')=='Original fictício'
  assert pg.evaluate("async()=>{let r=await receiptGet('fake-id');return await r.blob.text()}")=='antigo'
  expect(pg.locator('#undoStrip')).to_be_visible()
  assert any('falha sintética' in d for d in dialogs)
  assert not errors,errors
  ctx.close();print(f'OK {width}px: versão antiga sem extrato, colisão de foto, desfazer após reload, falha de gravação preserva estado e foto.')
 browser.close()
server.shutdown()
