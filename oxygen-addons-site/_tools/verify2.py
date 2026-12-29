import re,glob,html,sys
base="/mnt/user-data/outputs/oxygen-addons-site/add-ons/"
files=sorted(glob.glob(base+"git-client-add-on/*.html"))+[base+"git-client-add-on.html"]
H={f:open(f,encoding="utf-8").read() for f in files}
body=lambda s: s.split('<div class="body">',1)[1].split("</article>")[0]
# a) code blocks
pre=[(f.split("/")[-1],m) for f,s in H.items() for m in re.findall(r'<pre class="pre codeblock">(.*?)</pre>',s,re.S)]
print("a) <pre> blocks:",[(n,html.unescape(m)) for n,m in pre])
# b) paragraphs starting with an icon
print("b) paragraphs starting with an icon:")
for f,s in H.items():
    for m in re.finditer(r'<p class="([^"]*)"><img class="image inline-icon"[^>]*>(.{0,70})',s): print("   ",f.split("/")[-1][:36],"| class=",m.group(1),"|",re.sub(r"<[^>]+>","",m.group(2))[:45])
# d) Compatibility + install
s=H[base+"git-client-add-on.html"]; m=re.search(r'<div class="- topic/note note note_compatibility">.*?</div></div>',s,re.S)
print("d) compatibility note:",re.sub(r"<[^>]+>"," ",m.group(0)) if m else "MISSING")
s=H[base+"git-client-add-on/install-and-configure-access.html"]; print("e) boxed:",re.findall(r'<p class="p boxed">.*?</p>',s)[0][:200])
# c) note coverage: every PDF line/figure inside a note box must be inside an HTML note
exec(open('/home/claude/dbg.py').read())
norm=lambda t: re.sub(r"\s+","",re.sub(r"\(onpage\d*\)","",re.sub(r"\s+","",html.unescape(t).replace("\xad","")))).lower()
notes_text=norm("".join(re.sub(r"<[^>]+>","",n) for s in H.values() for n in re.findall(r'<div class="- topic/note note note_\w+">(.*?)</div></div>',s,re.S)))
notes_imgs=" ".join(m for s in H.values() for n in re.findall(r'<div class="- topic/note note note_\w+">(.*?)</div></div>',s,re.S) for m in re.findall(r'src="[^"]*?(p\d+-\d+)\.png"',n))
miss=0; total=0; nboxes=0
for pn in range(8,61):
    its=page_items(pn)
    ids=set(i["note"] for i in its if "note" in i); nboxes+=len(ids)
    for i in its:
        if "note" not in i: continue
        if i["typ"]=="line":
            t=norm("".join(sp["t"] for sp in i["spans"] if sp["k"]!="img")); 
            if not t or re.fullmatch(r"(note|tip|important|attention|warning|compatibility):?",t): continue
            if re.fullmatch(r"[•\d.a-z]{1,3}",t): continue
            total+=1
            if t.lstrip("•") not in notes_text and t not in notes_text: miss+=1; print("   NOT IN NOTE: p",pn+1,repr(i["text"][:70]))
        elif i["typ"]=="fig":
            total+=1
            if i["src"].split("/")[-1][:-4] not in notes_imgs: miss+=1; print("   FIGURE NOT IN NOTE: p",pn+1,i["src"])
print(f"c) note coverage: {total} lines/figures in PDF note boxes, {miss} missing from HTML notes ({nboxes} note boxes across pages)")
