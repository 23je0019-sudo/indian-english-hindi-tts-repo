"""Generate a self-contained offline audition + tagging tool (single HTML file).

Scans segment dirs, computes QC, and emits an HTML page with an embedded
manifest. You play each clip, keep/reject it, and tag an emotion by ear.
Decisions autosave to localStorage and export to decisions.json.

Usage:
    python scripts/build_audition.py <out_html> <segments_dir> [<segments_dir> ...]
"""
import os
import sys
import json
import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_qc import analyze  # noqa: E402

EMOTIONS = ["neutral", "calm", "happy", "excited", "serious",
            "sad", "angry", "surprised"]


def auto_flags(q):
    f = []
    if q["clip_pct"] > 0.1:
        f.append("clipping")
    if q["est_snr_db"] < 18:
        f.append("lowSNR")
    if q["dur_s"] < 3.5:
        f.append("short")
    if q["dur_s"] > 17:
        f.append("long")
    if q["peak_dbfs"] > -0.3:
        f.append("hot")
    if q["silence_pct"] > 45:
        f.append("gappy")
    return f


def main():
    out_html = sys.argv[1]
    dirs = sys.argv[2:]
    html_dir = os.path.dirname(os.path.abspath(out_html))
    records = []
    for d in dirs:
        for wav in sorted(glob.glob(os.path.join(d, "*.wav"))):
            q = analyze(wav)
            rel = os.path.relpath(os.path.abspath(wav), html_dir).replace("\\", "/")
            sid = os.path.basename(wav).rsplit("_", 1)[0]
            records.append({
                "clip": os.path.basename(wav),
                "source": sid,
                "rel": rel,
                "dur": q["dur_s"],
                "snr": q["est_snr_db"],
                "peak": q["peak_dbfs"],
                "clip_pct": q["clip_pct"],
                "sil": q["silence_pct"],
                "flags": auto_flags(q),
            })
    data_json = json.dumps(records, ensure_ascii=False)
    emo_json = json.dumps(EMOTIONS, ensure_ascii=False)
    langs = sorted({r["source"][:2] for r in records})
    tag = "_".join(langs) if langs else "set"
    html = (_TEMPLATE.replace("/*DATA*/", data_json)
            .replace("/*EMO*/", emo_json).replace("/*TAG*/", tag))
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrote {out_html} with {len(records)} clips from {len(dirs)} source(s).")


_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>TTS Audition</title>
<style>
:root{--bg:#0f1216;--card:#1a1f27;--mut:#8a94a6;--ok:#2ecc71;--no:#e74c3c;--accent:#4aa3ff;--warn:#f1c40f}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:#e6eaf0;font:14px/1.4 system-ui,Segoe UI,Arial}
header{position:sticky;top:0;background:#0b0e12;border-bottom:1px solid #222;padding:10px 14px;z-index:10}
h1{font-size:15px;margin:0 0 6px}
.bar{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.pill{background:#161b22;border:1px solid #2a3340;border-radius:20px;padding:3px 10px}
button{background:#222b36;color:#e6eaf0;border:1px solid #34404f;border-radius:7px;padding:6px 10px;cursor:pointer}
button:hover{border-color:var(--accent)}
.kbd{color:var(--mut);font-size:12px}
#list{padding:10px 14px;max-width:980px;margin:0 auto}
.card{display:grid;grid-template-columns:54px 1fr;gap:10px;background:var(--card);border:1px solid #232b35;border-radius:10px;padding:10px;margin:8px 0}
.card.cur{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.card.keep{border-left:5px solid var(--ok)}
.card.rej{border-left:5px solid var(--no);opacity:.6}
.idx{font-weight:700;color:var(--mut);text-align:center}
.meta{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:6px}
.chip{font-size:12px;color:var(--mut);background:#11161d;border:1px solid #232b35;border-radius:6px;padding:1px 7px}
.chip.bad{color:#111;background:var(--warn);border-color:var(--warn)}
audio{height:34px;vertical-align:middle}
select,input.note{background:#11161d;color:#e6eaf0;border:1px solid #2a3340;border-radius:6px;padding:5px}
.row2{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px}
.k{background:#143524;border-color:#1e6b3f}.r{background:#3a1717;border-color:#7a2b2b}
.sub{color:var(--mut)}
</style></head><body>
<header>
<h1>TTS Audition &amp; Emotion Tagging</h1>
<div class="bar">
<span class="pill" id="prog">0/0</span>
<span class="pill" style="color:var(--ok)" id="nkeep">keep 0</span>
<span class="pill" style="color:var(--no)" id="nrej">reject 0</span>
<select id="filter"><option value="all">all</option><option value="undecided">undecided</option><option value="flagged">flagged</option><option value="keep">kept</option></select>
<button onclick="rejectFlagged()">Reject all flagged</button>
<button onclick="exportJSON()">⬇ Export decisions.json</button>
<span class="kbd">keys: ↑/↓ move · Space play · K keep · R reject · 1-8 emotion</span>
</div></header>
<div id="list"></div>
<script>
const DATA = /*DATA*/;
const EMO = /*EMO*/;
const KEY = "audition_/*TAG*/";
let state = JSON.parse(localStorage.getItem(KEY) || "{}");
let cur = 0;
const listEl = document.getElementById("list");

function st(c){ if(!state[c]) state[c]={keep:null,emotion:"neutral",note:""}; return state[c]; }
function save(){ localStorage.setItem(KEY, JSON.stringify(state)); refreshCounts(); }

function refreshCounts(){
  let k=0,r=0,d=0,ks=0;
  DATA.forEach(x=>{const s=state[x.clip];if(!s||s.keep===null)d++;else if(s.keep){k++;ks+=x.dur;}else r++;});
  document.getElementById("prog").textContent=(DATA.length-d)+"/"+DATA.length+" decided";
  document.getElementById("nkeep").textContent="keep "+k+" ("+(ks/60).toFixed(1)+" min)";
  document.getElementById("nrej").textContent="reject "+r;
}

function render(){
  const filt=document.getElementById("filter").value;
  listEl.innerHTML="";
  DATA.forEach((x,i)=>{
    const s=st(x.clip);
    if(filt==="undecided"&&s.keep!==null)return;
    if(filt==="flagged"&&x.flags.length===0)return;
    if(filt==="keep"&&s.keep!==true)return;
    const card=document.createElement("div");
    card.className="card"+(i===cur?" cur":"")+(s.keep===true?" keep":"")+(s.keep===false?" rej":"");
    card.id="card"+i;
    const flags=x.flags.map(f=>`<span class="chip bad">${f}</span>`).join("");
    const emoOpts=EMO.map(e=>`<option value="${e}"${s.emotion===e?" selected":""}>${e}</option>`).join("");
    card.innerHTML=`<div class="idx">${i+1}</div><div>
      <div class="meta"><b>${x.clip}</b><span class="chip">${x.source}</span>
      <span class="chip">${x.dur}s</span><span class="chip">SNR ${x.snr}</span>
      <span class="chip">peak ${x.peak}</span><span class="chip">clip ${x.clip_pct}%</span>
      <span class="chip">sil ${x.sil}%</span>${flags}</div>
      <audio controls preload="none" src="${x.rel}" onplay="cur=${i};hi()"></audio>
      <div class="row2">
        <button class="k" onclick="setKeep(${i},true)">✓ Keep</button>
        <button class="r" onclick="setKeep(${i},false)">✗ Reject</button>
        <span class="sub">emotion</span>
        <select onchange="setEmo(${i},this.value)">${emoOpts}</select>
        <input class="note" placeholder="note" value="${(s.note||'').replace(/"/g,'&quot;')}" onchange="setNote(${i},this.value)" size="22">
      </div></div>`;
    listEl.appendChild(card);
  });
  refreshCounts();
}
function hi(){document.querySelectorAll('.card').forEach(c=>c.classList.remove('cur'));const e=document.getElementById('card'+cur);if(e){e.classList.add('cur');}}
function setKeep(i,v){st(DATA[i].clip).keep=v;save();paint(i);}
function setEmo(i,v){st(DATA[i].clip).emotion=v;save();}
function setNote(i,v){st(DATA[i].clip).note=v;save();}
function paint(i){const s=state[DATA[i].clip];const c=document.getElementById('card'+i);if(!c)return;c.classList.toggle('keep',s.keep===true);c.classList.toggle('rej',s.keep===false);}
function rejectFlagged(){DATA.forEach(x=>{if(x.flags.length){st(x.clip).keep=false;}});save();render();}
function exportJSON(){
  const out=DATA.map(x=>{const s=st(x.clip);return{clip:x.clip,source:x.source,keep:s.keep===true,emotion:s.emotion,note:s.note||"",dur:x.dur,snr:x.snr};});
  const blob=new Blob([JSON.stringify(out,null,2)],{type:"application/json"});
  const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="decisions_/*TAG*/.json";a.click();
}
function playCur(){const c=document.getElementById('card'+cur);if(!c)return;const a=c.querySelector('audio');if(a){if(a.paused)a.play();else a.pause();}}
document.addEventListener("keydown",e=>{
  if(e.target.tagName==="INPUT"||e.target.tagName==="SELECT")return;
  if(e.key==="ArrowDown"){cur=Math.min(DATA.length-1,cur+1);hi();document.getElementById('card'+cur)?.scrollIntoView({block:"center"});e.preventDefault();}
  else if(e.key==="ArrowUp"){cur=Math.max(0,cur-1);hi();document.getElementById('card'+cur)?.scrollIntoView({block:"center"});e.preventDefault();}
  else if(e.key===" "){playCur();e.preventDefault();}
  else if(e.key.toLowerCase()==="k"){setKeep(cur,true);}
  else if(e.key.toLowerCase()==="r"){setKeep(cur,false);}
  else if(/[1-8]/.test(e.key)){const idx=+e.key-1;if(idx<EMO.length){const s=st(DATA[cur].clip);s.emotion=EMO[idx];s.keep=true;save();render();hi();}}
});
document.getElementById("filter").addEventListener("change",render);
render();
</script></body></html>"""


if __name__ == "__main__":
    main()
