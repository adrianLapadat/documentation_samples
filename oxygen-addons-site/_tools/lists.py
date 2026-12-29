import glob,collections
from playwright.sync_api import sync_playwright
files=sorted(glob.glob("/mnt/user-data/outputs/oxygen-addons-site/add-ons/**/*.html",recursive=True))
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1280,"height":900})
    ul=collections.Counter(); ol=collections.Counter(); worst=[]; nul=nol=0; unwrapped=0
    for f in files:
        pg.goto("file://"+f,wait_until="domcontentloaded")
        r=pg.evaluate("""()=>{const o={ul:[],ol:[]};
          document.querySelectorAll('.wh_topic_content ul.ul, .wh_topic_content ol.ol').forEach(l=>{
            const k=l.tagName.toLowerCase(); const kids=[...l.children];
            for(let i=0;i<kids.length-1;i++){const a=kids[i].getBoundingClientRect(),b=kids[i+1].getBoundingClientRect();
              o[k].push({gap:Math.round(b.top-a.bottom),txt:kids[i].textContent.slice(0,40),simple:!kids[i].querySelector('p,ul,ol,div')})}});
          return o}""")
        for g in r["ul"]: ul[g["gap"]]+=1; nul+=1; (g["gap"]>2 and worst.append((f.split("/")[-1],g)))
        for g in r["ol"]: ol[g["gap"]]+=1; nol+=1
    print("bullet gaps between consecutive items (px -> count):",dict(ul))
    print("ordered gaps between consecutive items (px -> count):",dict(ol))
    print("bullet gaps > 2px:",worst[:6])
    b.close()
