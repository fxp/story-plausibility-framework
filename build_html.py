#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将《园丁》markdown 渲染为「纸感书卷」风格单文件网页。
功能：阅读进度条 / 回顶 / 目录锚点 / 自动深色模式 / 批注（划线+评论，localStorage 持久化，导出修订建议 .md）。
"""
import re, html

SRC = "园丁.md"
OUT = "园丁.html"

with open(SRC, encoding="utf-8") as f:
    md = f.read()

lines = md.split("\n")

# ---------- 解析 ----------
acts = []
cur_act = None
cur_ch = None
para_buf, quote_buf = [], []
ending = None

def para_flush():
    global para_buf, ending
    if para_buf and cur_ch is not None:
        t = "\n".join(para_buf).strip()
        if t:
            if "全文完" in t:
                ending = t
            else:
                cur_ch["parts"].append(("p", html.escape(t)))
    para_buf = []

def quote_flush():
    global quote_buf
    if quote_buf and cur_act is not None and cur_ch is not None:
        cur_ch["parts"].append(("q", [html.escape(l) for l in quote_buf]))
    quote_buf = []

for line in lines:
    s = line.strip()
    if not s or s == "---":
        para_flush(); quote_flush(); continue
    if s.startswith("### "):
        para_flush(); quote_flush()
        t = s[4:].strip()
        m = re.match(r"^(N\d+)\s*·\s*(.+)$", t)
        label, name = (m.group(1), m.group(2)) if m else ("", t)
        cid = "ch-" + label.lower().replace(" ", "")
        if cur_act is None:
            cur_act = {"title": "", "chapters": []}; acts.append(cur_act)
        cur_ch = {"id": cid, "label": label, "name": name, "parts": []}
        cur_act["chapters"].append(cur_ch)
    elif s.startswith("## "):
        para_flush(); quote_flush()
        cur_act = {"title": s[3:].strip(), "chapters": []}
        acts.append(cur_act)
        cur_ch = None
    elif s.startswith("# "):
        para_flush(); quote_flush()
    elif s.startswith("> "):
        para_flush()
        quote_buf.append(s[2:])
    else:
        quote_flush()
        para_buf.append(line.rstrip())
para_flush(); quote_flush()

cjk = len(re.findall(r"[\u4e00-\u9fff]", md))
minutes = max(1, round(cjk / 500))
n_ch = sum(len(a["chapters"]) for a in acts)

# ---------- 目录 ----------
toc_blocks = []
for i, act in enumerate(acts):
    items = []
    for ch in act["chapters"]:
        items.append(
            f'<li><a href="#{ch["id"]}"><span class="n">{ch["label"]}</span>'
            f'<span>{html.escape(ch["name"])}</span></a></li>'
        )
    toc_blocks.append(
        f'<div class="toc-act"><p class="ta">{html.escape(act["title"])}</p>'
        f'<ul>{"".join(items)}</ul></div>'
    )
toc_html = "".join(toc_blocks)

# ---------- 正文 ----------
content = []
for i, act in enumerate(acts):
    content.append(
        f'<section class="act" id="act-{i+1}"><h2>{html.escape(act["title"])}</h2>'
    )
    for ch in act["chapters"]:
        parts = []
        for kind, val in ch["parts"]:
            if kind == "p":
                parts.append(f'<p class="body">{val}</p>')
            else:
                parts.append('<blockquote>' + "<br>".join(val) + "</blockquote>")
        content.append(
            f'<section class="chapter" id="{ch["id"]}">'
            f'<p class="chlabel">{ch["label"]}</p>'
            f'<h3>{html.escape(ch["name"])}</h3>'
            + "".join(parts) + "</section>"
        )
    content.append("</section>")
content_html = "\n".join(content)

if ending:
    content_html += f'<p class="endmark">{html.escape(ending)}</p>'

# ---------- 模板 ----------
TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>园丁</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@400;600;700;900&display=swap" rel="stylesheet">
<style>
:root{
  --paper:#f6f2e9;
  --paper-2:#eee9dc;
  --ink:#2a2520;
  --ink-2:#5c564b;
  --ink-3:#948c7e;
  --cinnabar:#a83e34;
  --hairline:#ddd4c2;
  --serif:"Noto Serif SC","Songti SC","STSong","SimSun",serif;
  --mono:"SF Mono","JetBrains Mono",Menlo,Consolas,monospace;
  --grain-opacity:.05;
}
@media (prefers-color-scheme:dark){
  :root{
    --paper:#171511;
    --paper-2:#201d17;
    --ink:#d5cfc1;
    --ink-2:#a29b8d;
    --ink-3:#6f695d;
    --cinnabar:#c4655a;
    --hairline:#37332b;
    --grain-opacity:.07;
  }
}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
body{
  background:var(--paper);color:var(--ink);
  font-family:var(--serif);
  font-size:17px;line-height:2.05;letter-spacing:.015em;
  text-rendering:optimizeLegibility;
}
::selection{background:rgba(168,62,52,.22)}
body::before{
  content:"";position:fixed;inset:0;z-index:50;pointer-events:none;
  opacity:var(--grain-opacity);
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
}
.progress{position:fixed;top:0;left:0;right:0;height:3px;z-index:100}
.progress b{display:block;height:100%;width:0;background:var(--cinnabar)}
.page{max-width:44em;margin:0 auto;padding:0 1.6em}
/* 封面 */
.cover{padding:7.5em 0 5.5em;text-align:center}
.seal{
  width:58px;height:58px;margin:0 auto 2.6em;
  background:var(--cinnabar);color:#f6f2e9;
  display:flex;align-items:center;justify-content:center;
  font-size:30px;font-weight:700;border-radius:6px;
  transform:rotate(-3deg);
  box-shadow:0 3px 14px rgba(168,62,52,.30);
}
h1{
  font-size:clamp(2.5rem,7vw,3.5rem);font-weight:900;
  letter-spacing:.5em;text-indent:.5em;color:var(--ink);
}
.subtitle{margin-top:1.7em;color:var(--ink-3);font-size:.8rem;letter-spacing:.3em;text-indent:.3em}
.epigraph{margin:4.4em auto 0;max-width:25em;color:var(--ink-2);font-size:.95rem;letter-spacing:.08em}
.epigraph::before,.epigraph::after{content:"";display:block;width:2.6em;height:1px;background:var(--hairline);margin:0 auto}
.epigraph::before{margin-bottom:1.7em}
.epigraph::after{margin-top:1.7em}
/* 目录 */
.toc{
  margin:0 auto 3em;padding:2.8em 2.4em;
  background:var(--paper-2);border:1px solid var(--hairline);border-radius:10px;
}
.toc>h2{
  text-align:center;font-size:.92rem;font-weight:600;color:var(--ink-2);
  letter-spacing:.6em;text-indent:.6em;margin-bottom:2.2em;
}
.toc-grid{display:grid;grid-template-columns:1fr 1fr;gap:2.1em 2.8em}
.toc-act .ta{
  font-size:.78rem;color:var(--cinnabar);font-weight:600;
  letter-spacing:.22em;margin-bottom:1em;
}
.toc ul{list-style:none}
.toc li{margin:.18em 0}
.toc a{
  display:flex;align-items:baseline;gap:.75em;
  text-decoration:none;color:var(--ink-2);font-size:.93rem;
  transition:color .15s;
}
.toc a .n{font-family:var(--mono);font-size:.66rem;color:var(--ink-3);min-width:2.7em;letter-spacing:.04em}
.toc a:hover{color:var(--cinnabar)}
/* 幕 */
.act{margin-top:5.5em}
.act>h2{
  text-align:center;font-size:1.02rem;font-weight:600;color:var(--ink-2);
  letter-spacing:.55em;text-indent:.55em;
  padding:1.7em 0;border-top:1px solid var(--hairline);
  border-bottom:1px solid var(--hairline);
}
/* 章 */
.chapter{margin:4.6em 0 0;scroll-margin-top:1.5em}
.chlabel{
  font-family:var(--mono);font-size:.66rem;color:var(--cinnabar);
  letter-spacing:.42em;margin-bottom:.5em;
}
.chapter>h3{
  font-size:1.45rem;font-weight:700;letter-spacing:.12em;color:var(--ink);
  margin-bottom:1.9em;
}
.chapter>h3::after{
  content:"";display:block;width:2.5em;height:2px;
  background:var(--cinnabar);margin-top:1em;
}
.chapter p.body{
  text-indent:2em;margin:0 0 .38em;
  text-align:justify;text-justify:inter-ideograph;
  orphans:3;widows:3;
}
.chapter>h3+p.body{text-indent:0}
.chapter blockquote{
  margin:2.3em 0;padding:1.35em 1.6em;
  border-left:2px solid var(--cinnabar);
  background:var(--paper-2);border-radius:0 8px 8px 0;
  font-family:var(--mono);font-size:.8rem;line-height:2;
  color:var(--ink-2);letter-spacing:0;
}
.endmark{
  text-align:center;margin:6.5em 0 1em;
  color:var(--ink-2);font-size:.9rem;letter-spacing:.45em;text-indent:.45em;
}
footer{
  margin:4.5em 0 6.5em;text-align:center;
  color:var(--ink-3);font-size:.72rem;letter-spacing:.28em;text-indent:.28em;
}
#toTop{
  position:fixed;right:1.5em;bottom:1.5em;z-index:60;
  width:42px;height:42px;border-radius:50%;
  border:1px solid var(--hairline);background:var(--paper-2);color:var(--ink-3);
  font-size:1rem;cursor:pointer;
  opacity:0;transform:translateY(10px);transition:all .25s;pointer-events:none;
}
#toTop.show{opacity:1;transform:none;pointer-events:auto}
#toTop:hover{color:var(--cinnabar);border-color:var(--cinnabar)}

/* ================= 批注系统 ================= */
mark.hl{
  background:linear-gradient(to top, rgba(168,62,52,.32) 14%, transparent 14%);
  color:inherit;padding:.05em 0;cursor:pointer;border-radius:2px;
}
mark.hl:hover{ background:linear-gradient(to top, rgba(168,62,52,.52) 20%, transparent 20%); }
mark.hl.flash{ animation:hlflash 1.3s ease; }
@keyframes hlflash{
  0%,55%{ background:rgba(168,62,52,.42); }
  100%{ background:linear-gradient(to top, rgba(168,62,52,.32) 14%, transparent 14%); }
}
/* 选中工具条 */
.selbar{
  position:fixed;z-index:90;transform:translate(-50%,-100%);
  display:flex;gap:2px;background:var(--ink);color:var(--paper);
  padding:4px;border-radius:9px;
  box-shadow:0 6px 24px rgba(0,0,0,.28);
  opacity:0;pointer-events:none;transition:opacity .15s;
}
.selbar.show{opacity:1;pointer-events:auto}
.selbar button{
  background:none;border:0;color:inherit;cursor:pointer;
  font-family:var(--serif);font-size:.8rem;letter-spacing:.12em;
  padding:.4em 1em;border-radius:6px;
}
.selbar button:hover{background:var(--cinnabar);color:#f6f2e9}
/* 评论弹层 */
.cmpop{
  position:fixed;z-index:95;width:min(340px,calc(100vw - 24px));
  background:var(--paper-2);border:1px solid var(--hairline);border-radius:12px;
  box-shadow:0 12px 40px rgba(0,0,0,.2);padding:16px;
  opacity:0;pointer-events:none;transform:translateY(8px);transition:.18s;
}
.cmpop.show{opacity:1;pointer-events:auto;transform:none}
.cmpop-quote{
  font-size:.78rem;color:var(--ink-3);line-height:1.75;margin-bottom:.9em;
  max-height:4.6em;overflow:hidden;
  border-left:2px solid var(--cinnabar);padding-left:.85em;
}
.cmpop textarea{
  width:100%;min-height:88px;resize:vertical;
  background:var(--paper);color:var(--ink);
  border:1px solid var(--hairline);border-radius:8px;
  padding:.7em .95em;font-family:var(--serif);font-size:.88rem;line-height:1.8;
}
.cmpop textarea:focus{outline:none;border-color:var(--cinnabar)}
.cmpop-actions{display:flex;gap:8px;justify-content:flex-end;margin-top:10px}
.cmpop-actions button{
  font-family:var(--serif);font-size:.8rem;letter-spacing:.1em;
  padding:.5em 1.15em;border-radius:6px;cursor:pointer;
  border:1px solid var(--hairline);background:var(--paper);color:var(--ink-2);
}
.cmpop-actions .primary{background:var(--cinnabar);border-color:var(--cinnabar);color:#f6f2e9}
.cmpop-actions .primary:hover{opacity:.9}
.cmpop-actions .danger{color:var(--cinnabar);border-color:var(--cinnabar);margin-right:auto;background:transparent}
/* 批注入口按钮 */
.ann-fab{
  position:fixed;left:1.5em;bottom:1.5em;z-index:70;
  height:46px;padding:0 1.1em 0 1.3em;border-radius:99px;border:0;cursor:pointer;
  background:var(--ink);color:var(--paper);
  font-family:var(--serif);font-size:.82rem;letter-spacing:.15em;
  display:flex;align-items:center;gap:.55em;
  box-shadow:0 4px 16px rgba(0,0,0,.22);transition:background .2s;
}
.ann-fab:hover{background:var(--cinnabar)}
.ann-fab .cnt{
  font-family:var(--mono);font-size:.62rem;
  background:var(--cinnabar);color:#f6f2e9;
  min-width:17px;height:17px;border-radius:99px;
  display:none;align-items:center;justify-content:center;padding:0 4px;
}
.ann-fab.has .cnt{display:inline-flex}
/* 批注侧栏 */
.ann-panel{
  position:fixed;top:0;right:0;bottom:0;width:min(400px,94vw);z-index:80;
  background:var(--paper);border-left:1px solid var(--hairline);
  box-shadow:-16px 0 48px rgba(0,0,0,.14);
  transform:translateX(103%);transition:transform .3s cubic-bezier(.2,.8,.2,1);
  display:flex;flex-direction:column;
}
.ann-panel.open{transform:none}
.ann-panel header{
  display:flex;align-items:center;justify-content:space-between;
  padding:1.15em 1.4em;border-bottom:1px solid var(--hairline);
}
.ann-panel header h2{font-size:.95rem;letter-spacing:.4em;text-indent:.4em;color:var(--ink-2);font-weight:600}
#annClose{background:none;border:0;font-size:1.35rem;color:var(--ink-3);cursor:pointer;line-height:1;padding:.15em .3em}
#annClose:hover{color:var(--cinnabar)}
.ann-tools{display:flex;gap:.6em;padding:.9em 1.4em;border-bottom:1px solid var(--hairline)}
.ann-tools button{
  flex:1;font-family:var(--serif);font-size:.76rem;letter-spacing:.06em;
  padding:.55em 0;border-radius:6px;cursor:pointer;
  border:1px solid var(--hairline);background:var(--paper-2);color:var(--ink-2);
}
#annExport{border-color:var(--cinnabar);color:var(--cinnabar)}
#annExport:hover{background:var(--cinnabar);color:#f6f2e9}
#annClear:hover{border-color:var(--cinnabar);color:var(--cinnabar)}
.ann-panel ul{list-style:none;overflow-y:auto;flex:1;padding:.3em 0}
.ann-panel ul::-webkit-scrollbar{width:6px}
.ann-panel ul::-webkit-scrollbar-thumb{background:var(--hairline);border-radius:3px}
.ann-panel li{
  padding:1em 1.4em 1.1em;border-bottom:1px solid var(--hairline);
  cursor:pointer;transition:background .15s;
}
.ann-panel li:hover{background:var(--paper-2)}
.ann-quote{font-size:.85rem;color:var(--ink);line-height:1.8}
.ann-comment{margin-top:.5em;font-size:.84rem;color:var(--cinnabar);line-height:1.7}
.ann-comment.none{color:var(--ink-3)}
.ann-meta{
  margin-top:.6em;font-size:.68rem;color:var(--ink-3);
  display:flex;justify-content:space-between;align-items:center;letter-spacing:.05em;
}
.ann-meta .del{background:none;border:0;color:var(--ink-3);font-size:.68rem;cursor:pointer;letter-spacing:.1em;padding:.2em .4em}
.ann-meta .del:hover{color:var(--cinnabar)}
.ann-empty{padding:3.2em 2em;text-align:center;color:var(--ink-3);font-size:.82rem;line-height:2.3}
/* 首次提示 */
.hint{
  position:fixed;left:50%;bottom:2em;transform:translate(-50%,16px);z-index:70;
  background:var(--ink);color:var(--paper);font-size:.78rem;letter-spacing:.1em;
  padding:.7em 1.5em;border-radius:99px;opacity:0;transition:.4s;pointer-events:none;
}
.hint.show{opacity:.94;transform:translate(-50%,0)}

@media (max-width:640px){
  body{font-size:16px;line-height:2}
  .page{padding:0 1.15em}
  .cover{padding-top:5.2em}
  .toc{padding:2em 1.5em}
  .toc-grid{grid-template-columns:1fr;gap:1.8em}
  .act{margin-top:4em}
  .chapter{margin:3.6em 0 0}
}
</style>
</head>
<body>
<div class="progress"><b id="pbar"></b></div>
<div class="page">

<header class="cover">
  <div class="seal" aria-hidden="true">园</div>
  <h1>园丁</h1>
  <p class="subtitle">__NCH__ 章 · 约 __CJK__ 字 · __MIN__ 分钟</p>
  <div class="epigraph">
    <p>那张网什么都看得见，唯独看不见人心。</p>
  </div>
</header>

<nav class="toc" aria-label="目录">
  <h2>目 录</h2>
  <div class="toc-grid">__TOC__</div>
</nav>

<main>
__CONTENT__
</main>

<footer>《园丁》 · 十八章</footer>
</div>

<button id="toTop" title="回到顶部" aria-label="回到顶部">↑</button>

<!-- 批注系统 -->
<div id="selbar" class="selbar" role="toolbar" aria-label="划线工具">
  <button data-act="hl">划线</button>
  <button data-act="cm">评论</button>
</div>

<div id="cmpop" class="cmpop" role="dialog" aria-label="批注编辑">
  <p class="cmpop-quote" id="cmQuote"></p>
  <textarea id="cmText" placeholder="写下你的想法或修改建议…（⌘/Ctrl + Enter 保存）"></textarea>
  <div class="cmpop-actions">
    <button id="cmDelete" class="danger">删除批注</button>
    <button id="cmCancel">取消</button>
    <button id="cmSave" class="primary">保存</button>
  </div>
</div>

<button id="annFab" class="ann-fab" aria-label="打开批注列表">批注<span id="annCount" class="cnt">0</span></button>

<aside id="annPanel" class="ann-panel" aria-label="批注列表">
  <header>
    <h2>批 注</h2>
    <button id="annClose" aria-label="关闭">×</button>
  </header>
  <div class="ann-tools">
    <button id="annExport">导出修订建议 (.md)</button>
    <button id="annClear">清空全部</button>
  </div>
  <ul id="annList"></ul>
  <p id="annEmpty" class="ann-empty">还没有批注。<br>选中正文任意文字，即可划线、评论。<br>批注保存在本机浏览器中。</p>
</aside>

<div id="hint" class="hint">提示：选中正文文字，可划线并添加批注</div>

<script>
(function(){
  /* ---------- 进度条 / 回顶 ---------- */
  var bar=document.getElementById('pbar'),toTop=document.getElementById('toTop');
  function onScroll(){
    var h=document.documentElement,max=h.scrollHeight-h.clientHeight;
    bar.style.width=(max>0?(h.scrollTop/max*100):0)+'%';
    toTop.classList.toggle('show',h.scrollTop>520);
  }
  window.addEventListener('scroll',onScroll,{passive:true});onScroll();
  toTop.addEventListener('click',function(){window.scrollTo({top:0,behavior:'smooth'});});

  /* ---------- 批注系统 ---------- */
  var KEY='yuan-ding-annotations';
  var anns=[];
  try{anns=JSON.parse(localStorage.getItem(KEY))||[];}catch(e){anns=[];}

  var selbar=document.getElementById('selbar');
  var cmpop=document.getElementById('cmpop');
  var cmQuote=document.getElementById('cmQuote');
  var cmText=document.getElementById('cmText');
  var cmSave=document.getElementById('cmSave');
  var cmCancel=document.getElementById('cmCancel');
  var cmDelete=document.getElementById('cmDelete');
  var panel=document.getElementById('annPanel');
  var fab=document.getElementById('annFab');
  var listEl=document.getElementById('annList');
  var emptyEl=document.getElementById('annEmpty');
  var countEl=document.getElementById('annCount');
  var pendingInfo=null;   // 待创建批注的选择信息
  var editing=null;       // 正在查看/编辑的批注
  var MAIN=document.querySelector('main');

  var SYNC=(location.protocol==='http:')?'/api/anns':'http://127.0.0.1:8642/api/anns';
  var syncTimer=null;
  function persist(){
    localStorage.setItem(KEY,JSON.stringify(anns));
    if(syncTimer)clearTimeout(syncTimer);
    syncTimer=setTimeout(function(){
      try{
        fetch(SYNC,{method:'POST',headers:{'Content-Type':'text/plain'},body:JSON.stringify(anns)})
          .catch(function(){});
      }catch(e){}
    },400);
  }
  function uid(){return 'a'+Date.now().toString(36)+Math.random().toString(36).slice(2,7);}
  function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function fmtTime(t){var d=new Date(t),p=function(n){return(n<10?'0':'')+n;};return(d.getMonth()+1)+'-'+p(d.getDate())+' '+p(d.getHours())+':'+p(d.getMinutes());}
  function findAnn(id){for(var i=0;i<anns.length;i++){if(anns[i].id===id)return anns[i];}return null;}

  /* ----- 文本定位工具（基于章节全文的字符偏移，mark 包裹不改变 textContent，故偏移稳定） ----- */
  function textNodes(root){var w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),a=[];while(w.nextNode())a.push(w.currentNode);return a;}
  function fullText(root){return textNodes(root).map(function(n){return n.data;}).join('');}
  function nodeOffset(root,node){
    var ns=textNodes(root),g=0;
    for(var i=0;i<ns.length;i++){if(ns[i]===node)return g;g+=ns[i].data.length;}
    return -1;
  }
  function rangeFromOffsets(root,start,end){
    var ns=textNodes(root),g=0,s=null,e=null,so=0,eo=0;
    for(var i=0;i<ns.length;i++){
      var n=ns[i],len=n.data.length;
      if(s===null&&start>=g&&start<=g+len){s=n;so=start-g;}
      if(e===null&&end>=g&&end<=g+len){e=n;eo=end-g;}
      g+=len;
      if(s!==null&&e!==null)break;
    }
    if(s===null||e===null)return null;
    var r=document.createRange();r.setStart(s,so);r.setEnd(e,eo);return r;
  }
  function wrapRange(chapter,range,id){
    var ns=textNodes(chapter);
    for(var i=0;i<ns.length;i++){
      var node=ns[i];
      if(!range.intersectsNode(node))continue;
      var s=0,e=node.data.length;
      if(node===range.startContainer)s=range.startOffset;
      if(node===range.endContainer)e=range.endOffset;
      if(e<=s)continue;
      var frag=node.splitText(s);
      if(e-s<frag.data.length)frag.splitText(e-s);
      var mark=document.createElement('mark');
      mark.className='hl';mark.setAttribute('data-ann',id);
      if(frag.parentNode)frag.parentNode.replaceChild(mark,frag);
      mark.appendChild(frag);
    }
  }
  function anchorFromRange(chapter,range){
    var ft=fullText(chapter),s=-1,e=-1;
    var sc=range.startContainer,ec=range.endContainer;
    if(sc.nodeType===3&&ec.nodeType===3){
      var so=nodeOffset(chapter,sc),eo=nodeOffset(chapter,ec);
      if(so>=0&&eo>=0){s=so+range.startOffset;e=eo+range.endOffset;}
    }
    var text=range.toString();
    if(!(s>=0&&e>s&&ft.slice(s,e)===text)){
      var idx=ft.indexOf(text);
      if(idx<0)return null;
      s=idx;e=idx+text.length;
    }
    text=ft.slice(s,e);
    if(!text||text.replace(/\s/g,'').length<2)return null;
    return{start:s,end:e,text:text};
  }

  /* ----- 选中信息 ----- */
  function selInfo(){
    var sel=window.getSelection();
    if(!sel||sel.isCollapsed||sel.rangeCount===0)return null;
    var range=sel.getRangeAt(0);
    var n1=range.startContainer,n2=range.endContainer;
    var el1=n1.nodeType===3?n1.parentNode:n1;
    var el2=n2.nodeType===3?n2.parentNode:n2;
    if(!el1.closest||!el2.closest)return null;
    var c1=el1.closest('.chapter'),c2=el2.closest('.chapter');
    if(!c1||c1!==c2)return null;
    var a=anchorFromRange(c1,range);
    if(!a)return null;
    var lb=c1.querySelector('.chlabel'),tt=c1.querySelector('h3');
    return{chapter:c1,chapterId:c1.id,
      chapterName:(lb?lb.textContent+' · ':'')+(tt?tt.textContent:''),
      anchor:a,text:a.text};
  }

  /* ----- 工具条定位 ----- */
  function showSelbarFromSelection(){
    var info=selInfo();
    if(!info){hideSelbar();return;}
    pendingInfo=info;
    var r=window.getSelection().getRangeAt(0).getBoundingClientRect();
    var x=Math.min(Math.max(r.left+r.width/2,100),window.innerWidth-100);
    var y=Math.max(r.top-8,14);
    selbar.style.left=x+'px';selbar.style.top=y+'px';
    selbar.classList.add('show');
  }
  function hideSelbar(){selbar.classList.remove('show');}
  function withinUI(ev){
    var t=ev.target;
    return t&&t.closest&&(t.closest('.selbar')||t.closest('.cmpop')||t.closest('.ann-panel')||t.closest('.ann-fab'));
  }
  document.addEventListener('mouseup',function(ev){
    if(withinUI(ev))return;
    setTimeout(showSelbarFromSelection,10);
  });
  document.addEventListener('touchend',function(ev){
    if(withinUI(ev))return;
    setTimeout(showSelbarFromSelection,60);
  });
  selbar.addEventListener('mousedown',function(ev){ev.preventDefault();});
  window.addEventListener('scroll',hideSelbar,{passive:true});
  document.addEventListener('mousedown',function(ev){
    if(ev.target.closest&&ev.target.closest('.selbar'))return;
    hideSelbar();
  });

  /* ----- 新建批注 ----- */
  selbar.addEventListener('click',function(ev){
    var b=ev.target.closest('button');
    if(!b||!pendingInfo)return;
    var act=b.getAttribute('data-act');
    hideSelbar();
    if(act==='hl'){
      addAnnotation(pendingInfo,'');
      pendingInfo=null;
      window.getSelection().removeAllRanges();
    }else if(act==='cm'){
      openNewComment(pendingInfo);
    }
  });
  function addAnnotation(info,comment){
    var id=uid();
    var ann={id:id,chapterId:info.chapterId,chapterName:info.chapterName,
      start:info.anchor.start,end:info.anchor.end,text:info.text,
      comment:comment||'',createdAt:Date.now()};
    anns.push(ann);
    var r=rangeFromOffsets(info.chapter,ann.start,ann.end);
    if(r)wrapRange(info.chapter,r,id);
    persist();renderList();
    return ann;
  }

  /* ----- 评论弹层 ----- */
  function placePop(rect){
    var w=Math.min(340,window.innerWidth-24);
    var x=rect.left+rect.width/2-w/2;
    x=Math.min(Math.max(x,12),window.innerWidth-w-12);
    var y=rect.bottom+10;
    if(y+240>window.innerHeight)y=Math.max(rect.top-244,12);
    cmpop.style.left=x+'px';cmpop.style.top=y+'px';cmpop.style.width=w+'px';
  }
  function openNewComment(info){
    editing=null;pendingInfo=info;
    cmQuote.textContent='“'+(info.text.length>90?info.text.slice(0,90)+'…':info.text)+'”';
    cmText.value='';
    cmDelete.style.display='none';
    var r=window.getSelection().getRangeAt(0).getBoundingClientRect();
    placePop(r);
    cmpop.classList.add('show');
    setTimeout(function(){cmText.focus();},60);
  }
  function openEditComment(ann,rect){
    editing=ann;pendingInfo=null;
    cmQuote.textContent='“'+(ann.text.length>90?ann.text.slice(0,90)+'…':ann.text)+'”';
    cmText.value=ann.comment||'';
    cmDelete.style.display='';
    placePop(rect);
    cmpop.classList.add('show');
    setTimeout(function(){cmText.focus();},60);
  }
  cmSave.addEventListener('click',function(){
    if(pendingInfo){
      addAnnotation(pendingInfo,cmText.value.trim());
      pendingInfo=null;
      window.getSelection().removeAllRanges();
    }else if(editing){
      editing.comment=cmText.value.trim();
      persist();renderList();
    }
    cmpop.classList.remove('show');editing=null;
  });
  cmCancel.addEventListener('click',function(){
    pendingInfo=null;editing=null;cmpop.classList.remove('show');
  });
  cmDelete.addEventListener('click',function(){
    if(editing)removeAnnotation(editing.id);
    pendingInfo=null;editing=null;cmpop.classList.remove('show');
  });
  cmText.addEventListener('keydown',function(ev){
    if((ev.metaKey||ev.ctrlKey)&&ev.key==='Enter')cmSave.click();
  });
  document.addEventListener('mousedown',function(ev){
    if(withinUI(ev))return;
    if(cmpop.classList.contains('show')){cmpop.classList.remove('show');pendingInfo=null;editing=null;}
  });

  /* ----- 点击已有划线 ----- */
  MAIN.addEventListener('click',function(ev){
    var mark=ev.target.closest('mark.hl');
    if(!mark)return;
    var ann=findAnn(mark.getAttribute('data-ann'));
    if(!ann)return;
    openEditComment(ann,mark.getBoundingClientRect());
  });

  /* ----- 删除 ----- */
  function removeAnnotation(id){
    anns=anns.filter(function(a){return a.id!==id;});
    var marks=document.querySelectorAll('mark.hl[data-ann="'+id+'"]');
    for(var i=0;i<marks.length;i++){
      var m=marks[i],p=m.parentNode;
      while(m.firstChild)p.insertBefore(m.firstChild,m);
      p.removeChild(m);p.normalize();
    }
    persist();renderList();
  }

  /* ----- 侧栏渲染 ----- */
  function renderList(){
    countEl.textContent=anns.length;
    fab.classList.toggle('has',anns.length>0);
    listEl.innerHTML='';
    emptyEl.style.display=anns.length?'none':'block';
    var order={};
    var chs=document.querySelectorAll('.chapter');
    for(var i=0;i<chs.length;i++)order[chs[i].id]=i;
    var sorted=anns.slice().sort(function(a,b){
      var oa=(order[a.chapterId]!==undefined)?order[a.chapterId]:999;
      var ob=(order[b.chapterId]!==undefined)?order[b.chapterId]:999;
      return oa-ob||(a.start-b.start);
    });
    sorted.forEach(function(a){
      var li=document.createElement('li');
      li.innerHTML='<p class="ann-quote">“'+esc(a.text.length>72?a.text.slice(0,72)+'…':a.text)+'”</p>'
        +(a.comment?'<p class="ann-comment">'+esc(a.comment)+'</p>'
                   :'<p class="ann-comment none">（仅划线，无评论）</p>')
        +'<p class="ann-meta"><span>'+esc(a.chapterName)+' · '+fmtTime(a.createdAt)+'</span>'
        +'<button class="del">删除</button></p>';
      li.addEventListener('click',function(ev){
        if(ev.target.closest('.del')){removeAnnotation(a.id);return;}
        scrollToAnn(a.id);
      });
      listEl.appendChild(li);
    });
  }
  function scrollToAnn(id){
    var m=document.querySelector('mark.hl[data-ann="'+id+'"]');
    if(!m){
      var a=findAnn(id);
      if(a){var c=document.getElementById(a.chapterId);if(c)c.scrollIntoView({behavior:'smooth',block:'start'});}
      return;
    }
    panel.classList.remove('open');
    m.scrollIntoView({behavior:'smooth',block:'center'});
    m.classList.add('flash');
    setTimeout(function(){m.classList.remove('flash');},1400);
  }

  /* ----- 侧栏开关 ----- */
  fab.addEventListener('click',function(){panel.classList.add('open');});
  document.getElementById('annClose').addEventListener('click',function(){panel.classList.remove('open');});
  document.addEventListener('keydown',function(ev){
    if(ev.key==='Escape'){cmpop.classList.remove('show');panel.classList.remove('open');hideSelbar();}
  });

  /* ----- 导出修订建议 ----- */
  document.getElementById('annExport').addEventListener('click',function(){
    if(!anns.length){alert('还没有批注可导出。');return;}
    var groups={};
    anns.forEach(function(a){(groups[a.chapterId]=groups[a.chapterId]||[]).push(a);});
    var L=['# 《园丁》 · 修订建议','',
      '> 来自网页批注 · 共 '+anns.length+' 条 · 导出于 '+new Date().toLocaleString('zh-CN'),''];
    Object.keys(groups).forEach(function(cid){
      var list=groups[cid];
      L.push('## '+list[0].chapterName,'');
      list.forEach(function(a,i){
        L.push((i+1)+'. 原文：');
        L.push('   > '+a.text.replace(/\n/g,' '));
        L.push('');
        if(a.comment){L.push('   建议：'+a.comment.replace(/\n/g,' '));L.push('');}
        else{L.push('   （仅划线，无评论）');L.push('');}
      });
    });
    var blob=new Blob([L.join('\n')],{type:'text/markdown;charset=utf-8'});
    var link=document.createElement('a');
    link.href=URL.createObjectURL(blob);
    link.download='园丁-修订建议.md';
    document.body.appendChild(link);link.click();
    setTimeout(function(){URL.revokeObjectURL(link.href);link.remove();},600);
  });

  /* ----- 清空 ----- */
  document.getElementById('annClear').addEventListener('click',function(){
    if(!anns.length)return;
    if(!confirm('确定清空全部 '+anns.length+' 条批注？此操作不可恢复。'))return;
    anns=[];
    var marks=document.querySelectorAll('mark.hl');
    for(var i=0;i<marks.length;i++){
      var m=marks[i],p=m.parentNode;
      while(m.firstChild)p.insertBefore(m.firstChild,m);
      p.removeChild(m);p.normalize();
    }
    persist();renderList();
  });

  /* ----- 恢复已存批注 ----- */
  function restoreAnns(){
    var marks=document.querySelectorAll('mark.hl');
    for(var i=0;i<marks.length;i++){
      var m=marks[i],p=m.parentNode;
      while(m.firstChild)p.insertBefore(m.firstChild,m);
      p.removeChild(m);p.normalize();
    }
    var byChapter={};
    anns.forEach(function(a){(byChapter[a.chapterId]=byChapter[a.chapterId]||[]).push(a);});
    Object.keys(byChapter).forEach(function(cid){
      var chapter=document.getElementById(cid);
      if(!chapter)return;
      var ft=fullText(chapter);
      var items=byChapter[cid].map(function(a){
        var r=null;
        if(typeof a.start==='number'&&ft.slice(a.start,a.end)===a.text){
          r=rangeFromOffsets(chapter,a.start,a.end);
        }
        if(!r){
          var idx=ft.indexOf(a.text);
          if(idx>=0){a.start=idx;a.end=idx+a.text.length;r=rangeFromOffsets(chapter,idx,a.end);}
        }
        return{a:a,r:r};
      });
      items.forEach(function(it){
        if(it.r){wrapRange(chapter,it.r,it.a.id);}
      });
    });
    renderList();
  }
  /* 本地为空时，从中转服务恢复批注（换浏览器/换设备后自动拉取） */
  if(!anns.length){
    try{
      fetch(SYNC).then(function(r){return r.ok?r.json():null;}).then(function(d){
        if(Array.isArray(d)&&d.length){anns=d;restoreAnns();}
      }).catch(function(){});
    }catch(e){}
  }
  restoreAnns();

  /* ----- 首次使用提示 ----- */
  if(!localStorage.getItem('yuan-ding-hinted')){
    localStorage.setItem('yuan-ding-hinted','1');
    var hint=document.getElementById('hint');
    hint.classList.add('show');
    setTimeout(function(){hint.classList.remove('show');},5200);
  }
})();
</script>
</body>
</html>
"""

final = (
    TEMPLATE
    .replace("__TOC__", toc_html)
    .replace("__CONTENT__", content_html)
    .replace("__NCH__", str(n_ch))
    .replace("__CJK__", f"{cjk:,}")
    .replace("__MIN__", str(minutes))
)

with open(OUT, "w", encoding="utf-8") as f:
    f.write(final)

print("已生成:", OUT)
print(f"幕数: {len(acts)} | 章节数: {n_ch} | 正文约 {cjk:,} 字 | 约 {minutes} 分钟")
print("批注功能：划线 / 评论 / localStorage 持久化 / 导出修订建议 .md / 侧栏管理")
