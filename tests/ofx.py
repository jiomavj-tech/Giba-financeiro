"""OFX inteiramente fictício: prévia, repetição, divergências e preservação de classificação."""
from playwright.sync_api import sync_playwright,expect
from pathlib import Path
from functools import partial
import http.server,threading
ROOT=Path(__file__).resolve().parents[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_address[1]}/index.html'
def row(fit,date,amount,name,typ='CREDIT'):
 return f'<STMTTRN><TRNTYPE>{typ}<DTPOSTED>{date}<TRNAMT>{amount}<FITID>{fit}<NAME>{name}</STMTTRN>'
def doc(*rows,acct='FAKE-001'):
 return f'<OFX><BANKACCTFROM><ACCTID>{acct}</BANKACCTFROM><BANKTRANLIST>'+''.join(rows)+'</BANKTRANLIST></OFX>'
one=row('synthetic-1','20261202120000','25.50','Cliente ficticio')
two=row('synthetic-2','20261203120000','-10.00','Fornecedor ficticio','DEBIT')
legacy=row('synthetic-leg','20261204120000','50.00','Antigo ficticio')
bad_date=row('bad-date','20260230120000','900.00','Data invalida')
bad_amount=row('bad-amount','20261205120000','1e9','Valor invalido')
opening=row('opening','20261201120000','9999.00','SALDO ANTERIOR')
with sync_playwright() as p:
 browser=p.chromium.launch()
 for width in (360,400):
  ctx=browser.new_context(viewport={'width':width,'height':800})
  pg=ctx.new_page();errs=[];dialogs=[];pg.on('pageerror',lambda e:errs.append(str(e)));pg.on('dialog',lambda d:(dialogs.append(d.message),d.accept()))
  pg.goto(url,wait_until='load');pg.wait_for_function('idbLoaded')
  pg.evaluate("""()=>{bankSeed=[{txid:'old-synthetic',account:'pj',date:'2026-12-04',amount:50,description:'Antigo ficticio'}];prefs.bankOverrides['old-synthetic']='service';prefs.bankReviewed['old-synthetic']=true;save();}""")
  pg.wait_for_function('!idbWriting')
  def choose(content):
   pg.locator('#ofxFile').set_input_files({'name':'ficticio.ofx','mimeType':'application/x-ofx','buffer':content.encode('utf8')})
  choose(doc(one,one,two,legacy,bad_date,bad_amount,opening))
  expect(pg.locator('#ofxModal')).to_be_visible()
  pg.locator('#ofxAccount').select_option('pj')
  expect(pg.locator('#ofxCounts')).to_contain_text('Repetições no próprio arquivo')
  expect(pg.locator('#ofxCounts')).to_contain_text('Linhas com data/valor inválido')
  assert pg.evaluate('bankSeed.length')==1
  assert pg.evaluate('ofxPlan.add.length===2 && ofxPlan.upgrade.length===1 && ofxPlan.skipped.length===4')
  pg.locator('#ofxConfirm').click()
  expect(pg.locator('#ofxModal')).not_to_be_visible()
  pg.wait_for_function('!idbWriting')
  assert pg.evaluate('bankSeed.length')==3
  assert pg.evaluate("prefs.bankOverrides['old-synthetic']==='service' && prefs.bankReviewed['old-synthetic']===true")
  assert pg.evaluate("bankSeed.find(x=>x.txid==='old-synthetic').fitid")=='synthetic-leg'
  # A mesma janela de extrato não duplica importação.
  choose(doc(one,one,two,legacy))
  expect(pg.locator('#ofxModal')).to_be_visible()
  expect(pg.locator('#ofxConfirm')).to_be_disabled()
  assert pg.evaluate('ofxPlan.dup.length')==3
  pg.locator('#ofxCancel').click()
  # Divergência no próprio arquivo e em registro anterior impede a operação.
  choose(doc(one,row('synthetic-1','20261202120000','26.00','Cliente ficticio')))
  pg.wait_for_function("document.getElementById('ofxFile').value===''")
  assert any('informações divergentes' in x for x in dialogs)
  assert pg.evaluate('bankSeed.length')==3
  # Outra conta inicialmente PF, mudar para PJ deve invalidar a própria prévia.
  choose(doc(row('synthetic-1','20261202120000','26.00','Cliente ficticio'),acct='FAKE-OTHER'))
  expect(pg.locator('#ofxModal')).to_be_visible()
  pg.locator('#ofxAccount').select_option('pj')
  expect(pg.locator('#ofxConfirm')).to_be_disabled()
  expect(pg.locator('#ofxNote')).to_contain_text('data ou valor diferente')
  assert pg.evaluate('ofxPlan===null && bankSeed.length===3')
  pg.locator('#ofxCancel').click()
  assert pg.evaluate("ofxDate('20240229')==='2024-02-29' && !ofxDate('20230229') && !ofxDate('20261301') && !ofxDate('20261201246000')")
  assert pg.evaluate("parseOfxAmount('1.234,56').value===1234.56 && parseOfxAmount('1,234.56').value===1234.56 && parseOfxAmount('0x10')===null")
  # Sem FITID, duas transações idênticas podem ser legítimas: não deduplicar por mera semelhança.
  raw=doc(row('', '20261206200000','3.00','Duas compras ficticias'),row('', '20261206200000','3.00','Duas compras ficticias'))
  assert pg.evaluate("(t)=>{const x=parseOFX(t);return x.rows.length===2&&x.rows[0].fpBase!==x.rows[1].fpBase}",raw)
  assert not errs,errs
  ctx.close();print(f'OK {width}px: OFX prévia sem gravação, duplicata, data/valor inválido, conflitos e classificação preservada.')
 browser.close()
server.shutdown()
