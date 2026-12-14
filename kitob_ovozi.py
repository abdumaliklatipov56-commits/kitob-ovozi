#!/usr/bin/env python3
"""Kitob Ovozi (bitta fayl: server + ilova): haqiqiy oʻzbekcha Microsoft Neural ovozi (uz-UZ-Madina/Sardor).
Oʻrnatish:  pip install -U edge-tts
Ishga tushirish:  python kitob_ovozi.py
Brauzer oʻzi ochiladi, yoki oching: http://localhost:8765  (telefonda: konsolda chiqqan manzil)"""
import asyncio, os, socket, hashlib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import edge_tts

HERE = os.path.dirname(os.path.abspath(__file__))
VOICES = {"uz-UZ-MadinaNeural", "uz-UZ-SardorNeural"}
CACHE = {}

PAGE = r"""<!DOCTYPE html>
<html lang="uz">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>Kitob Ovozi — oʻzbekcha oʻqish</title>
<style>
:root{--bg:#faf7f2;--card:#fff;--tx:#222;--mut:#6b6b6b;--ac:#1b6b5a;--ac2:#e8f3f0;--hl:#fff3c4;--bd:#e2ddd3;--err:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#16181a;--card:#1f2326;--tx:#e8e6e1;--mut:#a09d96;--ac:#4fc3a6;--ac2:#1d2f2b;--hl:#3b3416;--bd:#33393d;--err:#ff8a80}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--tx);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;line-height:1.5}
.wrap{max-width:820px;margin:0 auto;padding:12px}
.card{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:14px;margin-bottom:12px}
h1{font-size:1.25rem;margin:4px 0 12px}
h2{font-size:1rem;margin:0 0 8px}
button,select{font:inherit;border-radius:10px;border:1px solid var(--bd);background:var(--card);color:var(--tx);padding:9px 14px;cursor:pointer}
button.p{background:var(--ac);color:#fff;border-color:var(--ac)}
button:disabled{opacity:.5}
textarea{width:100%;min-height:90px;border-radius:10px;border:1px solid var(--bd);background:var(--bg);color:var(--tx);padding:10px;font:inherit}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.mut{color:var(--mut);font-size:.85rem}
#status{padding:8px 12px;border-radius:10px;background:var(--ac2);font-size:.88rem;margin-top:8px}
#status.err{color:var(--err)}
.ctrl{position:sticky;top:0;z-index:5}
input[type=range]{flex:1;min-width:110px}
#reader{padding-bottom:50vh}
.para{padding:10px 12px;border-radius:10px;margin:6px 0;cursor:pointer;border-left:4px solid transparent}
.para.cur{background:var(--hl);border-left-color:var(--ac)}
.para .en{color:var(--mut);font-size:.88em;margin-bottom:4px}
.para .uz.wait{color:var(--mut);font-style:italic}
.tag{font-size:.7rem;color:var(--mut)}
.pbar{height:6px;background:var(--bd);border-radius:3px;overflow:hidden;margin-top:8px}
.pbar i{display:block;height:100%;background:var(--ac);width:0}
</style>
</head>
<body>
<div class="wrap">
<h1>📖 Kitob Ovozi</h1>

<div class="card">
  <h2>1. Kitob yuklash</h2>
  <div class="row">
    <button class="p" onclick="document.getElementById('file').click()">📂 Fayl tanlash (PDF, DOCX, EPUB, TXT)</button>
    <input id="file" type="file" accept=".pdf,.docx,.epub,.txt" hidden>
    <button id="testBtn">🔊 Ovozni tekshirish (Test)</button>
    <select id="voice"><option value="uz-UZ-MadinaNeural">Madina (ayol)</option><option value="uz-UZ-SardorNeural">Sardor (erkak)</option></select>
  </div>
  <p class="mut" style="margin:10px 0 4px">yoki matnni shu yerga joylang:</p>
  <textarea id="paste" placeholder="Matnni nusxalab joylashtiring..."></textarea>
  <div class="row" style="margin-top:8px">
    <button id="pasteBtn">Matnni yuklash</button>
    <label class="mut">Til:
      <select id="langMode">
        <option value="auto">Avto aniqlash</option>
        <option value="en">Ingliz → Oʻzbek tarjima</option>
        <option value="uz">Allaqachon oʻzbekcha</option>
      </select>
    </label>
  </div>
  <div id="status">Tayyor. Kitob yuklang yoki testni bosing.</div>
</div>

<div class="card ctrl">
  <div class="row">
    <button class="p" id="playBtn">▶ Oʻqish</button>
    <button id="prevBtn">⏮</button>
    <button id="nextBtn">⏭</button>
    <select id="view">
      <option value="both">Ikki tilli</option>
      <option value="uz">Faqat oʻzbekcha</option>
    </select>
  </div>
  <div class="row" style="margin-top:8px">
    <label class="mut">Tezlik <b id="rv">1.0x</b></label>
    <input id="rate" type="range" min="0.75" max="1.5" step="0.05" value="1">
    <label class="mut">Shrift <b id="fv">18</b></label>
    <input id="font" type="range" min="14" max="30" step="1" value="18">
  </div>
  <div class="pbar"><i id="bar"></i></div>
  <div class="mut" id="pos" style="margin-top:4px"></div>
</div>

<div id="reader"></div>
</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/mammoth/1.6.0/mammoth.browser.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js"></script>
<script>
const $=id=>document.getElementById(id);
const S={paras:[],idx:0,playing:false,token:0,src:0,tr:{},aheadPar:3,aheadAudio:2,doTranslate:false};
const player=new Audio(); player.preservesPitch=true;

function setStatus(t,err){const s=$('status');s.textContent=t;s.className=err?'err':'';}

/* ---------- TTS manbalari (zaxira tartibida) ---------- */
const TTS_BASE=location.protocol.startsWith('http')?'':'http://localhost:8765';
const SOURCES=[
 {name:'Microsoft Neural (uz-UZ)',url:t=>TTS_BASE+'/tts?voice='+encodeURIComponent($('voice').value)+'&text='+encodeURIComponent(t)}
];
function cleanForTTS(t){
 return t.replace(/([oOgG])['ʼ‘’`´ʻ]/g,'$1ʻ').replace(/\s+/g,' ').trim();
}
function splitChunks(text,max=350){
 text=cleanForTTS(text);
 const sents=text.match(/[^.!?…;:]+[.!?…;:]*["»”)]*\s*/g)||[text];
 const out=[];let cur='';
 const push=()=>{if(cur.trim())out.push(cur.trim());cur='';};
 for(let s of sents){
  while(s.length>max){
   let cut=s.lastIndexOf(',',max); if(cut<40)cut=s.lastIndexOf(' ',max); if(cut<1)cut=max;
   if((cur+s.slice(0,cut)).length>max)push();
   cur+=s.slice(0,cut+1);push();s=s.slice(cut+1);
  }
  if((cur+s).length>max)push();
  cur+=s;
 }
 push();
 return out.filter(x=>/[\p{L}\p{N}]/u.test(x));
}
function tryPlayUrl(url,token){
 return new Promise((res,rej)=>{
  let done=false;
  const fin=(ok,e)=>{if(done)return;done=true;clearTimeout(to);player.onended=player.onerror=player.onplaying=null;ok?res():rej(e)};
  const to=setTimeout(()=>{player.pause();fin(false,'timeout')},9000);
  player.onplaying=()=>{clearTimeout(to);player.onerror=()=>fin(false,'err');player.onended=()=>fin(true)};
  player.onerror=()=>fin(false,'error');
  player.src=url;player.playbackRate=+$('rate').value;
  player.play().catch(e=>fin(false,e));
  player._abort=()=>{fin(true)};
 });
}
async function speakChunk(text,token){
 // 1) onlayn manbalar
 for(let k=0;k<SOURCES.length;k++){
  const i=(S.src+k)%SOURCES.length;
  if(token!==S.token)return;
  try{
   setStatus('🔊 Oʻqilmoqda — manba: '+SOURCES[i].name);
   await tryPlayUrl(SOURCES[i].url(text),token);
   S.src=i;return;
  }catch(e){
   if(token!==S.token)return;
   setStatus('⚠️ '+SOURCES[i].name+' ishlamadi, qayta urinilmoqda...',true);
  }
 }
 throw new Error('Ovoz serveri javob bermadi. kitob_ovozi.py ishga tushirilganini va internet borligini tekshiring.');
}
function prefetchAudio(text){
 const u=SOURCES[S.src].url(text);
 const a=new Audio();a.preload='auto';a.src=u;
 (S._pf=S._pf||[]).push(a);if(S._pf.length>12)S._pf.shift();
}

/* ---------- Tarjima ---------- */
async function gtx(text){
 const u='https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=uz&dt=t&q='+encodeURIComponent(text);
 const r=await fetch(u);if(!r.ok)throw new Error('gtx '+r.status);
 const j=await r.json();return j[0].map(x=>x[0]).join('');
}
async function mymem(text){
 const r=await fetch('https://api.mymemory.translated.net/get?langpair=en|uz&q='+encodeURIComponent(text.slice(0,480)));
 const j=await r.json();if(!j.responseData||!j.responseData.translatedText)throw new Error('mm');
 return j.responseData.translatedText;
}
function polish(t){
 return t.replace(/\s+([,.!?;:])/g,'$1').replace(/o['’`‘]/g,'oʻ').replace(/g['’`‘]/g,'gʻ').replace(/O['’`‘]/g,'Oʻ').replace(/G['’`‘]/g,'Gʻ').trim();
}
function translateAt(i){
 if(i<0||i>=S.paras.length)return Promise.resolve();
 const p=S.paras[i];
 if(!S.doTranslate){p.uz=p.en;renderPara(i);return Promise.resolve();}
 if(S.tr[i])return S.tr[i];
 S.tr[i]=(async()=>{
  let out=null;
  for(let a=0;a<2&&!out;a++){try{out=await gtx(p.en)}catch(e){await new Promise(r=>setTimeout(r,500))}}
  if(!out){try{out=await mymem(p.en)}catch(e){}}
  if(!out){delete S.tr[i];p.err=true;renderPara(i);throw new Error('Tarjima xatosi');}
  p.uz=polish(out);p.err=false;renderPara(i);
 })();
 return S.tr[i];
}
function lookAhead(i){
 for(let k=0;k<=S.aheadPar;k++)translateAt(i+k).catch(()=>{});
 // ovozni oldindan yuklash
 (async()=>{
  for(let k=1;k<=S.aheadAudio;k++){
   const j=i+k;if(j>=S.paras.length)break;
   try{await translateAt(j)}catch(e){continue}
   const ch=splitChunks(S.paras[j].uz);if(ch[0])prefetchAudio(ch[0]);
   if(ch[1])prefetchAudio(ch[1]);
  }
 })();
}

/* ---------- Oʻqish ---------- */
async function playLoop(){
 const token=++S.token;S.playing=true;updPlay();
 try{
  while(S.playing&&token===S.token&&S.idx<S.paras.length){
   const i=S.idx;highlight(i);lookAhead(i);
   setStatus('⏳ '+(S.doTranslate?'Tarjima tayyorlanmoqda...':'Tayyorlanmoqda...'));
   await translateAt(i);
   if(token!==S.token)return;
   const chunks=splitChunks(S.paras[i].uz);
   for(let c=0;c<chunks.length;c++){
    if(token!==S.token)return;
    if(chunks[c+1])prefetchAudio(chunks[c+1]);
    await speakChunk(chunks[c],token);
   }
   if(token!==S.token)return;
   S.idx++;
  }
  if(token===S.token){S.playing=false;updPlay();if(S.idx>=S.paras.length)setStatus('✅ Kitob tugadi.');}
 }catch(e){
  if(token===S.token){S.playing=false;updPlay();setStatus('❌ '+e.message,true);}
 }
}
function stop(){S.token++;S.playing=false;player.pause();if(player._abort)try{player._abort()}catch(e){}
 if('speechSynthesis' in window)speechSynthesis.cancel();updPlay();}
function jump(i){
 i=Math.max(0,Math.min(S.paras.length-1,i));const was=S.playing;
 stop();S.idx=i;highlight(i);
 if(was)setTimeout(playLoop,50);
}
function updPlay(){$('playBtn').textContent=S.playing?'⏸ Toʻxtatish':'▶ Oʻqish';}

/* ---------- Interfeys ---------- */
function renderPara(i){
 const d=document.getElementById('p'+i);if(!d)return;const p=S.paras[i];
 const both=$('view').value==='both'&&S.doTranslate;
 let h='';
 if(both)h+='<div class="en">'+esc(p.en)+'</div>';
 if(p.uz)h+='<div class="uz">'+esc(p.uz)+'</div>';
 else h+='<div class="uz wait">'+(p.err?'⚠️ tarjima xatosi (qayta uriniladi)':'… tarjima kutilmoqda')+'</div>';
 d.innerHTML=h;
}
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function renderAll(){
 const r=$('reader');r.innerHTML='';
 S.paras.forEach((p,i)=>{
  const d=document.createElement('div');d.className='para';d.id='p'+i;
  d.onclick=()=>jump(i);r.appendChild(d);renderPara(i);
 });
 highlight(S.idx,false);
}
function highlight(i,scroll=true){
 document.querySelectorAll('.para.cur').forEach(e=>e.classList.remove('cur'));
 const d=document.getElementById('p'+i);
 if(d){d.classList.add('cur');if(scroll)d.scrollIntoView({behavior:'smooth',block:'center'});}
 $('pos').textContent=S.paras.length?('Xatboshi '+(i+1)+' / '+S.paras.length):'';
 $('bar').style.width=S.paras.length?((i+1)/S.paras.length*100)+'%':'0';
}

/* ---------- Matnni xatboshilarga ajratish ---------- */
function toParas(text){
 text=text.replace(/\r/g,'').replace(/\u00ad/g,'');
 let blocks=text.split(/\n\s*\n+/).map(b=>b.replace(/\s*\n\s*/g,' ').replace(/\s+/g,' ').trim()).filter(Boolean);
 if(blocks.length<3&&text.includes('\n'))blocks=text.split(/\n+/).map(b=>b.trim()).filter(Boolean);
 const out=[];
 for(const b of blocks){
  if(b.length<=700){out.push(b);continue;}
  const s=b.match(/[^.!?…]+[.!?…]+["»”)]*\s*|[^.!?…]+$/g)||[b];let cur='';
  for(const x of s){if((cur+x).length>600&&cur){out.push(cur.trim());cur=''}cur+=x}
  if(cur.trim())out.push(cur.trim());
 }
 return out.filter(x=>/[\p{L}\p{N}]/u.test(x));
}
function isEnglish(t){
 const w=t.slice(0,3000).toLowerCase().match(/[a-z']+/g)||[];if(w.length<20)return false;
 const c=new Set(['the','and','of','to','in','that','is','was','he','she','it','you','with','for','his','her','had','but','not','on']);
 let n=0;for(const x of w)if(c.has(x))n++;
 const uzc=new Set(['va','bu','bir','uchun','bilan','men','sen','u','ham','lekin','edi']);
 let m=0;for(const x of w)if(uzc.has(x))m++;
 return n/w.length>0.12&&n>m*2;
}
function loadText(text,name){
 const paras=toParas(text);
 if(!paras.length){setStatus('❌ Matn topilmadi (skanerlangan PDF boʻlishi mumkin).',true);return;}
 stop();
 const m=$('langMode').value;
 S.doTranslate=m==='en'||(m==='auto'&&isEnglish(text));
 S.paras=paras.map(t=>S.doTranslate?{en:t,uz:null}:{en:t,uz:t});
 S.tr={};S.idx=0;
 renderAll();
 setStatus('✅ '+(name||'Matn')+' yuklandi: '+paras.length+' xatboshi. '+(S.doTranslate?'Ingliz tilidan oʻzbekchaga tarjima yoqildi.':'Oʻzbekcha matn sifatida oʻqiladi.'));
 lookAhead(0);
}

/* ---------- Fayl oʻqish ---------- */
pdfjsLib.GlobalWorkerOptions.workerSrc='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
async function readPDF(buf){
 const pdf=await pdfjsLib.getDocument({data:buf}).promise;let out='';
 for(let n=1;n<=pdf.numPages;n++){
  setStatus('PDF oʻqilmoqda: '+n+'/'+pdf.numPages);
  const pg=await pdf.getPage(n);const c=await pg.getTextContent();
  let lastY=null,line='',lines=[],h=0;
  for(const it of c.items){
   const y=it.transform[5];h=Math.max(h,it.height||10);
   if(lastY!==null&&Math.abs(y-lastY)>2){lines.push({t:line,y:lastY});line='';}
   line+=it.str+(it.hasEOL?' ':'');lastY=y;
  }
  if(line)lines.push({t:line,y:lastY});
  let page='';
  for(let i=0;i<lines.length;i++){
   page+=lines[i].t.trim();
   const gap=i+1<lines.length?Math.abs(lines[i].y-lines[i+1].y):0;
   if(gap>h*1.9)page+='\n\n';else page+=' ';
  }
  page=page.replace(/(\w)-\s+(?=[a-z])/g,'$1');
  out+=page+'\n\n';
 }
 return out;
}
async function readDOCX(buf){return (await mammoth.extractRawText({arrayBuffer:buf})).value;}
async function readEPUB(buf){
 const zip=await JSZip.loadAsync(buf);
 const dp=new DOMParser();
 const cont=dp.parseFromString(await zip.file('META-INF/container.xml').async('string'),'application/xml');
 const opfPath=cont.querySelector('rootfile').getAttribute('full-path');
 const base=opfPath.includes('/')?opfPath.slice(0,opfPath.lastIndexOf('/')+1):'';
 const opf=dp.parseFromString(await zip.file(opfPath).async('string'),'application/xml');
 const man={};opf.querySelectorAll('manifest > item').forEach(i=>man[i.getAttribute('id')]=i.getAttribute('href'));
 let out='';const refs=[...opf.querySelectorAll('spine > itemref')];
 for(let k=0;k<refs.length;k++){
  setStatus('EPUB oʻqilmoqda: '+(k+1)+'/'+refs.length);
  const href=man[refs[k].getAttribute('idref')];if(!href)continue;
  const f=zip.file(decodeURIComponent(base+href))||zip.file(base+href);if(!f)continue;
  const doc=dp.parseFromString(await f.async('string'),'text/html');
  doc.querySelectorAll('script,style').forEach(e=>e.remove());
  const els=doc.querySelectorAll('p,h1,h2,h3,h4,h5,h6,li,blockquote');
  if(els.length)els.forEach(e=>{if(!e.querySelector('p,li'))out+=e.textContent.replace(/\s+/g,' ').trim()+'\n\n'});
  else out+=(doc.body?doc.body.textContent:'')+'\n\n';
 }
 return out;
}
$('file').onchange=async e=>{
 const f=e.target.files[0];if(!f)return;
 try{
  setStatus('Fayl oʻqilmoqda: '+f.name);
  const ext=f.name.split('.').pop().toLowerCase();let text;
  if(ext==='txt')text=await f.text();
  else{
   const buf=await f.arrayBuffer();
   if(ext==='pdf')text=await readPDF(buf);
   else if(ext==='docx')text=await readDOCX(buf);
   else if(ext==='epub')text=await readEPUB(buf);
   else throw new Error('Fayl turi qoʻllab-quvvatlanmaydi');
  }
  loadText(text,f.name);
 }catch(err){setStatus('❌ Faylni oʻqib boʻlmadi: '+err.message,true);}
 e.target.value='';
};
$('pasteBtn').onclick=()=>{const t=$('paste').value.trim();if(!t)return setStatus('Matn kiriting.',true);loadText(t,'Joylangan matn');};

/* ---------- Test ---------- */
$('testBtn').onclick=async()=>{
 stop();const token=++S.token;
 try{
  await speakChunk("Assalomu alaykum! Bu oʻzbek tilidagi ovoz sinovi. Gʻoya, shoshilmay, changalzor, bahor.",token);
  if(token===S.token)setStatus('✅ Ovoz ishlayapti. Faol manba: '+SOURCES[S.src].name);
 }catch(e){setStatus('❌ '+e.message,true);}
};

/* ---------- Boshqaruv ---------- */
$('playBtn').onclick=()=>{
 if(!S.paras.length)return setStatus('Avval kitob yuklang.',true);
 S.playing?stop():playLoop();
};
$('prevBtn').onclick=()=>S.paras.length&&jump(S.idx-1);
$('nextBtn').onclick=()=>S.paras.length&&jump(S.idx+1);
$('rate').oninput=e=>{$('rv').textContent=(+e.target.value).toFixed(2).replace(/0$/,'')+'x';player.playbackRate=+e.target.value;};
$('font').oninput=e=>{$('fv').textContent=e.target.value;$('reader').style.fontSize=e.target.value+'px';};
$('view').onchange=()=>S.paras.forEach((_,i)=>renderPara(i));
$('reader').style.fontSize='18px';
if('mediaSession' in navigator){
 navigator.mediaSession.setActionHandler('play',()=>!S.playing&&playLoop());
 navigator.mediaSession.setActionHandler('pause',stop);
 navigator.mediaSession.setActionHandler('nexttrack',()=>jump(S.idx+1));
 navigator.mediaSession.setActionHandler('previoustrack',()=>jump(S.idx-1));
}
</script>
</body>
</html>
"""

async def synth(text, voice):
    buf = bytearray()
    async for ch in edge_tts.Communicate(text, voice).stream():
        if ch["type"] == "audio":
            buf += ch["data"]
    return bytes(buf)

class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        if u.path == "/tts":
            q = parse_qs(u.query)
            text = (q.get("text", [""])[0]).strip()
            voice = q.get("voice", ["uz-UZ-MadinaNeural"])[0]
            if not text or len(text) > 1000 or voice not in VOICES:
                return self._send(400, b"bad request", "text/plain")
            key = hashlib.md5((voice + text).encode()).hexdigest()
            try:
                if key not in CACHE:
                    if len(CACHE) > 300: CACHE.clear()
                    CACHE[key] = asyncio.run(synth(text, voice))
                data = CACHE[key]
                if not data: raise RuntimeError("boʻsh audio")
                return self._send(200, data, "audio/mpeg")
            except Exception as e:
                print("TTS xato:", e)
                return self._send(502, str(e).encode(), "text/plain")
        self._send(404, b"not found", "text/plain")

    def log_message(self, *a): pass

def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "localhost"

if __name__ == "__main__":
    import webbrowser, threading
    port = int(os.environ.get("PORT", 8765))
    if "PORT" not in os.environ:  # mahalliy ishga tushirishda brauzerni ochish
        threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    print(f"Kompyuterda:  http://localhost:{port}")
    print(f"Telefonda (bir xil Wi-Fi): http://{lan_ip()}:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
