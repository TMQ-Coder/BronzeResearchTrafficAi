/* ============================================================
   TRAFFIC CONTROL · Front-end (auto-detect backend, self-healing)
   ============================================================ */

// Danh sách backend được thử lần lượt cho tới khi /health OK.
// Bạn có thể thêm URL deploy của mình.
const BACKEND_CANDIDATES = [
  "",                                // cùng origin (khi mở qua http://localhost:5000)
  "http://localhost:5000",
  "http://127.0.0.1:5000",
  "https://du-an-ai.onrender.com",   // backend deploy sẵn (đổi nếu khác)
];

let API_BASE = null;
let routesData = null;
let edgeElems = {};
let nodeElems = {};

const NODE_LAYOUT = {
  A: { x: 410, y: 410, label: "Trần Duy Hưng" },
  B: { x: 470, y: 320, label: "Nguyễn Chí Thanh" },
  C: { x: 540, y: 470, label: "Đường Láng" },
  D: { x: 320, y: 510, label: "Lê Văn Lương" },
  E: { x: 250, y: 410, label: "Khuất Duy Tiến" },
  F: { x: 280, y: 290, label: "Phạm Hùng" },
  G: { x: 480, y: 200, label: "Cầu Giấy" },
  H: { x: 320, y: 160, label: "Xuân Thủy" },
  I: { x: 600, y: 110, label: "Hoàng Quốc Việt" },
};

// ==================== HELPERS ====================
const $ = s => document.querySelector(s);
const $$ = s => document.querySelectorAll(s);
function el(tag, attrs = {}, children = []) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  for (const c of [].concat(children)) {
    if (c) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
  }
  return e;
}
const timeStr = () => new Date().toLocaleTimeString("vi-VN", { hour12: false });
const congestionClass = w => w == null ? "lo" : (w < 22 ? "lo" : (w < 32 ? "md" : "hi"));
const nodeCongestionClass = c => c == null ? "lo" : (c < 13 ? "lo" : (c < 19 ? "md" : "hi"));
const edgeKey = (u, v) => [u, v].sort().join("-");

// ==================== CLOCK ====================
setInterval(() => $("#clock").textContent = timeStr(), 1000);
$("#clock").textContent = timeStr();

// ==================== AUTO-DETECT BACKEND ====================
async function tryFetch(base, timeout = 2500) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  try {
    const res = await fetch(`${base}/health`, { signal: ctrl.signal });
    clearTimeout(timer);
    if (!res.ok) return false;
    const j = await res.json();
    return j && j.status === "ok";
  } catch (_) {
    clearTimeout(timer);
    return false;
  }
}

async function detectBackend() {
  for (const cand of BACKEND_CANDIDATES) {
    if (cand === "" && location.protocol === "file:") continue;
    if (await tryFetch(cand)) return cand;
  }
  return null;
}

function setHealthUI(connected, baseUrl) {
  const pill = $("#health-pill"), text = $("#health-text");
  pill.classList.toggle("is-ok", connected);
  pill.classList.toggle("is-bad", !connected);
  text.textContent = connected
    ? `ONLINE · ${baseUrl ? new URL(baseUrl, location.href).host : "same-origin"}`
    : "OFFLINE · backend chưa sẵn sàng";
}

function showOfflineBanner() {
  const banner = $("#offline-banner");
  if (!banner) return;
  banner.style.display = "flex";
  const extra = $("#offline-hint-extra");
  if (extra) {
    if (location.protocol === "file:") {
      extra.innerHTML =
        "Bạn đang mở file HTML trực tiếp (<code>file://</code>). " +
        "Hãy chạy <code>python app.py</code> rồi mở <code>http://localhost:5000</code>.";
    } else {
      extra.innerHTML =
        "Hãy đảm bảo Flask đã chạy: <code>python app.py</code> (port 5000). " +
        "Nếu backend ở URL khác, sửa <code>BACKEND_CANDIDATES</code> trong <code>app.js</code>.";
    }
  }
}
function hideOfflineBanner() {
  const banner = $("#offline-banner");
  if (banner) banner.style.display = "none";
}

// ==================== NETWORK MAP ====================
async function loadNetwork() {
  let data = null;
  if (API_BASE !== null) {
    try {
      const res = await fetch(`${API_BASE}/routes`);
      if (res.ok) data = await res.json();
    } catch (_) { }
  }
  // Nếu backend offline → thử load routes.json trực tiếp (static file)
  if (!data) {
    try {
      const res = await fetch("routes.json");
      if (res.ok) data = await res.json();
    } catch (_) { }
  }
  if (!data) {
    // Fallback cuối: vẽ layout mặc định để dashboard không trống trơn dù offline
    data = {
      nodes: Object.keys(NODE_LAYOUT).map(c => ({ code: c, name: NODE_LAYOUT[c].label, cam: null, gps: null })),
      edges: [
        { u: "A", v: "B", weight: 20 }, { u: "A", v: "E", weight: 24 }, { u: "A", v: "F", weight: 16 },
        { u: "B", v: "C", weight: 20 }, { u: "B", v: "G", weight: 18 }, { u: "C", v: "D", weight: 18 },
        { u: "D", v: "E", weight: 30 }, { u: "E", v: "F", weight: 22 }, { u: "F", v: "H", weight: 17 },
        { u: "G", v: "H", weight: 19 }, { u: "G", v: "I", weight: 21 }, { u: "H", v: "I", weight: 25 },
      ],
      routes: {},
    };
  }
  routesData = data;
  renderNetwork(data);
  renderMetrics(data);
}

function renderNetwork(data) {
  const svg = $("#net-svg");
  svg.innerHTML = "";
  edgeElems = {}; nodeElems = {};

  svg.appendChild(el("text", {
    x: 24, y: 32, "font-family": "JetBrains Mono", "font-size": "11", fill: "#485066",
    "letter-spacing": "0.1em",
  }, "NETWORK · CẦU GIẤY · 9 NODES · 12 EDGES"));

  (data.edges || []).forEach(e => {
    const a = NODE_LAYOUT[e.u], b = NODE_LAYOUT[e.v];
    if (!a || !b) return;
    const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy) || 1;
    const nx = -dy / len, ny = dx / len, offset = 18;
    const cx = (a.x + b.x) / 2 + nx * offset;
    const cy = (a.y + b.y) / 2 + ny * offset;
    const path = el("path", {
      class: `edge ${congestionClass(e.weight)}`,
      d: `M${a.x} ${a.y} Q${cx} ${cy} ${b.x} ${b.y}`,
      "data-id": edgeKey(e.u, e.v),
    });
    svg.appendChild(path);
    edgeElems[edgeKey(e.u, e.v)] = path;

    svg.appendChild(el("text", {
      x: (a.x + b.x) / 2 + nx * (offset + 6),
      y: (a.y + b.y) / 2 + ny * (offset + 6),
      "font-family": "JetBrains Mono", "font-size": "10",
      fill: "#6c7589", "text-anchor": "middle",
    }, e.weight.toFixed(1)));
  });

  (data.nodes || []).forEach(n => {
    const layout = NODE_LAYOUT[n.code]; if (!layout) return;
    const g = el("g", {
      class: "node", "data-code": n.code,
      transform: `translate(${layout.x},${layout.y})`
    });
    g.append(
      el("circle", { class: `node-ring ${nodeCongestionClass(n.cam)}`, r: 28 }),
      el("circle", { class: "node-bg", r: 22 }),
      el("text", { class: "node-code", y: 5 }, n.code),
      el("text", { class: "node-label", y: 50 }, n.name),
      el("text", { class: "node-num", y: 64 }, n.cam != null ? `${n.cam} xe/f` : "—"),
    );
    g.addEventListener("click", () => openVideoModal(n.code, n.name));
    svg.appendChild(g);
    nodeElems[n.code] = { g };
  });
}

// ==================== VIDEO MODAL ====================
function openVideoModal(code, name) {
  const modal  = $("#video-modal");
  const video  = $("#vm-video");
  const source = $("#vm-source");
  const file   = code.toLowerCase() + ".mp4";

  $("#vm-node-code").textContent = code;
  $("#vm-node-name").textContent = name;
  $("#vm-file").textContent = file;

  source.setAttribute("src", file);
  video.load();
  video.play().catch(() => {});
  modal.classList.add("is-open");
  document.body.style.overflow = "hidden";
}

function closeVideoModal() {
  const modal = $("#video-modal");
  const video = $("#vm-video");
  video.pause();
  video.removeAttribute("src");
  $("#vm-source").setAttribute("src", "");
  modal.classList.remove("is-open");
  document.body.style.overflow = "";
}
window.closeVideoModal = closeVideoModal;

// ESC key to close
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && $("#video-modal").classList.contains("is-open")) {
    closeVideoModal();
  }
});

function highlightPath(pathCodes) {
  Object.values(edgeElems).forEach(e => e.classList.remove("path-active"));
  Object.values(nodeElems).forEach(n => n.g.classList.remove("is-active"));
  if (!pathCodes || pathCodes.length < 2) return;
  for (let i = 0; i < pathCodes.length - 1; i++) {
    const e = edgeElems[edgeKey(pathCodes[i], pathCodes[i + 1])];
    if (e) e.classList.add("path-active");
  }
  pathCodes.forEach(c => nodeElems[c] && nodeElems[c].g.classList.add("is-active"));
}

// ==================== METRICS ====================
function renderMetrics(data) {
  const row = $("#metrics-row"); if (!row) return;
  const nodes = data.nodes || []; const routes = Object.values(data.routes || {});
  const camAvg = nodes.length && nodes.some(n => n.cam != null)
    ? (nodes.reduce((s, n) => s + (n.cam || 0), 0) / nodes.length).toFixed(1) : "—";
  const congested = nodes.filter(n => (n.cam || 0) >= 19).length;
  const fastest = routes.length ? routes.reduce((m, r) => r.cost < m.cost ? r : m, routes[0]) : null;
  const slowest = routes.length ? routes.reduce((m, r) => r.cost > m.cost ? r : m, routes[0]) : null;

  row.innerHTML = `
    <div class="metric"><div class="label">Mật độ TB / nút</div>
      <div class="value cyan">${camAvg}</div><div class="sub">xe/frame</div></div>
    <div class="metric"><div class="label">Nút đang đông</div>
      <div class="value amber">${congested}<span class="sub" style="color:var(--ink-3)"> / ${nodes.length}</span></div>
      <div class="sub">cam ≥ 19</div></div>
    <div class="metric"><div class="label">Lộ trình tốt nhất</div>
      <div class="value">${fastest ? fastest.cost.toFixed(1) : "—"}</div>
      <div class="sub">${fastest ? `${fastest.from_code} → ${fastest.to_code}` : "Cần backend"}</div></div>
    <div class="metric"><div class="label">Tắc nhất</div>
      <div class="value" style="color:var(--red)">${slowest ? slowest.cost.toFixed(1) : "—"}</div>
      <div class="sub">${slowest ? `${slowest.from_code} → ${slowest.to_code}` : "Cần backend"}</div></div>
  `;
}

// ==================== CHAT ====================
function addMsg(text, type, meta) {
  const win = $("#chat-window");
  const wrap = document.createElement("div");
  wrap.className = `msg msg-${type}`;
  const m = document.createElement("div"); m.className = "msg-meta";
  m.textContent = meta || `${type === "user" ? "USR" : "SYS"} · ${timeStr()}`;
  const b = document.createElement("div"); b.className = "msg-body";
  b.textContent = text;
  wrap.append(m, b);
  win.appendChild(wrap);
  win.scrollTop = win.scrollHeight;
}

async function send(presetText) {
  const input = $("#user-input");
  const loading = $("#loading");
  const text = (presetText !== undefined ? presetText : input.value).trim();
  if (!text) return;

  addMsg(text, "user");
  input.value = "";

  if (API_BASE === null) {
    // Thử dò lại 1 lần ngay tại đây — đề phòng user vừa start Flask
    const found = await detectBackend();
    if (found !== null) {
      API_BASE = found;
      setHealthUI(true, found);
      hideOfflineBanner();
      await loadNetwork(); await loadStats();
    } else {
      addMsg(
        "Chưa kết nối được backend. Hãy chạy `python app.py` rồi mở http://localhost:5000.",
        "bot"
      );
      showOfflineBanner();
      return;
    }
  }

  loading.style.display = "block";
  try {
    const res = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    addMsg(data.reply || "(không có phản hồi)", "bot");

    if (routesData && data.start && data.end) {
      const sc = nameToCode(data.start), ec = nameToCode(data.end);
      if (sc && ec && routesData.routes) {
        const r = routesData.routes[`${sc}->${ec}`];
        if (r) highlightPath(r.path_codes);
      }
    }
    loadStats();
  } catch (err) {
    addMsg("⚠️ Lỗi gọi backend: " + err.message +
      ". Kiểm tra Flask đã chạy ở port 5000 chưa.", "bot");
    API_BASE = null;
    setHealthUI(false);
    showOfflineBanner();
  } finally {
    loading.style.display = "none";
  }
}

function nameToCode(name) {
  if (!name) return null;
  const norm = s => (s || "").toLowerCase().replace(/đường\s+/i, "").trim();
  const target = norm(name);
  for (const code in NODE_LAYOUT) {
    if (norm(NODE_LAYOUT[code].label) === target) return code;
  }
  for (const code in NODE_LAYOUT) {
    if (norm(NODE_LAYOUT[code].label).includes(target) ||
      target.includes(norm(NODE_LAYOUT[code].label))) return code;
  }
  return null;
}

$("#user-input").addEventListener("keypress", e => {
  if (e.key === "Enter") { e.preventDefault(); send(); }
});
$$(".suggest").forEach(b => {
  b.addEventListener("click", () => send(b.textContent));
});

// ==================== STATS ====================
async function loadStats() {
  const body = $("#stats-body");
  if (API_BASE === null) {
    body.innerHTML = `<div class="muted small" style="padding:12px 0">
      Chưa kết nối backend. Hãy chạy <code>python app.py</code> rồi mở
      <code>http://localhost:5000</code>.</div>`;
    return;
  }
  try {
    const res = await fetch(`${API_BASE}/stats`);
    if (!res.ok) throw new Error("stats unavailable");
    const data = await res.json();
    const today = (data.by_day || []).find(d => d.date === new Date().toISOString().slice(0, 10));
    const todayCount = today ? today.count : 0;

    const summary = `
      <div class="stats-summary">
        <div class="ssm-item"><div class="ssm-num">${data.total ?? 0}</div>
          <div class="ssm-lbl">Tổng truy vấn</div></div>
        <div class="ssm-item"><div class="ssm-num" style="color:var(--amber)">${todayCount}</div>
          <div class="ssm-lbl">Hôm nay</div></div>
        <div class="ssm-item"><div class="ssm-num" style="color:var(--magenta)">${(data.top_routes || []).length}</div>
          <div class="ssm-lbl">Tuyến phổ biến</div></div>
      </div>`;

    let routesHtml = "";
    if ((data.top_routes || []).length === 0) {
      routesHtml = `<div class="muted small" style="padding:12px 0">
        Chưa có dữ liệu. Hãy gửi vài câu hỏi để xem thống kê.</div>`;
    } else {
      routesHtml = data.top_routes.map((r, i) => `
        <div class="stat-row">
          <div class="stat-rank">#${i + 1}</div>
          <div class="stat-route">
            <span>${r.from || "?"}</span><span class="arr">→</span><span>${r.to || "?"}</span>
          </div>
          <div class="stat-count">${r.count}</div>
        </div>`).join("");
    }
    body.innerHTML = summary + routesHtml;
  } catch (err) {
    body.innerHTML = `<div class="muted small">Không lấy được thống kê (${err.message})</div>`;
  }
}
window.loadStats = loadStats;  // dùng cho nút "Làm mới" trong HTML

// ==================== INIT ====================
async function initBackend() {
  const found = await detectBackend();
  if (found !== null) {
    API_BASE = found;
    setHealthUI(true, found);
    hideOfflineBanner();
    return true;
  }
  API_BASE = null;
  setHealthUI(false);
  showOfflineBanner();
  return false;
}

async function init() {
  await initBackend();
  await loadNetwork();
  await loadStats();

  // Self-healing: nếu offline → dò lại 8s/lần. Nếu đang online → ping nhẹ kiểm tra.
  setInterval(async () => {
    if (API_BASE === null) {
      const ok = await initBackend();
      if (ok) { await loadNetwork(); await loadStats(); }
    } else {
      const stillOk = await tryFetch(API_BASE, 1500);
      if (!stillOk) {
        API_BASE = null;
        setHealthUI(false);
        showOfflineBanner();
      } else {
        setHealthUI(true, API_BASE);
      }
    }
  }, 8000);
}
init();
