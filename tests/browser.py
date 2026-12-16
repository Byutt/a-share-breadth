from playwright.sync_api import sync_playwright
import sys
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=__import__('shutil').which('google-chrome'),args=['--no-sandbox'])
 for w in [390,1440,320]:
  p=b.new_page(viewport={"width":w,"height":860})
  errors=[]
  p.on("pageerror",lambda e: errors.append(str(e)))
  p.goto(sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8787/index.html')
  if len(sys.argv)==1:p.locator('a[href="./radar.html"]').click()
  p.wait_for_selector('#chart svg',timeout=4500)
  print(w, p.locator('#notice').inner_text(),p.evaluate('document.body.scrollWidth'), errors)
  assert p.evaluate('document.body.scrollWidth') <= w+1
  assert p.locator('#boards button').count()==9
  p.select_option('#model','V2')
  for i in range(9):
   p.locator('#boards button').nth(i).evaluate('b=>b.click()')
   if not p.locator('#detail .empty').count() and '仅有收盘' not in p.locator('#chart').inner_text():
    p.wait_for_selector('#chart svg',timeout=3000)
    p.select_option('#test','MA60')
    assert 'MA60' in p.locator('#chart').inner_text()
   p.wait_for_selector('#sellDetail table',timeout=5000)
   assert p.locator('#sellName').inner_text() == p.locator('#selected').inner_text()
   assert '逐年最高收盘日' in p.locator('#sellDetail').inner_text()
   if not p.locator('#sellRule').is_disabled():
    p.select_option('#sellRule','P0.1')
    assert 'P0.1 到期' in p.locator('#sellDetail').inner_text()
    p.select_option('#sellRule','E008')
    assert '暂离 60 日的代价' in p.locator('#sellDetail').inner_text()
   assert p.evaluate('document.body.scrollWidth') <= w+1
  p.select_option('#sellSector','931688.CSI')
  p.wait_for_selector('#sellDetail table',timeout=5000)
  assert '缺少开盘价' in p.locator('#sellDetail').inner_text()
  assert p.locator('#sellRule').is_disabled()
  p.select_option('#sellSector','000688.SH')
  p.wait_for_selector('#sellDetail table',timeout=5000)
  assert '科创50' in p.locator('#sellName').inner_text()
  assert p.locator('#sellAll table').first.locator('tbody tr').count()==4
  p.wait_for_selector('#profitMap details')
  assert p.locator('#profitMap details').count()>=10
  p.locator('#profitMap summary').first.click()
  assert '净收益' in p.locator('#profitMap details').first.inner_text()
  p.select_option('#profitSource','anchors')
  p.wait_for_selector('#profitMap details')
  assert p.locator('#profitMap details').count()>=8
  p.select_option('#profitScope','current')
  p.wait_for_selector('#profitMap details')
  assert p.locator('#profitMap details').count()==2
  assert p.evaluate('document.body.scrollWidth') <= w+1
  print('Verified exit dashboard',w)
  p.wait_for_selector('#trialCohort table')
  assert p.locator('#trialCohort tbody tr').count()==2
  for h in ('20','60','120','240'):
   p.select_option('#trialDays',h)
   assert h+' 个交易日内' in p.locator('#trialGrid').inner_text()
  assert p.locator('#syncStats table').count()==2
  assert '前瞻 E009' in p.locator('#trialLive').inner_text()
  p.locator('summary').filter(has_text='逐笔查看确认结果').click()
  assert p.locator('#trialTrades table tbody tr').count()>0
  assert p.evaluate('document.body.scrollWidth') <= w+1
  p.select_option('#trialDays','20')
  assert p.locator('.returnBars i').count()==3
  p.locator('summary').filter(has_text='去掉任一波').click()
  assert p.locator('#omitWaves tbody tr').count()>1
  assert p.evaluate('document.body.scrollWidth') <= w+1
  print('Verified entry lab',w)
  p.wait_for_selector('#factorCoverage table')
  assert p.locator('#factorCoverage tbody tr').count()==5
  for k in ['E001','E002','E003','E004','E005']:
   p.select_option('#factorRule',k)
   assert p.locator('#factorOutcome .factorCompare b').count()==2
   assert k in p.locator('#factorRows thead').inner_text()
  for k in ['20240924','20250407','today','forward','entries']:
   p.select_option('#factorSample',k)
   if k=='today':
    assert p.locator('#factorRows tbody tr').count()==9
   if k.isdigit():
    assert p.locator('#factorRows tbody tr').count()==8
   assert p.evaluate('document.body.scrollWidth')<=w+1
  p.locator('summary').filter(has_text='预测时间与数据覆盖').click()
  assert p.locator('#factorChecks table').is_visible()
  p.wait_for_selector('#revisionTable tbody tr')
  assert p.locator('#revisionTable tbody tr').count()==2
  p.select_option('#revisionCode','000688.SH')
  p.wait_for_selector('#revisionChart svg')
  p.select_option('#revisionCode','399006.SZ')
  assert '创业板指' in p.locator('#revisionCaption').inner_text()
  p.locator('summary').filter(has_text='查看逐笔预测修正').click()
  assert p.locator('#revisionEvents table').is_visible()
  assert '持有期内指定日期' in p.locator('#revisionEvents thead').inner_text()
  assert 'E004' in p.locator('#eventOverlap').inner_text()
  assert p.evaluate('document.body.scrollWidth')<=w+1
  print('Verified factor lab',w)
  assert not errors,errors
  p.close()
