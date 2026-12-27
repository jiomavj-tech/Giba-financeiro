"""Fila IndexedDB, migração e aviso de gravação. Perfis novos e dados fictícios."""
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
record={'id':'fake-id','name':'Original fictício','amount':5,'month':'2026-12','date':'2026-12-01','status':'paid','account':'pj','category':'Teste'}
def start(browser,w):
 ctx=browser.new_context(viewport={'width':w,'height':800})
 page=ctx.new_page();dialogs=[];errors=[]
 page.on('dialog',lambda d:(dialogs.append(d.message),d.accept()))
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(url,wait_until='load');page.wait_for_function('idbLoaded')
 page.evaluate("(row)=>{data=[row];save()}",record)
 page.wait_for_function('!idbWriting')
 return ctx,page,dialogs,errors
with sync_playwright() as p:
 browser=p.chromium.launch()
 for w in ((360,) if BASELINE else (360,400)):
  ctx,page,dialogs,errors=start(browser,w)
  # A primeira gravação fica parada enquanto a segunda edição modifica a memória.
  page.evaluate("""()=>{lsMirror=false;window.originalOp=dataOp;window.observed=[];let first=true;window.gate=new Promise(r=>window.releaseGate=r);
   dataOp=async(...args)=>{if(args[0]==='kv'&&args[2]==='put'){if(first){first=false;await gate}observed.push(args[3].items[0].name)}return originalOp(...args)};
   data[0].name='A fictício';save();data[0].name='B fictício';save();toast('Conta salva com sucesso.')}""")
  if not BASELINE:
   expect(page.locator('#saveProgress')).to_be_visible()
   expect(page.locator('#toast')).to_contain_text('Gravando')
  page.evaluate('()=>releaseGate()')
  page.wait_for_function('!idbWriting')
  if BASELINE:
   assert page.evaluate('observed')==['B fictício','B fictício']
   print('BASELINE: a referência mutável alterou a primeira gravação já enfileirada.')
  else:
   assert page.evaluate('observed')==['A fictício','B fictício']
   expect(page.locator('#saveProgress')).not_to_be_visible()
   expect(page.locator('#toast')).to_contain_text('gravadas')
   assert page.evaluate("async()=> (await originalOp('kv','readonly','get','state')).items[0].name")=='B fictício'
   page.evaluate("""()=>{dataOp=async(...args)=>{if(args[0]==='kv'&&args[2]==='put'){await new Promise(r=>setTimeout(r,220));throw Error('falha normal sintética')}return originalOp(...args)};
    data[0].name='C fictício';save();toast('Conta salva com sucesso.')}""")
   expect(page.locator('#saveProgress')).to_be_visible()
   expect(page.locator('#toast')).to_contain_text('Gravando')
   page.wait_for_function('!idbWriting')
   expect(page.locator('#storageStrip')).to_be_visible()
   expect(page.locator('#toast')).to_contain_text('ainda não gravadas')
   assert page.evaluate("async()=> (await originalOp('kv','readonly','get','state')).items[0].name")=='B fictício'
   assert page.evaluate('data[0].name')=='C fictício' # disponível para backup
   assert not errors,errors
  ctx.close()

  # Marcador indica banco principal ausente: não regravar a cópia antiga.
  ctx,page,dialogs,errors=start(browser,w)
  page.evaluate("""async()=>{await dataOp('kv','readwrite','delete','state');localStorage.setItem(IDB_FLAG,'1')}""")
  page.reload(wait_until='load');page.wait_for_function('idbLoaded && !idbWriting')
  if BASELINE:
   assert page.evaluate("async()=> !!(await dataOp('kv','readonly','get','state'))")
   print('BASELINE: banco principal ausente foi preenchido automaticamente a partir da cópia local marcada antiga.')
  else:
   assert page.evaluate('storageBlocked')
   expect(page.locator('#storageStrip')).to_be_visible()
   assert page.evaluate("async()=> !(await dataOp('kv','readonly','get','state'))")
   assert page.evaluate('()=>save()') is False
  ctx.close()

  if not BASELINE:
   # Marcador ativo: o banco principal é autoritativo mesmo se a cópia local tiver timestamp posterior.
   ctx,page,dialogs,errors=start(browser,w)
   page.evaluate("""()=>{const st=JSON.parse(localStorage.getItem(KEY));st.savedAt='2099-01-01T00:00:00Z';st.items[0].name='Cópia fictícia antiga';localStorage.setItem(KEY,JSON.stringify(st));localStorage.setItem(IDB_FLAG,'1')}""")
   page.reload(wait_until='load');page.wait_for_function('idbLoaded && !idbWriting')
   assert page.evaluate('data[0].name')=='Original fictício'
   assert not errors,errors
   ctx.close()

   # Espelho local recente sem marcador: migração deve atualizar o banco antigo.
   ctx,page,dialogs,errors=start(browser,w)
   page.evaluate("""()=>{const st=JSON.parse(localStorage.getItem(KEY));st.savedAt='2099-01-01T00:00:00Z';st.items[0].name='Espelho recente fictício';localStorage.setItem(KEY,JSON.stringify(st));localStorage.removeItem(IDB_FLAG)}""")
   page.reload(wait_until='load');page.wait_for_function('idbLoaded && !idbWriting')
   assert page.evaluate('data[0].name')=='Espelho recente fictício'
   assert page.evaluate("async()=> (await dataOp('kv','readonly','get','state')).items[0].name")=='Espelho recente fictício'
   assert page.evaluate('()=>{idbLoaded=false;let ok=save();idbLoaded=true;return ok}') is False
   assert not errors,errors
   ctx.close()
   print(f'OK {w}px: snapshots imutáveis, gravação pendente/erro visíveis, migração e proteção do banco ausente.')
 browser.close()
server.shutdown()
