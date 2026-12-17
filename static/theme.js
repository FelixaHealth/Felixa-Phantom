var t=null;try{t=localStorage.getItem('felixa-theme')}catch(e){}
try{if(t!=='dark'&&t!=='light')t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':null;if(t)document.documentElement.dataset.theme=t}catch(e){}
try{var sd=sessionStorage.getItem('phantom-side');document.documentElement.dataset.side=sd==='open'||sd==='folded'?sd:(window.innerWidth<=900?'folded':'open')}catch(e){document.documentElement.dataset.side='open'}
try{if(sessionStorage.getItem('phantom-welcomed')!=='1'){document.documentElement.classList.add('wl-on');var ws=document.createElement('style');ws.textContent='html.wl-on,html.wl-on body{background:#242e22!important;overflow:hidden!important;overflow-x:clip!important;scrollbar-width:none}html.wl-on::-webkit-scrollbar,html.wl-on body::-webkit-scrollbar{display:none}';document.head.appendChild(ws)}}catch(e){}

/* Where the app is served from: at its own address the base is empty; behind the website it is /phantom/app. appPath(p) puts that base in front of an address that starts with / (idempotent), for addresses read from data-* attributes. */
window.appPath=function(p){try{if(typeof p!=='string'||p.charCodeAt(0)!==47||p.charCodeAt(1)===47)return p;var l=document.querySelector('link[rel="manifest"]');if(!l)return p;var b=new URL(l.getAttribute('href'),location.href).pathname.replace(/\/manifest\.webmanifest$/,'');return b&&p.indexOf(b+String.fromCharCode(47))!==0?b+p:p}catch(e){return p}};
/* Behind the website the proxy moves only the page words it knows under /phantom/app. Every link and form of this app is moved here too, before it is shown and again at the moment it is used, so a page the proxy has never heard of (database, communities, organization, compare) cannot land on the website's 404. */
(function(){function fix(el,a){try{var v=el.getAttribute(a);if(v&&window.appPath){var w=window.appPath(v);if(w!==v)el.setAttribute(a,w)}}catch(e){}}
function all(){var i,n=document.querySelectorAll('a[href]');for(i=0;i<n.length;i++)fix(n[i],'href');n=document.querySelectorAll('form[action]');for(i=0;i<n.length;i++)fix(n[i],'action')}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',all);else all();
document.addEventListener('click',function(e){var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;if(a)fix(a,'href')},true);
document.addEventListener('submit',function(e){if(e.target&&e.target.getAttribute)fix(e.target,'action')},true)})();
