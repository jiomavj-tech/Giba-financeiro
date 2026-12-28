"""V11 com dados exclusivamente fictícios: busca nas movimentações, resumo do ano por conta/categoria,
importação de planilha CSV sem duplicar e aviso de devolução só quando o valor não foi compensado."""
from playwright.sync_api import sync_playwright,expect
from pathlib import Path
from functools import partial
import http.server,threading,os
ROOT=Path(os.environ.get('FIN_TEST_ROOT') or Path(__file__).resolve().parents[1])
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_address[1]}/index.html'
EMPRESA='\ufeffData;Descrição;Entrada (R$);Saída (R$);Saldo (R$);Categoria\n'+\
 '05/01/2026;CREDITO PIX - CLIENTE FICTICIO A;300,00;;300,00;Serviço\n'+\
 '06/01/2026;CARTAO DEBITO - POSTO FICTICIO;;120,50;179,50;Veículo / combustível\n'+\
 '07/01/2026;CARTAO DEBITO - PADARIA FICTICIA;;12,30;167,20;Alimentação / mercado\n'+\
 '10/02/2026;CREDITO PIX - CLIENTE FICTICIO B;1.234,56;;1.401,76;Serviço\n'+\
 '11/02/2026;DEVOLUCAO PIX - CLIENTE FICTICIO B;;1.234,56;167,20;Devolução a cliente\n'+\
 '12/02/2026;SALDO DO DIA;;;167,20;\n'
PESSOAL='Data,Histórico,Valor\n2026-01-08,CARTAO DEBITO - MERCADO FICTICIO,-45.90\n2026-01-09,CREDITO PIX - PARENTE FICTICIO,100.00\n'
with sync_playwright() as p:
 browser=p.chromium.launch()
 for width in (360,400):
  ctx=browser.new_context(viewport={'width':width,'height':800})
  pg=ctx.new_page();errs=[];dialogs=[];answers=[];pg.on('pageerror',lambda e:errs.append(str(e)));pg.on('dialog',lambda d:(dialogs.append(d.message),d.accept(answers.pop(0)) if d.type=='prompt' and answers else d.accept()))
  pg.goto(url,wait_until='load');pg.wait_for_function('idbLoaded')
  expect(pg.locator('#whatsNew')).to_be_visible();pg.locator('#whatsNewOk').click();expect(pg.locator('#whatsNew')).to_be_hidden()
  assert pg.evaluate("prefs.seenVersion===APP_VERSION")
  vis=pg.evaluate("[...document.querySelectorAll('[hidden]')].filter(e=>getComputedStyle(e).display!=='none').map(e=>e.id||e.className||e.tagName)")
  assert not vis,('elementos hidden visíveis',vis)
  def csv(name,content,acc=None):
   pg.locator('#csvFile').set_input_files({'name':name,'mimeType':'text/csv','buffer':content.encode('utf8')})
   expect(pg.locator('#ofxModal')).to_be_visible()
   expect(pg.locator('#ofxTitle')).to_have_text('Importar planilha CSV')
   if acc:pg.locator('#ofxAccount').select_option(acc)
  csv('extrato_empresa.csv',EMPRESA)
  assert pg.evaluate("ofxPlan.account==='pj' && ofxPlan.add.length===5 && ofxPlan.skipped.length===1 && ofxPlan.info.balance===167.2"),pg.evaluate('JSON.stringify(ofxPlan.info)')
  pg.locator('#ofxConfirm').click();expect(pg.locator('#ofxModal')).not_to_be_visible();pg.wait_for_function('!idbWriting')
  assert pg.evaluate("bankSeed.length===5 && bankSeed.every(x=>x.source==='csv')")
  assert pg.evaluate("debitCategory(bankSeed.find(x=>/POSTO/.test(x.description)))==='Combustível' && debitCategory(bankSeed.find(x=>/PADARIA/.test(x.description)))==='Restaurantes e padarias'")
  assert pg.evaluate("meiSummary().total===0"),'entradas importadas não podem somar no MEI sem confirmação'
  # Reimportar não duplica.
  csv('extrato_empresa.csv',EMPRESA);expect(pg.locator('#ofxConfirm')).to_be_disabled()
  assert pg.evaluate('ofxPlan.dup.length===5');pg.locator('#ofxCancel').click()
  csv('pessoal.csv',PESSOAL,'pf');pg.locator('#ofxConfirm').click();expect(pg.locator('#ofxModal')).not_to_be_visible();pg.wait_for_function('!idbWriting')
  assert pg.evaluate("bankSeed.filter(x=>x.account==='pf').length===2")
  # Planilha sem colunas e arquivo xlsx: aviso claro, nada gravado.
  pg.locator('#csvFile').set_input_files({'name':'x.csv','mimeType':'text/csv','buffer':b'Nome;Coisa\nx;y\n'})
  pg.wait_for_function("document.getElementById('csvFile').value===''")
  pg.locator('#csvFile').set_input_files({'name':'x.xlsx','mimeType':'application/octet-stream','buffer':b'PK'})
  pg.wait_for_function("document.getElementById('csvFile').value===''")
  assert any('cabeçalho' in d for d in dialogs) and any('Salve a planilha como CSV' in d for d in dialogs)
  assert pg.evaluate('bankSeed.length===7')
  # Classificar os créditos de serviço: devolução do mesmo valor compensada não gera aviso; sem compensação gera.
  pg.evaluate("""()=>{for(const x of bankSeed.filter(x=>x.account==='pj'&&x.amount>0)){prefs.bankOverrides[x.txid]='service';prefs.bankReviewed[x.txid]=true}
   const b=bankSeed.find(x=>x.amount===1234.56);meiNormalize().bankDetails[b.txid]={include:false};save();renderAll()}""")
  pg.wait_for_function('!idbWriting')
  assert 'DEVOLUÇÃO' not in pg.locator('#meiRisk').inner_text()
  pg.evaluate("()=>{const b=bankSeed.find(x=>x.amount===1234.56);meiNormalize().bankDetails[b.txid]={};renderMEI()}")
  pg.evaluate("()=>{bankSeed.push({txid:'f-x',account:'pj',date:'2026-03-01',amount:-50,description:'DEVOLUCAO PIX - CLIENTE FICTICIO A'});renderMEI()}")
  assert 'DEVOLUÇÃO' in pg.locator('#meiRisk').inner_text()
  pg.evaluate("()=>{bankSeed=bankSeed.filter(x=>x.txid!=='f-x');renderAll()}")
  # Busca por nome, valor brasileiro e categoria sem acento (todo o período da conta).
  pg.locator('[data-banktab="pj"]').click()
  for q,n in (('cliente ficticio b','2'),('1.234,56','2'),('combustivel','1'),('nada-disso','0')):
   pg.locator('#bankSearch').fill(q);expect(pg.locator('#bankListNote')).to_contain_text(f'de {n} lançamentos')
  pg.locator('#bankSearch').fill('')
  # V12.5: achou na outra conta -> botão para trocar.
  expect(pg.locator('#bankSearchOther')).to_be_hidden()
  pg.evaluate("()=>{bankSeed.push({txid:'so-pf',account:'pf',date:'2026-02-10',amount:-33,description:'CARTAO DEBITO - SO NA PESSOAL'});renderAll()}")
  pg.locator('#bankSearch').fill('so na pessoal');expect(pg.locator('#bankListNote')).to_contain_text('de 0 lançamentos')
  expect(pg.locator('#bankSearchOther')).to_have_text('Ver 1 na conta pessoal');pg.locator('#bankSearchOther').click()
  expect(pg.locator('#bankHistoryTitle')).to_have_text('Movimentações pessoais');expect(pg.locator('#bankListNote')).to_contain_text('de 1 lançamentos');expect(pg.locator('#bankSearchOther')).to_be_hidden()
  pg.evaluate("()=>{bankSeed=bankSeed.filter(x=>x.txid!=='so-pf');renderAll()}");pg.locator('#bankSearch').fill('');pg.locator('[data-banktab="pj"]').click()
  # Resumo do ano por conta e categoria.
  expect(pg.locator('#resumoAno')).to_be_visible()
  S=pg.evaluate("yearSummary('2026')")
  assert abs(S['mei']-1534.56)<0.001 and abs(S['inPJ']-1534.56)<0.001 and abs(S['inPF']-100)<0.001,S
  assert abs(S['outPJ']-1367.36)<0.001 and abs(S['outPF']-45.9)<0.001,S
  assert abs(S['consPJ']-132.8)<0.001 and abs(S['consPF']-45.9)<0.001,S
  own=pg.evaluate("(()=>{let o=0,i=0;for(const x of bankSeed){if(x.account!=='pj'||!x.date.startsWith('2026'))continue;if(x.amount<0&&debitCategory(x)==='Transferência interna')o+=-x.amount;if(x.amount>0&&OWN_IN_LABELS.has(incomeTypeLabel(x)))i+=x.amount}return [Math.round(o*100)/100,Math.round(i*100)/100]})()")
  assert [S['own']['out'],S['own']['in']]==own,(S['own'],own)
  assert pg.locator('#yearChart .yc-row').count()==pg.evaluate("Object.keys(yearSummary($('yearPick').value).months).filter(m=>m<=today().slice(0,7)).length")
  expect(pg.locator('#yearKpis')).to_contain_text('Retiradas da empresa para você');expect(pg.locator('#yearKpis')).to_contain_text('Aportes seus na empresa')
  expect(pg.locator('#yearExpense')).to_contain_text('Movimentação financeira')
  with pg.expect_download() as d:pg.locator('#yearCsv').click()
  body=Path(d.value.path()).read_text(encoding='utf-8-sig')
  assert '"faturamento_mei"' in body and '1534,56' in body,body[:300]
  with pg.expect_download() as d:pg.locator('#yearDoc').click()
  assert 'Resumo do ano 2026' in Path(d.value.path()).read_text(encoding='utf-8')
  # V11.1: pagamentos que se repetem (4+ meses) e alerta de gasto acima da média dos 3 meses anteriores.
  pg.evaluate("""()=>{for(let m=1;m<=5;m++)bankSeed.push({txid:'r'+m,account:'pj',date:`2026-0${m}-15`,amount:-(m===5?400:100),description:'CARTAO DEBITO - POSTO RECORRENTE'});renderAll()}""")
  rec=pg.evaluate("recurringPayments('2026').find(o=>o.name==='POSTO RECORRENTE')")
  assert rec and rec['monthCount']==5 and rec['median']==100 and rec['category']=='Combustível',rec
  expect(pg.locator('#yearRecurring')).to_contain_text('POSTO RECORRENTE')
  pg.locator('[data-banktab="pj"]').click();pg.locator('#bankMonth').select_option('2026-05')
  expect(pg.locator('#expenseAlert')).to_be_visible();expect(pg.locator('#expenseAlert')).to_contain_text('Combustível')
  assert pg.evaluate("categoryPrevAverages('pj','2026-01')===null")
  pg.evaluate("()=>{bankSeed.push({txid:'mat1',account:'pj',date:'2026-05-20',amount:-80,description:'CARTAO DEBITO - LOJA FICTICIA'});prefs.bankDebitOverrides.mat1='Materiais para serviços';renderBank()}")
  expect(pg.locator('#sumMaterials')).not_to_have_text('R$ 0,00')
  # V11.2: mistura entre contas.
  pg.evaluate("""()=>{bankSeed.push({txid:'mx1',account:'pj',date:'2026-06-01',amount:-200,description:'CARTAO DEBITO - FORNECEDOR FICTICIO'},{txid:'mx2',account:'pf',date:'2026-06-02',amount:-150,description:'CARTAO DEBITO - FORNECEDOR FICTICIO'},{txid:'mx3',account:'pj',date:'2026-06-03',amount:-60,description:'CARTAO DEBITO - SUPERMERCADO FICTICIO'});
   prefs.bankDebitOverrides.mx1='Materiais para serviços';prefs.bankDebitOverrides.mx2='Compras diversas';prefs.bankDebitOverrides.mx3='Mercados e supermercados';renderAll()}""")
  mix=pg.evaluate("accountMixing('2026')")
  assert any(o['name']=='FORNECEDOR FICTICIO' and o['total']==150 for o in mix['supplierOnPersonal']),mix
  assert any(o['cat']=='Mercados e supermercados' and o['total']==60 for o in mix['personalOnPJ']),mix
  expect(pg.locator('#yearMixing')).to_contain_text('FORNECEDOR FICTICIO')
  # V11.3: sugestões do simulador pelos extratos só mudam os campos ao tocar no botão.
  pg.evaluate("()=>{prefs.fuelWeekly=0;prefs.lunchDaily=0;applyMonth('2026-06')}")
  g=pg.evaluate("simSuggestions('2026-06')")
  assert g and g['used']==['2026-05','2026-04','2026-03'] and pg.evaluate('prefs.fuelWeekly')==0,g
  expect(pg.locator('#simSuggest')).to_be_visible()
  pg.locator('#simSuggestUse').click()
  assert pg.evaluate('prefs.fuelWeekly')==g['fuelWeekly'] and pg.evaluate('prefs.lunchDaily')==g['lunchDaily']
  assert pg.evaluate("simSuggestions('2025-01')") is None
  # V11.4: DAS mensal (nome típico de guia; "DAS" solto em nome de loja não conta).
  pg.evaluate("""()=>{bankSeed.push({txid:'d1',account:'pj',date:'2026-02-19',amount:-86.05,description:'PAGAMENTO DE TRIBUTOS - DAS SIMPLES NACIONAL'},{txid:'d2',account:'pj',date:'2026-04-02',amount:-87.4,description:'CONV SIMPLES NACIONAL'},{txid:'d3',account:'pf',date:'2026-02-10',amount:-30,description:'CARTAO DEBITO - ACAI MORRO DAS PEDRAS'});meiNormalize().year=2026;meiNormalize().dasPaid={'2026-05':true};renderMEI()}""")
  st=pg.evaluate("dasStatus(2026)")
  assert [o['state'] for o in st[:5]]==['found','found','missing','missing','manual'] and st[1]['late'] and not st[0]['late'],st[:5]
  # V13.8: sem extrato do período, o mês não conta como DAS faltando.
  emp=pg.evaluate("(()=>{const keep=bankSeed;bankSeed=[];const r=dasStatus(2026).map(o=>o.state);bankSeed=keep;return r})()")
  assert 'missing' not in emp and emp.count('nodata')>=1,emp
  assert not pg.evaluate("isDasPayment(bankSeed.find(x=>x.txid==='d3'))")
  pg.locator('[data-das-paid="2026-03"]').check()
  pg.wait_for_function("meiNormalize().dasPaid['2026-03']===true")
  expect(pg.locator('#meiDasStatus')).to_contain_text('86,05')
  # V11.5: mudar a categoria de todas as saídas encontradas pela busca, só na conta aberta e com confirmação.
  pg.evaluate("""()=>{bankSeed.push({txid:'k1',account:'pf',date:'2026-07-01',amount:-10,description:'PG.P/INTERNET - LOJA FICTICIA K'},{txid:'k2',account:'pf',date:'2026-07-02',amount:-20,description:'CARTAO DEBITO - LOJA FICTICIA K'},{txid:'k3',account:'pj',date:'2026-07-03',amount:-30,description:'CARTAO DEBITO - LOJA FICTICIA K'});renderAll()}""")
  pg.locator('[data-banktab="pf"]').click();pg.locator('#bankSearch').fill('loja ficticia k')
  expect(pg.locator('#bulkSearch')).to_be_visible();expect(pg.locator('#bulkSearchText')).to_contain_text('2 saída(s)')
  pg.locator('#bulkSearchCat').select_option('Materiais para serviços');pg.locator('#bulkSearchApply').click()
  pg.wait_for_function("debitCategory(bankSeed.find(x=>x.txid==='k1'))==='Materiais para serviços'&&debitCategory(bankSeed.find(x=>x.txid==='k2'))==='Materiais para serviços'")
  assert pg.evaluate("prefs.bankDebitOverrides.k3===undefined"),'a outra conta não pode mudar'
  pg.locator('#bankSearch').fill('');expect(pg.locator('#bulkSearch')).to_be_hidden()
  # V12.9: desfazer a mudança em lote.
  expect(pg.locator('#bulkUndo')).to_be_visible();pg.locator('#bulkUndo').click();pg.wait_for_function('!idbWriting')
  assert pg.evaluate("prefs.bankDebitOverrides.k1===undefined&&prefs.bankDebitOverrides.k2===undefined"),pg.evaluate("JSON.stringify([prefs.bankDebitOverrides.k1,prefs.bankDebitOverrides.k2])")
  expect(pg.locator('#bulkUndo')).to_be_hidden()
  pg.evaluate("()=>{prefs.bankDebitOverrides.k1='Materiais para serviços';prefs.bankDebitOverrides.k2='Materiais para serviços';save();renderAll()}")
  # V11.7: observação por lançamento (editar, apagar, buscar e importar pela planilha).
  pg.evaluate("()=>{bankSeed.push({txid:'n1',account:'pj',date:'2026-08-01',amount:250,description:'CREDITO PIX - PESSOA FICTICIA N'});renderAll()}")
  pg.locator('[data-banktab="pj"]').click();pg.locator('#bankSearch').fill('pessoa ficticia n')
  answers.append('  presente de aniversario  ')
  pg.locator('[data-txnote="n1"]').click()
  pg.wait_for_function("bankSeed.find(x=>x.txid==='n1').note==='presente de aniversario'")
  pg.locator('#bankSearch').fill('aniversario');expect(pg.locator('#bankTransactions')).to_contain_text('presente de aniversario')
  answers.append('');pg.locator('[data-txnote="n1"]').click()
  pg.wait_for_function("bankSeed.find(x=>x.txid==='n1').note===undefined")
  # V13.1: recibo a partir de uma entrada (dados fictícios).
  assert pg.evaluate("[valorExtenso(1250),valorExtenso(86.05),valorExtenso(1000000),valorExtenso(1.01)]")==['mil duzentos e cinquenta reais','oitenta e seis reais e cinco centavos','um milhão de reais','um real e um centavo']
  answers.extend(['EMPRESA FICTICIA','00.000.000/0000-00','Cidade Ficticia','','PESSOA FICTICIA N','instalação de teste'])
  pg.locator('#bankSearch').fill('pessoa ficticia n')
  with pg.expect_download() as d:pg.locator('[data-txreceipt="n1"]').click()
  rec=Path(d.value.path()).read_text(encoding='utf-8')
  assert all(k in rec for k in ('RECIBO','PESSOA FICTICIA N','duzentos e cinquenta reais','instalação de teste','EMPRESA FICTICIA','Cidade Ficticia, 1 de agosto de 2026')),rec[:600]
  assert pg.evaluate("prefs.receiptIssuer.name")=='EMPRESA FICTICIA' and not answers
  assert 'RECIBO Nº 0001' in rec
  answers.extend(['OUTRO NOME','serviço 2'])
  with pg.expect_download() as d:pg.locator('[data-txreceipt="n1"]').click()
  r2=Path(d.value.path()).read_text(encoding='utf-8');assert 'OUTRO NOME' in r2 and 'RECIBO Nº 0001' in r2 and not answers
  assert pg.locator('[data-txreceipt]').count()==pg.evaluate("[...document.querySelectorAll('#bankTransactions tr')].filter(r=>r.querySelector('[data-txreceipt]')).length")
  pg.locator('#bankSearch').fill('')
  assert pg.evaluate("parseCsvStatement('Data;Descrição;Valor;Observação\\n01/02/2026;PIX FICTICIO;10,00;nota de teste\\n').rows[0].note")=='nota de teste'
  # V11.8: pagamento que se repete vira conta fixa pelo formulário (só grava ao salvar).
  n0=pg.evaluate('data.length');i=pg.evaluate("__recurring.findIndex(o=>o.name==='POSTO RECORRENTE')")
  assert i>=0
  pg.locator(f'[data-recur="{i}"]').click();expect(pg.locator('#modal')).to_be_visible()
  assert pg.evaluate("$('fName').value==='POSTO RECORRENTE'&&$('fAmount').value==='100.00'&&$('fDate').value==='2026-06-15'&&$('fConfidence').value==='estimate'")
  assert pg.evaluate('data.length')==n0
  pg.locator('#modal').evaluate("m=>m.querySelector('form').requestSubmit()")
  pg.wait_for_function(f'data.length==={n0+1}');pg.wait_for_function('!idbWriting')
  # V12.6: conta nova parcelada.
  n1=pg.evaluate('data.length');pg.evaluate("openForm(null)");expect(pg.locator('#fInstallWrap')).to_be_visible()
  pg.locator('#fName').fill('MAQUINA FICTICIA');pg.locator('#fAmount').fill('100');pg.locator('#fDate').fill('2026-01-31');pg.locator('#fMonth').fill('2026-01');pg.locator('#fInstall').fill('3')
  pg.locator('#modal').evaluate("m=>m.querySelector('form').requestSubmit()");pg.wait_for_function(f'data.length==={n1+3}');pg.wait_for_function('!idbWriting')
  got=pg.evaluate("data.filter(x=>x.name.startsWith('MAQUINA FICTICIA')).map(x=>[x.name,x.month,x.date,x.amount,x.status]).sort((a,b)=>a[1].localeCompare(b[1]))")
  assert got==[['MAQUINA FICTICIA (1/3)','2026-01','2026-01-31',100,'pending'],['MAQUINA FICTICIA (2/3)','2026-02','2026-02-28',100,'pending'],['MAQUINA FICTICIA (3/3)','2026-03','2026-03-31',100,'pending']],got
  eid=pg.evaluate("data.find(x=>x.name==='MAQUINA FICTICIA (2/3)').id");pg.evaluate(f"openForm('{eid}')");expect(pg.locator('#fInstallWrap')).to_be_hidden();pg.locator('#cancel').click()
  # V12.7: conta vencida com saída igual no extrato -> sugestão, sem baixa automática.
  pg.evaluate("()=>{data.push({id:'bill-f',name:'BOLETO FICTICIO',amount:77.7,date:'2026-03-10',month:'2026-03',account:'pj',status:'pending',confidence:'confirmed',category:'Boleto'},{id:'bill-g',name:'OUTRO FICTICIO',amount:77.7,date:'2026-03-11',month:'2026-03',account:'pj',status:'pending',confidence:'confirmed',category:'Boleto'});bankSeed.push({txid:'bf1',account:'pj',date:'2026-03-12',amount:-77.7,description:'PAGAMENTO BOLETO - FICTICIO'},{txid:'bf2',account:'pf',date:'2026-03-12',amount:-77.7,description:'OUTRA CONTA'});renderOverdueList()}")
  assert pg.evaluate("billStatementMatches(overdueItems()).get('bill-f')?.txid")=='bf1'
  assert pg.evaluate("billStatementMatches(overdueItems()).has('bill-g')")==False
  assert 'Parece pago' in pg.evaluate("$('overdueList').textContent")
  pg.evaluate("openPayForm('bill-f')");assert pg.evaluate("$('payDate').value")=='2026-03-12';pg.evaluate("closePayForm()")
  assert pg.evaluate("data.find(x=>x.id==='bill-f').status")=='pending'
  pg.evaluate("()=>{data=data.filter(x=>!x.id.startsWith('bill-'));bankSeed=bankSeed.filter(x=>!['bf1','bf2'].includes(x.txid));renderAll()}")
  # V12.8: clientes pagando na conta pessoal.
  pg.evaluate("()=>{bankSeed.push({txid:'cp1',account:'pf',date:'2026-04-04',amount:321,description:'CREDITO PIX - CLIENTE FICTICIO PF'});prefs.bankCreditOverrides=prefs.bankCreditOverrides||{};renderAll()}")
  cop=pg.evaluate("(()=>{const r=bankSeed.filter(x=>x.account==='pf'&&x.amount>0&&x.date.startsWith('2026')&&txIsMeiRevenue(x));return [r.length,Math.round(r.reduce((t,x)=>t+x.amount,0)*100)/100]})()")
  m=pg.evaluate("accountMixing('2026').clientsOnPersonal");assert [m['count'],m['total']]==cop,(m,cop)
  if cop[0]:expect(pg.locator('#yearMixing')).to_contain_text('Clientes pagando serviço na conta pessoal')
  pg.evaluate("()=>{bankSeed=bankSeed.filter(x=>x.txid!=='cp1');renderAll()}")
  # V13.3: vencimentos para a agenda (.ics).
  pg.evaluate("()=>{data.push({id:'ics-a',name:'BOLETO FICTICIO; teste, agenda',amount:100,date:'2030-01-15',month:'2030-01',account:'pj',status:'pending',confidence:'confirmed',category:'Boleto',note:'linha 1'},{id:'ics-b',name:'JA PAGO',amount:5,date:'2030-01-16',month:'2030-01',account:'pj',status:'paid',confidence:'confirmed',category:'Boleto'});save()}")
  with pg.expect_download() as d:pg.locator('#icsExport').click()
  ics=Path(d.value.path()).read_bytes().decode('utf-8')
  assert ics.count('BEGIN:VEVENT')==pg.evaluate("data.filter(x=>x.status!=='paid'&&/^\\d{4}-\\d{2}-\\d{2}$/.test(x.date||'')&&x.date>=today()).length")
  un=ics.replace('\r\n ','')
  assert 'DTSTART;VALUE=DATE:20300115' in un and 'DTEND;VALUE=DATE:20300116' in un and 'BOLETO FICTICIO\\; teste\\, agenda' in un and 'JA PAGO' not in un and 'TRIGGER:-P1D' in un,un[:800]
  assert all(len(l.encode())<=75 for l in ics.split('\r\n')),'linha longa no .ics'
  pg.evaluate("()=>{data=data.filter(x=>!x.id.startsWith('ics-'));save();renderAll()}")
  # V13.6: Esc fecha janelas.
  pg.evaluate("openForm(null)");expect(pg.locator('#modal')).to_be_visible();pg.keyboard.press('Escape');expect(pg.locator('#modal')).not_to_be_visible()
  pg.evaluate("lateDismissed=false;renderOverdueList();$('overdueModal').classList.add('open')");pg.keyboard.press('Escape');assert not pg.evaluate("$('overdueModal').classList.contains('open')")
  # V13.10: rotina do mês.
  pg.evaluate("renderAll()");expect(pg.locator('#routineList')).to_contain_text('Extrato da empresa');expect(pg.locator('#routineList')).to_contain_text('backup')
  assert pg.locator('#routineList li').count()>=6
  expect(pg.locator('#routineList')).to_contain_text('painel do MEI')
  # V12.0: relatório do ano com DAS, mistura entre contas e pagamentos que se repetem.
  with pg.expect_download() as d:pg.locator('#yearDoc').click()
  rel=Path(d.value.path()).read_text(encoding='utf-8')
  assert all(k in rel for k in ('Retiradas da empresa','DAS mensal','Mistura entre as contas','Pagamentos que se repetem','FORNECEDOR FICTICIO','POSTO RECORRENTE')),rel[:400]
  # V13.0: o relatório aberto num celular não rola a página para o lado.
  rp=ctx.new_page();rp.set_content(rel.replace('<button onclick="window.print()">','<button>'));sw=rp.evaluate('[document.documentElement.scrollWidth,document.documentElement.clientWidth]');rp.close()
  assert sw[0]<=sw[1]+1,('relatório rola para o lado',width,sw)
  # V12.1: a página não pode rolar para o lado no celular (tabelas largas rolam dentro do próprio quadro).
  wide=pg.evaluate("""()=>{const W=document.documentElement.clientWidth;return [...document.querySelectorAll('#resumoAno *,#historicoBancario *,#meiDasPanel *,#simSuggest *')].filter(e=>{if(e.closest('.table-scroll'))return false;const r=e.getBoundingClientRect();return r.width>0&&(r.right>W+1)}).slice(0,8).map(e=>(e.id||e.className||e.tagName)+':'+Math.round(e.getBoundingClientRect().right))}""")
  assert not wide,('passa da largura da tela',width,wide)
  culprits=pg.evaluate("""()=>{const W=document.documentElement.clientWidth;return [...document.querySelectorAll('body *')].filter(e=>{if(e.closest('.table-scroll,.mei-table-scroll'))return false;const st=getComputedStyle(e);if(st.position==='fixed')return false;const r=e.getBoundingClientRect();if(!(r.width>0&&r.right>W+1))return false;const p=e.parentElement;const pr=p&&p.getBoundingClientRect();return !(pr&&pr.right>W+1&&p!==document.body)}).slice(0,10).map(e=>(e.id?'#'+e.id:'')+'.'+String(e.className).slice(0,40)+'<'+e.tagName+'> right='+Math.round(e.getBoundingClientRect().right)+' w='+Math.round(e.getBoundingClientRect().width))}""")
  chain=pg.evaluate("""()=>{const out=[];let e=document.querySelector('.mei-table-scroll');while(e&&e!==document.body){const st=getComputedStyle(e);out.push((e.id?'#'+e.id:'')+'.'+String(e.className).slice(0,30)+' w='+Math.round(e.getBoundingClientRect().width)+' d='+st.display+' gtc='+st.gridTemplateColumns.slice(0,40));e=e.parentElement}return out}""")
  assert pg.evaluate("getComputedStyle(document.querySelector('#resumoAno thead')).display!=='none'"),'títulos das colunas do resumo precisam aparecer'
  assert pg.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'),('página rola para o lado',pg.evaluate('document.documentElement.scrollWidth'),culprits,chain)
  vis=pg.evaluate("[...document.querySelectorAll('[hidden]')].filter(e=>getComputedStyle(e).display!=='none').map(e=>e.id||e.className||e.tagName)")
  assert not vis,('elementos hidden visíveis',vis)
  # V13.4: tema escuro opcional. Guarda fotos (claro e escuro) para conferência e mede o contraste do texto.
  import os;os.makedirs('/tmp/telas',exist_ok=True)
  pg.evaluate("window.scrollTo(0,0)");pg.screenshot(path=f'/tmp/telas/claro-{width}.png',full_page=True)
  if width<500:
   import base64
   for nm in ('monthRoutine','resumoAno','yearChart','yearMixing','meiDasPanel','historicoBancario','centralClassificacao','painelGastos'):
    y=pg.evaluate(f"(e=>e?Math.max(0,Math.round(e.getBoundingClientRect().top+window.scrollY-20)):-1)(document.getElementById('{nm}'))")
    if y>=0:print('TELACLARA:'+nm+':'+base64.b64encode(pg.screenshot(type='jpeg',quality=45,full_page=True,clip={'x':0,'y':y,'width':width,'height':800})).decode())
  pg.locator('#themeToggle').click();assert pg.evaluate("document.documentElement.classList.contains('dark')")
  pg.evaluate("window.scrollTo(0,0)");pg.screenshot(path=f'/tmp/telas/escuro-{width}.png',full_page=True)
  CONTRASTE="""()=>{const L=c=>{const m=c.match(/[\\d.]+/g);if(!m)return null;const [r,g,b]=m.slice(0,3).map(v=>{v=v/255;return v<=0.03928?v/12.92:((v+0.055)/1.055)**2.4});return {l:0.2126*r+0.7152*g+0.0722*b,a:m.length>3?+m[3]:1}};
   const bgOf=e=>{while(e){const st=getComputedStyle(e),c=L(st.backgroundColor);if(st.backgroundImage&&st.backgroundImage!=='none')return null;if(c&&c.a>0.5)return c.l;e=e.parentElement}return L('rgb(255,255,255)').l};
   const out=[];for(const e of document.querySelectorAll('body *')){if(!e.childNodes.length||![...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim()))continue;const r=e.getBoundingClientRect();if(!r.width||!r.height)continue;const st=getComputedStyle(e);if(st.visibility==='hidden'||+st.opacity===0)continue;
    const fg=L(st.color),bg=bgOf(e);if(!fg||bg===null)continue;const hi=Math.max(fg.l,bg),lo=Math.min(fg.l,bg),ratio=(hi+0.05)/(lo+0.05);if(ratio<3)out.push((e.id?'#'+e.id:'')+'.'+String(e.className).slice(0,25)+' '+e.textContent.trim().slice(0,25)+' '+ratio.toFixed(2))}return out}"""
  low=pg.evaluate(CONTRASTE)

  print('contraste baixo no escuro:',len(low),low[:25])
  assert len(low)==0,('texto com pouco contraste no tema escuro',low)
  if width<500:
   import base64
   for nm in ('top','resumoAno','historicoBancario','meiPainel','debts'):
    y=0 if nm=='top' else pg.evaluate(f"(e=>Math.max(0,Math.round(e.getBoundingClientRect().top+window.scrollY-20)))(document.getElementById('{nm}')||document.querySelector('.{nm}'))")
    print('TELA:'+nm+':'+base64.b64encode(pg.screenshot(type='jpeg',quality=45,full_page=True,clip={'x':0,'y':y,'width':width,'height':800})).decode())
  # V13.5: janelas no tema escuro (nova conta, baixa de pagamento, importação).
  for nome,abrir,fechar in (('nova conta',"openForm(null)","closeForm()"),('pagamento',"openPayForm(data.find(x=>x.status!=='paid').id)","closePayForm()"),('vencidas',"lateDismissed=false;renderOverdueList();$('overdueModal').classList.add('open')","closeLateModal()")):
   pg.evaluate(abrir);pg.wait_for_timeout(150)
   lowm=[x for x in pg.evaluate(CONTRASTE)];print('contraste janela',nome,len(lowm),lowm[:10])
   if width<500:
    import base64;print('TELA:janela_'+nome.replace(' ','_')+':'+base64.b64encode(pg.screenshot(type='jpeg',quality=45)).decode())
   pg.evaluate(fechar)
   assert not lowm,('pouco contraste na janela',nome,lowm)
  pg.reload(wait_until='load');pg.wait_for_function('idbLoaded');assert pg.evaluate("document.documentElement.classList.contains('dark')"),'tema escuro some ao reabrir'
  pg.evaluate("$('themeToggle').click()");assert pg.evaluate("localStorage.getItem('giba-financeiro-tema')")=='auto'
  pg.emulate_media(color_scheme='dark');pg.wait_for_function("document.documentElement.classList.contains('dark')");assert 'automático' in pg.locator('#themeToggle').inner_text()
  pg.emulate_media(color_scheme='light');pg.wait_for_function("!document.documentElement.classList.contains('dark')")
  pg.evaluate("$('themeToggle').click()");assert pg.evaluate("localStorage.getItem('giba-financeiro-tema')")=='claro' and not pg.evaluate("document.documentElement.classList.contains('dark')")
  assert not errs,errs
  ctx.close();print(f'OK {width}px: CSV importado sem duplicar, busca, resumo anual e aviso de devolução.')
 browser.close()
server.shutdown()
