"""本地网页界面：python app.py 然后打开 http://127.0.0.1:7788"""
import json
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import sync

PORT = 7788
_state = {"busy": False, "log": []}


def log(msg):
    _state["log"].append(msg)
    if len(_state["log"]) > 200:
        _state["log"] = _state["log"][-200:]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/":
                self._send(200, PAGE, "text/html; charset=utf-8")
            elif u.path == "/api/state":
                self._send(200, {"busy": _state["busy"], "log": _state["log"][-40:]})
            elif u.path == "/api/snapshot":
                self._send(200, sync.snapshot())
            elif u.path == "/api/pull":
                self._do_pull(q)
            elif u.path == "/api/push":
                self._do_push(q)
            else:
                self._send(404, {"error": "not found"})
        except Exception as e:
            traceback.print_exc()
            self._send(500, {"error": str(e)})

    def _do_pull(self, q):
        slot = q.get("slot", [""])[0]
        if not slot:
            return self._send(400, {"error": "缺少 slot"})
        log(f"开始从 PS5 拉取 {slot} ...")
        try:
            r = sync.ps5_to_larp(slot)
            log(r["message"])
            self._send(200, r)
        except Exception as e:
            log(f"失败: {e}")
            self._send(500, {"error": str(e)})

    def _do_push(self, q):
        slot = q.get("slot", [""])[0]
        if not slot:
            return self._send(400, {"error": "缺少 slot"})
        log(f"开始推送 {slot} 到 PS5 ...")
        try:
            r = sync.larp_to_ps5(slot)
            log(r["message"])
            self._send(200, r)
        except Exception as e:
            log(f"失败: {e}")
            self._send(500, {"error": str(e)})


PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GTA6 存档同步</title>
<style>
  :root{
    --bg:#0f1115; --panel:#171a21; --panel2:#1e222b; --line:#2a2f3a;
    --tx:#e6e9ef; --dim:#8b94a7; --acc:#f0a13c; --ok:#4ec98a; --err:#f0605d;
    --ps5:#0070d1; --pc:#f0a13c;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--tx);
       font:14px/1.6 "Segoe UI","Microsoft YaHei",system-ui,sans-serif}
  .wrap{max-width:1180px;margin:0 auto;padding:28px 22px 60px}
  header{display:flex;align-items:center;gap:14px;margin-bottom:6px}
  h1{font-size:20px;margin:0;font-weight:650;letter-spacing:.3px}
  .sub{color:var(--dim);font-size:12.5px;margin-bottom:22px}
  .bar{display:flex;gap:10px;align-items:center;margin-bottom:20px;flex-wrap:wrap}
  button{background:var(--panel2);color:var(--tx);border:1px solid var(--line);
         padding:8px 16px;border-radius:8px;cursor:pointer;font-size:13.5px;
         font-family:inherit;transition:.15s}
  button:hover:not(:disabled){background:#262b36;border-color:#3a4150}
  button:disabled{opacity:.45;cursor:not-allowed}
  button.pri{background:var(--acc);color:#191100;border-color:var(--acc);font-weight:600}
  button.pri:hover:not(:disabled){background:#ffb355}
  button.ghost{background:transparent}
  .cols{display:grid;grid-template-columns:1fr 1fr;gap:18px}
  @media(max-width:900px){.cols{grid-template-columns:1fr}}
  .col{background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden}
  .chead{padding:14px 16px;border-bottom:1px solid var(--line);
         display:flex;align-items:center;gap:9px;background:var(--panel2)}
  .dot{width:9px;height:9px;border-radius:50%}
  .chead b{font-size:14px;font-weight:600}
  .chead span{color:var(--dim);font-size:12px;margin-left:auto}
  .list{padding:8px}
  .item{display:flex;align-items:center;gap:12px;padding:11px 12px;border-radius:9px;
        cursor:pointer;transition:.12s;border:1px solid transparent}
  .item:hover{background:#1b1f27}
  .item.sel{background:#232936;border-color:var(--acc)}
  .item .num{width:26px;height:26px;border-radius:7px;background:#2a3040;color:var(--dim);
             display:grid;place-items:center;font-size:11.5px;font-weight:600;flex:none}
  .item.sel .num{background:var(--acc);color:#191100}
  .item .meta{flex:1;min-width:0}
  .item .t{font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .item .d{font-size:11.5px;color:var(--dim);margin-top:1px}
  .item .pg{font-size:12px;color:var(--ok);font-variant-numeric:tabular-nums;flex:none}
  .tag{font-size:10.5px;padding:1px 6px;border-radius:4px;background:#2a3040;
       color:var(--dim);margin-left:6px;vertical-align:1px}
  .tag.auto{background:#3a2f18;color:#d9a355}
  .empty{padding:26px;text-align:center;color:var(--dim);font-size:13px}
  .mid{display:flex;flex-direction:column;gap:9px;justify-content:center;
       padding:0 4px;margin:16px 0}
  .mid button{width:100%}
  .logbox{background:#12151b;border:1px solid var(--line);border-radius:10px;
          padding:12px 14px;margin-top:20px;font:12px/1.7 ui-monospace,Consolas,monospace;
          color:var(--dim);max-height:170px;overflow:auto;white-space:pre-wrap}
  .logbox .ok{color:var(--ok)} .logbox .er{color:var(--err)}
  .toast{position:fixed;bottom:26px;left:50%;transform:translateX(-50%) translateY(80px);
         background:#232936;border:1px solid var(--line);color:var(--tx);
         padding:12px 22px;border-radius:10px;font-size:13.5px;opacity:0;
         transition:.28s;pointer-events:none;max-width:80vw;z-index:99}
  .toast.show{opacity:1;transform:translateX(-50%) translateY(0)}
  .toast.good{border-color:#2e6b4a} .toast.bad{border-color:#6b2e2e}
  .spin{display:inline-block;width:12px;height:12px;border:2px solid var(--line);
        border-top-color:var(--acc);border-radius:50%;animation:sp .7s linear infinite}
  @keyframes sp{to{transform:rotate(360deg)}}
</style>
</head>
<body>
<div class="wrap">
  <header><h1>GTA6 存档同步</h1></header>
  <div class="sub">PS5 ↔ PC（larp）存档双向同步 · 点击槽位选中，再点中间按钮</div>

  <div class="bar">
    <button class="ghost" onclick="load()">刷新</button>
    <span id="stat" style="color:var(--dim);font-size:12.5px"></span>
  </div>

  <div class="cols">
    <div class="col">
      <div class="chead"><i class="dot" style="background:var(--ps5)"></i>
        <b>PS5</b><span id="ps5n"></span></div>
      <div class="list" id="ps5list"></div>
    </div>

    <div class="col">
      <div class="chead"><i class="dot" style="background:var(--pc)"></i>
        <b>PC · larp</b><span id="pcn"></span></div>
      <div class="list" id="pclist"></div>
    </div>
  </div>

  <div class="mid">
    <button id="btnPull" class="pri" disabled onclick="pull()">← PS5 传到 PC</button>
    <button id="btnPush" disabled onclick="push()">PC 传到 PS5 →</button>
  </div>

  <div class="logbox" id="log">就绪。先点「刷新」读取两端存档。</div>
</div>
<div class="toast" id="toast"></div>

<script>
let snap={larp:[],ps5:[]}, selPs5=null, selPc=null, busy=false;

function fmt(n){return n>1024*1024?(n/1048576).toFixed(1)+'MB':(n/1024).toFixed(0)+'KB'}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}

function item(x, side){
  const sel = side==='ps5' ? selPs5===x.slot : selPc===x.slot;
  const tag = x.autosave ? '<span class="tag auto">自动</span>' : '';
  const bad = x.ok===false ? ' <span class="tag" style="background:#3a1f1f;color:#f0605d">校验失败</span>' : '';
  return `<div class="item ${sel?'sel':''}" onclick="pick('${side}','${esc(x.slot)}')">
    <div class="num">${x.num+1}</div>
    <div class="meta">
      <div class="t">${esc(x.title)||'(无名字)'}${tag}${bad}</div>
      <div class="d">${x.slot} · ${x.time} · ${fmt(x.size)}</div>
    </div>
    <div class="pg">${x.progress}%</div>
  </div>`;
}

function render(){
  const p5=snap.ps5||[], pc=snap.larp||[];
  document.getElementById('ps5n').textContent = p5.length+' 个存档';
  document.getElementById('pcn').textContent = pc.length+' 个槽位';
  document.getElementById('ps5list').innerHTML = p5.length
    ? p5.map(x=>item(x,'ps5')).join('')
    : '<div class="empty">PS5 上没有读到存档</div>';
  document.getElementById('pclist').innerHTML = pc.length
    ? pc.map(x=>item(x,'pc')).join('')
    : '<div class="empty">larp 存档目录是空的</div>';
  upd();
}

function pick(side,slot){
  if(busy) return;
  if(side==='ps5'){ selPs5 = selPs5===slot?null:slot; }
  else { selPc = selPc===slot?null:slot; }
  render();
}

function upd(){
  document.getElementById('btnPull').disabled = busy || !selPs5;
  document.getElementById('btnPush').disabled = busy || !selPc;
  document.getElementById('btnPull').innerHTML = busy&&selPs5 ? '<i class="spin"></i> 同步中…' : '← PS5 传到 PC';
  document.getElementById('btnPush').innerHTML = busy&&selPc ? '<i class="spin"></i> 同步中…' : 'PC 传到 PS5 →';
}

function toast(msg, ok){
  const t=document.getElementById('toast');
  t.textContent=msg; t.className='toast show '+(ok?'good':'bad');
  clearTimeout(t._h); t._h=setTimeout(()=>t.className='toast',4200);
}

async function load(){
  document.getElementById('stat').textContent='读取中…';
  try{
    const r=await fetch('/api/snapshot'); const d=await r.json();
    snap=d; render();
    document.getElementById('stat').textContent =
      d.error ? ('⚠ '+d.error) : '两端已连接';
    if(d.error) document.getElementById('stat').style.color='var(--err)';
    else document.getElementById('stat').style.color='var(--dim)';
  }catch(e){
    document.getElementById('stat').textContent='读取失败: '+e;
  }
}

async function act(url,label){
  busy=true; upd();
  try{
    const r=await fetch(url); const d=await r.json();
    if(d.error){ toast(d.error,false); }
    else { toast(d.message||label,true); selPs5=null; selPc=null; }
  }catch(e){ toast('请求失败: '+e,false); }
  busy=false; await load(); pollLog();
}

function pull(){ if(selPs5) act('/api/pull?slot='+encodeURIComponent(selPs5),'已传到 PC'); }
function push(){ if(selPc) act('/api/push?slot='+encodeURIComponent(selPc),'已传到 PS5'); }

async function pollLog(){
  try{
    const r=await fetch('/api/state'); const d=await r.json();
    const box=document.getElementById('log');
    box.innerHTML = d.log.length
      ? d.log.map(l=>{
          const cls = l.includes('失败')||l.includes('错误') ? 'er' : (l.includes('已')||l.includes('完成') ? 'ok' : '');
          return `<div class="${cls}">${esc(l)}</div>`;
        }).join('')
      : '就绪。';
    box.scrollTop = box.scrollHeight;
  }catch(e){}
}

load(); setInterval(pollLog, 3000);
</script>
</body>
</html>
"""


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"存档同步工具已启动: http://127.0.0.1:{PORT}")
    print("按 Ctrl+C 停止")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()
