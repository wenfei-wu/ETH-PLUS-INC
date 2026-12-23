"""Build the ETH+ INC reader from the official Markdown files. Python 3.10+."""
from pathlib import Path
from urllib.parse import urlsplit, unquote
from html import escape
from lxml import html, etree
from markdown_it import MarkdownIt
import json, shutil, re, unicodedata, posixpath

here=Path(__file__).resolve().parent
root=here.parent
src=root/'inc-v1.2'
dest=root/'docs'
repo='https://github.com/ETH-PLUS/ETH-PLUS-INC'
files=['README.md','docs/01-data-plane.md','docs/02-cluster-control.md','docs/03-switch-control.md']
urls=['index.html']+[Path(x).stem+'.html' for x in files[1:]]
names=['技术总览','概况和数据平面','控制平面（集群）','控制平面（交换机）']
md=MarkdownIt('commonmark',{'html':True}).enable('table')
def save(name,s):
    (dest/name).write_text(s,encoding='utf8',newline='\n')
def slug(s):
    return ''.join(c for c in s.lower() if c in '-_ ' or unicodedata.category(c)[0] in 'LMN').replace(' ','-')
def rewrite(f,u):
    p=urlsplit(u)
    if p.scheme:
        assert p.scheme=='https'
        return u
    if not p.path:return u
    path=posixpath.normpath(posixpath.join(posixpath.dirname(f),unquote(p.path)))
    assert path in files or path.startswith('assets/'),path
    return (urls[files.index(path)] if path in files else path)+('#'+p.fragment if p.fragment else '')
def title(i):
    return f'第 {i} 册　'+names[i] if i else names[i]
dest.mkdir(exist_ok=True)
if (dest/'assets').exists():
    shutil.rmtree(dest/'assets')
for p in (src/'assets').rglob('*'):
    if p.is_file() and p.suffix in {'.svg','.png','.pdf'} and p.name!='eth-plus-dark.png':
        t=dest/p.relative_to(src)
        t.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(p,t)
for name in ['reader.css','reader.js']:shutil.copyfile(here/name,dest/name)
save('.nojekyll','')
idx=[]
for n,f in enumerate(files):
    art=html.fromstring('<article>'+md.render((src/f).read_text(encoding='utf8'))+'</article>')
    ids=set(art.xpath('.//@id'))
    toc=[]
    for h in art.xpath('.//h1|.//h2|.//h3|.//h4|.//h5|.//h6'):
        text=h.text_content()
        initial=slug(text)
        key=initial
        suffix=0
        while key in ids:
            suffix+=1
            key=initial+'-'+str(suffix)
        h.set('id',key)
        ids.add(key)
        if h.tag in ['h2','h3']:
            toc.append(f'<a class="{h.tag}" href="#{escape(key)}">{escape(text)}</a>')
        if h.tag!='h1':
            a=etree.SubElement(h,'a',href='#'+key,**{'class':'anchor','aria-label':'本节链接'})
    for attr in ['href','src','srcset']:
        for elem in art.xpath(f'.//*[@{attr}]'):
            elem.set(attr,rewrite(f,elem.get(attr)))
    for im in art.xpath('.//img'):
        path=dest/im.get('src')
        if path.suffix=='.svg':
            v=etree.parse(str(path)).getroot().get('viewBox').split()
            im.set('width',str(round(float(v[2]))))
            im.set('height',str(round(float(v[3]))))
            im.getparent().set('title','打开原图')
    for t in art.xpath('.//table'):
        w=html.Element('div',tabindex='0',**{'class':'scroll','role':'region','aria-label':'表格，可横向滚动'})
        t.addnext(w)
        w.append(t)
    h=art.find('h1')
    if n==0:
        for p in art.xpath('.//picture'):p.drop_tree()
        h.text='在网计算技术规范'
        art.set('class','overview')
        h.getnext().set('class','lead')
        intro=h.getnext().getnext()
        intro.set('class','metadata')
        intro.getnext().set('class','lede')
    else:h.getnext().set('class','metadata')
    page=urls[n]
    record=None
    for el in art:
        if el.tag in ('h1','h2','h3','h4','h5','h6'):
            record=[page+'#'+el.get('id'),title(n),el.text_content(),'']
            idx.append(record)
        elif record is not None:
            record[3]+=' '+' '.join(el.text_content().split())
    books=''.join(f'<a href="{u}"'+(' aria-current="page"' if j==n else '')+f'><span>{("0"+str(j)) if j else "⌂"}</span>{names[j]}</a>' for j,u in enumerate(urls))
    footer=''.join(f'<a href="{urls[j]}">{("← " if j<n else "")+title(j)+(" →" if j>n else "")}</a>' for j in [n-1,n+1] if 0<=j<len(files))
    content=html.tostring(art,encoding='unicode',method='html')
    save(page,f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title(n)} · ETH+ 在网计算规范 v1.2</title>
<link rel="stylesheet" href="reader.css"><script defer src="index-data.js"></script><script defer src="reader.js"></script></head>
<body id="top"><header><div class="bar">
<button id="menu" aria-controls="side" aria-expanded="false">目录</button>
<a class="logo" href="index.html"><img src="assets/eth-plus.png" alt="高通量以太网联盟 ETH+ Consortium" width="205" height="41"></a>
<span class="version">INC　v1.2</span>
<button id="find" aria-label="搜索全部三册"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="8" cy="8" r="6"/><path d="M13 13L18 18"/></svg>搜索<span>全部三册</span><kbd>/</kbd></button>
<button id="print">打印本页</button><a class="git" href="{repo}">GitHub ↗</a></div></header>
<div class="grid"><aside id="side"><nav aria-label="切换分册">{books}</nav><b>本页目录</b><nav class="toc" aria-label="章节">{''.join(toc)}</nav></aside>
<main><div class="eyebrow">ETH+　 /　 INC　 /　 {title(n)}<a href="{repo}/blob/main/inc-v1.2/{f}">查看原文 ↗</a></div>
{content}<footer>{footer}<a href="#top">返回顶部 ↑</a></footer></main></div>
<dialog aria-label="全文检索"><form method="dialog"><input type="search" placeholder="搜索三册规范，例如 IncManager" aria-label="搜索关键词" autocomplete="off"><button>关闭</button></form><section aria-live="polite"></section></dialog>
</body></html>''')
save('index-data.js','window.incIndex='+json.dumps(idx,ensure_ascii=False,separators=(',',':'))+';\n')
count=0
for u in urls:
    d=html.parse(str(dest/u))
    ids=d.xpath('//@id')
    assert len(ids)==len(set(ids))
    for ref in d.xpath('//a/@href|//img/@src|//source/@srcset|//script/@src|//link/@href'):
        p=urlsplit(ref)
        if p.scheme: continue
        file=dest/(unquote(p.path) or u)
        assert file.is_file(),(file,ref)
        if p.fragment:
            if file.name==u:assert unquote(p.fragment) in ids,(u,ref)
            else:assert unquote(p.fragment) in html.parse(str(file)).xpath('//@id'),(u,ref)
        count+=1
    print(u,len(d.xpath('//table')),'tables',len(d.xpath('//article//img')),'figures')
print(count,'local references OK,',len(idx),'sections indexed')
