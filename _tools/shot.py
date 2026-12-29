import sys
from playwright.sync_api import sync_playwright
base="file:///mnt/user-data/outputs/oxygen-addons-site/"
jobs=[("index.html","/tmp/s-index.png",1280,900,False),
      ("add-ons/git-client-add-on/review-stage-commit-and-synchronize-changes.html","/tmp/s-review.png",1280,1100,False),
      ("add-ons/git-client-add-on/git-client-actions-reference.html","/tmp/s-actions.png",1280,1100,False)]
with sync_playwright() as p:
    b=p.chromium.launch()
    for f,o,w,h,full in jobs:
        pg=b.new_page(viewport={"width":w,"height":h})
        pg.goto(base+f); pg.wait_for_timeout(600)
        pg.screenshot(path=o,full_page=full)
    b.close()
print("ok")
