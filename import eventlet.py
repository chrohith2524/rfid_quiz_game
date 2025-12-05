import eventlet
eventlet.monkey_patch()

from flask import Flask, request, jsonify, render_template_string
from flask_socketio import SocketIO
import random, time, json, os
from datetime import datetime

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="eventlet")

# ------------------- RFID UID Maps -------------------
letter_uids = {
    "35278F02": "A", "A3624B39": "B", "93B09239": "C", "436F7733": "D",
    "F3C48333": "E", "234F4F39": "F", "2F2499DA": "G", "F2910C01": "H",
    "62A60901": "I", "E2B81201": "J", "C26F0901": "K"
}
number_uids = {
    "35278F02": "0", "A3624B39": "1", "93B09239": "2", "436F7733": "3",
    "F3C48333": "4", "234F4F39": "5", "2F2499DA": "6", "F2910C01": "7",
    "62A60901": "8", "E2B81201": "9", "C26F0901": "10"
}
shape_uids = {
    "35278F02": "Circle", "A3624B39": "Rectangle",
    "93B09239": "Triangle", "436F7733": "Square"
}

letter_to_word = {
    "A": "Apple", "B": "Ball", "C": "Cat", "D": "Duck", "E": "Egg",
    "F": "Frog", "G": "Goat", "H": "House", "I": "Ice Cream",
    "J": "Jug", "K": "Kite"
}

HISTORY_FILE = "games.json"

# ------------------- Game State -------------------
state = {
    "category": "Letters",
    "mode": "Sequential",
    "queue": [],
    "current": None,
    "score": 0,
    "total": 0,
    "start": None,
    "finished": False
}

# ------------------- History Helpers -------------------
def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r") as f:
            try:
                return json.load(f)
            except Exception:
                return []
    return []

def save_history(history):
    with open(HISTORY_FILE, "w") as f:
        json.dump(history, f, indent=2)

# ------------------- Game Helpers -------------------
def items_for(cat):
    if cat == "Letters":
        return list(letter_to_word.keys())
    if cat == "Numbers":
        return [str(i) for i in range(11)]
    if cat == "Shapes":
        return list(shape_uids.values())
    return []

def resolve(uid, category):
    if category == "Letters":
        return letter_uids.get(uid)
    if category == "Numbers":
        return number_uids.get(uid)
    if category == "Shapes":
        return shape_uids.get(uid)
    return None

def emit_update(msg, stat):
    socketio.emit("update", {
        "msg": msg,
        "stat": stat,
        "cat": state["category"],
        "item": state["current"],
        "score": state["score"],
        "total": state["total"],
        "history": load_history()
    })

def next_item():
    if state["queue"]:
        state["current"] = state["queue"].pop(0)
    else:
        state["current"] = None
        finish_game()

def start_game(cat, mode):
    q = items_for(cat)
    if mode == "Random":
        random.shuffle(q)
    state.update(
        category=cat,
        mode=mode,
        queue=q.copy(),
        score=0,
        total=len(q),
        start=time.time(),
        finished=False
    )
    next_item()
    emit_update("Game started!", "neutral")

def finish_game():
    if state["finished"]:
        return
    state["finished"] = True
    if state["start"] is None:
        duration = 0
    else:
        duration = round(time.time() - state["start"], 2)
    date_played = datetime.now().strftime("%d-%m-%Y %H:%M:%S")

    emit_update(f"🏁 Quiz Completed in {duration} sec!", "done")

    hist = load_history()
    hist.insert(0, {
        "category": state["category"],
        "score": state["score"],
        "total": state["total"],
        "time": duration,
        "date": date_played
    })
    save_history(hist[:5])

# ------------------- Routes -------------------
@app.route("/")
def home():
    return render_template_string(HTML_PAGE)

@app.route("/start", methods=["POST"])
def start():
    d = request.get_json(force=True)
    start_game(d.get("category", "Letters"), d.get("mode", "Sequential"))
    return jsonify(ok=True)

@app.route("/scan", methods=["POST"])
def scan():
    uid = request.get_json(force=True).get("uid", "").upper()
    cat = state["category"]
    item = resolve(uid, cat)

    print(f"[SCAN] UID {uid} -> {item} (cat={cat}) expect {state['current']}")

    if not state["current"]:
        finish_game()
    elif item == state["current"]:
        state["score"] += 1
        next_item()
        if state["current"] is None:
            finish_game()
        else:
            emit_update("✅ Correct!", "ok")
    else:
        emit_update("❌ Wrong! Try again", "wrong")

    return jsonify(ok=True)

@socketio.on("connect")
def connect():
    emit_update("Connected", "neutral")

# ------------------- HTML (NEW UI) -------------------
HTML_PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>RFID Quiz Learning</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{
  --bg:#0f172a;
  --card:#0b1220;
  --accent:#38bdf8;
  --accent-soft:rgba(56,189,248,0.2);
  --ok:#22c55e;
  --wrong:#ef4444;
  --text:#e5e7eb;
  --muted:#9ca3af;
  --border:#1f2937;
}

/* Reset + base */
*{box-sizing:border-box;margin:0;padding:0}
body{
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;
  background:radial-gradient(circle at top,#1e293b 0,#020617 55%);
  min-height:100vh;
  color:var(--text);
  display:flex;
  align-items:center;
  justify-content:center;
  padding:16px;
}

/* Layout */
.app{
  max-width:1100px;
  width:100%;
  display:grid;
  grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);
  gap:18px;
}
@media(max-width:900px){
  .app{grid-template-columns:1fr;max-width:600px}
}

/* Card */
.card{
  background:linear-gradient(145deg,#020617,#020617 40%,#020617 60%,#020617);
  border-radius:22px;
  padding:18px 18px 20px;
  border:1px solid rgba(148,163,184,0.18);
  box-shadow:0 24px 60px rgba(15,23,42,0.75);
  position:relative;
  overflow:hidden;
}
.card::before{
  content:"";
  position:absolute;
  inset:-40%;
  background:radial-gradient(circle at top left,rgba(56,189,248,0.12),transparent 55%);
  opacity:0.85;
  pointer-events:none;
}

/* Header */
.header{
  display:flex;
  align-items:flex-start;
  justify-content:space-between;
  gap:12px;
  margin-bottom:12px;
  position:relative;
  z-index:1;
}
.title-wrap h1{
  font-size:1.4rem;
  font-weight:650;
  letter-spacing:.02em;
}
.title-wrap p{
  font-size:.8rem;
  color:var(--muted);
  margin-top:3px;
}
.badge{
  font-size:.7rem;
  text-transform:uppercase;
  letter-spacing:.12em;
  padding:3px 8px;
  border-radius:999px;
  border:1px solid rgba(148,163,184,0.6);
  color:var(--muted);
}

/* Controls */
.controls{
  display:flex;
  flex-wrap:wrap;
  gap:8px;
  margin-bottom:12px;
}
.select-wrap{
  position:relative;
}
label{
  font-size:.7rem;
  color:var(--muted);
  display:block;
  margin-bottom:2px;
}
select,button{
  font-size:.8rem;
  border-radius:999px;
  border:1px solid var(--border);
  background:rgba(15,23,42,0.9);
  color:var(--text);
  padding:6px 12px;
  outline:none;
}
select:focus,button:focus{
  border-color:var(--accent);
  box-shadow:0 0 0 1px rgba(56,189,248,0.4);
}
button{
  background:linear-gradient(135deg,#0ea5e9,#22c55e);
  border:none;
  font-weight:600;
  cursor:pointer;
  display:inline-flex;
  align-items:center;
  gap:6px;
}
button:hover{filter:brightness(1.05)}
button:active{transform:scale(.98)}

/* Status + progress */
.status-row{
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:8px;
  margin-bottom:10px;
}
#status{
  font-size:.85rem;
  font-weight:500;
}
.status-pill{
  padding:4px 10px;
  border-radius:999px;
  background:rgba(15,23,42,0.85);
  border:1px solid rgba(148,163,184,0.4);
  display:inline-flex;
  align-items:center;
  gap:6px;
  font-size:.75rem;
  color:var(--muted);
}
.dot{
  width:7px;height:7px;border-radius:999px;background:var(--muted);
}
.ok .dot{background:var(--ok)}
.wrong .dot{background:var(--wrong)}
.neutral .dot{background:var(--accent)}
.done .dot{background:#22c55e}

/* Progress bar */
.progress{
  width:100%;
  height:7px;
  border-radius:999px;
  background:rgba(15,23,42,1);
  overflow:hidden;
  border:1px solid rgba(30,64,175,0.6);
  box-shadow:0 0 0 1px rgba(15,23,42,0.8),0 8px 18px rgba(15,23,42,0.9);
}
.progress-inner{
  height:100%;
  width:0%;
  background:linear-gradient(90deg,#22c55e,#a3e635,#facc15);
  transition:width .35s ease-out;
}

/* Stage */
.stage{
  margin-top:12px;
  padding:14px 14px 16px;
  border-radius:18px;
  background:radial-gradient(circle at top,rgba(15,23,42,0.7),rgba(15,23,42,0.96));
  border:1px solid rgba(15,23,42,0.95);
  box-shadow:inset 0 0 25px rgba(15,23,42,0.9);
  display:grid;
  grid-template-columns:minmax(0,0.95fr) minmax(0,1.3fr);
  gap:12px;
  align-items:center;
}
@media(max-width:600px){
  .stage{
    grid-template-columns:1fr;
  }
}
.target-label{
  font-size:.75rem;
  color:var(--muted);
  margin-bottom:3px;
  letter-spacing:.08em;
  text-transform:uppercase;
}
.big{
  font-size:clamp(2.0rem, 4vw, 3.2rem);  /* auto-shrink on smaller width */
  font-weight:700;
  letter-spacing:.04em;
  line-height:1.05;
  word-break:break-word;                 /* allow break if too long */
  max-width: 100%;
}
.big.small-text {
  font-size: 2rem !important;
  line-height: 1.1;
}
.item-wrap{
  display:flex;
  flex-direction:column;
  align-items:flex-start;
  gap:4px;
}
#hint{
  font-size:.8rem;
  color:var(--muted);
}

/* Image */
.image-wrap{
  justify-self:center;
}
#pic{
  width:210px;
  height:210px;
  max-width:55vw;
  border-radius:18px;
  object-fit:contain;
  background:radial-gradient(circle at top,#020617,#020617 60%,#020617);
  border:1px solid rgba(30,64,175,0.9);
  box-shadow:
    0 0 0 1px rgba(15,23,42,1),
    0 18px 45px rgba(15,23,42,0.9),
    0 0 25px rgba(56,189,248,0.35);
  transition:transform .25s ease,box-shadow .25s ease;
  opacity:1;          /* 👈 always visible */
}

#pic.show{
  opacity:1;
  transform:translateY(0);
}
.flash-ok{
  box-shadow:0 0 0 1px rgba(34,197,94,0.7),0 0 30px rgba(34,197,94,0.7);
}
.flash-wrong{
  box-shadow:0 0 0 1px rgba(239,68,68,0.8),0 0 35px rgba(239,68,68,0.9);
}

/* Score row */
.score-row{
  margin-top:12px;
  display:flex;
  align-items:center;
  justify-content:space-between;
  font-size:.85rem;
  color:var(--muted);
}
#score{
  font-weight:500;
  color:var(--text);
}
.pill{
  padding:3px 9px;
  border-radius:999px;
  border:1px solid rgba(148,163,184,0.5);
  font-size:.7rem;
}

/* Right column: history */
.card-small{
  background:rgba(15,23,42,0.96);
  border-radius:18px;
  padding:14px 14px 16px;
  border:1px solid rgba(30,64,175,0.7);
  box-shadow:0 18px 50px rgba(15,23,42,0.9);
}
.card-small h2{
  font-size:.95rem;
  margin-bottom:6px;
}
.card-small p{
  font-size:.75rem;
  color:var(--muted);
  margin-bottom:10px;
}
table{
  width:100%;
  border-collapse:collapse;
  margin-top:4px;
  font-size:.75rem;
}
thead{
  background:rgba(15,23,42,0.9);
}
th,td{
  padding:6px 4px;
  text-align:left;
  border-bottom:1px solid rgba(31,41,55,0.85);
}
th{
  font-weight:500;
  color:var(--muted);
}
tbody tr.highlight{
  background:rgba(56,189,248,0.08);
}
tbody tr:hover{
  background:rgba(15,23,42,0.9);
}
td span.tag{
  font-size:.7rem;
  padding:2px 6px;
  border-radius:999px;
  background:rgba(15,23,42,0.85);
  border:1px solid rgba(55,65,81,0.9);
}

/* Status colors */
.ok{color:var(--ok);}
.wrong{color:var(--wrong);}
.neutral{color:var(--muted);}
.done{color:#38bdf8;font-weight:600;}

</style>
</head>
<body>
<div class="app">

  <!-- LEFT: main game card -->
  <div class="card">
    <div class="header">
      <div class="title-wrap">
        <h1>RFID Quiz Learning</h1>
        <p>Tap the correct card to match the item on the screen.</p>
      </div>
      <div class="badge">LIVE GAME</div>
    </div>

    <div class="controls">
      <div class="select-wrap">
        <label for="c">Category</label>
        <select id="c">
          <option>Letters</option>
          <option>Numbers</option>
          <option>Shapes</option>
        </select>
      </div>
      <div class="select-wrap">
        <label for="m">Mode</label>
        <select id="m">
          <option>Sequential</option>
          <option>Random</option>
        </select>
      </div>
      <div style="margin-left:auto">
        <label>&nbsp;</label>
        <button id="start">
          ▶ Start Game
        </button>
      </div>
    </div>

    <div class="status-row">
      <div id="status" class="neutral">Waiting for game to start…</div>
      <div class="status-pill" id="status-pill">
        <div class="dot"></div>
        <span id="status-text">Idle</span>
      </div>
    </div>

    <div class="progress">
      <div class="progress-inner" id="progress-inner"></div>
    </div>

    <div class="stage">
      <div class="item-wrap">
        <div class="target-label">Current Target</div>
        <div id="item" class="big"></div>
        <div id="hint"></div>
      </div>
      <div class="image-wrap">
        <img id="pic" src="">
      </div>
    </div>

    <div class="score-row">
      <div id="score">Score: 0/0</div>
      <div class="pill" id="cat-pill">Category: -</div>
    </div>
  </div>

  <!-- RIGHT: history card -->
  <div class="card-small">
    <h2>📊 Last 5 Games</h2>
    <p>Track how learners are doing over time.</p>
    <table>
      <thead>
        <tr>
          <th>Category</th>
          <th>Score</th>
          <th>Time (s)</th>
          <th>Date</th>
        </tr>
      </thead>
      <tbody id="hist"></tbody>
    </table>
  </div>

</div>

<script src="https://cdn.socket.io/4.5.4/socket.io.min.js"></script>
<script>
// Preload images
const preloadImages = () => {
  const imgs = ['A','B','C','D','E','F','G','H','I','J','K',
    '0','1','2','3','4','5','6','7','8','9','10',
    'Circle','Rectangle','Triangle','Square'];
  imgs.forEach(i => {const img=new Image();img.src='/static/images/'+i+'.jpg';});
};
window.onload = preloadImages;

const s = io();

const st   = document.getElementById('status');
const it   = document.getElementById('item');
const sc   = document.getElementById('score');
const btn  = document.getElementById('start');
const cat  = document.getElementById('c');
const mod  = document.getElementById('m');
const pic  = document.getElementById('pic');
const hist = document.getElementById('hist');
const prog = document.getElementById('progress-inner');
const hint = document.getElementById('hint');
const catPill = document.getElementById('cat-pill');
const statusPill = document.getElementById('status-pill');
const statusText = document.getElementById('status-text');

// Text-to-speech
function speak(t){
  if('speechSynthesis' in window && t){
    let u = new SpeechSynthesisUtterance(t);
    u.lang = 'en-IN';
    u.pitch = 1.0;
    u.rate  = 1.0;
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  }
}

function phrase(cat,i){
  if(!i) return "";
  if(cat==='Letters'){
    const w={A:'Apple',B:'Ball',C:'Cat',D:'Duck',E:'Egg',F:'Frog',G:'Goat',H:'House',I:'Ice Cream',J:'Jug',K:'Kite'};
    return `${i} for ${w[i]||''}`.trim();
  }
  if(cat==='Numbers'){
    const n={"0":"Zero","1":"One","2":"Two","3":"Three","4":"Four","5":"Five","6":"Six","7":"Seven","8":"Eight","9":"Nine","10":"Ten"};
    return n[i] || i;
  }
  return i;
}

function shortHint(cat,i){
  if(!i) return "";
  if(cat==='Letters'){
    return "Say the letter and word aloud when the card is tapped.";
  }
  if(cat==='Numbers'){
    return "Count out loud with the number on the card.";
  }
  return "Ask the learner to name and trace this shape.";
}

function renderHistory(list){
  hist.innerHTML = (list||[]).map((x,i)=>`
    <tr class="${i===0?'highlight':''}">
      <td>${x.category}</td>
      <td>${x.score}/${x.total}</td>
      <td>${x.time}</td>
      <td>📅 ${x.date||"-"}</td>
    </tr>
  `).join('');
}

btn.onclick = async () => {
  await fetch('/start',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({category:cat.value,mode:mod.value})
  });
};

// Socket updates from server
s.on('update', d => {
  // Status text & classes
  st.textContent = d.msg;
  st.className   = d.stat || 'neutral';

  // Status pill
  statusPill.classList.remove('ok','wrong','done','neutral');
  statusPill.classList.add(d.stat || 'neutral');
  statusText.textContent =
    d.stat === 'ok'    ? 'Correct card!' :
    d.stat === 'wrong' ? 'Try again…' :
    d.stat === 'done'  ? 'Quiz finished' :
                         'Ready';

  // Score & category
  sc.textContent = `Score: ${d.score}/${d.total}`;
  catPill.textContent = `Category: ${d.cat || '-'}`;

  // Progress bar
  let pct = 0;
  if(d.total > 0){
    pct = Math.min(100, Math.max(0, (d.score / d.total) * 100));
  }
  prog.style.width = pct + '%';

  // Item & image
 // Set item text
it.textContent = d.item || '';

// Auto-adjust size for long words
it.classList.remove('small-text');
if (d.item && d.item.length > 7) {  // words longer than 7 characters
    it.classList.add('small-text');
}

  hint.textContent = shortHint(d.cat, d.item);

if(d.item){
  pic.classList.remove('flash-ok','flash-wrong');
  pic.src = '/static/images/'+d.item+'.jpg';
  // Voice + flashes...
  speak(phrase(d.cat,d.item));
  if(d.stat === 'ok'){
    pic.classList.add('flash-ok');
    setTimeout(()=>pic.classList.remove('flash-ok'),300);
  } else if(d.stat === 'wrong'){
    pic.classList.add('flash-wrong');
    setTimeout(()=>pic.classList.remove('flash-wrong'),350);
  }
}


  renderHistory(d.history||[]);
});
</script>
</body>
</html>"""

# ------------------- Run -------------------
if __name__ == "__main__":
    # start with a default game so UI has something to show
    start_game("Letters", "Sequential")
    port = int(os.environ.get("PORT", 5050))
    socketio.run(app, host="0.0.0.0", port=port, debug=True)
