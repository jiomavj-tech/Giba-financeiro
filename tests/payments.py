"""Baixa, exclusão e diário de comprovante: somente dados fictícios."""
import os,http.server,threading
from pathlib import Path
from functools import partial
from playwright.sync_api import sync_playwright
ROOT=Path(os.environ.get('FIN_TEST_ROOT',Path(__file__).resolve().parents[1]))
BASELINE=os.environ.get('FIN_BASELINE')=='1'
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_address[1]}/index.html'
record={'id':'fake-proof','name':'Conta fictícia','amount':5,'month':'2026-12','date':'2026-12-01','status':'paid','paidAt':'2026-12-01','account':'pj','category':'Teste','receipt':{'name':'antigo.png','storedAt':'2026-12-01T00:00:00Z'}}
def start(browser,w):
 ctx=browser.new_context(viewport={'width':w,'height':800})
 page=ctx.new_page();dialogs=[];errors=[]
 page.on('dialog',lambda d:(dialogs.append(d.message),d.accept()))
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(url,wait_until='load');page.wait_for_function('idbLoaded && !document.body.inert')
 page.evaluate("""async row=>{data=[row];await receiptPut({id:row.id,name:'antigo.png',blob:new Blob(['antigo fictício'],{type:'image/png'})});save();}""",record)
 page.wait_for_function('!idbWriting')
 return ctx,page,dialogs,errors
def fail(page):
 page.evaluate("""()=>{lsMirror=false;window.goodDataOp=dataOp;dataOp=async(...args)=>{if(args[0]==='kv'&&args[2]==='put'){await new Promise(r=>setTimeout(r,200));throw Error('falha sintética')};return goodDataOp(...args)}}""")
def photo(page):
 return page.evaluate("async()=> (await receiptGet('fake-proof'))?.name || null")
def disk(page):
 return page.evaluate("async()=> (await dataOp('kv','readonly','get','state')).items.find(x=>x.id==='fake-proof') || null")
def pay(page):
 page.evaluate("()=>openPayForm('fake-proof')")
 page.locator('#payDate').fill('2026-12-02')
 page.locator('#payProof').set_input_files({'name':'novo.png','mimeType':'image/png','buffer':b'novo ficticio'})
 page.locator('#paySave').click()
 if BASELINE: page.wait_for_function("!document.getElementById('payModal').classList.contains('open')")
 page.wait_for_function('!idbWriting && !restoreBusy && !document.body.inert')
with sync_playwright() as p:
 browser=p.chromium.launch()
 for w in ((360,) if BASELINE else (360,400)):
  ctx,page,dialogs,errors=start(browser,w)
  fail(page);pay(page)
  assert disk(page)['receipt']['name']=='antigo.png'
  if BASELINE:
   assert photo(page)=='novo.png'
   print('BASELINE: falha da baixa manteve registro antigo no disco, mas sobrescreveu sua foto.')
  else:
   assert photo(page)=='antigo.png'
   assert page.evaluate("data[0].receipt.name")=='antigo.png'
   assert page.evaluate("async()=>!(await dataOp('snapshots','readonly','get','pending-payment'))")
   page.evaluate('()=>{dataOp=goodDataOp}')
   pay(page)
   assert photo(page)=='novo.png' and disk(page)['paidAt']=='2026-12-02'
   page.reload(wait_until='load');page.wait_for_function('idbLoaded && !document.body.inert')
   assert photo(page)=='novo.png' and disk(page)['receipt']['name']=='novo.png'
   assert not errors,errors
  ctx.close()
  ctx,page,dialogs,errors=start(browser,w)
  fail(page);page.evaluate("()=>openForm('fake-proof')");page.locator('#deleteRecord').click()
  page.wait_for_function('!idbWriting && !restoreBusy && !document.body.inert')
  assert disk(page)['id']=='fake-proof'
  if BASELINE:
   page.wait_for_function("async()=>!(await receiptGet('fake-proof'))")
   print('BASELINE: falha da exclusão manteve lançamento no disco, mas apagou comprovante.')
  else:
   assert photo(page)=='antigo.png' and page.evaluate("data[0].id")=='fake-proof'
   page.evaluate('()=>{dataOp=goodDataOp}')
   page.locator('#deleteRecord').click()
   page.wait_for_function('!restoreBusy && !document.body.inert')
   assert disk(page) is None and photo(page) is None
   page.reload(wait_until='load');page.wait_for_function('idbLoaded && !document.body.inert')
   assert disk(page) is None
   assert not errors,errors
  ctx.close()
  if not BASELINE:
   # Interrompe a operação entre foto e dados e, separadamente, após a confirmação dos dados.
   for committed in (False,True):
    ctx,page,dialogs,errors=start(browser,w)
    page.evaluate("""async committed=>{const operationId='operacao-ficticia';
     await dataOp('snapshots','readwrite','put',{id:'pending-payment',recordId:data[0].id,operationId,priorPhotos:await snapshotReceipts([data[0].id])});
     await receiptPut({id:data[0].id,name:'novo.png',blob:new Blob(['novo fictício'],{type:'image/png'})});
     if(committed){data[0].receipt={name:'novo.png',operationId};await persistRestoreState()}
    }""",committed)
    page.reload(wait_until='load');page.wait_for_function('idbLoaded && !document.body.inert')
    assert photo(page)==('novo.png' if committed else 'antigo.png')
    assert disk(page)['receipt']['name']==('novo.png' if committed else 'antigo.png')
    assert page.evaluate("async()=>!(await dataOp('snapshots','readonly','get','pending-payment'))")
    assert not errors,errors
    ctx.close()
   print(f'OK {w}px: baixa/exclusão duráveis, foto preservada em falha, nova tentativa e recuperação após interrupção.')
 browser.close()
server.shutdown()
