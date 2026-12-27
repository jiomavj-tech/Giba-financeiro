"""Compatibilidade de backups e comprovantes, somente fixtures sintéticas."""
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
row={'id':'fake-id','name':'Fictício','amount':5,'month':'2026-12','date':'2026-12-01','status':'paid','account':'pj','category':'Teste'}
def start(browser,w):
 ctx=browser.new_context(viewport={'width':w,'height':800},accept_downloads=True)
 pg=ctx.new_page();dialogs=[];errors=[]
 pg.on('dialog',lambda d:(dialogs.append(d.message),d.accept()))
 pg.on('pageerror',lambda e:errors.append(str(e)))
 pg.goto(url,wait_until='load');pg.wait_for_function('idbLoaded && !document.body.inert')
 return ctx,pg,dialogs,errors
def restore(pg,fixture):
 pg.locator('#importFile').set_input_files({'name':'ficticio.json','mimeType':'application/json','buffer':json.dumps(fixture).encode()})
 pg.wait_for_function('!restoreBusy && !document.body.inert')
def photo(id):
 return {'id':id,'name':'ficticio.png','dataUrl':'data:image/png;base64,bm92bw=='}
with sync_playwright() as p:
 browser=p.chromium.launch()
 for w in ((360,) if BASELINE else (360,400)):
  ctx,pg,dialogs,errors=start(browser,w)
  # Um backup legado tem foto mas não inclui o vínculo no lançamento.
  restore(pg,{'version':3,'items':[row],'bankSeed':[],'receipts':[photo(row['id'])]})
  assert pg.evaluate("async()=>!!(await receiptGet('fake-id'))")
  count=pg.evaluate("async()=> (await buildBackupText()).receipts.length")
  if BASELINE:
   assert count==0 and pg.evaluate('!data[0].receipt')
   print('BASELINE: foto de backup legado gravada sem vínculo e omitida na exportação seguinte.')
  else:
   assert count==1 and pg.evaluate("data[0].receipt.name")=='ficticio.png'
  assert not errors,errors
  ctx.close()
  # Exportar um arquivo parcial não equivale a ter todas as fotos.
  ctx,pg,dialogs,errors=start(browser,w)
  pg.evaluate("""row=>{data=[{...row,receipt:{name:'ausente.png'}}];prefs.lastBackup=null;save()}""",row)
  pg.wait_for_function('!idbWriting');pg.evaluate('()=>openBackupModal()')
  with pg.expect_download():pg.locator('#backupSave').click()
  pg.wait_for_function('!idbWriting && !document.getElementById("backupModal").classList.contains("open")')
  assert any('ficaram de fora' in d for d in dialogs)
  if BASELINE:
   assert pg.evaluate('!!prefs.lastBackup')
   expect(pg.locator('#backupStrip')).not_to_be_visible()
   print('BASELINE: backup parcial marcou data de backup e ocultou lembrete.')
  else:
   assert pg.evaluate('!prefs.lastBackup && prefs.backupMissingCount===1')
   expect(pg.locator('#backupStrip')).to_be_visible()
   pg.reload(wait_until='load');pg.wait_for_function('idbLoaded && !document.body.inert')
   expect(pg.locator('#backupStrip')).to_be_visible()
  ctx.close()
  # A própria exportação não limita a 300 fotos; um arquivo válido com 301 deve voltar.
  ctx,pg,dialogs,errors=start(browser,w)
  rows=[{**row,'id':f'fake-{i}','receipt':{'name':'ficticio.png'}} for i in range(301)]
  restore(pg,{'version':4,'items':rows,'bankSeed':[],'receipts':[photo(x['id']) for x in rows]})
  if BASELINE:
   assert pg.evaluate('data.length')!=301 and any('inválido ou grande demais' in d for d in dialogs)
   print('BASELINE: 301 fotos válidas são rejeitadas apesar de exportação sem limite de quantidade.')
  else:
   assert pg.evaluate('data.length')==301
   assert pg.evaluate("async()=> (await buildBackupText()).receipts.length")==301
  ctx.close()
  if not BASELINE:
   ctx,pg,dialogs,errors=start(browser,w)
   pg.evaluate("""async row=>{data=[{...row,receipt:{name:'antigo.png'}}];await receiptPut({id:row.id,name:'antigo.png',blob:new Blob(['antigo'],{type:'image/png'})});save()}""",row)
   pg.wait_for_function('!idbWriting')
   # Declara foto que não está no arquivo: avisar antes de substituir, sem misturar versões.
   restore(pg,{'version':4,'items':[{**row,'receipt':{'name':'ausente.png'}}],'bankSeed':[]})
   assert any('não incluem foto' in d for d in dialogs)
   assert pg.evaluate("async()=>!(await receiptGet('fake-id'))")
   pg.locator('#undoRestore').click();pg.wait_for_function('!restoreBusy')
   assert pg.evaluate("async()=> (await receiptGet('fake-id')).name")=='antigo.png'
   # Lista malformada não é silenciosamente convertida em vazia.
   restore(pg,{'version':4,'items':[row],'bankSeed':[],'receipts':{'erro':True}})
   assert any('Lista de comprovantes inválida' in d for d in dialogs)
   assert pg.evaluate("async()=> (await receiptGet('fake-id')).name")=='antigo.png'
   assert not errors,errors
   ctx.close()
   print(f'OK {w}px: foto legada vinculada, backup parcial avisado após recarga, 301 fotos restauráveis, ausência explícita e undo.')
 browser.close()
server.shutdown()
