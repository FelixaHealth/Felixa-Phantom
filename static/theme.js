var t=null;try{t=localStorage.getItem('felixa-theme')}catch(e){}
try{if(t!=='dark'&&t!=='light')t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':null;if(t)document.documentElement.dataset.theme=t}catch(e){}
try{var sd=sessionStorage.getItem('phantom-side');document.documentElement.dataset.side=sd==='open'||sd==='folded'?sd:(window.innerWidth<=900?'folded':'open')}catch(e){document.documentElement.dataset.side='open'}
try{if(sessionStorage.getItem('phantom-welcomed')!=='1')document.documentElement.classList.add('wl-on')}catch(e){}

/* Where the app is served from: at its own address the base is empty; behind the website it is /phantom/app. appPath(p) puts that base in front of an address that starts with / (idempotent), for addresses read from data-* attributes. */
window.appPath=function(p){try{if(typeof p!=='string'||p.charCodeAt(0)!==47||p.charCodeAt(1)===47)return p;var l=document.querySelector('link[rel="manifest"]');if(!l)return p;var b=new URL(l.getAttribute('href'),location.href).pathname.replace(/\/manifest\.webmanifest$/,'');return b&&p.indexOf(b+String.fromCharCode(47))!==0?b+p:p}catch(e){return p}};
