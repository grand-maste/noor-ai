import os, re, io, json, base64, pathlib
from datetime import date
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import edge_tts
from google import genai

app = FastAPI()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "noor_model")
DB_FILE = os.path.join(BASE_DIR, "users_db.json")
ADMIN_PASS = "05367331430Mt"

app.mount("/model", StaticFiles(directory=MODEL_DIR), name="model")
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

api_key = os.environ.get("GEMINI_API_KEY", "").strip()
client = genai.Client(api_key=api_key) if api_key else None

def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    default_db = {
        "global_style": "أسلوب قصف كوميدي ساخر ولاذع وخفيف دم بدون دلع أو مجاملة، في جملة أو جملتين قصيرتين فقط.",
        "codes": {
            "MT-VIP": {
                "name": "محمد طاهر (المالك)",
                "notes": "هذا مبرمجك ومالكك، احترميه وامزحي معه بلطف وذكاء بدون إهانة.",
                "active": True,
                "daily_limit": 9999,
                "used_today": 0,
                "last_date": str(date.today())
            }
        }
    }
    save_db(default_db)
    return default_db

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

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

@app.post("/verify")
async def verify(code: str = Form(...)):
    db = load_db()
    user = db["codes"].get(code.strip())
    if not user:
        return {"ok": False, "msg": "الكود غير صحيح! تواصل مع محمد طاهر."}
    if not user.get("active", True):
        return {"ok": False, "msg": "تم إيقاف هذا الكود من قبل المدير."}
    return {"ok": True, "name": user.get("name", "")}

@app.post("/chat")
async def chat(text: str = Form(...), code: str = Form("")):
    db = load_db()
    user = db["codes"].get(code.strip())
    if not user or not user.get("active", True):
        return {"locked": True, "reply": "تم إيقاف وصولك أو الكود غير صالح.", "audio_b64": ""}
    today_str = str(date.today())
    if user.get("last_date") != today_str:
        user["used_today"] = 0
        user["last_date"] = today_str
    if user["used_today"] >= user.get("daily_limit", 30):
        return {"locked": False, "reply": "خلصت رسائلك المجانية لليوم، ارجع بكرة!", "audio_b64": ""}
    user["used_today"] += 1
    save_db(db)
    if not client:
        return {"reply": "يرجى إضافة مفتاح GEMINI_API_KEY في إعدادات السحابة.", "audio_b64": ""}
    prompt = f"أنتِ نور، شخصية ذكية وسريعة البديهة على هاتف {user['name']}.\nالأسلوب العام المطلوب من المدير: {db['global_style']}\nملاحظات سرية عن هذا المستخدم: {user['notes']}\nقواعد: ردي بنفس لغة المستخدم (عربي بدون تشكيل أو تركي عامي) في جملة أو جملتين قصيرتين فقط."
    resp = client.models.generate_content(model="gemini-3.1-flash-lite", contents=f"{prompt}\nالمستخدم ({user['name']}): {text}")
    reply = re.sub(r"\[CMD:.*?\]", "", resp.text).strip()
    is_arabic = bool(re.search(r"[\u0600-\u06FF]", reply))
    voice = "ar-SY-AmanyNeural" if is_arabic else "tr-TR-EmelNeural"
    comm = edge_tts.Communicate(reply, voice, pitch="+2Hz" if is_arabic else "+4Hz", rate="+6%" if is_arabic else "+8%")
    buf = io.BytesIO()
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    return {"reply": reply, "audio_b64": base64.b64encode(buf.getvalue()).decode("utf-8")}

@app.post("/admin/api")
async def admin_api(request: Request):
    form = await request.form()
    if form.get("password") != ADMIN_PASS:
        return {"ok": False}
    db = load_db()
    act = form.get("action")
    if act == "global":
        db["global_style"] = form.get("style", "")
    elif act == "add":
        c = form.get("code", "").strip()
        if c:
            db["codes"][c] = {"name": form.get("name", "صديق"), "notes": form.get("notes", ""), "active": True, "daily_limit": int(form.get("limit") or 30), "used_today": 0, "last_date": str(date.today())}
    elif act == "toggle":
        c = form.get("code")
        if c in db["codes"]:
            db["codes"][c]["active"] = not db["codes"][c]["active"]
    elif act == "delete":
        c = form.get("code")
        if c in db["codes"] and c != "MT-VIP":
            del db["codes"][c]
    save_db(db)
    return {"ok": True, "db": db}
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
  .header {{ z-index:3; padding:14px; display:flex; justify-content:center; align-items:center; gap:8px; background:linear-gradient(to bottom, rgba(15,23,42,0.85), transparent); }}
  .badge {{ padding:6px 14px; border-radius:20px; background:rgba(56,189,248,0.15); border:1px solid rgba(56,189,248,0.4); color:#38bdf8; font-weight:bold; font-size:13px; }}
  #langBtn, #logoutBtn {{ padding:6px 12px; border-radius:20px; background:rgba(236,72,153,0.2); border:1px solid #ec4899; color:#fff; font-weight:bold; font-size:13px; cursor:pointer; }}
  #logoutBtn {{ background:rgba(100,116,139,0.25); border-color:#64748b; }}
  .bottom-panel {{ z-index:3; padding:16px 16px 28px; background:linear-gradient(to top, rgba(15,23,42,0.95) 60%, transparent); display:flex; flex-direction:column; align-items:center; gap:14px; }}
  .msg-box {{ width:100%; max-width:440px; padding:14px 18px; background:rgba(30,41,59,0.85); border:1px solid rgba(148,163,184,0.25); border-radius:18px; font-size:16px; line-height:1.5; text-align:center; color:#f8fafc; }}
  #micBtn {{ width:76px; height:76px; border-radius:50%; border:none; background:linear-gradient(135deg, #ec4899, #8b5cf6); color:#fff; font-size:32px; box-shadow:0 8px 25px rgba(236,72,153,0.5); cursor:pointer; }}
  #micBtn.active {{ background:#ef4444; transform:scale(1.12); box-shadow:0 0 30px #ef4444; }}
  #lockScreen {{ position:fixed; inset:0; z-index:10; background:rgba(15,23,42,0.97); display:flex; flex-direction:column; align-items:center; justify-content:center; padding:24px; gap:16px; }}
  #lockScreen input {{ width:100%; max-width:320px; padding:14px; border-radius:14px; border:1px solid #38bdf8; background:#1e293b; color:#fff; font-size:18px; text-align:center; }}
  #lockScreen button {{ width:100%; max-width:320px; padding:14px; border-radius:14px; border:none; background:linear-gradient(135deg, #ec4899, #8b5cf6); color:#fff; font-size:18px; font-weight:bold; cursor:pointer; }}
</style>
</head>
<body>
  <div id="lockScreen">
    <h2 style="color:#38bdf8;">تفعيل تطبيق نور ✨</h2>
    <p style="color:#94a3b8; text-align:center;">أدخل كود التفعيل الخاص بك للمتابعة</p>
    <input type="text" id="codeInput" placeholder="مثال: AHMED-2026" />
    <button onclick="verifyCode()">تفعيل الدخول</button>
    <p id="lockErr" style="color:#f87171; font-size:14px;"></p>
  </div>
  <canvas id="canvas"></canvas>
  <div class="header">
    <div class="badge" id="status">نور جاهزة 🔥</div>
    <button id="langBtn">عربي 🇸🇦</button>
    <button id="logoutBtn" onclick="changeCode()">الكود 🔑</button>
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
const lockScreen = document.getElementById('lockScreen');
let model = null, audioCtx = null, currentMouth = 0, smoothMouth = 0, isTalking = false;
let currentLang = 'ar-SA';
let savedCode = localStorage.getItem('noor_access_code') || '';

async function verifyCode(autoCode) {{
  const code = (autoCode || document.getElementById('codeInput').value).trim();
  if (!code) return;
  const fd = new FormData();
  fd.append('code', code);
  const r = await fetch('/verify', {{ method: 'POST', body: fd }});
  const j = await r.json();
  if (j.ok) {{
    savedCode = code;
    localStorage.setItem('noor_access_code', code);
    lockScreen.style.display = 'none';
    statusEl.innerText = 'أهلاً ' + j.name + ' ✨';
  }} else {{
    localStorage.removeItem('noor_access_code');
    lockScreen.style.display = 'flex';
    document.getElementById('lockErr').innerText = j.msg;
  }}
}}
function changeCode() {{ localStorage.removeItem('noor_access_code'); lockScreen.style.display = 'flex'; }}
if (savedCode) {{ verifyCode(savedCode); }}

langBtn.onclick = () => {{
  currentLang = currentLang === 'ar-SA' ? 'tr-TR' : 'ar-SA';
  langBtn.innerText = currentLang === 'tr-TR' ? 'Türkçe 🇹🇷' : 'عربي 🇸🇦';
  if (rec) rec.lang = currentLang;
}};

async function startNoor() {{
  try {{
    const dpr = Math.min(window.devicePixelRatio || 2, 3);
    const app = new PIXI.Application({{ view: document.getElementById('canvas'), autoStart: true, resizeTo: window, transparent: true, resolution: dpr, autoDensity: true, antialias: true }});
    model = await PIXI.live2d.Live2DModel.from('{m_url}', {{ autoInteract: false }});
    app.stage.addChild(model);
    const scale = Math.min(window.innerWidth / model.width, window.innerHeight / model.height) * 1.35;
    model.scale.set(scale);
    model.x = (window.innerWidth - model.width) / 2;
    model.y = window.innerHeight * 0.03;
    if (model.internalModel.motionManager) {{
      model.internalModel.motionManager.stopAllMotions();
      model.internalModel.motionManager.groups.idle = null;
      if (model.internalModel.motionManager.expressionManager) model.internalModel.motionManager.expressionManager.stopAllExpressions();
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
  }} catch (err) {{ replyBox.innerText = 'السبب: ' + (err.message || err); }}
}}
window.addEventListener('load', startNoor);

const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const rec = SR ? new SR() : null;
if (rec) {{ rec.lang = currentLang; rec.interimResults = false; }}
micBtn.onclick = () => {{
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === 'suspended') audioCtx.resume();
  if (!rec) {{ replyBox.innerText = 'يرجى فتح التطبيق في متصفح Google Chrome'; return; }}
  try {{ rec.lang = currentLang; micBtn.classList.add('active'); statusEl.innerText = currentLang === 'tr-TR' ? 'Dinliyorum... 🎙️' : 'أسمعك الآن... 🎙️'; rec.start(); }} catch(e) {{}}
}};
if (rec) {{
  rec.onresult = async (e) => {{
    micBtn.classList.remove('active');
    const txt = e.results[0][0].transcript;
    replyBox.innerText = txt;
    statusEl.innerText = currentLang === 'tr-TR' ? 'Düşünüyor... 🔥' : 'تجهز الرد... 🔥';
    try {{
      const fd = new FormData();
      fd.append('text', txt); fd.append('code', savedCode);
      const r = await fetch('/chat', {{ method: 'POST', body: fd }});
      const j = await r.json();
      if (j.locked) {{ lockScreen.style.display = 'flex'; document.getElementById('lockErr').innerText = j.reply; return; }}
      replyBox.innerText = j.reply; statusEl.innerText = '🔊';
      if (j.audio_b64) await playSyncedAudio(j.audio_b64);
    }} catch (err) {{ statusEl.innerText = 'خطأ في الاتصال بالسيرفر'; }}
  }};
  rec.onerror = () => {{ micBtn.classList.remove('active'); statusEl.innerText = 'نور جاهزة 🔥'; }};
}}
async function playSyncedAudio(b64) {{
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === 'suspended') await audioCtx.resume();
  const bin = atob(b64); const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const audioBuffer = await audioCtx.decodeAudioData(bytes.buffer);
  const channelData = audioBuffer.getChannelData(0); const sr = audioBuffer.sampleRate;
  const source = audioCtx.createBufferSource(); source.buffer = audioBuffer; source.connect(audioCtx.destination);
  const startTime = audioCtx.currentTime; isTalking = true; source.start(0);
  const syncTimer = setInterval(() => {{
    const elapsed = audioCtx.currentTime - startTime;
    if (elapsed >= audioBuffer.duration) {{ clearInterval(syncTimer); isTalking = false; currentMouth = 0; return; }}
    const idx = Math.floor(elapsed * sr); const win = Math.floor(sr * 0.02); let sum = 0;
    for (let i = idx; i < Math.min(channelData.length, idx + win); i++) sum += channelData[i] * channelData[i];
    currentMouth = Math.min(1.0, Math.max(0.0, (Math.sqrt(sum / win) - 0.01) * 14.0));
  }}, 20);
  source.onended = () => {{ clearInterval(syncTimer); isTalking = false; currentMouth = 0; statusEl.innerText = 'نور جاهزة 🔥'; }};
}}
</script>
</body>
</html>"""

@app.get("/admin", response_class=HTMLResponse)
async def admin_page():
    return """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>لوحة تحكم نور</title>
<style>
  body { background:#0f172a; color:#f8fafc; font-family:system-ui, sans-serif; padding:16px; max-width:600px; margin:auto; }
  .card { background:#1e293b; border:1px solid #334155; border-radius:16px; padding:16px; margin-bottom:16px; }
  input, textarea { width:100%; padding:10px; margin:6px 0 12px; border-radius:10px; border:1px solid #475569; background:#0f172a; color:#fff; font-size:15px; }
  button { padding:10px 16px; border-radius:10px; border:none; background:#ec4899; color:#fff; font-weight:bold; cursor:pointer; }
  .btn-blue { background:#0284c7; } .btn-red { background:#dc2626; } .btn-green { background:#16a34a; }
  .user-row { border-top:1px solid #334155; padding:12px 0; display:flex; flex-direction:column; gap:6px; }
</style></head><body>
  <h2>لوحة تحكم المدير 👑</h2>
  <div id="loginBox" class="card">
    <label>كلمة مرور المدير:</label>
    <input type="password" id="adminPass" placeholder="أدخل كلمة المرور" />
    <button onclick="loadAdmin()">دخول</button>
  </div>
  <div id="panel" style="display:none;">
    <div class="card">
      <h3>تغيير أسلوب نور للجميع دفعة واحدة</h3>
      <textarea id="globalStyle" rows="3"></textarea>
      <button class="btn-blue" onclick="saveGlobal()">حفظ الأسلوب العام</button>
    </div>
    <div class="card">
      <h3>إضافة كود لصديق جديد ➕</h3>
      <input type="text" id="newCode" placeholder="الكود (مثال: AHMED-1)" />
      <input type="text" id="newName" placeholder="اسم الصديق" />
      <input type="text" id="newNotes" placeholder="ملاحظات عن الصديق لتقصفه نور فيها" />
      <input type="number" id="newLimit" value="30" placeholder="الحد اليومي للرسائل" />
      <button onclick="addUser()">إنشاء الكود</button>
    </div>
    <div class="card">
      <h3>قائمة الأصحاب والأكواد النشطة</h3>
      <div id="usersList"></div>
    </div>
  </div>
<script>
let pass = '';
async function api(action, extra={}) {
  const fd = new FormData(); fd.append('password', pass); fd.append('action', action);
  for (const k in extra) fd.append(k, extra[k]);
  const r = await fetch('/admin/api', { method: 'POST', body: fd });
  return await r.json();
}
async function loadAdmin() {
  pass = document.getElementById('adminPass').value;
  const res = await api('get');
  if (!res.ok) { alert('كلمة المرور خاطئة!'); return; }
  document.getElementById('loginBox').style.display = 'none';
  document.getElementById('panel').style.display = 'block';
  document.getElementById('globalStyle').value = res.db.global_style;
  renderUsers(res.db.codes);
}
function renderUsers(codes) {
  const list = document.getElementById('usersList'); list.innerHTML = '';
  for (const code in codes) {
    const u = codes[code];
    const div = document.createElement('div'); div.className = 'user-row';
    div.innerHTML = `<div><b>${u.name}</b> — الكود: <code style="color:#38bdf8;">${code}</code> (${u.active ? 'مفعّل ✅' : 'موقوف ⛔'})</div><div style="font-size:13px; color:#94a3b8;">الملاحظات: ${u.notes} | اليوم: ${u.used_today}/${u.daily_limit}</div><div style="display:flex; gap:8px;"><button class="${u.active ? 'btn-red' : 'btn-green'}" onclick="toggleUser('${code}')">${u.active ? 'إيقاف' : 'تفعيل'}</button><button class="btn-red" onclick="delUser('${code}')">حذف</button></div>`;
    list.appendChild(div);
  }
}
async function saveGlobal() { const res = await api('global', { style: document.getElementById('globalStyle').value }); if (res.ok) alert('تم التحديث للجميع!'); }
async function addUser() {
  const res = await api('add', { code: document.getElementById('newCode').value.trim(), name: document.getElementById('newName').value.trim(), notes: document.getElementById('newNotes').value.trim(), limit: document.getElementById('newLimit').value });
  if (res.ok) { document.getElementById('newCode').value = ''; document.getElementById('newName').value = ''; document.getElementById('newNotes').value = ''; renderUsers(res.db.codes); }
}
async function toggleUser(code) { const res = await api('toggle', { code }); if (res.ok) renderUsers(res.db.codes); }
async function delUser(code) { if (code !== 'MT-VIP') { const res = await api('delete', { code }); if (res.ok) renderUsers(res.db.codes); } }
</script></body></html>"""