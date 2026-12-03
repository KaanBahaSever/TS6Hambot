// Demo on GitHub Pages (built by tools/demo.py): nothing is sent anywhere. Forms, buttons that save and the
// questions to the bot only show a short notice. Loaded before script.js.
(function(){
var TEXT='Demo: nothing is saved here.';
function note(){var old=document.querySelector('.demo-toast');if(old)old.remove();
var t=document.createElement('div');t.className='toast demo-toast';t.setAttribute('role','status');t.textContent=TEXT;
document.body.appendChild(t)}
window.addEventListener('submit',function(ev){ev.preventDefault();ev.stopImmediatePropagation();note()},true);
HTMLFormElement.prototype.submit=function(){note()};
HTMLFormElement.prototype.requestSubmit=function(){note()};
window.fetch=function(){return Promise.resolve(new Response(JSON.stringify({ok:false,text:TEXT}),
{headers:{'Content-Type':'application/json'}}))};
// Light or dark (My account → Appearance) stays in this browser instead of the account, so the other demo pages
// follow. script.js shows the change right away.
var KEY='demo-theme',root=document.documentElement,saved=null;
try{saved=localStorage.getItem(KEY)}catch(e){}
if(saved==='light'||saved==='dark'){root.classList.remove('t-auto','t-light','t-dark');root.classList.add('t-'+saved);
  var r=document.querySelector('input[name=theme][value="'+saved+'"]');if(r)r.checked=r.defaultChecked=true}
window.addEventListener('change',function(ev){var i=ev.target;if(i.name!=='theme'||i.type!=='radio')return;
  try{if(i.value==='light'||i.value==='dark')localStorage.setItem(KEY,i.value);else localStorage.removeItem(KEY)}catch(e){}});
// The switch in the head (sun/moon) too
window.addEventListener('click',function(ev){var b=ev.target.closest&&ev.target.closest('.theme-switch button');
  if(b&&(b.value==='light'||b.value==='dark')){try{localStorage.setItem(KEY,b.value)}catch(e){}}});
})();
