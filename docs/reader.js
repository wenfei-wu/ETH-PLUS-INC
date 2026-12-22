'use strict';
const $=s=>document.querySelector(s);
const menu=$('#menu'), side=$('#side'), panel=$('dialog'), search=$('input'), result=$('section');
function drawer(on){
  side.classList.toggle('open',on);
  menu.setAttribute('aria-expanded',String(on));
}
menu.onclick=()=>drawer(!side.classList.contains('open'));
document.addEventListener('click',e=>{
  if(!menu.contains(e.target)&&(!side.contains(e.target)||e.target.closest('a')))drawer(false);
});
const toc=Array.from(document.querySelectorAll('.toc a'));
const targets=toc.map(a=>document.getElementById(decodeURIComponent(a.hash.slice(1))));
let last=-1;
function current(){
  let i=targets.findIndex(t=>t.getBoundingClientRect().top>120);
  i=i===-1?targets.length-1:i-1;
  if(last===i)return;
  toc[last]?.classList.remove('on');
  last=i;
  const a=toc[i];
  if(!a)return;
  a.classList.add('on');
  if(side.clientHeight && (a.offsetTop<side.scrollTop || a.offsetTop+a.offsetHeight>side.scrollTop+side.clientHeight))side.scrollTop=a.offsetTop-side.clientHeight/3;
}
window.addEventListener('scroll',current,{passive:true});
function reveal(){
  const t=document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if(!t)return;
  for(let p=t.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;
  t.scrollIntoView();
}
window.addEventListener('hashchange',reveal);
window.addEventListener('load',()=>{reveal();current()});
$('#print').onclick=()=>window.print();
function find(){
  result.replaceChildren();
  const q=search.value.trim().toLowerCase();
  if(!q){result.innerText='输入术语、字段或章节名，搜索总览与三册正文。';return}
  let hits=[];
  for(const [url,book,heading,body] of window.incIndex){
    const start=body.toLowerCase().indexOf(q),head=heading.toLowerCase().includes(q);
    if(head||start>=0)hits.push({url,book,heading,body,start,head});
  }
  hits.sort((a,b)=>Number(b.head)-Number(a.head));
  result.append('匹配 '+hits.length+' 个章节');
  for(const {url,book,heading,body,start} of hits){
    const a=document.createElement('a'),s=document.createElement('small');
    a.href=url;
    a.textContent=book+'　·　'+heading;
    if(start<0)s.textContent=body.slice(0,90);
    else{
      const mark=document.createElement('mark');
      mark.textContent=body.slice(start,start+q.length);
      s.append((start>35?'…':'')+body.slice(Math.max(0,start-35),start),mark,body.slice(start+q.length,start+q.length+60));
    }
    a.append(s);a.onclick=()=>panel.close();result.append(a);
  }
  result.scrollTop=0;
}
function show(){drawer(false);panel.showModal();search.focus();search.select();find()}
$('#find').onclick=show;
search.oninput=find;
search.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();result.querySelector('a')?.click()}};
window.addEventListener('keydown',e=>{
  if(e.key==='Escape')drawer(false);
  if(e.key==='/'&&!panel.open&&!e.metaKey&&!e.ctrlKey&&!e.altKey){e.preventDefault();show()}
});
let opened=[];
window.addEventListener('beforeprint',()=>{opened=Array.from(document.querySelectorAll('details:not([open])'));opened.forEach(el=>el.open=true)});
window.addEventListener('afterprint',()=>opened.forEach(el=>el.open=false));
