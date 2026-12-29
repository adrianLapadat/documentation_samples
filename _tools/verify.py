import glob,collections
from playwright.sync_api import sync_playwright
files=sorted(glob.glob("/mnt/user-data/outputs/oxygen-addons-site/add-ons/git-client-add-on/*.html"))
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1280,"height":900})
    notes=0; types=collections.Counter(); bad=[]; lists=0; icons=0; off=[]; figs=[]
    for f in files:
        pg.goto("file://"+f,wait_until="domcontentloaded"); pg.wait_for_timeout(150)
        name=f.split("/")[-1]
        r=pg.evaluate("""()=>{const o={n:[],i:[],f:[]};
          document.querySelectorAll('div.note').forEach(n=>o.n.push({c:n.className.split(' ').pop(),cap:!!n.querySelector('.figcap,.fignone'),ul:!!n.querySelector('ul,ol'),tx:n.textContent.slice(0,50)}));
          document.querySelectorAll('img.inline-icon').forEach(i=>{const b=i.getBoundingClientRect();o.i.push({r:b.height/parseFloat(getComputedStyle(i).fontSize),d:getComputedStyle(i).display})});
          document.querySelectorAll('.fignone img').forEach(i=>{if(i.naturalWidth<70&&i.naturalHeight<70)o.f.push(i.getAttribute('src'))});return o}""")
        for n in r["n"]:
            notes+=1; types[n["c"]]+=1; lists+=n["ul"]
            if n["cap"]: bad.append((name,n["tx"]))
        for i in r["i"]:
            icons+=1
            if i["d"]!="inline" or not 1.0<=i["r"]<=1.4: off.append((name,i))
        figs+=[(name,x) for x in r["f"]]
    print("notes",notes,dict(types),"with lists",lists,"| caption/figure inside note:",bad)
    print("inline icons",icons,"out-of-spec",off,"| tiny figs",figs)
    b.close()
