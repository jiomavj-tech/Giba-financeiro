"""Prova regressiva com armazenamento e arquivos inteiramente sintéticos.
Com FIN_BASELINE=1 comprova os dois defeitos concretos da 10.4.
"""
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
old={'txid':'old-fiction','account':'pj','date':'2026-12-01','description':'Antigo fictício','amount':10}
invalid={'txid':'invalid-fiction','account':'pj','date':None,'description':'Inválido fictício','amount':9}
ofx='<OFX><ACCTID>FAKE-TEST<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261202120000<TRNAMT>5.00<FITID>new-fiction<NAME>Novo ficticio</STMTTRN></OFX>'
def start(browser,w):
 ctx=browser.new_context(viewport={'width':w,'height':800})
 page=ctx.new_page();dialogs=[];errors=[]
 page.on('dialog',lambda d:(dialogs.append(d.message),d.accept()))
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(url,wait_until='load');page.wait_for_function('idbLoaded')
 page.evaluate("(row)=>{bankSeed=[row];prefs.bankOverrides[row.txid]='service';save()}",old)
 page.wait_for_function('!idbWriting')
 return ctx,page,dialogs,errors
def ofx_upload(page):
 page.locator('#ofxFile').set_input_files({'name':'ficticio.ofx','mimeType':'application/x-ofx','buffer':ofx.encode()})
 expect(page.locator('#ofxModal')).to_be_visible()
 page.locator('#ofxAccount').select_option('pj')
def restore_upload(page,rows):
 backup={'version':4,'items':[],'prefs':{},'bankSeed':rows,'receipts':[]}
 page.locator('#importFile').set_input_files({'name':'ficticio.json','mimeType':'application/json','buffer':json.dumps(backup).encode()})
 page.wait_for_function("document.getElementById('importFile').value==='' && !restoreBusy")
with sync_playwright() as p:
 browser=p.chromium.launch()
 for w in ((360,) if BASELINE else (360,400)):
  ctx,page,dialogs,errors=start(browser,w)
  # Sem espelho local, falha na transação IndexedDB depois de um atraso.
  page.evaluate("""()=>{lsMirror=false;window.goodDataOp=dataOp;dataOp=async(...args)=>{if(args[0]==='kv'&&args[2]==='put'){await new Promise(r=>setTimeout(r,180));throw Error('falha de escrita fictícia')}return goodDataOp(...args)}}""")
  ofx_upload(page);page.locator('#ofxConfirm').click()
  if BASELINE:
   expect(page.locator('#ofxModal')).not_to_be_visible()
   page.wait_for_function('!idbWriting')
   assert page.evaluate('bankSeed.length')==2
   assert page.evaluate("async()=> (await goodDataOp('kv','readonly','get','state')).bankSeed.length")==1
   print('BASELINE: 10.4 exibiu importação concluída sem gravação confirmada.')
  else:
   page.wait_for_function('!restoreBusy')
   expect(page.locator('#ofxModal')).to_be_visible()
   assert page.evaluate('bankSeed.length')==1
   assert page.evaluate("prefs.bankOverrides['old-fiction']")== 'service'
   assert page.evaluate("async()=> (await goodDataOp('kv','readonly','get','state')).bankSeed.length")==1
   assert any('Nada foi importado' in x for x in dialogs)
   # A prévia é refeita, o usuário pode confirmar novamente e o estado fica durável.
   page.evaluate('()=>{dataOp=goodDataOp}')
   page.locator('#ofxConfirm').click();expect(page.locator('#ofxModal')).not_to_be_visible()
   assert page.evaluate("async()=> (await dataOp('kv','readonly','get','state')).bankSeed.length")==2
   page.reload(wait_until='load');page.wait_for_function('idbLoaded')
   assert page.evaluate('bankSeed.length')==2
   assert page.evaluate("prefs.bankOverrides['old-fiction']")=='service'
   assert not errors,errors
  ctx.close()
  ctx,page,dialogs,errors=start(browser,w)
  restore_upload(page,[invalid])
  if BASELINE:
   assert page.evaluate("async()=> (await dataOp('kv','readonly','get','state')).bankSeed[0].date===null")
   print('BASELINE: 10.4 aceitou e gravou linha bancária com data inválida, antes da renderização.')
  else:
   assert page.evaluate("bankSeed.length===1&&bankSeed[0].txid==='old-fiction'")
   assert page.evaluate("async()=>!(await dataOp('snapshots','readonly','get','before-restore'))")
   assert any('Extrato inválido na linha 1' in x for x in dialogs)
   restore_upload(page,[old,old])
   assert any('Extrato inválido na linha 2' in x for x in dialogs)
   assert page.evaluate('bankSeed.length')==1
   legacy={**old,'amount':'12.50'}
   del legacy['txid']
   restore_upload(page,[legacy])
   assert page.evaluate("bankSeed.length===1&&bankSeed[0].amount===12.5&&bankSeed[0].txid.startsWith('bk-')")
   expect(page.locator('#undoStrip')).to_be_visible()
   assert not errors,errors
   print(f'OK {w}px: OFX falhou sem alterar histórico, retry durável; backup inválido rejeitado e legado sem ID compatível.')
  ctx.close()
 browser.close()
server.shutdown()
