"""Apenas dados sintéticos, em navegador novo e servidor local."""
from playwright.sync_api import sync_playwright,expect
from pathlib import Path
from functools import partial
import http.server,threading,json,re
ROOT=Path(__file__).resolve().parents[1]
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_address[1]}/index.html'
with sync_playwright() as p:
 browser=p.chromium.launch()
 for width in (360,400,1200):
  ctx=browser.new_context(viewport={'width':width,'height':800},accept_downloads=True)
  pg=ctx.new_page(); errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
  pg.goto(url,wait_until='load');pg.wait_for_function('idbLoaded')
  expected=re.search(r'VERSÃO (\d+(?:\.\d+)*)',(ROOT/'LEIA-ME.txt').read_text()).group(1)
  expect(pg.locator('.footer')).to_contain_text('v'+expected)
  assert pg.evaluate('data.length===0 && bankSeed.length===0')
  # Constrói dados sintéticos sem acessar backups ou movimentações reais.
  pg.evaluate("""()=>{data=[{id:'teste-a',name:'=1+1',amount:-42.5,month:'2026-12',date:'2026-12-02',status:'paid',account:'pj',category:'Teste'}];bankSeed=[];save();}""")
  pg.wait_for_function('!idbWriting')
  pg.reload(wait_until='load');pg.wait_for_function('idbLoaded')
  assert pg.evaluate('data[0].id')=='teste-a'
  with pg.expect_download() as dl:pg.locator('#exportCsv').click()
  contents=Path(dl.value.path()).read_text()
  assert '"\'=1+1"' in contents and '"-42.5"' in contents
  assert pg.evaluate("""async()=>{let b=await buildBackupText();let e=JSON.parse(await encryptBackup(b.text,'senha-sintetica'));return JSON.parse(await decryptBackup(e,'senha-sintetica')).items[0].id==='teste-a'}""")
  pg.wait_for_function("navigator.serviceWorker.controller!==null")
  ctx.set_offline(True);pg.reload(wait_until='load');pg.wait_for_function('idbLoaded')
  assert pg.evaluate('data[0].id')=='teste-a'
  assert pg.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
  assert not errors,errors
  ctx.close();print(f'OK {width}px: migração local, CSV, backup cifrado e reabertura offline com dado fictício')
 browser.close()
server.shutdown()
