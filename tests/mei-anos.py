"""Exercícios distintos, migração fictícia e limites anuais; não usa dados reais."""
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
legacy={'version':2,'savedAt':'2026-12-25T00:00:00Z','items':[],'bankSeed':[],'prefs':{'mei':{'year':2026,'opening':'2025-01-01','limits':{'2026':80000},'employee':'yes','documentNote':'Nota fictícia 2026','reviewed':{'2026-01':True}}}}
with sync_playwright() as p:
 browser=p.chromium.launch()
 for w in (360,400):
  ctx=browser.new_context(viewport={'width':w,'height':800},accept_downloads=True)
  ctx.add_init_script("if (!localStorage.getItem('giba-fixture-loaded')) { localStorage.setItem('giba-financeiro-pwa-private-v1', "+json.dumps(json.dumps(legacy))+"); localStorage.setItem('giba-fixture-loaded','1'); }")
  page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(url,wait_until='load');page.wait_for_function('idbLoaded')
  expect(page.locator('#meiEmployee')).to_have_value('yes')
  expect(page.locator('#meiDocumentNote')).to_have_value('Nota fictícia 2026')
  expect(page.locator('#meiLimit')).to_have_value('80000')
  page.locator('#meiYear').select_option('2027')
  expect(page.locator('#meiEmployee')).to_have_value('unknown')
  expect(page.locator('#meiDocumentNote')).to_have_value('')
  expect(page.locator('#meiLimit')).to_have_value('110000')
  assert page.evaluate("Object.keys(meiNormalize().reviewed).join(',')")=='2026-01'
  page.locator('#meiEmployee').select_option('no')
  page.locator('#meiDocumentNote').fill('Nota fictícia 2027')
  page.locator('#meiDocumentNote').press('Tab')
  page.locator('#meiYear').select_option('2025')
  expect(page.locator('#meiEmployee')).to_have_value('unknown')
  expect(page.locator('#meiLimit')).to_have_value('81000')
  expect(page.locator('#meiDocumentNote')).to_have_value('')
  page.locator('#meiYear').select_option('2026')
  expect(page.locator('#meiEmployee')).to_have_value('yes')
  expect(page.locator('#meiDocumentNote')).to_have_value('Nota fictícia 2026')
  expect(page.locator('#meiLimit')).to_have_value('80000')
  page.wait_for_function('!idbWriting')
  page.reload(wait_until='load');page.wait_for_function('idbLoaded')
  page.locator('#meiYear').select_option('2027')
  expect(page.locator('#meiEmployee')).to_have_value('no')
  expect(page.locator('#meiDocumentNote')).to_have_value('Nota fictícia 2027')
  with page.expect_download() as dl:page.locator('#meiPrintYear').click()
  report=Path(dl.value.path()).read_text()
  assert 'Nota fictícia 2027' in report and 'Nota fictícia 2026' not in report
  page.locator('#meiYear').select_option('2028')
  expect(page.locator('#meiEmployee')).to_have_value('unknown')
  expect(page.locator('#meiLimit')).to_have_value('140000')
  assert page.evaluate("()=>{meiNormalize().opening='2027-07-01';return Math.abs(meiCap(2027)-55000.02)<0.001}")
  assert not errors,errors
  ctx.close();print(f'OK {w}px: legado no ano selecionado, 2025/26/27/28 independentes, exportação anual e teto proporcional.')
 browser.close()
server.shutdown()
