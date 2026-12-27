/* A writer is a small figure and a short code, never "Person A" or "Speaker 1". The code is four characters of the writer's Parent ID (the same person, the same code,
   in every chat); with no ID, such as a voice on a recording, it is P1, P2 ... Only what is shown changes: the values the app works with stay as they are. */
(function(){ 'use strict';
 var RE=/\b(?:Person ([A-Z]{1,2}(?![A-Za-z])|\d{1,3})|Speaker (\d{1,2}))\b/g, COL=['#b8750a','#2f7d46','#a8432a','#6b5a1e','#8a4b12','#3f6b2a','#7a2f22','#545454'];
 var SVG='<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="8.5" r="4.2"/><path d="M4 21c.9-4.6 4-7 8-7s7.1 2.4 8 7z"/></svg>';
 function info(label){ var pid=null; try{ pid=typeof STM!=='undefined'&&STM&&STM.ids?STM.ids[label]:null; }catch(e){}
  var n=label.replace(/^\S+ /,''), k=/^\d/.test(n)?+n:n.split('').reduce(function(a,c){ return a*26+c.charCodeAt(0)-64; },0); return {code:pid?pid.slice(2,6):'P'+k,pid:pid||''}; }
 function colour(code){ var h=0; for(var i=0;i<code.length;i++) h=(h*31+code.charCodeAt(i))>>>0; return COL[h%COL.length]; }
 function chip(code,pid){ var s=document.createElement('span'); s.className='who-chip'; if(pid) s.title=pid; var i=document.createElement('i'); i.style.background=colour(code); i.innerHTML=SVG; var b=document.createElement('b'); b.textContent=code; s.append(i,b); return s; }
 function words(t){ return t.replace(RE,function(m){ return info(m).code; }); }
 var SKIP='script,style,textarea,input,[contenteditable="true"],.who-chip';
 function text(node){ var t=node.nodeValue, p=node.parentNode; RE.lastIndex=0; if(!p||!t||!RE.test(t)) return; if(p.nodeType===1&&p.closest&&p.closest(SKIP)) return;
  if(p.nodeName==='OPTION'){ if(!p.hasAttribute('value')) p.setAttribute('value',p.textContent); node.nodeValue=words(t); return; }
  if(p.namespaceURI!=='http://www.w3.org/1999/xhtml'){ node.nodeValue=words(t); return; }          /* drawings hold text only */
  var f=document.createDocumentFragment(), last=0, m; RE.lastIndex=0;
  while((m=RE.exec(t))){ if(m.index>last) f.append(t.slice(last,m.index)); var w=info(m[0]); f.append(chip(w.code,w.pid)); last=RE.lastIndex; }
  if(last<t.length) f.append(t.slice(last)); p.replaceChild(f,node); }
 var ATTR=['title','aria-label','data-tip'];
 function attrs(el){ ATTR.forEach(function(a){ var v=el.getAttribute(a); if(v){ var n=words(v); if(n!==v) el.setAttribute(a,n); } }); }
 function walk(root){ if(root.nodeType===3){ text(root); return; } if(root.nodeType!==1||root.matches(SKIP)) return; attrs(root);
  var w=document.createTreeWalker(root,5), list=[], n; while((n=w.nextNode())) list.push(n); list.forEach(function(x){ if(x.nodeType===3) text(x); else attrs(x); }); }
 var mo=new MutationObserver(function(ms){ ms.forEach(function(m){ if(m.type==='childList') m.addedNodes.forEach(walk); else if(m.type==='characterData') text(m.target); else attrs(m.target); }); });
 window.WHO={chip:chip,words:words};
 function start(){ walk(document.body); mo.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:ATTR}); }
 if(document.body) start(); else document.addEventListener('DOMContentLoaded',start);
})();
