var t=null;try{t=localStorage.getItem('felixa-theme')}catch(e){}
try{if(t!=='dark'&&t!=='light')t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':null;if(t)document.documentElement.dataset.theme=t}catch(e){}
try{var s=localStorage.getItem('felixa-side');document.documentElement.dataset.side=s==='open'||s==='folded'?s:(window.innerWidth>900?'open':'folded')}catch(e){}
try{if(sessionStorage.getItem('phantom-welcomed')!=='1')document.documentElement.classList.add('wl-on')}catch(e){}
