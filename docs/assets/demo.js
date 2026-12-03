// Demo on GitHub Pages (built by tools/demo.py): nothing is sent anywhere. Forms, buttons that save and the
// questions to the bot only show a short notice. Loaded in the head, before the page is drawn and before script.js.
(function(){
var TEXT='Demo: nothing is saved here.';
function note(){var old=document.querySelector('.demo-toast');if(old)old.remove();
var t=document.createElement('div');t.className='toast demo-toast';t.setAttribute('role','status');t.textContent=TEXT;
document.body.appendChild(t)}
window.addEventListener('submit',function(ev){ev.preventDefault();ev.stopImmediatePropagation();note()},true);
HTMLFormElement.prototype.submit=function(){note()};
HTMLFormElement.prototype.requestSubmit=function(){note()};
// Questions to the bot get “not here”. Only the light/dark switch counts as saved: the demo keeps it in this browser.
window.fetch=function(url,o){var theme=o&&o.body&&String(o.body).indexOf('op=theme')>=0;
return Promise.resolve(new Response(JSON.stringify(theme?{ok:true,text:''}:{ok:false,text:TEXT}),
{headers:{'Content-Type':'application/json'}}))};
// Light or dark (My account → Appearance and the switch in the head) stays in this browser instead of the account, so
// the other demo pages follow. Set here in the head, so the page is drawn in it right away and doesn't flash.
var KEY='demo-theme',root=document.documentElement,saved=null;
try{saved=localStorage.getItem(KEY)}catch(e){}
if(saved==='light'||saved==='dark'){root.classList.remove('t-auto','t-light','t-dark');root.classList.add('t-'+saved);
  document.addEventListener('DOMContentLoaded',function(){
    var r=document.querySelector('input[name=theme][value="'+saved+'"]');if(r)r.checked=r.defaultChecked=true})}
window.addEventListener('change',function(ev){var i=ev.target;if(i.name!=='theme'||i.type!=='radio')return;
  try{if(i.value==='light'||i.value==='dark')localStorage.setItem(KEY,i.value);else localStorage.removeItem(KEY)}catch(e){}});
window.addEventListener('click',function(ev){var b=ev.target.closest&&ev.target.closest('.theme-switch button');
  if(b&&(b.value==='light'||b.value==='dark')){try{localStorage.setItem(KEY,b.value)}catch(e){}}});
})();
