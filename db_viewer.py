"""db_viewer.py - Web-based SQLite Database Viewer"""
import sqlite3, json, os, sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "traffic_data.db")
PORT = 8899

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Traffic DB Viewer</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Inter',sans-serif;background:#0f1117;color:#e1e4e8;min-height:100vh}
.header{background:linear-gradient(135deg,#1a1b2e 0%,#16213e 50%,#0f3460 100%);padding:28px 40px;border-bottom:1px solid rgba(99,135,255,.2)}
.header h1{font-size:22px;font-weight:700;background:linear-gradient(135deg,#6c8cff,#a78bfa);-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.header p{color:#8b92a5;font-size:13px;margin-top:4px}
.stats{display:flex;gap:16px;padding:24px 40px;flex-wrap:wrap}
.stat-card{background:linear-gradient(135deg,#1a1f35,#1e2440);border:1px solid rgba(99,135,255,.15);border-radius:12px;padding:18px 24px;min-width:160px;flex:1}
.stat-card .label{font-size:11px;text-transform:uppercase;letter-spacing:1px;color:#6c8cff;font-weight:600}
.stat-card .value{font-size:28px;font-weight:700;margin-top:4px;color:#fff}
.controls{padding:16px 40px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.controls select,.controls input{background:#1a1f35;border:1px solid rgba(99,135,255,.2);color:#e1e4e8;padding:10px 16px;border-radius:8px;font-size:13px;font-family:inherit;outline:none;transition:border .2s}
.controls select:focus,.controls input:focus{border-color:#6c8cff}
.controls input{flex:1;min-width:200px}
.btn{background:linear-gradient(135deg,#6c8cff,#a78bfa);color:#fff;border:none;padding:10px 20px;border-radius:8px;font-size:13px;font-weight:600;cursor:pointer;transition:opacity .2s}
.btn:hover{opacity:.85}
.btn-outline{background:transparent;border:1px solid rgba(99,135,255,.3);color:#6c8cff}
.btn-outline:hover{background:rgba(99,135,255,.1)}
.table-wrap{padding:0 40px 40px;overflow-x:auto}
table{width:100%;border-collapse:collapse;margin-top:16px;font-size:13px}
thead th{background:#161b2e;color:#6c8cff;font-weight:600;text-transform:uppercase;font-size:11px;letter-spacing:.5px;padding:12px 16px;text-align:left;position:sticky;top:0;border-bottom:2px solid rgba(99,135,255,.2)}
tbody tr{border-bottom:1px solid rgba(255,255,255,.04);transition:background .15s}
tbody tr:hover{background:rgba(99,135,255,.06)}
tbody td{padding:10px 16px;max-width:350px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#c9cdd5}
tbody tr:nth-child(even){background:rgba(255,255,255,.015)}
.empty{text-align:center;padding:60px;color:#5a6070;font-size:15px}
.footer{text-align:center;padding:20px;color:#3a3f50;font-size:12px}
.clickable{cursor:pointer;color:#a78bfa}
.clickable:hover{color:#c4b5fd}
.modal-bg{display:none;position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:100;align-items:center;justify-content:center}
.modal-bg.active{display:flex}
.modal{background:#1a1f35;border:1px solid rgba(99,135,255,.2);border-radius:16px;padding:28px;max-width:600px;width:90%;max-height:80vh;overflow-y:auto;position:relative}
.modal h3{color:#a78bfa;margin-bottom:12px;font-size:16px}
.modal pre{white-space:pre-wrap;word-break:break-word;color:#c9cdd5;font-size:13px;line-height:1.7;font-family:inherit}
.modal .close{position:absolute;top:12px;right:16px;background:none;border:none;color:#5a6070;font-size:20px;cursor:pointer}
.modal .close:hover{color:#fff}
</style>
</head>
<body>
<div class="header">
  <h1>Traffic Database Viewer</h1>
  <p id="dbInfo">Loading...</p>
</div>
<div class="stats" id="statsRow"></div>
<div class="controls">
  <select id="tableSelect" onchange="loadTable()"></select>
  <input type="text" id="searchInput" placeholder="Search..." oninput="renderTable()">
  <button class="btn" onclick="loadTable()">Refresh</button>
  <button class="btn btn-outline" onclick="exportCSV()">Export CSV</button>
</div>
<div class="table-wrap"><div id="tableContainer"><div class="empty">Loading...</div></div></div>
<div class="footer">traffic_data.db viewer</div>
<div class="modal-bg" id="modalBg" onclick="closeModal()">
  <div class="modal" onclick="event.stopPropagation()">
    <button class="close" onclick="closeModal()">&times;</button>
    <h3 id="modalTitle"></h3>
    <pre id="modalBody"></pre>
  </div>
</div>
<script>
let currentData=[], currentCols=[];
const longCols = ['suggested_path','user_message'];

async function api(params){
  try {
    const r = await fetch('/api?' + new URLSearchParams(params));
    return await r.json();
  } catch(e) {
    console.error('API error:', e);
    return null;
  }
}

async function init(){
  const info = await api({action:'info'});
  if(!info){document.getElementById('dbInfo').textContent='Error connecting';return}
  document.getElementById('dbInfo').textContent = info.db_path + ' — ' + info.size_kb + ' KB — ' + info.table_count + ' table(s)';

  const sel = document.getElementById('tableSelect');
  sel.innerHTML = '';
  info.tables.forEach(t => {
    const o = document.createElement('option');
    o.value = t; o.textContent = t;
    sel.appendChild(o);
  });

  // Stats
  const stats = await api({action:'stats'});
  if(stats){
    const row = document.getElementById('statsRow');
    row.innerHTML = '';
    stats.forEach(s => {
      row.innerHTML += '<div class="stat-card"><div class="label">'+s.label+'</div><div class="value">'+s.value+'</div></div>';
    });
  }
  loadTable();
}

async function loadTable(){
  const table = document.getElementById('tableSelect').value;
  if(!table) return;
  const data = await api({action:'query', table: table});
  if(!data){document.getElementById('tableContainer').innerHTML='<div class="empty">Error loading</div>';return}
  currentCols = data.columns;
  currentData = data.rows;
  renderTable();
}

function renderTable(){
  const search = document.getElementById('searchInput').value.toLowerCase();
  const filtered = search
    ? currentData.filter(r => currentCols.some(c => ((r[c]||'')+'').toLowerCase().includes(search)))
    : currentData;

  if(!filtered.length){
    document.getElementById('tableContainer').innerHTML='<div class="empty">No data found</div>';
    return;
  }

  let h = '<table><thead><tr>';
  currentCols.forEach(c => h += '<th>'+c+'</th>');
  h += '</tr></thead><tbody>';

  filtered.forEach((r, ri) => {
    h += '<tr>';
    currentCols.forEach(c => {
      const v = r[c] != null ? r[c] : '';
      const vs = v + '';
      if(longCols.includes(c) && vs.length > 50){
        h += '<td class="clickable" onclick="showDetail('+ri+',\''+c+'\')" title="Click to expand">'+vs.substring(0,50)+'...</td>';
      } else {
        h += '<td>'+vs+'</td>';
      }
    });
    h += '</tr>';
  });
  h += '</tbody></table>';
  document.getElementById('tableContainer').innerHTML = h;
}

function showDetail(rowIdx, col){
  const search = document.getElementById('searchInput').value.toLowerCase();
  const filtered = search
    ? currentData.filter(r => currentCols.some(c => ((r[c]||'')+'').toLowerCase().includes(search)))
    : currentData;
  const row = filtered[rowIdx];
  if(!row) return;
  document.getElementById('modalTitle').textContent = col;
  document.getElementById('modalBody').textContent = row[col] || '';
  document.getElementById('modalBg').classList.add('active');
}

function closeModal(){
  document.getElementById('modalBg').classList.remove('active');
}

function exportCSV(){
  if(!currentData.length) return;
  let csv = currentCols.join(',') + '\n';
  currentData.forEach(r => {
    csv += currentCols.map(c => '"'+((r[c]||'')+'').replace(/"/g,'""')+'"').join(',') + '\n';
  });
  const blob = new Blob(['\ufeff'+csv], {type:'text/csv;charset=utf-8'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'traffic_data_export.csv';
  a.click();
}

document.addEventListener('keydown', e => { if(e.key==='Escape') closeModal(); });
init();
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == '/api':
            self.handle_api(parsed)
        elif parsed.path in ('/', '/index.html'):
            self.respond(200, 'text/html', HTML_PAGE.encode('utf-8'))
        else:
            self.send_error(404)

    def handle_api(self, parsed):
        params = parse_qs(parsed.query)
        action = params.get('action', [''])[0]

        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()

            if action == 'info':
                c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'")
                tables = [r[0] for r in c.fetchall()]
                result = {
                    'db_path': DB_PATH,
                    'size_kb': round(os.path.getsize(DB_PATH) / 1024, 1),
                    'tables': tables,
                    'table_count': len(tables)
                }

            elif action == 'stats':
                c.execute("SELECT COUNT(*) FROM user_history")
                total = c.fetchone()[0]
                c.execute("SELECT COUNT(DISTINCT user_id) FROM user_history")
                users = c.fetchone()[0]
                c.execute("SELECT COUNT(*) FROM user_history WHERE start_point NOT IN ('Unknown','ERROR')")
                valid = c.fetchone()[0]
                result = [
                    {'label': 'Total Records', 'value': total},
                    {'label': 'Unique Users', 'value': users},
                    {'label': 'Valid Routes', 'value': valid},
                    {'label': 'DB Size', 'value': f"{round(os.path.getsize(DB_PATH)/1024,1)} KB"}
                ]

            elif action == 'query':
                table = params.get('table', ['user_history'])[0]
                # sanitize
                table = ''.join(ch for ch in table if ch.isalnum() or ch == '_')
                c.execute(f"SELECT * FROM [{table}] ORDER BY rowid DESC")
                cols = [d[0] for d in c.description]
                rows = [dict(zip(cols, row)) for row in c.fetchall()]
                result = {'columns': cols, 'rows': rows}

            else:
                result = {'error': 'unknown action'}

            conn.close()
            self.respond_json(result)

        except Exception as e:
            self.respond_json({'error': str(e)})

    def respond(self, code, content_type, body):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', len(body))
        self.end_headers()
        self.wfile.write(body)

    def respond_json(self, data):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.respond(200, 'application/json; charset=utf-8', body)

    def log_message(self, format, *args):
        pass


if __name__ == '__main__':
    print(f"[DB Viewer] Database: {DB_PATH}")
    print(f"[DB Viewer] Open http://localhost:{PORT}")
    print("[DB Viewer] Press Ctrl+C to stop")
    try:
        HTTPServer(('127.0.0.1', PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
