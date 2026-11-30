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
})();
