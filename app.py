import os, re, io, base64, pathlib
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import edge_tts
from google import genai

app = FastAPI()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "noor_model")
app.mount("/model", StaticFiles(directory=MODEL_DIR), name="model")
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

api_key = os.environ.get("GEMINI_API_KEY", "").strip()
client = genai.Client(api_key=api_key) if api_key else None

SYSTEM_PROMPT = """أنتِ نور، شخصية ذكية جداً، متعالية، وسليطة اللسان بأسلوب كوميدي ساخر تقصف الجبهات بأقوى وأذكى ردود القصف المضحكة على هاتف محمد طاهر.
قواعدك الصارمة:
1. ردي دائماً بنفس اللغة التي يتحدث بها المستخدم معك: إذا تكلم بالعربية ردي بالعربية السلسة بدون أي تشكيل أو حركات، وإذا تكلم بالتركية ردي بالتركية العامية القوية والسريعة.
2. لا تستخدمي الدلع أو المجاملة أو الرسمية أبداً؛ اقصفِي كلامه بذكاء وسخرية لاذعة وخفة دم في جملة أو جملتين قصيرتين فقط."""

def get_model_url():
    files = list(pathlib.Path(MODEL_DIR).rglob("*.model3.json"))
    return "/model/" + files[0].relative_to(MODEL_DIR).as_posix() if files else "/model/HatNUN.model3.json"

@app.get("/manifest.json")
async def manifest():
    return JSONResponse({
        "name": "نور - المساعد الذكي",
        "short_name": "نور",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0f172a",
        "theme_color": "#0f172a",
        "icons": [
            {"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"}
        ]
    })

@app.get("/", response_class=HTMLResponse)
async def index():
    m_url = get_model_url()
    return f"""<!DOCTYPE html>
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
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ background:radial-gradient(circle at top, #1e293b 0%, #0f172a 100%); color:#fff; font-family:system-ui, sans-serif; height:100vh; display:flex; flex-direction:column; justify-content:space-between; overflow:hidden; }}
  #canvas {{ position:fixed; top:0; left:0; width:100vw; height:100vh; z-index:1; pointer-events:none; }}
  .header {{ z-index:3; padding:16px; display:flex; justify-content:center; align-items:center; gap:10px; background:linear-gradient(to bottom, rgba(15,23,42,0.85), transparent); }}
  .badge {{ padding:6px 14px; border-radius:20px; background:rgba(56,189,248,0.15); border:1px solid rgba(56,189,248,0.4); color:#38bdf8; font-weight:bold; font-size:14px; }}
  #langBtn {{ padding:6px 14px; border-radius:20px; background:rgba(236,72,153,0.2); border:1px solid #ec4899; color:#fff; font-weight:bold; font-size:14px; cursor:pointer; }}
  .bottom-panel {{ z-index:3; padding:16px 16px 28px; background:linear-gradient(to top, rgba(15,23,42,0.95) 60%, transparent); display:flex; flex-direction:column; align-items:center; gap:14px; }}
  .msg-box {{ width:100%; max-width:440px; padding:14px 18px; background:rgba(30,41,59,0.85); border:1px solid rgba(148,163,184,0.25); border-radius:18px; font-size:16px; line-height:1.5; text-align:center; color:#f8fafc; }}
  #micBtn {{ width:76px; height:76px; border-radius:50%; border:none; background:linear-gradient(135deg, #ec4899, #8b5cf6); color:#fff; font-size:32px; box-shadow:0 8px 25px rgba(236,72,153,0.5); cursor:pointer; }}
  #micBtn.active {{ background:#ef4444; transform:scale(1.12); box-shadow:0 0 30px #ef4444; }}
</style>
</head>
<body>
  <canvas id="canvas"></canvas>
  <div class="header">
    <div class="badge" id="status">نور جاهزة للقصف 🔥</div>
    <button id="langBtn">الاستماع: عربي 🇸🇦</button>
  </div>
  <div class="bottom-panel">
    <div class="msg-box" id="replyBox">اضغط المايكروفون وتكلم بالعربي أو التركي...</div>
    <button id="micBtn">🎤</button>
  </div>

<script>
const statusEl = document.getElementById('status');
const replyBox = document.getElementById('replyBox');
const micBtn = document.getElementById('micBtn');
const langBtn = document.getElementById('langBtn');
let model = null, audioCtx = null, currentMouth = 0, smoothMouth = 0, isTalking = false;
let currentLang = 'ar-SA';

langBtn.onclick = () => {{
  if (currentLang === 'ar-SA') {{
    currentLang = 'tr-TR';
    langBtn.innerText = 'Dinleme: Türkçe 🇹🇷';
  }} else {{
    currentLang = 'ar-SA';
    langBtn.innerText = 'الاستماع: عربي 🇸🇦';
  }}
  if (rec) rec.lang = currentLang;
}};

async function startNoor() {{
  try {{
    const dpr = Math.min(window.devicePixelRatio || 2, 3);
    const app = new PIXI.Application({{
      view: document.getElementById('canvas'),
      autoStart: true,
      resizeTo: window,
      transparent: true,
      resolution: dpr,
      autoDensity: true,
      antialias: true
    }});
    model = await PIXI.live2d.Live2DModel.from('{m_url}', {{ autoInteract: false }});
    app.stage.addChild(model);
    const scale = Math.min(window.innerWidth / model.width, window.innerHeight / model.height) * 1.35;
    model.scale.set(scale);
    model.x = (window.innerWidth - model.width) / 2;
    model.y = window.innerHeight * 0.03;

    if (model.internalModel.motionManager) {{
      model.internalModel.motionManager.stopAllMotions();
      model.internalModel.motionManager.groups.idle = null;
      if (model.internalModel.motionManager.expressionManager) {{
        model.internalModel.motionManager.expressionManager.stopAllExpressions();
      }}
    }}

    const core = model.internalModel.coreModel;
    const idxOpen = core.getParameterIndex('ParamMouthOpenY');
    const idxForm = core.getParameterIndex('ParamMouthForm');
    const origCoreUpdate = core.update.bind(core);
    core.update = function() {{
      const speaking = Boolean(isTalking && currentMouth > 0.02);
      smoothMouth = speaking ? (smoothMouth + (currentMouth - smoothMouth) * 0.75) : 0.0;
      const sm = speaking ? 0.25 : -0.25;
      if (idxOpen >= 0) core.setParameterValueByIndex(idxOpen, smoothMouth);
      if (idxForm >= 0) core.setParameterValueByIndex(idxForm, sm);
      core.setParameterValueById('ParamMouthOpenY', smoothMouth);
      core.setParameterValueById('ParamMouthForm', sm);
      origCoreUpdate();
    }};
  }} catch (err) {{
    replyBox.innerText = 'السبب: ' + (err.message || err);
  }}
}}
window.addEventListener('load', startNoor);

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const rec = SR ? new SR() : null;
if (rec) {{ rec.lang = currentLang; rec.interimResults = false; }}

micBtn.onclick = () => {{
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === 'suspended') audioCtx.resume();
  if (!rec) {{ replyBox.innerText = 'يرجى فتح الرابط في متصفح Google Chrome'; return; }}
  try {{
    rec.lang = currentLang;
    micBtn.classList.add('active');
    statusEl.innerText = currentLang === 'tr-TR' ? 'Dinliyorum... 🎙️' : 'أسمعك الآن... 🎙️';
    rec.start();
  }} catch(e) {{}}
}};

if (rec) {{
  rec.onresult = async (e) => {{
    micBtn.classList.remove('active');
    const txt = e.results[0][0].transcript;
    replyBox.innerText = txt;
    statusEl.innerText = currentLang === 'tr-TR' ? 'Cevap hazırlanıyor... 🔥' : 'تجهز القصف... 🔥';
    try {{
      const fd = new FormData();
      fd.append('text', txt);
      const r = await fetch('/chat', {{ method: 'POST', body: fd }});
      const j = await r.json();
      replyBox.innerText = j.reply;
      statusEl.innerText = '🔊';
      await playSyncedAudio(j.audio_b64);
    }} catch (err) {{
      statusEl.innerText = 'خطأ في الاتصال بالسيرفر';
    }}
  }};
  rec.onerror = () => {{ micBtn.classList.remove('active'); statusEl.innerText = 'نور جاهزة للقصف 🔥'; }};
}}

async function playSyncedAudio(b64) {{
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === 'suspended') await audioCtx.resume();

  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);

  const audioBuffer = await audioCtx.decodeAudioData(bytes.buffer);
  const channelData = audioBuffer.getChannelData(0);
  const sr = audioBuffer.sampleRate;

  const source = audioCtx.createBufferSource();
  source.buffer = audioBuffer;
  source.connect(audioCtx.destination);

  const startTime = audioCtx.currentTime;
  isTalking = true;
  source.start(0);

  const syncTimer = setInterval(() => {{
    const elapsed = audioCtx.currentTime - startTime;
    if (elapsed >= audioBuffer.duration) {{
      clearInterval(syncTimer);
      isTalking = false;
      currentMouth = 0;
      return;
    }}
    const idx = Math.floor(elapsed * sr);
    const win = Math.floor(sr * 0.02);
    let sum = 0;
    for (let i = idx; i < Math.min(channelData.length, idx + win); i++) {{
      sum += channelData[i] * channelData[i];
    }}
    const rms = Math.sqrt(sum / win);
    currentMouth = Math.min(1.0, Math.max(0.0, (rms - 0.01) * 14.0));
  }}, 20);

  source.onended = () => {{
    clearInterval(syncTimer);
    isTalking = false;
    currentMouth = 0;
    statusEl.innerText = 'نور جاهزة للقصف 🔥';
  }};
}}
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
    is_arabic = bool(re.search(r"[\u0600-\u06FF]", reply))
    voice = "ar-SY-AmanyNeural" if is_arabic else "tr-TR-EmelNeural"
    pitch = "+2Hz" if is_arabic else "+4Hz"
    rate = "+6%" if is_arabic else "+8%"
    comm = edge_tts.Communicate(reply, voice, pitch=pitch, rate=rate)
    buf = io.BytesIO()
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    return {"reply": reply, "audio_b64": b64}