// Übersetzungen: Die Seite legt sie als JSON-Block (id=hb-sprache) ab, Schlüssel ist der deutsche Text. {name} wird ersetzt.
function TR(t,w){var d=window.HB_SPRACHE;if(d===undefined){var el=document.getElementById('hb-sprache');
try{d=el?JSON.parse(el.textContent):{}}catch(e){d={}}window.HB_SPRACHE=d}
var s=d[t]||t;return w?s.replace(/\{(\w+)\}/g,function(m,k){return k in w?w[k]:m}):s}

function geaendert(f){if(f.type=='hidden'||f.type=='submit'||f.type=='button')return false;
if(f.type=='checkbox'||f.type=='radio')return f.checked!==f.defaultChecked;
if(f.tagName=='SELECT'){var d=0;[].forEach.call(f.options,function(o,i){if(o.defaultSelected)d=i});return f.selectedIndex!==d}
return f.value!==f.defaultValue}
// Neu laden, aber nicht, solange ein Menü oder eine Einstellung offen ist oder jemand tippt. Ladekarten (data-neu-laden)
// fragen öfter nach, die Seitenleiste (details.grp) zählt nicht als offenes Menü, ein offener Dialog (Assistent) schon.
function ruhig(){return !document.querySelector('details[open]:not(.grp),select:focus,input:focus,textarea:focus,.dialog,.frage,dialog[open],.dd-k.offen,.schublade:not([hidden])')&&
![].some.call(document.querySelectorAll('input:not(.menue-an),select,textarea'),geaendert)}
setInterval(function(){if(ruhig())location.reload()},30000);
(function(){var l=document.querySelector('[data-neu-laden]');if(!l)return;
setInterval(function(){if(ruhig())location.reload()},Math.max(2,+l.dataset.neuLaden||3)*1000)})();
document.addEventListener('click',function(ev){document.querySelectorAll('details.menu[open],details.dropdown[open]').forEach(function(d){if(!d.contains(ev.target))d.removeAttribute('open')})});
document.querySelectorAll('.rechte-zeile[data-andere]').forEach(function(z){
var andere=JSON.parse(z.dataset.andere),boxen=[].slice.call(z.querySelectorAll('input'));
function teil(a,b){return a.every(function(x){return b.indexOf(x)>=0})}
function im_weg(s){for(var i=0;i<andere.length;i++){var o=andere[i][1];if(!teil(s,o)&&!teil(o,s))return andere[i][0]}return null}
function pruefen(){var s=boxen.filter(function(b){return b.checked}).map(function(b){return b.value});
boxen.forEach(function(b){var t=b.checked?s.filter(function(v){return v!==b.value}):s.concat([b.value]),w=im_weg(t);
b.parentNode.classList.toggle('gesperrt',!!w);
b.parentNode.title=w?TR('Geht nicht zusammen mit „{name}“: TeamSpeak arbeitet mit Stufen. Erst dort ändern oder andere Häkchen setzen.',{name:w}):''})}
boxen.forEach(function(b){b.addEventListener('click',function(ev){if(b.parentNode.classList.contains('gesperrt'))ev.preventDefault()});
b.addEventListener('change',pruefen)});pruefen()});
document.querySelectorAll('.leiter[data-mengen]').forEach(function(z){
var mengen=JSON.parse(z.dataset.mengen),boxen=[].slice.call(z.querySelectorAll('input:not([disabled])'));
function menge(b,an){return an?mengen[b.value].concat(['*']):mengen[b.value]}
function teil(a,b){return a.every(function(x){return b.indexOf(x)>=0})}
function pruefen(){boxen.forEach(function(b){var s=menge(b,!b.checked),w=null;
boxen.forEach(function(o){var t=menge(o,o.checked);if(o!==b&&!w&&!teil(s,t)&&!teil(t,s))w=o.dataset.name});
b.parentNode.classList.toggle('gesperrt',!!w);
b.parentNode.title=w?TR('Geht nicht zusammen mit „{name}“: TeamSpeak arbeitet mit Stufen. Von zwei Gruppen muss eine überall dürfen, wo die andere darf.',{name:w}):''})}
boxen.forEach(function(b){b.addEventListener('click',function(ev){if(b.parentNode.classList.contains('gesperrt'))ev.preventDefault()});
b.addEventListener('change',pruefen)});z.pruefen=pruefen;pruefen()});
document.querySelectorAll('[data-vorlage]').forEach(function(k){k.addEventListener('click',function(){
var v=JSON.parse(k.dataset.vorlage),f=k.closest('form'),s=f.querySelector('input[name=stumm]');
f.querySelectorAll('.leiter').forEach(function(z){var w=v[z.dataset.key];
z.querySelectorAll('input:not([disabled])').forEach(function(b){b.checked=w=='alle'||w=='ohne_gast'&&!b.dataset.gast});z.pruefen()});
if(s)s.checked=!!v.stumm})});
// Gruppe oder Channel wechseln, ohne zu speichern: Die Seite speichert die Änderungen selbst und geht danach weiter.
document.querySelectorAll('.rollen-raster').forEach(function(r){var f=r.querySelector('form.einst input[name=was][value=speichern]');
if(!f)return;f=f.form;r.querySelectorAll('.rollen a').forEach(function(a){a.addEventListener('click',function(ev){
if(![].some.call(f.elements,geaendert))return;var w=new URLSearchParams(a.search).get('g')||new URLSearchParams(a.search).get('k');
if(!w)return;ev.preventDefault();var i=document.createElement('input');i.type='hidden';i.name='weiter';i.value=w;f.appendChild(i);f.submit()})})});
// Ausklappfeld mit Bildern (Zuordnen der Abzeichen): die Wahl oben anzeigen und zuklappen.
document.querySelectorAll('details.dropdown').forEach(function(d){d.addEventListener('change',function(ev){
var l=ev.target.closest('label'),s=d.querySelector('summary');if(!l)return;s.innerHTML='';
[].forEach.call(l.children,function(c){if(c.tagName!='INPUT')s.appendChild(c.cloneNode(true))});d.removeAttribute('open')})});
// Rückfragen vor dem Löschen usw. (data-frage an Knopf oder Formular) und der Kopieren-Knopf. Hier statt im HTML,
// damit die Seite Skripte im HTML ganz verbieten kann (Content-Security-Policy).
document.addEventListener('click',function(ev){var b=ev.target.closest('button[data-frage]');
if(b&&!confirm(b.dataset.frage)){ev.preventDefault();return}
var k=ev.target.closest('[data-kopieren]');if(k&&navigator.clipboard)navigator.clipboard.writeText(k.previousElementSibling.textContent)});
document.addEventListener('submit',function(ev){var f=ev.target;if(f.dataset&&f.dataset.frage&&!confirm(f.dataset.frage))ev.preventDefault()});

// Knöpfe zeigen, dass sie arbeiten (Speichern, Starten …), bis die nächste Seite da ist.
document.addEventListener('submit',function(ev){var f=ev.target,b=ev.submitter;setTimeout(function(){if(ev.defaultPrevented)return;
if(!b)b=f.querySelector('button:not([type=button])');if(b&&b.classList.contains('btn'))b.classList.add('arbeitet')},0)});
// Seitenleiste: zugeklappte Gruppen merken (nur in diesem Browser).
document.querySelectorAll('details.grp[data-grp]').forEach(function(d){var k='grp-'+d.dataset.grp;
try{if(localStorage.getItem(k)==='zu'&&!d.classList.contains('hat-aktiv'))d.removeAttribute('open')}catch(e){}
d.addEventListener('toggle',function(){try{localStorage.setItem(k,d.open?'auf':'zu')}catch(e){}})});
// Suche in Listen (Gruppen → „+“): filtert schon beim Tippen, Enter fragt den Server.
document.querySelectorAll('input[data-suche]').forEach(function(i){var l=document.getElementById(i.dataset.suche);if(!l)return;
i.addEventListener('input',function(){var q=i.value.trim().toLowerCase();
l.querySelectorAll('.prow').forEach(function(r){r.hidden=q&&r.dataset.name.indexOf(q)<0})})});
// Esc schließt das Seitenpanel.
document.addEventListener('keydown',function(ev){var z=document.querySelector('.seitenpanel .panel-kopf a.ibtn');
if(ev.key==='Escape'&&z)location.href=z.getAttribute('href')});
// Vorschau einer Meldung (Twitch): ersetzt {name}, {titel}, {spiel} und {link} beim Tippen. Nur Text, kein HTML.
document.querySelectorAll('textarea[data-vorschau]').forEach(function(t){var z=document.getElementById(t.dataset.vorschau);if(!z)return;
t.addEventListener('input',function(){z.textContent=t.value.replace(/\{(\w+)\}/g,function(a,k){return k in z.dataset?z.dataset[k]:a}).slice(0,1000)})});

// Spieleserver: Assistent zum Anlegen und Bearbeiten (Dialog in der Mitte), Gruppen als Chips mit Suche und die
// Rückfrage beim Löschen. Die Daten kommen als JSON-Block von der Seite (#spiele-daten), Fragen an den Bot gehen an
// /spieleserver/abfrage, gespeichert wird mit einem normalen Formular an /spieleserver.
(function(){
var quelle=document.getElementById('spiele-daten');if(!quelle)return;
var D=JSON.parse(quelle.textContent);
var $=function(s){return document.querySelector(s)};
var esc=function(t){return String(t==null?'':t).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})};
var ic=function(n,k){return '<svg class="i'+(k?' '+k:'')+'" aria-hidden="true"><use href="#i-'+n+'"/></svg>'};
var ADR=/^[A-Za-z0-9.-]+:\d{1,5}$/,ALLE='__alle';
var ebene=document.createElement('div'),popEbene=document.createElement('div');popEbene.id='pop-ebene';
document.body.appendChild(ebene);document.body.appendChild(popEbene);

var SPIELE={steam:{t:TR('Steam-Spiel'),s:TR('Enshrouded, Valheim, Palworld, ARK und andere'),a:TR('Spielerzahl über die Steam-Abfrage')},
  minecraft:{t:'Minecraft',s:TR('Java Edition'),a:TR('Spielerzahl über den Minecraft-Status')},
  anderes:{t:TR('Anderes Spiel'),s:TR('Ohne Spielerzahl'),a:TR('Ob er läuft, sagt das Panel oder dein Skript')}};
var HOSTS={kinetic:{t:TR('Kinetic Panel'),ic:'wolke',s:TR('Gemieteter Server bei Kinetic. Starten, Neustarten und Stoppen über die Kinetic-Schnittstelle')},
  panel:{t:TR('Eigenes Panel'),ic:'server',s:TR('Pterodactyl oder Pelican, zum Beispiel bei dir zu Hause. Dieselbe Schnittstelle wie Kinetic')},
  skript:{t:TR('Eigenes Skript'),ic:'code',s:TR('Der Bot ruft eine Adresse auf, wenn jemand startet oder stoppt. Für Docker, AMP, Crafty oder Home Assistant')},
  status:{t:TR('Nur Status'),ic:'auge',s:TR('Kein Starten und Stoppen. Der Bot zeigt nur, ob er läuft und wie viele spielen')}};
var CH=[['status','Status-Channel',TR('Der Bot benennt ihn jede Minute um, z. B. „Enshrouded: 3/16“')],
  ['start','Start-Channel',TR('Wer reingeht, startet den Server')],['neustart','Neustart-Channel',TR('Wer reingeht, startet den Server neu')],
  ['stopp','Stopp-Channel',TR('Wer reingeht, stoppt ihn, aber nur, wenn gerade niemand spielt')]];
var SCHRITTE=[TR('Spiel'),'Hosting',TR('Verbindung'),'TeamSpeak',TR('Prüfen')];
var PFAD={};D.channels.forEach(function(c){PFAD[c[0]]=c[1]});
var kineticPanel=function(){return D.panels.find(function(p){return p.kinetic})};
var eigenePanels=function(){return D.panels.filter(function(p){return !p.kinetic})};

function bot(daten){var b=new URLSearchParams(daten);
  return fetch('/spieleserver/abfrage',{method:'POST',body:b,credentials:'same-origin'}).then(function(r){return r.json()})
  .catch(function(){return {ok:false,text:TR('Keine Antwort vom Bot. Bitte die Seite neu laden.')}})}

var w=null,gpop=null;
function leer(){return {modus:'neu',alt:'',schritt:0,besucht:0,spiel:null,name:'',host:null,panel:'',sid:'',sidHand:'',adresse:'',
  pruefung:null,skript:{url:'',key:'',gespeichert:false},skriptTest:null,neuesPanel:null,liste:{},
  ch:{status:'neu',start:'neu',neustart:'neu',stopp:'neu'},eltern:D.spacer?'spacer':'0',
  gruppen:D.gruppen.indexOf('Admin')>=0?['Admin']:[],pause:5,fehler:''}}
function panelId(){return w.host==='kinetic'?(kineticPanel()||{}).id||'__neu':w.panel}

function opt(name,wert,titel,text,o){o=o||{};
  return '<label class="opt"><input type="radio" name="'+name+'" value="'+esc(wert)+'"'+(o.gewaehlt?' checked':'')+(o.aus?' disabled':'')+'>'
  +'<span class="opt-k">'+(o.icon?'<span class="oic">'+ic(o.icon)+'</span>':'')+'<span class="ot"><b>'+titel+'</b><small>'+text+'</small>'
  +(o.aus&&o.grund?'<span class="grund">'+o.grund+'</span>':'')+'</span>'+(o.zu?'<span class="zu">'+o.zu+'</span>':'')+'</span></label>'}

function schrittSpiel(){
  return '<div class="wz-teil"><h3>'+TR('Welches Spiel läuft darauf?')+'</h3><p class="hilfe">'+TR('Davon hängt ab, wie der Bot die Spielerzahl abfragt')+'</p>'
  +'<div class="optionen drei">'+Object.keys(SPIELE).map(function(k){var v=SPIELE[k];return opt('spiel',k,v.t,v.s+'. '+v.a,{gewaehlt:w.spiel===k})}).join('')+'</div></div>'
  +'<div class="wz-teil"><label class="feld"><span>'+TR('Name')+'</span><input type="text" id="wz-name" maxlength="24" value="'+esc(w.name)+'" placeholder="'+TR('z. B. Valheim')+'" autocomplete="off">'
  +'<small>'+TR('So heißt er im TeamSpeak und hier · {n} von 24 Zeichen',{n:'<span data-live="zeichen">'+w.name.length+'</span>'})+'</small></label></div>'}

function schrittHosting(){
  var k=kineticPanel(),n=eigenePanels().length;
  return '<div class="wz-teil"><h3>'+TR('Wer startet und stoppt den Server?')+'</h3><p class="hilfe">'+TR('Mit Steuerung legt der Bot im TeamSpeak auch Start- und Stopp-Channels an')+'</p>'
  +'<div class="optionen zwei-sp">'
  +opt('host','kinetic',HOSTS.kinetic.t+' '+(k?'<span class="pill ok">'+TR('Verbunden')+'</span>':'<span class="count">noch nicht verbunden</span>'),HOSTS.kinetic.s,{icon:HOSTS.kinetic.ic,gewaehlt:w.host==='kinetic'})
  +opt('host','panel',HOSTS.panel.t+(n?' <span class="count">'+n+' verbunden</span>':''),HOSTS.panel.s,{icon:HOSTS.panel.ic,gewaehlt:w.host==='panel'})
  +opt('host','skript',HOSTS.skript.t,HOSTS.skript.s,{icon:HOSTS.skript.ic,gewaehlt:w.host==='skript'})
  +opt('host','status',HOSTS.status.t,HOSTS.status.s,{icon:HOSTS.status.ic,gewaehlt:w.host==='status',aus:w.spiel==='anderes',grund:TR('Bei „Anderes Spiel“ gäbe es dann nichts abzufragen')})
  +'</div></div><p class="hint u-m0">'+TR('Selbst gehostet? Mit Pterodactyl oder Pelican nimm „Eigenes Panel“. Ohne Panel geht „Eigenes Skript“ oder „Nur Status“.')+'</p>'}

function neuesPanelKasten(){var np=w.neuesPanel,kin=w.host==='kinetic';
  return '<div class="kasten"><div class="felder">'
  +(kin?'':'<label class="feld"><span>'+TR('Name')+'</span><input type="text" id="np-name" maxlength="24" value="'+esc(np.name)+'" placeholder="Homelab"></label>')
  +'<label class="feld"><span>'+TR('Adresse')+'</span><input type="text" id="np-url" maxlength="200" value="'+esc(np.url)+'" placeholder="https://panel.example.org"></label>'
  +'<label class="feld"><span>'+TR('Schlüssel')+'</span><input type="password" id="np-key" maxlength="300" value="'+esc(np.key)+'" placeholder="ptlc_…" autocomplete="off">'
  +'<small>'+TR('Im Panel unter Account, API Credentials')+'</small></label></div>'
  +'<p class="hint u-m0">'+(kin?TR('Den Schlüssel legst du auf kineticpanel.net unter Account Settings, API credentials an.'):
   TR('Der Bot muss das Panel erreichen können. Läuft er nicht bei dir im Netz, braucht das Panel eine https-Adresse von außen mit gültigem Zertifikat, z. B. über einen Cloudflare-Tunnel.'))
  +' '+TR('Die Seite zeigt den Schlüssel danach nie wieder an.')+'</p>'
  +(np.fehler?'<p class="fehler">'+esc(np.fehler)+'</p>':'')
  +'<div><button type="button" class="btn primary" data-a="np-verbinden">Verbinden</button></div></div>'}

function panelWahl(){
  var liste=eigenePanels(),html='<div class="wz-teil"><label class="feld"><span>'+TR('Panel')+'</span><select id="wz-panel">'
  +liste.map(function(p){return '<option value="'+esc(p.id)+'"'+(w.panel===p.id?' selected':'')+'>'+esc(p.name)+' · '+esc(p.host)+'</option>'}).join('')
  +'<option value="__neu"'+(w.panel==='__neu'?' selected':'')+'>'+TR('Neues Panel verbinden …')+'</option></select>'
  +'<small>'+TR('Verbundene Panels stehen unter Verwaltung → Verbindung')+'</small></label>';
  if(w.panel==='__neu')html+=neuesPanelKasten();
  return html+'</div>'}

function serverListe(){
  var id=panelId(),p=D.panels.find(function(x){return x.id===id});if(!p)return '';
  var l=w.liste[id];if(!l){l=w.liste[id]={laedt:true};bot({was:'server_liste',panel:id}).then(function(a){w&&(w.liste[id]=a.ok?{server:a.server}:{fehler:a.text});if(a.ok===false)w.sidOffen=true;zeichnen()})}
  var schon=function(s){return D.server.some(function(x){return x.steuerung==='panel'&&x.panel===id&&x.panel_server_id===s.id&&x.name!==w.alt})};
  var zeilen=l.laedt?'<p class="muted u-m0">'+TR('Lädt die Server aus dem Panel …')+'</p>':l.fehler?'<p class="fehler">'+esc(l.fehler)+'</p>':
    !l.server.length?'<p class="muted u-m0">'+TR('In diesem Konto ist kein Server.')+'</p>':
    '<div class="optionen liste">'+l.server.map(function(s){var aus=schon(s);
      return opt('sid',s.id,esc(s.name),s.ip?esc(s.ip+':'+s.port):TR('Keine Adresse im Panel'),{aus:aus,grund:TR('Ist hier schon angelegt'),zu:esc(s.id),gewaehlt:w.sid===s.id})}).join('')+'</div>';
  return '<div class="wz-teil"><h3>'+(w.host==='kinetic'?TR('Welcher Server aus deinem Kinetic-Konto?'):TR('Welcher Server aus „{name}“?',{name:esc(p.name)}))+'</h3>'
  +'<p class="hilfe">'+TR('Die Liste kommt direkt aus dem Panel. Die Server-ID musst du nicht abtippen')+'</p>'+zeilen
  +'<details class="klappe"'+(w.sidHand||w.sidOffen?' open':'')+'><summary>'+ic('rechts')+TR('Server-ID von Hand eingeben')+'</summary>'
  +'<div class="kasten"><label class="feld"><span>Server-ID</span><input type="text" id="wz-sid" maxlength="40" value="'+esc(w.sidHand)+'" placeholder="1a2b3c4d">'
  +'<small>'+TR('Aus der Adresszeile im Panel: …/server/1a2b3c4d')+'</small></label></div></details></div>'}

function skriptTeil(){var t=w.skriptTest;
  return '<div class="wz-teil"><h3>'+TR('Wohin schickt der Bot die Befehle?')+'</h3>'
  +'<p class="hilfe">'+TR('Beim Starten, Neustarten und Stoppen schickt der Bot eine Anfrage an diese Adresse. Was dann passiert, entscheidet dein Skript')+'</p>'
  +'<div class="felder"><label class="feld"><span>'+TR('Adresse')+'</span><input type="text" id="sk-url" maxlength="200" value="'+esc(w.skript.url)+'" placeholder="https://homelab.example.org/ts-bot"></label>'
  +'<label class="feld"><span>'+TR('Schlüssel')+'</span><input type="password" id="sk-key" maxlength="200" value="'+esc(w.skript.key)+'" autocomplete="off" placeholder="'+(w.skript.gespeichert?TR('Gespeichert. Leer lassen, um ihn zu behalten'):TR('Denkst du dir aus'))+'">'
  +'<small>'+TR('Dein Skript prüft ihn. Die Seite zeigt ihn nie wieder an')+'</small></label></div>'
  +'<pre class="code"><b>POST</b> '+esc(w.skript.url||'https://homelab.example.org/ts-bot')+'\nAuthorization: Bearer ••••••••\n{"aktion": "start", "server": "'+esc(w.name||'Valheim')+'"}\n\n'
  +'<b>aktion</b> '+TR('start, restart, stop oder status')+'\n'+'<b>Antwort</b> '+TR('auf status: {"laeuft": true}')+'</pre>'
  +'<div class="wz-zeile u-ai-center"><button type="button" class="btn" data-a="sk-test">'+ic('senden')+TR('Anfrage „status“ schicken')+'</button>'
  +'<span class="ergebnis '+(t?(t.ok?'gut':'schlecht'):'')+'">'+(t?ic(t.ok?'haken':'x')+esc(t.text):'')+'</span></div></div>'}

function adressTeil(){if(w.spiel==='anderes')return '';var p=w.pruefung,pflicht=w.host==='status';
  return '<div class="wz-teil"><h3>'+TR('Wo fragt der Bot die Spielerzahl ab?')+'</h3>'
  +'<div class="wz-zeile"><label class="feld"><span>'+TR('Adresse mit Query-Port')+(pflicht?'':' <span class="dim">('+TR('freiwillig')+')</span>')+'</span>'
  +'<input type="text" id="wz-adr" maxlength="100" value="'+esc(w.adresse)+'" placeholder="'+(w.spiel==='minecraft'?'203.0.113.10:25565':'203.0.113.10:15637')+'">'
  +'<small>'+(w.spiel==='minecraft'?TR('Bei Minecraft derselbe Port wie zum Spielen, meist 25565'):TR('Bei Steam-Spielen meist der Spiel-Port plus 1. Steht im Panel unter Network'))+(w.vorschlag?' '+TR('· aus dem Panel vorgeschlagen'):'')+'</small></label>'
  +'<button type="button" class="btn" data-a="pruefen">'+TR('Prüfen')+'</button></div>'
  +'<span id="wz-adr-erg" class="ergebnis '+(p?(p.ok?'gut':'schlecht'):'')+'" aria-live="polite">'+(p?ic(p.ok?'haken':'x')+esc(p.text):'')+'</span>'
  +(w.host!=='kinetic'?'<p class="hint u-m0">'+TR('Läuft der Server bei dir zu Hause und der Bot woanders, muss der Query-Port von außen erreichbar sein (bei Steam-Spielen UDP). Im selben Netz reicht die interne Adresse.')+'</p>':'')+'</div>'}

function schrittVerbindung(){var html='';
  if(w.host==='panel')html+=panelWahl();
  if(w.host==='kinetic'&&!kineticPanel())html+='<div class="wz-teil"><h3>'+TR('Kinetic verbinden')+'</h3>'+neuesPanelKasten()+'</div>';
  else if(w.host==='kinetic'||(w.host==='panel'&&w.panel!=='__neu'&&w.panel))html+=serverListe();
  if(w.host==='skript')html+=skriptTeil();
  if(html&&w.spiel!=='anderes')html+='<hr class="wz-trenner">';
  return html+adressTeil()}

var mitSteuerung=function(){return w.host!=='status'};
var chAktiv=function(k){return k==='status'||mitSteuerung()};
function tsBaum(){var n=w.name||TR('Neuer Server'),z=[];
  if(D.spacer)z.push('<div class="ts-z spacer">'+esc(D.spacer_name)+'</div>');
  D.server.forEach(function(s){if(s.name===w.alt||!s.titel)return;z.push('<div class="ts-z e1">'+ic('mic','ci')+'<span class="nm">'+esc(s.titel)+'</span></div>')});
  var titel={status:TR('⚪ {name}: wird abgefragt',{name:n}),start:TR('▶ {name} starten',{name:n}),neustart:TR('🔄 {name} neu starten',{name:n}),stopp:TR('⏹ {name} stoppen',{name:n})},hatStatus=w.ch.status!=='0';
  CH.forEach(function(c){var k=c[0];if(!chAktiv(k)||w.ch[k]==='0')return;var neu=w.ch[k]==='neu';
    var name=neu?titel[k]:(PFAD[w.ch[k]]||'').split('/').pop();
    z.push('<div class="ts-z '+(k==='status'||!hatStatus?'e1':'e2')+' '+(neu?'neu':'da')+'">'+ic('mic','ci')+'<span class="nm">'+esc(name)+'</span><span class="tg">'+(neu?'neu':'')+'</span></div>')});
  return '<div class="ts-baum" aria-label="'+TR('Vorschau im TeamSpeak')+'"><div class="kopfz">'+ic('auge')+TR('So sieht es danach im TeamSpeak aus')+'</div>'+z.join('')+'</div>'}

function gName(g){return g===ALLE?TR('Alle auf dem Server'):g}
function gruppenText(){return !w.gruppen.length?TR('Niemand, nur über die Webseite'):w.gruppen.map(gName).join(', ')}
function gruppenHinweis(){if(!w.gruppen.length)return TR('Noch keine Gruppe. Dann startet ihn nur, wer auf der Webseite das Recht dazu hat');
  if(w.gruppen.indexOf(ALLE)>=0)return TR('Jeder, der in den Start-Channel geht, startet den Server');
  return TR('Nur diese Gruppen starten ihn über den Start-Channel. Auf der Webseite gelten die Rechte der Konten')}
function gruppenChips(){return w.gruppen.map(function(g){return '<span class="gchip'+(g===ALLE?' alle':'')+'">'+esc(gName(g))
  +'<button type="button" class="gchip-x" data-gr-weg="'+esc(g)+'" aria-label="'+esc(gName(g))+' entfernen">'+ic('x')+'</button></span>'}).join('')
  +'<button type="button" class="gchip-plus" data-a="gr-plus" aria-haspopup="listbox" aria-expanded="'+(gpop?'true':'false')+'">'+ic('plus')+(w.gruppen.length?TR('Gruppe'):TR('Gruppe hinzufügen'))+'</button>'}

function schrittTeamspeak(){
  var opts=function(k){var l=[['neu',TR('Neu anlegen')],['0',TR('Keiner')]].concat(D.channels);var wert=chAktiv(k)?w.ch[k]:'0';
    return l.map(function(o){return '<option value="'+esc(o[0])+'"'+(wert===o[0]?' selected':'')+'>'+esc(o[1])+'</option>'}).join('')};
  var zeilen=CH.map(function(c){var a=chAktiv(c[0]);return '<div class="ch-z'+(a?'':' aus')+'"><div><b>'+c[1]+'</b><small>'+(a?c[2]:TR('Gibt es nur mit Steuerung'))+'</small></div>'
    +'<select data-ch="'+c[0]+'" aria-label="'+c[1]+'"'+(a?'':' disabled')+'>'+opts(c[0])+'</select></div>'}).join('');
  var eltern=(D.spacer?[['spacer',TR('Unter dem Spacer „{name}“ (oberste Ebene)',{name:D.spacer_name})]]:[]).concat([['0',TR('Oberste Ebene')]],D.channels);
  var links='<div class="wz-teil"><h3>'+TR('Channels im TeamSpeak')+'</h3><div class="ch-liste">'+zeilen+'</div>'
  +'<label class="feld"><span>'+TR('Liegen unter')+'</span><select id="wz-eltern">'+eltern.map(function(o){return '<option value="'+esc(o[0])+'"'+(w.eltern===o[0]?' selected':'')+'>'+esc(o[1])+'</option>'}).join('')+'</select>'
  +'<small>'+TR('Neue Channels entstehen dort, vorhandene verschiebt der Bot dorthin')+'</small></label></div>';
  if(mitSteuerung())links+='<hr class="wz-trenner"><div class="wz-teil"><h3>'+TR('Starten per TeamSpeak')+'</h3><div class="start-reihe">'
  +'<div class="feld"><span id="gr-l">'+TR('Wer darf per TeamSpeak starten')+'</span><div class="gr-chips" id="gr-chips" role="group" aria-labelledby="gr-l">'+gruppenChips()+'</div>'
  +'<small id="gr-hinweis">'+esc(gruppenHinweis())+'</small></div>'
  +'<label class="feld"><span>Pause nach einem Start</span><input type="number" id="wz-pause" min="0" step="1" value="'+esc(w.pause)+'"><small>'+TR('Minuten bis zum nächsten Start')+'</small></label></div></div>';
  return '<div class="ts-raster"><div class="ts-links">'+links+'</div><div class="ts-rechts">'+tsBaum()+'</div></div>'}

function steuerText(){
  if(w.host==='kinetic'||w.host==='panel'){var p=D.panels.find(function(x){return x.id===panelId()}),l=w.liste[panelId()]||{};
    var s=(l.server||[]).find(function(x){return x.id===w.sid});
    return [HOSTS[w.host].t+(w.host==='panel'&&p?' · '+p.name:''),s?s.name+' · '+s.id:'Server-ID '+(w.sid||w.sidHand)]}
  if(w.host==='skript')return [TR('Eigenes Skript'),w.skript.url];
  return [TR('Nur Status'),TR('Kein Starten und Stoppen')]}
var neueChannels=function(){return CH.filter(function(c){return chAktiv(c[0])&&w.ch[c[0]]==='neu'}).length};
function schrittPruefen(){var st=steuerText(),n=neueChannels(),p=w.pruefung,checks=[];
  var reihe=function(t,wert,klein,s){return '<div><dt>'+t+'</dt><dd>'+wert+(klein?'<small>'+klein+'</small>':'')+'</dd><button type="button" class="aendern" data-geh="'+s+'">'+TR('Ändern')+'</button></div>'};
  if(w.spiel!=='anderes'&&w.adresse)checks.push(p&&p.ok?['',TR('Server antwortet unter {adresse}',{adresse:w.adresse})]:['offen',TR('Adresse noch nicht geprüft. Der Bot fragt nach dem Anlegen jede Minute')]);
  if(w.host==='skript')checks.push(w.skriptTest&&w.skriptTest.ok?['',TR('Dein Skript antwortet')]:['offen',TR('Skript noch nicht getestet')]);
  var unter=w.eltern==='spacer'?D.spacer_name:w.eltern==='0'?TR('oberste Ebene'):PFAD[w.eltern]||'';
  return '<div class="wz-teil"><h3>'+TR('Alles richtig?')+'</h3><dl class="zus u-m0">'
  +reihe(TR('Name'),esc(w.name),'',0)+reihe(TR('Spiel'),SPIELE[w.spiel].t,SPIELE[w.spiel].a,0)+reihe(TR('Steuerung'),esc(st[0]),esc(st[1]),1)
  +(w.spiel!=='anderes'?reihe(TR('Spielerzahl'),w.adresse?esc(w.adresse):'<span class="muted">'+TR('Keine Adresse')+'</span>',w.adresse?'':TR('Status kommt dann nur vom Panel'),2):'')
  +reihe('Channels',n?TR('{n} neu unter „{wo}“',{n:n,wo:esc(unter)}):TR('Keine neuen'),'',3)
  +(mitSteuerung()?reihe(TR('Starten per TS'),esc(gruppenText()),TR('Danach {n} Minuten Pause',{n:esc(w.pause)}),3):'')
  +'</dl></div>'+(checks.length?'<ul class="pruefliste">'+checks.map(function(c){return '<li class="'+c[0]+'">'+ic(c[0]?'info':'haken')+esc(c[1])+'</li>'}).join('')+'</ul>':'')}

var RENDER=[schrittSpiel,schrittHosting,schrittVerbindung,schrittTeamspeak,schrittPruefen];

function fehlt(i){
  if(i===0){if(!w.spiel)return TR('Bitte ein Spiel wählen');if(!w.name.trim())return TR('Bitte einen Namen eintragen');
    var n=w.name.trim().toLowerCase();if(D.server.some(function(s){return s.name.toLowerCase()===n&&s.name!==w.alt}))return TR('Einen Spieleserver „{name}“ gibt es schon',{name:w.name.trim()})}
  if(i===1&&!w.host)return TR('Bitte wählen, wer den Server steuert');
  if(i===2){
    if(w.host==='kinetic'||w.host==='panel'){if(panelId()==='__neu'||!panelId())return TR('Erst das Panel verbinden');
      if(!w.sid&&!/^[A-Za-z0-9_-]{1,40}$/.test(w.sidHand.trim()))return TR('Bitte einen Server aus der Liste wählen')}
    if(w.host==='skript'){if(!/^https:\/\/\S{4,}$/i.test(w.skript.url))return TR('Die Adresse fürs Skript muss mit https:// anfangen');
      if(!w.skript.key&&!w.skript.gespeichert)return TR('Bitte den Schlüssel fürs Skript eintragen')}
    if(w.host==='status'&&w.spiel!=='anderes'&&!w.adresse.trim())return TR('Ohne Panel braucht der Bot die Adresse, sonst sieht er nichts');
    if(w.spiel!=='anderes'&&w.adresse.trim()&&!ADR.test(w.adresse.trim()))return TR('Die Adresse bitte als IP:Port schreiben, z. B. 203.0.113.10:15637')}
  return ''}

function oeffnen(daten){w=daten;
  ebene.innerHTML='<div class="scrim" data-a="zu"></div><aside class="dialog wz" role="dialog" aria-modal="true" aria-labelledby="wz-titel">'
  +'<div class="panel-kopf"><div class="oben"><h2 id="wz-titel">'+(w.modus==='neu'?TR('Neuer Spieleserver'):TR('{name} bearbeiten',{name:esc(w.alt)}))+'</h2>'
  +'<button type="button" class="ibtn" data-a="zu" aria-label="'+TR('Schließen')+'">'+ic('x')+'</button></div>'
  +(w.modus==='neu'?'<ol class="schritte" id="wz-schritte"></ol>':'<div class="seg" role="tablist" id="wz-tabs"></div>')+'</div>'
  +'<div class="wz-body" id="wz-body"></div><div class="fuss wz-fuss" id="wz-fuss"></div></aside>';
  zeichnen(true)}

function zeichnen(fokus){if(!w)return;popZu(false);
  var body=$('#wz-body'),oben=body.scrollTop;
  if(w.modus==='neu')$('#wz-schritte').innerHTML=SCHRITTE.map(function(t,i){
    var kl=i===w.schritt?'on':(i<w.besucht||i<w.schritt)?'fertig':'',inhalt='<span>'+(kl==='fertig'?ic('haken'):i+1)+'</span><span class="lb">'+t+'</span>';
    return '<li class="'+kl+'">'+(kl==='fertig'?'<button type="button" data-geh="'+i+'" aria-label="'+TR('Zurück zu {schritt}',{schritt:t})+'">'+inhalt+'</button>':inhalt)+'</li>'}).join('');
  else $('#wz-tabs').innerHTML=SCHRITTE.slice(0,4).map(function(t,i){return '<button type="button" role="tab" data-geh="'+i+'"'+(i===w.schritt?' aria-current="page" aria-selected="true"':'')+'>'+t+'</button>'}).join('');
  body.innerHTML=RENDER[w.schritt]();body.scrollTop=fokus?0:oben;fussZeichnen();
  if(fokus){var f=body.querySelector('input:checked:not([disabled]),input[type=text]');f&&f.focus({preventScroll:true})}}

function fussZeichnen(){var f=fehlt(w.schritt),letzter=w.schritt===SCHRITTE.length-1,feh=w.fehler?'<span class="fehler u-as-center">'+esc(w.fehler)+'</span>':'';
  $('#wz-fuss').innerHTML=w.modus==='neu'
    ?(w.schritt>0?'<button type="button" class="btn links" data-a="zurueck">'+TR('Zurück')+'</button>':'<button type="button" class="btn links" data-a="zu">'+TR('Abbrechen')+'</button>')
     +feh+'<button type="button" class="btn primary" data-a="'+(letzter?'anlegen':'weiter')+'"'+(f?' aria-disabled="true"':'')+'>'+(letzter?TR('Spieleserver anlegen'):TR('Weiter'))+'</button>'
    :'<button type="button" class="btn links" data-a="zu">'+TR('Abbrechen')+'</button>'+feh+'<button type="button" class="btn primary" data-a="speichern">'+TR('Änderungen speichern')+'</button>'}

function zu(){popZu(false);w=null;ebene.innerHTML=''}
function weiter(){var f=fehlt(w.schritt);if(f){w.fehler=f;fussZeichnen();return}
  w.fehler='';w.schritt++;w.besucht=Math.max(w.besucht,w.schritt);zeichnen(true)}

function absenden(){
  for(var i=0;i<3;i++){var f=fehlt(i);if(f){w.schritt=i;w.fehler=f;zeichnen(true);return}}
  var werte=[['was','speichern'],['alt',w.alt],['name',w.name.trim()],['spiel',w.spiel],['adresse',w.spiel==='anderes'?'':w.adresse.trim()],
    ['steuerung',w.host==='kinetic'?'panel':w.host],['panel',w.host==='kinetic'||w.host==='panel'?panelId():''],['panel_server_id',w.sid||w.sidHand.trim()],
    ['skript_url',w.host==='skript'?w.skript.url.trim():''],['skript_key',w.host==='skript'?w.skript.key:''],
    ['start_alle',w.gruppen.indexOf(ALLE)>=0?'1':''],['sperre_minuten',String(w.pause)],['eltern',w.eltern]];
  w.gruppen.forEach(function(g){if(g!==ALLE)werte.push(['erlaubte_gruppen',g])});
  CH.forEach(function(c){werte.push([c[0]+'_channel_id',chAktiv(c[0])?w.ch[c[0]]:'0'])});
  var form=document.createElement('form');form.method='post';form.action='/spieleserver';form.hidden=true;
  werte.forEach(function(p){var i=document.createElement('input');i.type='hidden';i.name=p[0];i.value=p[1];form.appendChild(i)});
  document.body.appendChild(form);var k=$('#wz-fuss .btn.primary');k&&k.classList.add('arbeitet');form.submit()}

function bearbeiten(name){var s=D.server.find(function(x){return x.name===name});if(!s)return;
  var kp=s.steuerung==='panel'&&(D.panels.find(function(p){return p.id===s.panel})||{}).kinetic;
  var d=leer();Object.assign(d,{modus:'edit',alt:s.name,besucht:4,spiel:s.spiel,name:s.name,host:s.steuerung==='panel'?(kp?'kinetic':'panel'):s.steuerung,
    panel:s.steuerung==='panel'&&!kp?s.panel:'',sid:s.panel_server_id,adresse:s.adresse,skript:{url:s.skript_url,key:'',gespeichert:s.skript_key},
    ch:Object.assign({},s.ch),eltern:s.eltern,gruppen:s.start_alle?[ALLE]:s.gruppen.slice(),pause:s.pause});
  if(d.host==='panel'&&!d.panel)d.panel=(eigenePanels()[0]||{id:'__neu'}).id;oeffnen(d)}

/* Gruppen-Suche: eigene Ebene über dem Dialog, bleibt im Dialog und öffnet dorthin, wo mehr Platz ist */
function gruppenAuffrischen(){var c=$('#gr-chips');if(c)c.innerHTML=gruppenChips();var h=$('#gr-hinweis');if(h)h.textContent=gruppenHinweis();if(gpop){popZeichnen();popLage()}}
function popTreffer(){var such=gpop.such.trim().toLowerCase(),frei=function(g){return w.gruppen.indexOf(g)<0&&(!such||gName(g).toLowerCase().indexOf(such)>=0)};
  return {alle:w.gruppen.indexOf(ALLE)<0&&frei(ALLE)?[ALLE]:[],gruppen:D.gruppen.filter(frei),raenge:D.raenge.filter(frei)}}
function popZeichnen(){var t=popTreffer(),flach=t.alle.concat(t.gruppen,t.raenge),n=0;gpop.aktiv=Math.min(gpop.aktiv,Math.max(0,flach.length-1));
  var zeile=function(g){var i=n++;return '<button type="button" role="option" class="gp-z'+(i===gpop.aktiv?' an':'')+(g===ALLE?' alle':'')+'" data-gr-dazu="'+esc(g)+'" id="gp-'+i+'"'+(i===gpop.aktiv?' aria-selected="true"':'')+'>'
    +(g===ALLE?ic('leute'):'')+'<span>'+esc(gName(g))+'</span>'+(g===ALLE?'<small>'+TR('ohne Einschränkung')+'</small>':'')+'</button>'};
  var teil=function(titel,l){return l.length?(titel?'<div class="gp-titel">'+titel+'</div>':'')+l.map(zeile).join(''):''};
  var l=$('#gp-liste');if(!l)return;
  l.innerHTML=flach.length?teil('',t.alle)+teil(TR('Gruppen'),t.gruppen)+teil(TR('Ränge'),t.raenge):'<p class="gp-leer">'+(gpop.such?TR('Keine Gruppe mit „{name}“',{name:esc(gpop.such)}):TR('Alle Gruppen sind schon gewählt'))+'</p>';
  var a=document.getElementById('gp-'+gpop.aktiv);a&&a.scrollIntoView({block:'nearest'});$('#gp-such').setAttribute('aria-activedescendant',flach.length?'gp-'+gpop.aktiv:'')}
function popAuf(){gpop={such:'',aktiv:0};
  popEbene.innerHTML='<div class="gpop" id="gpop" role="dialog" aria-label="'+TR('Gruppe hinzufügen')+'"><label class="suche">'+ic('suche')
  +'<input type="search" id="gp-such" placeholder="'+TR('Gruppe suchen')+'" autocomplete="off" role="combobox" aria-expanded="true" aria-controls="gp-liste"></label>'
  +'<div class="gp-liste" id="gp-liste" role="listbox" aria-label="Gruppen"></div></div>';
  popZeichnen();popLage();var p=$('.gchip-plus');p&&p.setAttribute('aria-expanded','true');$('#gp-such').focus()}
function popLage(){var knopf=$('.gchip-plus'),pop=$('#gpop');if(!knopf||!pop)return;
  var r=knopf.getBoundingClientRect(),b=pop.offsetWidth,dlg=($('.dialog.wz')||document.body).getBoundingClientRect(),rand=8,kopf=pop.querySelector('.suche').offsetHeight+10,voll=kopf+264;
  var unten=Math.min(dlg.bottom,innerHeight)-rand-(r.bottom+4),oben=r.top-4-(Math.max(dlg.top,0)+rand),nachUnten=unten>=voll||unten>=oben;
  pop.querySelector('.gp-liste').style.maxHeight=Math.max(96,Math.min(264,(nachUnten?unten:oben)-kopf))+'px';
  pop.style.top=nachUnten?(r.bottom+4)+'px':'auto';pop.style.bottom=nachUnten?'auto':(innerHeight-r.top+4)+'px';
  pop.style.left=Math.max(dlg.left+rand,Math.min(r.left,dlg.right-b-rand))+'px'}
function popZu(fokus){if(!gpop)return;gpop=null;popEbene.innerHTML='';var p=$('.gchip-plus');if(p){p.setAttribute('aria-expanded','false');fokus&&p.focus()}}
function gruppeDazu(g){if(g===ALLE){w.gruppen=[ALLE];gruppenAuffrischen();popZu(true);return}
  w.gruppen=w.gruppen.filter(function(x){return x!==ALLE}).concat(g);gpop.such='';var s=$('#gp-such');if(s){s.value='';s.focus()}gruppenAuffrischen()}

/* Rückfrage beim Löschen: mit Schalter für die Channels, deshalb eigener Dialog statt confirm() */
function loeschen(name){
  ebene.innerHTML='<div class="scrim" data-a="zu"></div><div class="frage" role="alertdialog" aria-modal="true" aria-labelledby="fr-t">'
  +'<h2 id="fr-t">'+TR('{name} löschen?',{name:esc(name)})+'</h2><p>'+TR('Der Bot fragt ihn danach nicht mehr ab. Am Spieleserver selbst ändert sich nichts.')+'</p>'
  +'<form method="post" action="/spieleserver" id="fr-form"><input type="hidden" name="was" value="loeschen"><input type="hidden" name="alt" value="'+esc(name)+'">'
  +'<label class="schalter"><input type="checkbox" name="channels_loeschen" value="1"><span class="spur"></span><span>'+TR('Seine Channels im TeamSpeak auch löschen')+'</span></label>'
  +'<div class="fuss"><button type="button" class="btn" data-a="zu">'+TR('Abbrechen')+'</button><button class="btn gefahr">'+TR('Löschen')+'</button></div></form></div>';
  $('#fr-form .btn.gefahr').focus()}

document.addEventListener('click',function(ev){var t=ev.target;
  if(gpop&&!t.closest('#gpop,.gchip-plus,.gchip-x'))popZu(false);
  var a=t.closest('[data-assistent]');if(a){ev.preventDefault();var m=a.closest('details');m&&m.removeAttribute('open');
    a.dataset.assistent==='neu'?oeffnen(leer()):bearbeiten(a.dataset.name);return}
  var l=t.closest('[data-loeschen]');if(l){var m2=l.closest('details');m2&&m2.removeAttribute('open');loeschen(l.dataset.loeschen);return}
  if(!w&&!t.closest('[data-a="zu"]'))return;
  var weg=t.closest('[data-gr-weg]');if(weg){w.gruppen=w.gruppen.filter(function(x){return x!==weg.dataset.grWeg});gruppenAuffrischen();var p=$('.gchip-x')||$('.gchip-plus');p&&p.focus();return}
  var dazu=t.closest('[data-gr-dazu]');if(dazu){gruppeDazu(dazu.dataset.grDazu);return}
  var geh=t.closest('[data-geh]');if(geh){w.schritt=+geh.dataset.geh;w.fehler='';zeichnen(true);return}
  var el=t.closest('[data-a]');if(!el)return;var was=el.dataset.a;
  if(was==='zu')zu();else if(was==='weiter')weiter();else if(was==='zurueck'){w.fehler='';w.schritt--;zeichnen(true)}
  else if(was==='anlegen'||was==='speichern')absenden();
  else if(was==='gr-plus')gpop?popZu(true):popAuf();
  else if(was==='pruefen'){var adr=w.adresse.trim();if(!ADR.test(adr)){w.pruefung={ok:false,text:TR('Bitte als IP:Port schreiben, z. B. 203.0.113.10:15637')};zeichnen();return}
    el.classList.add('arbeitet');bot({was:'adresse',spiel:w.spiel,adresse:adr}).then(function(r){if(!w)return;w.pruefung={ok:r.ok,text:r.text,adresse:adr};zeichnen()})}
  else if(was==='sk-test'){el.classList.add('arbeitet');bot({was:'skript',skript_url:w.skript.url.trim(),skript_key:w.skript.key,alt:w.alt,name:w.name}).then(function(r){if(!w)return;w.skriptTest=r;zeichnen()})}
  else if(was==='np-verbinden'){var np=w.neuesPanel;el.classList.add('arbeitet');
    bot({was:'panel_neu',name:w.host==='kinetic'?'Kinetic':np.name,api_url:np.url,api_key:np.key}).then(function(r){if(!w)return;
      if(!r.ok){np.fehler=r.text;zeichnen();return}
      D.panels.push(r.panel);w.liste[r.panel.id]={server:r.server};if(w.host==='panel')w.panel=r.panel.id;w.neuesPanel=null;w.sid='';zeichnen()})}});

document.addEventListener('change',function(ev){if(!w)return;var t=ev.target;
  if(t.name==='spiel'){w.spiel=t.value;if(w.spiel==='anderes'&&w.host==='status')w.host=null;w.pruefung=null}
  else if(t.name==='host'){w.host=t.value;w.sid='';w.pruefung=null;
    if(w.host==='panel'&&!w.panel)w.panel=(eigenePanels()[0]||{id:'__neu'}).id;
    if((w.host==='panel'&&w.panel==='__neu')||(w.host==='kinetic'&&!kineticPanel()))w.neuesPanel={name:'',url:w.host==='kinetic'?'https://kineticpanel.net':'',key:'',fehler:''}}
  else if(t.name==='sid'){w.sid=t.value;w.sidHand='';var l=w.liste[panelId()]||{},s=(l.server||[]).find(function(x){return x.id===w.sid});
    if(s&&s.ip&&s.port&&w.spiel!=='anderes'){w.adresse=s.ip+':'+(w.spiel==='steam'?s.port+1:s.port);w.vorschlag=true;w.pruefung=null}}
  else if(t.id==='wz-panel'){w.panel=t.value;w.sid='';if(t.value==='__neu')w.neuesPanel={name:'',url:'',key:'',fehler:''}}
  else if(t.dataset.ch)w.ch[t.dataset.ch]=t.value;
  else if(t.id==='wz-eltern')w.eltern=t.value;
  else return;
  w.fehler='';zeichnen()});

document.addEventListener('input',function(ev){if(!w)return;var t=ev.target,v=t.value;
  if(t.id==='wz-name'){w.name=v;var z=$('[data-live=zeichen]');if(z)z.textContent=v.length}
  else if(t.id==='wz-adr'){w.adresse=v;w.pruefung=null;w.vorschlag=false;var e=$('#wz-adr-erg');if(e){e.className='ergebnis';e.innerHTML=''}}
  else if(t.id==='wz-sid'){w.sidHand=v;if(v){w.sid='';document.querySelectorAll('input[name=sid]').forEach(function(r){r.checked=false})}}
  else if(t.id==='wz-pause')w.pause=Math.max(0,parseInt(v,10)||0);
  else if(t.id==='sk-url'){w.skript.url=v;w.skriptTest=null}
  else if(t.id==='sk-key')w.skript.key=v;
  else if(t.id==='gp-such'&&gpop){gpop.such=v;gpop.aktiv=0;popZeichnen();return}
  else if(/^np-/.test(t.id)&&w.neuesPanel)w.neuesPanel[{'np-name':'name','np-url':'url','np-key':'key'}[t.id]]=v;
  else return;
  w.fehler='';fussZeichnen()});

document.addEventListener('keydown',function(ev){
  if(gpop&&ev.target.id==='gp-such'){var k=[].slice.call(document.querySelectorAll('#gp-liste [data-gr-dazu]'));
    if(ev.key==='ArrowDown'||ev.key==='ArrowUp'){ev.preventDefault();gpop.aktiv=(gpop.aktiv+(ev.key==='ArrowDown'?1:-1)+k.length)%Math.max(1,k.length);popZeichnen();return}
    if(ev.key==='Enter'){ev.preventDefault();var b=k[gpop.aktiv];b&&gruppeDazu(b.dataset.grDazu);return}
    if(ev.key==='Escape'){ev.preventDefault();popZu(true);return}}
  if(ev.key==='Escape'&&gpop){popZu(true);return}
  if(ev.key==='Escape'&&ebene.innerHTML){zu();return}
  if(ev.key==='Enter'&&w&&w.modus==='neu'&&ev.target.matches('.wz input[type=text],.wz input[type=number]')){ev.preventDefault();weiter()}});
document.addEventListener('scroll',function(){if(gpop)popLage()},true);
addEventListener('resize',function(){if(gpop)popLage()});
})();

// ---- Bausteine ----
// Dropdown: <select class=dd> bekommt einen eigenen Knopf mit Liste (feste Breite, lange Einträge enden mit …).
// Das echte Feld bleibt darunter und wird mitgeschickt. Pfeiltasten, Enter und Esc gehen.
(function(){
var PFEIL='<svg class="i" viewBox="0 0 24 24"><path d="M6.5 9.5L12 15l5.5-5.5"/></svg>',
    HAKEN='<svg class="i" viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
function text(s){var o=s.options[s.selectedIndex];return o?o.textContent:''}
function esc(t){return String(t).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function zu(k,fokus){if(!k)return;k.classList.remove('offen');var l=k.querySelector('.dd-liste');if(l)l.remove();
  var b=k.querySelector('.dd-knopf');b.setAttribute('aria-expanded','false');if(fokus)b.focus()}
function auf(k){document.querySelectorAll('.dd-k.offen').forEach(function(x){zu(x)});var s=k.querySelector('select'),
  l=document.createElement('div');l.className='dd-liste';l.setAttribute('role','listbox');
  [].forEach.call(s.options,function(o,i){if(o.disabled||o.hidden)return;var b=document.createElement('button');b.type='button';
    b.setAttribute('role','option');b.setAttribute('aria-selected',i===s.selectedIndex?'true':'false');b.dataset.i=i;
    b.innerHTML=HAKEN+'<span>'+esc(o.textContent)+'</span>';l.appendChild(b)});
  k.appendChild(l);k.classList.add('offen');k.querySelector('.dd-knopf').setAttribute('aria-expanded','true');
  (l.querySelector('[aria-selected=true]')||l.querySelector('button')).focus()}
function waehlen(k,i){var s=k.querySelector('select');s.selectedIndex=+i;k.querySelector('.dd-knopf span').textContent=text(s);
  s.dispatchEvent(new Event('change',{bubbles:true}));zu(k,true)}
function einbauen(s){if(s.closest('.dd-k'))return;var k=document.createElement('span');
  k.className='dd-k'+(s.classList.contains('s')?' s':'')+(s.classList.contains('l')?' l':'')+(s.classList.contains('voll')?' voll':'');
  s.parentNode.insertBefore(k,s);k.appendChild(s);s.tabIndex=-1;s.setAttribute('aria-hidden','true');
  var b=document.createElement('button');b.type='button';b.className='dd-knopf';b.setAttribute('aria-haspopup','listbox');
  b.setAttribute('aria-expanded','false');b.setAttribute('aria-label',s.getAttribute('aria-label')||'');
  b.innerHTML='<span>'+esc(text(s))+'</span>'+PFEIL;k.appendChild(b);
  s.addEventListener('change',function(){b.querySelector('span').textContent=text(s)})}
document.querySelectorAll('select.dd').forEach(einbauen);
document.addEventListener('click',function(ev){var b=ev.target.closest('.dd-knopf'),o=ev.target.closest('.dd-liste button');
  if(o){waehlen(o.closest('.dd-k'),o.dataset.i);return}
  if(b){var k=b.closest('.dd-k');k.classList.contains('offen')?zu(k,true):auf(k);return}
  document.querySelectorAll('.dd-k.offen').forEach(function(x){zu(x)})});
document.addEventListener('keydown',function(ev){var t=ev.target,k=t.closest&&t.closest('.dd-k');if(!k)return;
  if(t.classList.contains('dd-knopf')&&(ev.key==='ArrowDown'||ev.key==='ArrowUp')){ev.preventDefault();auf(k);return}
  var l=k.querySelector('.dd-liste');if(!l)return;var bs=[].slice.call(l.querySelectorAll('button')),i=bs.indexOf(t);
  if(ev.key==='ArrowDown'){ev.preventDefault();bs[Math.min(bs.length-1,i+1)].focus()}
  else if(ev.key==='ArrowUp'){ev.preventDefault();bs[Math.max(0,i-1)].focus()}
  else if(ev.key==='Escape'){ev.preventDefault();zu(k,true)}
  else if(ev.key==='Tab'){zu(k)}});
})();

// Chips als Leiter (data-leiter="hoch": eine Gruppe nimmt alle darüber mit, "runter": alle darunter). Klick auf die
// äußerste gewählte nimmt nur sie weg. So entsteht nie eine Auswahl, die TeamSpeak nicht kann.
(function(){
document.addEventListener('click',function(ev){var chip=ev.target.closest('.lchip');if(!chip)return;
  var reihe=chip.closest('[data-leiter]');if(!reihe)return;ev.preventDefault();if(chip.classList.contains('fest'))return;
  var chips=[].slice.call(reihe.querySelectorAll('.lchip')),runter=reihe.dataset.leiter==='runter';
  if(runter)chips.reverse();
  var i=chips.indexOf(chip),an=chips.map(function(c){var x=c.querySelector('input');return x&&x.checked}),
      unterste=an.lastIndexOf(true);
  chips.forEach(function(c,j){var x=c.querySelector('input');if(!x||c.classList.contains('fest'))return;
    var soll=i===unterste?j<i:j<=i;if(x.checked!==soll){x.checked=soll;x.dispatchEvent(new Event('change',{bubbles:true}))}})});
})();

// Stepper: − und + an einem Zahlenfeld, leer heißt ∞.
document.addEventListener('click',function(ev){var b=ev.target.closest('.stepper button');if(!b)return;ev.preventDefault();
  var f=b.parentNode.querySelector('input'),n=(parseInt(f.value,10)||0)+(+b.dataset.schritt||0);
  f.value=n<=0?'':String(n);f.dispatchEvent(new Event('input',{bubbles:true}))});

// Speichern-Leiste für Formulare mit data-entwurf: zählt die geänderten Felder (nach Name, nicht nach Klicks).
(function(){
document.querySelectorAll('form[data-entwurf]').forEach(function(f){
  var leiste=document.createElement('div');leiste.className='speicherleiste';leiste.hidden=true;leiste.setAttribute('role','status');
  leiste.innerHTML='<span></span><button type=button class="btn leise">'+TR('Verwerfen')+'</button><button type=button class="btn primary">'+TR('Speichern')+'</button>';
  document.body.appendChild(leiste);
  function zaehlen(){var namen={};[].forEach.call(f.elements,function(x){if(!x.name||!geaendert(x))return;
    // Schalter mit gleichem Namen zählen einzeln, eine Leiter aus Chips zählt als ein Feld.
    namen[x.type==='checkbox'&&!x.closest('[data-leiter]')?x.name+'='+x.value:x.name]=1});
    var n=Object.keys(namen).length;leiste.hidden=!n;leiste.querySelector('span').textContent=n===1?TR('1 Änderung nicht gespeichert'):TR('{n} Änderungen nicht gespeichert',{n:n});
    return n}
  f.addEventListener('input',zaehlen);f.addEventListener('change',zaehlen);
  leiste.querySelectorAll('button')[0].addEventListener('click',function(){f.reset();
    f.querySelectorAll('select.dd').forEach(function(s){s.dispatchEvent(new Event('change',{bubbles:true}))});
    f.dispatchEvent(new Event('zurueck'));zaehlen()});
  leiste.querySelectorAll('button')[1].addEventListener('click',function(){f.requestSubmit?f.requestSubmit():f.submit()});
  window.addEventListener('beforeunload',function(ev){if(zaehlen()&&!f.dataset.sendet){ev.preventDefault();ev.returnValue=''}});
  f.addEventListener('submit',function(){f.dataset.sendet='1'});
  zaehlen()});
})();

// Platzhalter-Knöpfe ({name} …) fügen an der Schreibmarke ein.
document.addEventListener('click',function(ev){var b=ev.target.closest('[data-einfuegen]');if(!b)return;
  var t=document.getElementById(b.dataset.ziel);if(!t)return;var a=t.selectionStart==null?t.value.length:t.selectionStart,
  z=t.selectionEnd==null?a:t.selectionEnd;t.value=t.value.slice(0,a)+b.dataset.einfuegen+t.value.slice(z);t.focus();
  t.selectionStart=t.selectionEnd=a+b.dataset.einfuegen.length;t.dispatchEvent(new Event('input',{bubbles:true}))});

// Ränge: Seitenleiste rechts zum Bearbeiten eines Rangs. Sie schreibt direkt in die Felder der Zeile, gespeichert wird
// mit der Speichern-Leiste. Abbrechen nimmt zurück, was seit dem Öffnen geändert wurde.
(function(){var sl=document.getElementById('rang-schublade');if(!sl)return;var aktiv=null,vorher=null;
function feld(z,n){return z.querySelector('input[name='+n+']')}
function zeigen(z){['stufe_name','stufe_stunden'].forEach(function(n){var w=feld(z,n).value,el=z.querySelector('[data-zeigt='+n+']');
  if(!el)return;if(n==='stufe_stunden'){var x=parseFloat(w.replace(',','.'));el.textContent=isNaN(x)?'?':x.toLocaleString(document.documentElement.lang||'de')}else el.textContent=w||TR('(ohne Namen)')})}
function oeffnen(z){if(aktiv)aktiv.classList.remove('on');aktiv=z;z.classList.add('on');
  vorher={stufe_name:feld(z,'stufe_name').value,stufe_stunden:feld(z,'stufe_stunden').value};
  sl.querySelectorAll('[data-spiegel]').forEach(function(i){i.value=feld(z,i.dataset.spiegel).value});
  sl.querySelector('h2').textContent=vorher.stufe_name;var b=z.querySelector('.abz').innerHTML;
  sl.querySelectorAll('.abz-gross').forEach(function(a){a.innerHTML=b});
  sl.querySelector('.leute-info').textContent=TR('{leute} mit diesem Rang. Ändern sich die Stunden, rechnet der Bot alle neu ein.',{leute:z.dataset.leute});
  document.querySelectorAll('form[data-rang-index] input[name=index]').forEach(function(i){i.value=z.dataset.rang});
  hbLeiste(sl,true);sl.querySelector('[data-spiegel]').focus({preventScroll:true})}
function zu(zurueck){if(!aktiv)return;if(zurueck)Object.keys(vorher).forEach(function(n){var f=feld(aktiv,n);
  if(f.value!==vorher[n]){f.value=vorher[n];f.dispatchEvent(new Event('input',{bubbles:true}))}});
  zeigen(aktiv);aktiv.classList.remove('on');var z=aktiv;aktiv=null;hbLeiste(sl,false);z.focus({preventScroll:true})}
sl.addEventListener('input',function(ev){var i=ev.target;if(!aktiv||!i.dataset.spiegel)return;var f=feld(aktiv,i.dataset.spiegel);
  f.value=i.value;f.dispatchEvent(new Event('input',{bubbles:true}));zeigen(aktiv);
  if(i.dataset.spiegel==='stufe_name')sl.querySelector('h2').textContent=i.value});
document.addEventListener('click',function(ev){var t=ev.target,z=t.closest('.rang');
  if(z&&!t.closest('.luecke')){oeffnen(z);return}
  var k=t.closest('[data-schublade]');if(k){zu(k.dataset.schublade==='zu')}});
document.addEventListener('keydown',function(ev){var z=ev.target.closest&&ev.target.closest('.rang');
  if(z&&(ev.key==='Enter'||ev.key===' ')&&ev.target===z){ev.preventDefault();oeffnen(z)}
  if(ev.key==='Escape'&&aktiv)zu(true);
  if(ev.key==='Enter'&&aktiv&&ev.target.closest('#rang-schublade')&&ev.target.tagName==='INPUT'){ev.preventDefault();zu(false)}});
var f=document.querySelector('form[data-entwurf]');if(f)f.addEventListener('zurueck',function(){document.querySelectorAll('.rang').forEach(zeigen)});
})();

// Dialoge zum Bestätigen: Knopf mit data-dialog=ID öffnet, data-dialog-zu schließt (Esc geht von selbst).
document.addEventListener('click',function(ev){var b=ev.target.closest('[data-dialog]');
  if(b){var d=document.getElementById(b.dataset.dialog);if(d&&d.showModal){d.showModal();var i=d.querySelector('input:not([type=hidden])');if(i)i.focus()}return}
  var z=ev.target.closest('[data-dialog-zu]');if(z)z.closest('dialog').close()});

// Channel-Rechte: Suche im Baum, Schnellwahl, Satz in Klartext beim Ändern.
(function(){
var such=document.querySelector('.baum-suche');
if(such)such.addEventListener('input',function(){var q=such.value.trim().toLowerCase();
  document.querySelectorAll('.baum-liste .kz').forEach(function(a){var zeigen=!q||a.dataset.name.indexOf(q)>=0;a.hidden=!zeigen;
    var n=a.nextElementSibling;while(n&&n.classList.contains('cl')){n.hidden=!zeigen;n=n.nextElementSibling}})});
var f=document.querySelector('form.kanal-form');if(!f)return;
function chips(feld){return [].slice.call(f.querySelectorAll('[data-feld='+feld+'] input'))}
function setzen(feld,art){var cs=chips(feld);cs.forEach(function(c,i){if(c.disabled)return;
  var soll=art==='alle'||(art==='ohne_gast'&&i<cs.length-1);if(c.checked!==soll){c.checked=soll;c.dispatchEvent(new Event('change',{bubbles:true}))}})}
function stand(feld){var cs=chips(feld),an=cs.filter(function(c){return c.checked});
  if(an.length===cs.length)return 'alle';if(an.every(function(c){return c.disabled}))return 'keine';
  if(an.length===cs.length-1&&!cs[cs.length-1].checked)return 'ohne_gast';return ''}
function reden(){var r=f.querySelector('input[name=reden]');return r?r.checked:true}
function esc(t){return String(t).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function und(n){return n.length>1?n.slice(0,-1).join(', ')+' '+TR('und')+' '+n[n.length-1]:(n[0]||TR('niemand'))}
function satz(){var p=f.querySelector('[data-satz]');if(!p)return;
  var r=chips('rein'),ra=r.filter(function(c){return c.checked}),h=chips('hochladen'),ha=h.filter(function(c){return c.checked});
  var t=ra.length===r.length?TR('Alle dürfen rein'):TR('Nur <b>{rein}</b> dürfen rein',{rein:esc(und(ra.map(function(c){return c.dataset.name})))});
  var pw=f.querySelector('input[name=passwort]'),weg=f.querySelector('input[name=passwort_weg]'),pl=f.querySelector('input[name=plaetze]');
  var mitPw=(pw&&pw.value)||(f.dataset.pw==='1'&&!(weg&&weg.checked)),extra=[];
  if(mitPw)extra.push(TR('mit Passwort'));if(pl&&parseInt(pl.value,10)>0)extra.push(TR('höchstens {plaetze} Leute',{plaetze:parseInt(pl.value,10)}));
  if(extra.length)t+=' ('+extra.join(', ')+')';
  t+=reden()?TR(', alle dürfen reden.')+' ':TR(', niemand darf reden.')+' ';
  t+=ha.length===h.length?TR('Dateien hochladen dürfen alle.'):TR('Dateien hochladen dürfen {hoch}',{hoch:esc(und(ha.map(function(c){return c.dataset.name})))})+'.';
  p.innerHTML=t}
function wahl(){var sw=f.querySelector('[data-schnellwahl]');if(!sw)return;var jetzt={rein:stand('rein'),hochladen:stand('hochladen'),stumm:!reden()},treffer=null;
  sw.querySelectorAll('button').forEach(function(b){var v=JSON.parse(b.dataset.schnell);b.removeAttribute('aria-current');
    if(treffer||!v.rein)return;if(v.rein===jetzt.rein&&v.hochladen===jetzt.hochladen&&!!v.stumm===jetzt.stumm)treffer=b});
  (treffer||sw.querySelector('button:last-child')).setAttribute('aria-current','true')}
f.addEventListener('click',function(ev){var b=ev.target.closest('[data-schnell]');if(!b)return;var v=JSON.parse(b.dataset.schnell);if(!v.rein)return;
  setzen('rein',v.rein);setzen('hochladen',v.hochladen);var r=f.querySelector('input[name=reden]');
  if(r&&r.checked===!!v.stumm){r.checked=!v.stumm;r.dispatchEvent(new Event('change',{bubbles:true}))}satz();wahl()});
['input','change','zurueck'].forEach(function(t){f.addEventListener(t,function(){satz();wahl()})});
wahl();
})();

// Gruppen: Schnellwahl (Wie Guest, Mitglied, Moderator, Alles). Ziele heißt: alle Gruppen unter dieser.
(function(){var f=document.querySelector('form.gruppen-form');if(!f)return;var sw=f.querySelector('[data-gschnell]');if(!sw)return;
function stand(){var s=[].slice.call(f.querySelectorAll('input[name=schalter]')).filter(function(x){return x.checked}).map(function(x){return x.value}).sort(),z=[];
  f.querySelectorAll('[data-ziel]').forEach(function(r){var cs=[].slice.call(r.querySelectorAll('input')),an=cs.filter(function(c){return c.checked});
    if(!an.length)return;if(an.length===cs.filter(function(c){return c.dataset.unter}).length&&an.every(function(c){return c.dataset.unter}))z.push(r.dataset.ziel);else z.push('?'+r.dataset.ziel)});
  return {s:s,z:z.sort()}}
function markieren(){var j=stand(),t=null;sw.querySelectorAll('button').forEach(function(b){b.removeAttribute('aria-current');var v=JSON.parse(b.dataset.gvorlage);
  if(t||!v.schalter)return;if(JSON.stringify(v.schalter.slice().sort())===JSON.stringify(j.s)&&JSON.stringify(v.ziele.slice().sort())===JSON.stringify(j.z))t=b});
  (t||sw.querySelector('button:last-child')).setAttribute('aria-current','true')}
sw.addEventListener('click',function(ev){var b=ev.target.closest('[data-gvorlage]');if(!b)return;var v=JSON.parse(b.dataset.gvorlage);if(!v.schalter)return;
  function setz(x,soll){if(x.checked!==soll){x.checked=soll;x.dispatchEvent(new Event('change',{bubbles:true}))}}
  f.querySelectorAll('input[name=schalter]').forEach(function(x){setz(x,v.schalter.indexOf(x.value)>=0)});
  f.querySelectorAll('[data-ziel]').forEach(function(r){var an=v.ziele.indexOf(r.dataset.ziel)>=0;
    r.querySelectorAll('input').forEach(function(x){setz(x,an&&!!x.dataset.unter)})});markieren()});
['change','zurueck'].forEach(function(t){f.addEventListener(t,markieren)});markieren();
})();

// Rangfolge: Gruppen zwischen Stufen ziehen (oder ⋮), + legt eine leere Stufe an. Das Feld „stufen“ hält das Ergebnis.
(function(){var f=document.querySelector('form.rangfolge');if(!f)return;var ol=f.querySelector('.stufen-liste'),feld=f.querySelector('input[name=stufen]'),zieh=null;
var PLUS='<span class=linie></span><span class=plus><svg class="i" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg></span>';
function stufen(){return [].slice.call(ol.querySelectorAll('li.stk[data-stufe]'))}
function ordnen(){ol.querySelectorAll('.luecke').forEach(function(l){l.remove()});
  stufen().forEach(function(st,i){var leer=!st.querySelector('.rchip:not(.zu)');
    if(leer&&!st.classList.contains('neu')){st.remove();return}
    if(!leer)st.classList.remove('neu');var ph=st.querySelector('.st-leer');if(leer&&!ph)st.querySelector('.st-chips').insertAdjacentHTML('beforeend','<span class=st-leer>'+TR('Gruppe hierher ziehen')+'</span>');
    if(!leer&&ph)ph.remove()});
  stufen().forEach(function(st,i){st.querySelector('.st-n').textContent=i+1;
    var l=document.createElement('li');l.className='luecke';l.innerHTML='<button type=button class=zone aria-label="'+TR('Neue Stufe hier')+'">'+PLUS+'</button>';st.before(l)});
  var wert=JSON.stringify(stufen().map(function(st){return [].slice.call(st.querySelectorAll('.rchip[data-key]')).map(function(c){return c.dataset.key})}).filter(function(x){return x.length}));
  if(feld.value!==wert){feld.value=wert;feld.dispatchEvent(new Event('input',{bubbles:true}))}}
function neueStufe(vor){var st=document.createElement('li');st.className='kkarte stk neu';st.dataset.stufe='';
  st.innerHTML='<span class=st-n></span><div class=st-chips></div><span class=st-info></span>';vor?vor.before(st):ol.appendChild(st);return st}
function hinein(chip,st){var z=st.querySelector('.st-chips'),r=z.querySelector('.rchip.zu,.rchip.fest');r?r.before(chip):z.appendChild(chip);ordnen()}
function zuMenue(){var m=ol.querySelector('.stufen-menue');if(m)m.remove()}
ol.addEventListener('click',function(ev){var z=ev.target.closest('.luecke .zone');
  if(z){neueStufe(z.closest('.luecke').nextElementSibling);ordnen();return}
  var mb=ev.target.closest('[data-stufenmenue]');
  if(mb){ev.stopPropagation();var offen=ol.querySelector('.stufen-menue');zuMenue();var chip=mb.closest('.rchip');if(offen&&offen.parentNode===chip)return;
    var st=chip.closest('li.stk'),alle=stufen(),i=alle.indexOf(st),allein=st.querySelectorAll('.rchip:not(.zu)').length===1,guestHier=!!st.querySelector('.rchip.fest');
    var m=document.createElement('div');m.className='stufen-menue';m.innerHTML='<button type=button data-z=hoch'+(i<=0?' disabled':'')+'>'+TR('Eine Stufe höher')+'</button>'
      +'<button type=button data-z=runter'+(i>=alle.length-1?' disabled':'')+'>'+TR('Eine Stufe tiefer')+'</button>'
      +'<button type=button data-z=neu-oben'+(allein?' disabled':'')+'>'+TR('Eigene Stufe darüber')+'</button>'
      +'<button type=button data-z=neu-unten'+(allein||guestHier?' disabled':'')+'>'+TR('Eigene Stufe darunter')+'</button>';chip.appendChild(m);return}
  var zb=ev.target.closest('.stufen-menue button');
  if(zb){var chip2=zb.closest('.rchip'),st2=chip2.closest('li.stk'),a=stufen(),j=a.indexOf(st2),art=zb.dataset.z;zuMenue();
    if(art==='hoch')hinein(chip2,a[j-1]);else if(art==='runter')hinein(chip2,a[j+1]);
    else if(art==='neu-oben')hinein(chip2,neueStufe(st2));else if(art==='neu-unten')hinein(chip2,neueStufe(st2.nextElementSibling&&st2.nextElementSibling.nextElementSibling));
    return}});
document.addEventListener('click',function(ev){if(!ev.target.closest('.stufen-menue,[data-stufenmenue]'))zuMenue()});
ol.addEventListener('dragstart',function(ev){var c=ev.target.closest('.rchip[draggable]');if(!c)return;zieh=c;c.classList.add('zieht');ol.classList.add('zieht');
  ev.dataTransfer.effectAllowed='move';ev.dataTransfer.setData('text/plain',c.dataset.key);zuMenue()});
ol.addEventListener('dragend',function(){if(zieh)zieh.classList.remove('zieht');zieh=null;ol.classList.remove('zieht');ol.querySelectorAll('.drueber').forEach(function(x){x.classList.remove('drueber')})});
function ziel(t){return t.closest('li.stk[data-stufe],li.luecke')}
ol.addEventListener('dragover',function(ev){if(!zieh)return;var z=ziel(ev.target);if(!z)return;ev.preventDefault();
  ol.querySelectorAll('.drueber').forEach(function(x){if(x!==z)x.classList.remove('drueber')});z.classList.add('drueber')});
ol.addEventListener('drop',function(ev){if(!zieh)return;var z=ziel(ev.target);if(!z)return;ev.preventDefault();
  if(z.classList.contains('luecke'))hinein(zieh,neueStufe(z.nextElementSibling));else hinein(zieh,z)});
f.addEventListener('zurueck',function(){location.reload()});
ordnen();
})();

// ---- Seitenleiste rechts (Baustein für alle Seiten) ----
// Zum Bearbeiten von etwas Bestehendem. Sie schwebt als Karte, beginnt auf Höhe der ersten Karte (data-anker oder der
// erste Bereich mit data-flip) und ist so hoch wie ihr Inhalt. Ab 1000 px rückt die Seite zur Seite statt verdeckt zu
// werden, die Karten gleiten zum neuen Platz (FLIP); wer in eine andere Reihe muss, blendet dort ein statt quer zu fliegen.
// Öffnen: data-leiste="ID" an einem Link (ohne Skript führt er zur Seite mit offener Leiste), schließen: data-leiste-zu.
(function(){
function wenig(){return matchMedia('(prefers-reduced-motion: reduce)').matches}
function karten(){return [].slice.call(document.querySelectorAll('main [data-flip]>*'))}
function messen(){return karten().map(function(el){return el.getBoundingClientRect()})}
function gleiten(vorher){if(wenig())return;karten().forEach(function(el,i){var a=vorher[i];if(!a)return;
  var b=el.getBoundingClientRect(),dx=a.left-b.left,dy=a.top-b.top,sx=b.width?a.width/b.width:1;
  var wandert=Math.abs(dx)>=1||Math.abs(dy)>=1,waechst=Math.abs(sx-1)>.08;if(!wandert&&!waechst)return;
  if(Math.abs(dy)>b.height*.5||Math.abs(dx)>b.width*1.2)
    el.animate([{opacity:0,transform:'scale(.97)'},{opacity:1,transform:'none'}],{duration:260,delay:80,easing:'cubic-bezier(.22,1,.36,1)',fill:'backwards'});
  else el.animate([{transform:'translate('+dx+'px,'+dy+'px)',opacity:wandert?.55:.75},{transform:'none',opacity:1}],{duration:320,easing:'cubic-bezier(.22,1,.36,1)'})})}
function anker(){return document.querySelector('main [data-anker]')||document.querySelector('main [data-flip]')}
function setzen(){var a=anker(),top=Math.max(12,a?Math.round(a.getBoundingClientRect().top):12);
  document.documentElement.style.setProperty('--leiste-top',top+'px')}
function offene(){return document.querySelector('.schublade:not([hidden]):not(.raus)')}
// auf: true öffnen, false schließen. Wird auch von den Rängen benutzt (window.hbLeiste).
function leiste(sl,auf){if(!sl)return;var war=!!offene(),vorher=messen();
  if(auf){[].forEach.call(document.querySelectorAll('.schublade:not([hidden])'),function(x){if(x!==sl)schliessen(x,true)});
    sl.classList.remove('raus');sl.hidden=false;if(!war&&!wenig()){sl.classList.add('rein');sl.addEventListener('animationend',function(){sl.classList.remove('rein')},{once:true})}}
  else schliessen(sl,false);
  var jetzt=!!offene();if(jetzt!==war){document.body.classList.toggle('mit-leiste',jetzt);gleiten(vorher)}setzen()}
function schliessen(sl,sofort){if(sl.hidden)return;
  if(sofort||wenig()){sl.hidden=true;return}
  sl.classList.add('raus');setTimeout(function(){if(sl.classList.contains('raus')){sl.hidden=true;sl.classList.remove('raus')}},330)}
window.hbLeiste=leiste;
document.addEventListener('click',function(ev){var a=ev.target.closest('[data-leiste]');
  if(a){var sl=document.getElementById(a.dataset.leiste);if(!sl)return;ev.preventDefault();
    document.querySelectorAll('details.menu[open]').forEach(function(d){d.removeAttribute('open')});leiste(sl,true);
    document.querySelectorAll('[data-leiste-karte]').forEach(function(k){k.classList.toggle('on',k.dataset.leisteKarte===a.dataset.leiste)});
    var f=sl.querySelector('input:not([type=hidden]),select,textarea,button');if(f&&!f.closest('.sk-kopf'))f.focus({preventScroll:true});return}
  var z=ev.target.closest('[data-leiste-zu]');if(z){ev.preventDefault();var s=z.closest('.schublade');leiste(s,false);
    document.querySelectorAll('[data-leiste-karte].on').forEach(function(k){k.classList.remove('on')});
    if(s&&s.dataset.ohneSkript&&history.replaceState)history.replaceState(null,'',location.pathname+location.search.replace(/([?&])offen=[^&]*&?/,'$1').replace(/[?&]$/,''))}});
document.addEventListener('keydown',function(ev){if(ev.key!=='Escape')return;var s=offene();
  if(!s||s.id==='rang-schublade'||document.querySelector('.dd-k.offen,dialog[open]'))return;
  leiste(s,false);document.querySelectorAll('[data-leiste-karte].on').forEach(function(k){k.classList.remove('on')})});
addEventListener('scroll',function(){if(offene())setzen()},{passive:true});
addEventListener('resize',setzen);
// Kam die Seite schon mit offener Leiste (Link ohne Skript oder nach einem Fehler), rückt sie gleich zur Seite.
var s=offene();if(s){s.dataset.ohneSkript='1';document.body.classList.add('mit-leiste');setzen();
  document.querySelectorAll('[data-leiste-karte="'+s.id+'"]').forEach(function(k){k.classList.add('on')})}
})();

// Dialoge mit data-sofort gehen beim Laden auf (z. B. das einmal gezeigte Passwort eines neuen Kontos).
document.querySelectorAll('dialog[data-sofort]').forEach(function(d){if(d.showModal)d.showModal()});

// Felder, die nur bei einer Wahl gelten (data-bei="panel skript"), zeigt die Seite nur dann. Die Wahl steht in
// einem Feld mit data-steuert im selben Formular.
document.querySelectorAll('select[data-steuert]').forEach(function(s){var f=s.form;if(!f)return;
  function zeigen(){f.querySelectorAll('[data-bei]').forEach(function(x){x.hidden=x.dataset.bei.split(' ').indexOf(s.value)<0})}
  s.addEventListener('change',zeigen);zeigen()});
