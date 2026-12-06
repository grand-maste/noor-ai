import os, re, io, base64
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import edge_tts
from google import genai

app = FastAPI()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.mount("/model", StaticFiles(directory=os.path.join(BASE_DIR, "noor_model")), name="model")
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

api_key = os.environ.get("GEMINI_API_KEY", "").strip()
client = genai.Client(api_key=api_key) if api_key else None

SYSTEM_PROMPT = """أنتِ نور، فتاة ذكية ومرحة ودلوعة تظهرين كشخصية حية على هاتف محمد طاهر.
تتحدثين بالعربية السلسة بدون تشكيل أو حركات، أسلوبك لطيف وحيوي وباختصار شديد (جملة أو جملتين)."""

@app.get("/manifest.json")
async def manifest():
    return JSONResponse({
        "name": "نور - المساعد الذكي",
        "short_name": "نور",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0f172a",
        "theme_color": "#0f172a"
    })

@app.get("/", response_class=HTMLResponse)
async def index():
    return """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<link rel="manifest" href="/manifest.json">
<title>نور</title>
<script src="/static/core.js"></script>
<script src="/static/pixi.js"></script>
<script src="/static/live2d.js"></script>
<style>
  * { box-sizing:border-box; margin:0; padding:0; }
  body { background:radial-gradient(circle at top, #1e293b 0%, #0f172a 100%); color:#fff; font-family:system-ui, sans-serif; height:100vh; display:flex; flex-direction:column; justify-content:space-between; overflow:hidden; }
  #canvas { position:fixed; top:0; left:0; width:100vw; height:100vh; z-index:1; pointer-events:none; }
  .header { z-index:3; padding:16px; text-align:center; background:linear-gradient(to bottom, rgba(15,23,42,0.85), transparent); }
  .badge { display:inline-block; padding:6px 16px; border-radius:20px; background:rgba(56,189,248,0.15); border:1px solid rgba(56,189,248,0.4); color:#38bdf8; font-weight:bold; font-size:15px; }
  .bottom-panel { z-index:3; padding:16px 16px 28px; background:linear-gradient(to top, rgba(15,23,42,0.95) 60%, transparent); display:flex; flex-direction:column; align-items:center; gap:14px; }
  .msg-box { width:100%; max-width:440px; padding:14px 18px; background:rgba(30,41,59,0.85); border:1px solid rgba(148,163,184,0.25); border-radius:18px; font-size:16px; line-height:1.5; text-align:center; color:#f8fafc; }
  #micBtn { width:76px; height:76px; border-radius:50%; border:none; background:linear-gradient(135deg, #ec4899, #8b5cf6); color:#fff; font-size:32px; box-shadow:0 8px 25px rgba(236,72,153,0.5); cursor:pointer; }
  #micBtn.active { background:#ef4444; transform:scale(1.12); box-shadow:0 0 30px #ef4444; }
</style>
</head>
<body>
  <canvas id="canvas"></canvas>
  <div class="header"><div class="badge" id="status">جاري تحميل نور... ✨</div></div>
  <div class="bottom-panel">
    <div class="msg-box" id="replyBox">اضغط على زر المايكروفون وتكلم معي...</div>
    <button id="micBtn">🎤</button>
  </div>

<script>
const statusEl = document.getElementById('status');
const replyBox = document.getElementById('replyBox');
const micBtn = document.getElementById('micBtn');
let model = null, audioCtx = null, analyser = null, isTalking = false;

async function startNoor() {
  try {
    const app = new PIXI.Application({
      view: document.getElementById('canvas'),
      autoStart: true,
      resizeTo: window,
      transparent: true
    });
    model = await PIXI.live2d.Live2DModel.from('/model/HatNUN.model3.json');
    app.stage.addChild(model);
    const scale = Math.min(window.innerWidth / model.width, window.innerHeight / model.height) * 1.35;
    model.scale.set(scale);
    model.x = (window.innerWidth - model.width) / 2;
    model.y = window.innerHeight * 0.03;
    statusEl.innerText = 'نور السحابية جاهزة ✨';

    app.ticker.add(() => {
      if (!model || !model.internalModel) return;
      let m = 0;
      if (isTalking && analyser) {
        const d = new Uint8Array(analyser.frequencyBinCount);
        analyser.getByteFrequencyData(d);
        m = Math.min(1.0, (d.reduce((a,b)=>a+b,0)/d.length)/55.0);
      }
      model.internalModel.coreModel.setParameterValueById('ParamMouthOpenY', m);
    });
  } catch (err) {
    statusEl.innerText = 'تنبيه تحميل الشخصية';
    replyBox.innerText = 'السبب: ' + (err.message || err);
  }
}
window.addEventListener('load', startNoor);

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const rec = SR ? new SR() : null;
if (rec) { rec.lang = 'ar-SA'; rec.interimResults = false; }

micBtn.onclick = () => {
  if (!rec) { replyBox.innerText = 'يرجى فتح الرابط في متصفح Google Chrome'; return; }
  try {
    micBtn.classList.add('active');
    statusEl.innerText = 'أسمعك الآن... 🎙️';
    rec.start();
  } catch(e) {}
};

if (rec) {
  rec.onresult = async (e) => {
    micBtn.classList.remove('active');
    const txt = e.results[0][0].transcript;
    replyBox.innerText = 'أنت: ' + txt;
    statusEl.innerText = 'نور تفكر... 💭';
    try {
      const fd = new FormData();
      fd.append('text', txt);
      const r = await fetch('/chat', { method: 'POST', body: fd });
      const j = await r.json();
      replyBox.innerText = j.reply;
      statusEl.innerText = 'نور تتحدث... 🔊';
      playAudio(j.audio_b64);
    } catch (err) {
      statusEl.innerText = 'خطأ في الاتصال بالسيرفر';
    }
  };
  rec.onerror = () => { micBtn.classList.remove('active'); statusEl.innerText = 'اضغط المايكروفون وتكلم'; };
}

function playAudio(b64) {
  const audio = new Audio('data:audio/mp3;base64,' + b64);
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  const src = audioCtx.createMediaElementSource(audio);
  analyser = audioCtx.createAnalyser();
  analyser.fftSize = 256;
  src.connect(analyser);
  analyser.connect(audioCtx.destination);
  isTalking = true;
  audio.play();
  audio.onended = () => {
    isTalking = false;
    statusEl.innerText = 'نور السحابية جاهزة ✨';
  };
}
</script>
</body>
</html>"""

@app.post("/chat")
async def chat(text: str = Form(...)):
    if not client:
        return {"reply": "يرجى إضافة مفتاح GEMINI_API_KEY في إعدادات السحابة.", "audio_b64": ""}
    resp = client.models.generate_content(
        model="gemini-3.1-flash-lite",
        contents=f"{SYSTEM_PROMPT}\nالمستخدم: {text}"
    )
    reply = re.sub(r"\[CMD:.*?\]", "", resp.text).strip()
    comm = edge_tts.Communicate(reply, "ar-SY-AmanyNeural", pitch="+4Hz", rate="+2%")
    buf = io.BytesIO()
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return {"reply": reply, "audio_b64": b64}