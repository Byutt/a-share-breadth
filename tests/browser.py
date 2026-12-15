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
  assert not errors,errors
  p.close()
