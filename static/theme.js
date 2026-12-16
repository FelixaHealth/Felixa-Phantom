var t=null;try{t=localStorage.getItem('felixa-theme')}catch(e){}
try{if(t!=='dark'&&t!=='light')t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':null;if(t)document.documentElement.dataset.theme=t}catch(e){}
try{var sd=sessionStorage.getItem('phantom-side');document.documentElement.dataset.side=sd==='open'||sd==='folded'?sd:(window.innerWidth<=900?'folded':'open')}catch(e){document.documentElement.dataset.side='open'}
try{if(sessionStorage.getItem('phantom-welcomed')!=='1')document.documentElement.classList.add('wl-on')}catch(e){}
