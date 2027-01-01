#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""由 dashboard/ 的即時資料庫產生 publish/calculator.html —— IT 選型與授權計數機（網頁版）。

資料來源（全部為單一真相）：
  dashboard/software-data.json   軟件家族、Editions、牌價、EOL／EOS
  dashboard/data-*.json          440 款硬件規格與生命週期
範本：
  mini-app/it-calculator/index.html

用法：
  python3 publish/build_calculator.py
正常由 publish/sync.py 自動呼叫。
"""

from __future__ import annotations

__version__ = "1.0.2"

import string

CALC_LOADER_JS = r"""
(function(){
  var DATA_URL = '$data_url';
  var bar = document.getElementById('bootBar');
  var started = false, dataText = null, dataErr = '';
  var logosReady = (typeof window.sesameLogoImg === 'function');
  function say(msg, err){ if(bar){ bar.textContent = msg; if(err){ bar.className = 'bootbar err'; } } }
  function hideBar(){ if(bar && bar.parentNode){ bar.parentNode.removeChild(bar); } }
  function tryStart(){
    if(started || dataText === null || !logosReady){ return; }
    if(dataErr){ say('資料載入失敗：' + dataErr + '（請重新整理或檢查網絡）', true); return; }
    started = true;
    try{
      document.getElementById('app-data').textContent = dataText;
      window.__CALC_BOOT__();
      hideBar();
    }catch(err){
      say('頁面初始化失敗：' + ((err && err.message) || err), true);
      if(window.console && console.error){ console.error(err); }
    }
    try{
      if('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')){
        navigator.serviceWorker.register('sw.js').catch(function(){});
      }
    }catch(e){}
  }
  var tries = 0;
  function pollLogos(){
    if(logosReady || typeof window.sesameLogoImg === 'function'){ logosReady = true; tryStart(); return; }
    tries++;
    if(tries > 120){
      window.sesameLogoImg = window.sesameLogoImg || function(){ return ''; };
      window.sesameLogoPair = window.sesameLogoPair || function(){ return ''; };
      window.sesameLogoSlug = window.sesameLogoSlug || function(){ return ''; };
      window.sesameOrigin = window.sesameOrigin || function(){ return ''; };
      window.sesameOriginTag = window.sesameOriginTag || function(){ return ''; };
      logosReady = true; tryStart(); return;
    }
    setTimeout(pollLogos, 50);
  }
  pollLogos();
  if(typeof fetch !== 'function'){ dataErr = '此瀏覽器不支援 fetch'; dataText = ''; tryStart(); return; }
  fetch(DATA_URL).then(function(r){ if(!r.ok){ throw new Error('HTTP ' + r.status); } return r.text(); })
    .then(function(t){ dataText = t; tryStart(); })
    .catch(function(e){ dataErr = (e && e.message) ? e.message : String(e); dataText = ''; tryStart(); });
})();
"""

import glob
import json
import os
import re
import sys

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DASH = os.path.join(ROOT, "dashboard")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from logo_utils import SESAME_CALC_SVG, LOGO_CSS, build_logo_js, logos_asset
import publish_assets
TEMPLATE_PATH = os.path.join(ROOT, "mini-app", "it-calculator", "index.html")
OUT_PATH = os.path.join(HERE, "calculator.html")

CAT_META = [
    ("OS - Client", "OS — 用戶端", "💻"),
    ("OS - Server & Linux", "OS — 伺服器與 Linux", "🖥️"),
    ("Virtualization & Hypervisor", "虛擬化與 Hypervisor", "🧩"),
    ("Backup & Data Protection", "備份與資料保護", "💾"),
    ("Endpoint Security (EPP/EDR)", "端點安全（EPP/EDR）", "🛡️"),
    ("Email & Collaboration", "郵件與協作", "✉️"),
    ("Office & Productivity", "辦公與生產力", "📝"),
    ("Monitoring & Observability", "監控與可觀測性", "📈"),
    ("Log Management & SIEM", "日誌管理與 SIEM", "🧾"),
    ("IAM", "身分與存取管理（IAM）", "🔑"),
    ("MDM / UEM", "行動／端點裝置管理（MDM／UEM）", "📱"),
    ("Enterprise Apps & Databases", "企業應用與資料庫", "🗄️"),
]
CAT_ZH = {k: zh for k, zh, _ in CAT_META}

HW_FILES = [
    "data-switches.json",
    "data-fw-router.json",
    "data-wireless.json",
    "data-server-hci.json",
    "data-storage.json",
    "data-lb.json",
]

HW_GROUP = {
    "Switch": ("switch", "交換機"),
    "Firewall": ("fw", "防火牆／路由器"),
    "Router": ("fw", "防火牆／路由器"),
    "Wireless AP": ("wl", "無線控制器"),
    "Wireless Controller": ("wl", "無線控制器"),
    "Server": ("srv", "HCI"),
    "HCI": ("srv", "HCI"),
    "Storage": ("st", "儲存"),
    "Load Balancer": ("lb", "負載平衡"),
}


def _infer_pm(p: dict) -> str:
    lm = (p.get("licensing_model") or "").lower()
    bill = (p.get("billing_model") or "").lower()
    eds = p.get("editions") or []
    statuses = {((e.get("price") or {}).get("status") or "") for e in eds}
    if "免費" in (p.get("licensing_model") or "") and "free" in statuses and len(statuses) == 1:
        return "免費"
    if "free" in bill and "subscription" not in bill and "perpetual" not in bill:
        return "免費"
    if "freemium" in bill and "subscription" not in bill:
        return "免費"
    if "混合" in lm or ("perpetual" in bill and "subscription" in bill):
        return "混合"
    if "用量" in lm or "consumption" in bill or "payg" in bill:
        return "用量"
    if "perpetual" in bill or "買斷" in lm or "永久" in lm:
        if "subscription" in bill or "訂閱" in lm:
            return "混合"
        return "買斷"
    if "免費" in (p.get("licensing_model") or "") and "free" in statuses:
        return "免費"
    return "訂閱"


def build_data() -> dict:
    with open(os.path.join(DASH, "software-data.json"), encoding="utf-8") as fh:
        sw_blob = json.load(fh)
    sw_meta = sw_blob.get("meta") or {}
    sw_products = sw_blob.get("products") or []
    verified = sw_meta.get("verified_on") or ""

    cat_counts: dict[str, int] = {}
    for p in sw_products:
        c = p.get("category") or ""
        cat_counts[c] = cat_counts.get(c, 0) + 1

    cats = [
        {"key": k, "zh": zh, "icon": ic, "count": cat_counts.get(k, 0)}
        for k, zh, ic in CAT_META
    ]

    sw_editions_list = []
    total_editions = 0
    for p in sorted(sw_products, key=lambda x: ((x.get("vendor") or "").lower(), (x.get("product") or "").lower())):
        eds_out = []
        ed_names = []
        for e in p.get("editions") or []:
            pr = e.get("price") or {}
            ed_names.append(e.get("name") or "")
            eds_out.append({
                "n": e.get("name") or "",
                "st": pr.get("status") or "quote",
                "amt": pr.get("amount"),
                "cur": pr.get("currency") or "",
                "unit": pr.get("unit") or "",
                "term": pr.get("term") or "",
                "txt": pr.get("text") or "",
            })
        total_editions += len(eds_out)

        nxt = p.get("next_event")
        nx_out = None
        if isinstance(nxt, dict) and nxt.get("date"):
            nx_out = {
                "d": nxt.get("date") or "",
                "k": nxt.get("kind") or "",
                "l": nxt.get("label") or "",
            }

        urls = p.get("licence_urls") or p.get("official_urls") or []
        url = urls[0] if urls else ""
        aliases = " ".join(p.get("aliases") or [])
        hay = " ".join([
            p.get("vendor") or "",
            p.get("product") or "",
            p.get("category") or "",
            aliases,
            " ".join(ed_names),
            p.get("licensing_metric") or "",
        ]).lower()

        sw_editions_list.append({
            "id": p.get("id") or "",
            "v": p.get("vendor") or "",
            "p": p.get("product") or "",
            "cat": p.get("category") or "",
            "catZh": CAT_ZH.get(p.get("category") or "", p.get("category") or ""),
            "dep": p.get("deployment") or "",
            "lm": p.get("licensing_model") or "",
            "metric": p.get("licensing_metric") or "",
            "bill": p.get("billing_model") or "",
            "pm": _infer_pm(p),
            "st": p.get("eol_status") or "",
            "sn": p.get("status_note") or "",
            "saas": bool(p.get("saas")),
            "ver": p.get("latest_version") or "",
            "url": url,
            "nx": nx_out,
            "hay": hay,
            "ed": eds_out,
        })

    hw_raw = []
    for fn in HW_FILES:
        fp = os.path.join(DASH, fn)
        if os.path.exists(fp):
            with open(fp, encoding="utf-8") as fh:
                data = json.load(fh)
                if isinstance(data, list):
                    hw_raw.extend(data)

    hw_list = []
    for i, m in enumerate(hw_raw):
        cat = m.get("category") or ""
        g, gz = HW_GROUP.get(cat, ("other", cat))
        ks = m.get("key_specs") or {}
        ks_vals = " ".join(str(v) for v in ks.values())
        hay = " ".join([
            m.get("vendor") or "",
            m.get("model") or "",
            m.get("tier") or "",
            cat,
            gz,
            str(m.get("port_count") or ""),
            ks_vals,
        ]).lower()
        hw_list.append({
            "id": f"hw-{i:03d}",
            "p": m.get("model") or "",
            "v": m.get("vendor") or "",
            "c": cat,
            "g": g,
            "gz": gz,
            "t": m.get("tier") or "",
            "pc": m.get("port_count") or "",
            "ff": m.get("form_factor") or "",
            "ks": ks,
            "lv": m.get("latest_version") or "",
            "eos": m.get("eos_date") or "",
            "eol": m.get("eol_date") or "",
            "st": m.get("status") or "",
            "ds": m.get("datasheet_url") or "",
            "vo": m.get("verified_on") or "",
            "hay": hay,
        })

    return {
        "meta": {
            "verified": verified,
            "swFamilies": len(sw_products),
            "swEditions": total_editions,
            "hwModels": len(hw_list),
            "cats": cats,
        },
        "sw": {"editions": sw_editions_list},
        "hw": hw_list,
    }


BACK_BAR_CSS = """
.back-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 14px;
  border-bottom:1px solid var(--rule);background:var(--paper-2);font-size:12px}
.back-bar a{display:inline-flex;align-items:center;gap:5px;font-weight:700;color:var(--teal);
  padding:3px 9px;border:1px solid var(--rule);border-radius:999px;background:var(--paper)}
.back-bar a:hover{border-color:var(--teal);text-decoration:none}
.back-bar .subnote{color:var(--ink-3);font-size:11px;font-family:var(--mono)}
.st-rng{color:var(--amber);border-color:var(--amber)}
.ed-calc-btn{
  display:inline-block;margin-top:4px;padding:2px 7px;font-size:10.5px;font-weight:600;
  border:1px solid var(--rule);border-radius:2px;background:var(--paper-2);color:var(--teal);
}
.ed-calc-btn[aria-expanded="true"]{background:var(--teal);color:#fff;border-color:var(--teal)}
.ed-res{margin-top:4px;font-size:11px;line-height:1.45;color:var(--ink-2)}
.ed-res .est{display:inline;font-family:var(--mono);font-weight:700;color:var(--ink);font-size:11.5px}
.ed-res .ren{display:block;font-size:10.5px;color:var(--ink-3);font-family:var(--mono)}
.ed-calc{
  grid-column:1 / -1;margin-top:7px;padding:9px 10px;border:1px solid var(--rule);
  border-radius:3px;background:var(--paper-2);display:none;
}
.ed-calc.open{display:block}
.ed-calc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:7px;align-items:end}
.ed-calc label{display:flex;flex-direction:column;gap:2px;font-size:10px;color:var(--ink-3)}
.ed-calc input,.ed-calc select{
  height:28px;border:1px solid var(--rule);border-radius:2px;background:var(--paper);
  color:var(--ink);font-family:var(--mono);font-size:11.5px;padding:0 6px;width:100%;
}
.ed-calc select{font-family:var(--sans)}
.ed-calc-foot{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:7px;
  padding-top:6px;border-top:1px dotted var(--rule);font-size:11px;flex-wrap:wrap}
.ed-calc-reset{font-size:10.5px;color:var(--ink-3);border:1px solid var(--rule);padding:2px 7px;border-radius:2px;background:var(--paper)}
"""

BACK_BAR_HTML = """<div class="back-bar">
  <a href="index.html">← 返回新聞中心</a>
  <span class="subnote">Sesame Dashboard · 每日 08:30 同步</span>
</div>
"""

TAB2_TOOLBAR_OLD = """        <div class="mini-inputs">
          <label>用戶／裝置 <input id="swU" type="number" inputmode="numeric" min="1" step="10" value="100"></label>
          <label>伺服器／節點 <input id="swS" type="number" inputmode="numeric" min="1" step="1" value="2"></label>
          <label>年期 <select class="sel" id="swY"><option value="1">1 年</option><option value="3" selected>3 年</option><option value="5">5 年</option></select></label>
        </div>"""

TAB2_TOOLBAR_NEW = """        <div class="mini-inputs">
          <label>用戶／端點 <input id="swU" type="number" inputmode="numeric" min="1" step="10" value="100"></label>
          <label>伺服器／節點 <input id="swS" type="number" inputmode="numeric" min="1" step="1" value="2"></label>
          <label>每台核心 <input id="swC" type="number" inputmode="numeric" min="1" step="2" value="16" style="width:50px"></label>
          <label>容量 TB <input id="swTB" type="number" inputmode="numeric" min="1" step="1" value="10" style="width:50px"></label>
          <label>首約 <select class="sel" id="swY"><option value="1">1 年</option><option value="3" selected>3 年</option><option value="5">5 年</option></select></label>
          <label>續約 <select class="sel" id="swRY"><option value="0">不計 (0年)</option><option value="1">1 年</option><option value="2">2 年</option><option value="3" selected>3 年</option><option value="5">5 年</option></select></label>
          <label>續約年加幅% <input id="swRInc" type="number" inputmode="decimal" min="0" max="50" step="1" value="5" style="width:48px"></label>
          <label>貨幣 <select class="sel" id="swCur"><option value="USD">USD</option><option value="HKD">HKD</option></select></label>
        </div>"""

TAB2_JS_OLD_START = "/* =================================================================\n   TAB 2 — 軟件授權計算\n   ================================================================= */"
TAB2_JS_OLD_END = "/* =================================================================\n   TAB 3 — 硬件\n   ================================================================= */"

TAB2_JS_NEW = """/* =================================================================
   TAB 2 — 軟件授權計算（含自訂計法／填銀碼／Range 區間／續約試算）
   ================================================================= */
S.swC = num(store.get('itc.sw.c',16),16,1,256);
S.swTB = num(store.get('itc.sw.tb',10),10,1,100000);
S.swRY = num(store.get('itc.sw.ry',3),3,0,10);
S.swRInc = num(store.get('itc.sw.rinc',5),5,0,50);
S.swCur = store.get('itc.sw.cur', S.cur || 'USD');
var SW_CUSTOM = store.get('itc.sw.custom', {});
if(!SW_CUSTOM || typeof SW_CUSTOM !== 'object') SW_CUSTOM = {};
var SW_CALC_OPEN = {};

var SW_METHODS = [
  {k:'user_yr', l:'按用戶／端點（年費）'},
  {k:'user_mo', l:'按用戶／端點（月費）'},
  {k:'srv_yr',  l:'按伺服器／節點（年費）'},
  {k:'core_yr', l:'按 CPU 核心（年費）'},
  {k:'tb_yr',   l:'按容量 TB（年費）'},
  {k:'flat_yr', l:'固定總價（年費）'},
  {k:'once_user', l:'買斷（按用戶／裝置）＋維護費'},
  {k:'once_srv',  l:'買斷（按伺服器）＋維護費'},
  {k:'once_core', l:'買斷（按 CPU 核心）＋維護費'}
];

function fmtSw(usd, dec){
  if(usd==null || !isFinite(usd)) return '—';
  var v = (S.swCur==='HKD') ? usd*S.fx : usd;
  var d = (dec===undefined)?0:dec;
  var p = (S.swCur==='HKD') ? 'HK$' : 'US$';
  return p + Number(v).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
}
function fmtSwRng(lo, hi, dec){
  if(lo==null) return '—';
  if(hi!=null && hi>lo) return fmtSw(lo,dec) + ' ~ ' + fmtSw(hi,dec);
  return fmtSw(lo,dec);
}

function parseEditionDefault(f, e){
  var txt = String(e.txt || '');
  var unit = String(e.unit || '');
  var term = String(e.term || '');
  var hay = (unit + ' ' + term + ' ' + txt + ' ' + (f.metric || '')).toLowerCase().replace(/／/g,'/');
  var minP = (e.amt != null) ? Number(e.amt) : null;
  var maxP = null;
  var isRange = false;
  var isRef = (e.st !== 'public' && e.st !== 'free');

  /* 從文字抽出價格或 Range（例：US$257–348、US$50–55、$19.60） */
  var mRng = txt.match(/(?:US\\$|\\$)\\s*([\\d,]+(?:\\.\\d+)?)\\s*[–\\-~至]\\s*(?:US\\$|\\$)?\\s*([\\d,]+(?:\\.\\d+)?)/i);
  if(mRng){
    var a = Number(mRng[1].replace(/,/g,''));
    var b = Number(mRng[2].replace(/,/g,''));
    if(isFinite(a) && isFinite(b) && b > a){
      minP = a; maxP = b; isRange = true;
    }
  } else if(minP == null){
    var mOne = txt.match(/(?:US\\$|\\$)\\s*([\\d,]+(?:\\.\\d+)?)/i);
    if(mOne){
      var v = Number(mOne[1].replace(/,/g,''));
      if(isFinite(v) && v > 0){ minP = v; }
    }
  }

  /* 若標示每 10 台／每 5 席，自動換算為單台／單席 */
  var mBatch = (unit + ' ' + txt).match(/(?:per|\\/|每)\\s*(10|5)\\s*(?:devices|席|users|台)/i);
  if(mBatch && minP != null){
    var div = Number(mBatch[1]);
    if(div > 1){
      minP = Number((minP / div).toFixed(2));
      if(maxP != null) maxP = Number((maxP / div).toFixed(2));
    }
  }

  /* 推斷計費模式 */
  var method = 'user_yr';
  var isOnce = (f.pm === '買斷' || /one-?time|perpetual|永久|買斷/i.test(hay));
  if(/core|核/.test(hay)){
    method = isOnce ? 'once_core' : 'core_yr';
  } else if(/\\btb\\b|betb|fetb|per\\s*tb|\\/.*tb/.test(hay)){
    method = 'tb_yr';
  } else if(/server|node|host|socket|伺服器|節點/.test(hay) && !/user|device|workstation|endpoint|用戶|裝置/.test(hay)){
    method = isOnce ? 'once_srv' : 'srv_yr';
  } else if(/(?:user|seat|mailbox|device|workstation|endpoint|machine|用戶|席|信箱|裝置|端點).*\\/(?:month|mo|月)|\\/(?:user|device|seat)\\/month/.test(hay)){
    method = 'user_mo';
  } else if(isOnce || f.cat==='OS - Client' || f.cat==='Office & Productivity'){
    if(/subscription|訂閱|annual|\\/year|\\/年|365/.test(hay)) method = 'user_yr';
    else method = 'once_user';
  } else if(/12 個月合約|flat|cluster|platform/i.test(hay) && minP && minP >= 5000){
    method = 'flat_yr';
  } else if(f.pm === '訂閱'){
    method = 'user_yr';
  }

  return {
    method: method,
    min: minP,
    max: maxP,
    sa: 20,
    isRange: isRange,
    isRef: isRef,
    isFree: (e.st === 'free'),
    custom: false
  };
}

function getEditionCfg(f, e, idx){
  var def = parseEditionDefault(f, e);
  var key = f.id + '::' + idx;
  var ov = SW_CUSTOM[key];
  if(ov){
    var minV = (ov.min !== '' && ov.min !== null && ov.min !== undefined) ? Number(ov.min) : null;
    var maxV = (ov.max !== '' && ov.max !== null && ov.max !== undefined) ? Number(ov.max) : null;
    return {
      method: ov.method || def.method,
      min: (minV !== null && isFinite(minV)) ? minV : null,
      max: (maxV !== null && isFinite(maxV) && maxV > (minV||0)) ? maxV : null,
      sa: (ov.sa !== undefined && isFinite(Number(ov.sa))) ? Number(ov.sa) : 20,
      isRange: (minV !== null && maxV !== null && maxV > minV),
      isRef: false,
      isFree: false,
      custom: true,
      cur: ov.cur || S.swCur
    };
  }
  def.cur = 'USD';
  return def;
}

function calcEditionCost(cfg){
  var U = Math.max(1, S.swU), SV = Math.max(1, S.swS), C = Math.max(1, S.swC), TB = Math.max(1, S.swTB);
  var Y = Math.max(1, S.swY), RY = Math.max(0, S.swRY), r = Math.max(0, S.swRInc) / 100;
  if(cfg.isFree && !cfg.custom){
    return {hasVal:true, free:true, initLo:0, initHi:0, renLo:0, renHi:0, totLo:0, totHi:0, label:'免費授權'};
  }
  if(cfg.min == null || !isFinite(cfg.min)){
    return {hasVal:false, label:'未有單價 · 可按下方「🧮 計數機」填報價'};
  }
  /* 若自訂貨幣為 HKD，內部統一轉為 USD 再交給 fmtSw 顯示 */
  var divFx = (cfg.custom && cfg.cur === 'HKD') ? S.fx : 1;
  var pLo = cfg.min / divFx;
  var pHi = (cfg.max != null && cfg.max > cfg.min) ? (cfg.max / divFx) : pLo;

  var qty = U, unitLbl = U + ' 用戶／端點';
  var m = cfg.method;
  if(m==='user_mo'){ qty = U*12; unitLbl = U + ' 用戶 × 12 月'; }
  else if(m==='srv_yr' || m==='once_srv'){ qty = SV; unitLbl = SV + ' 台伺服器'; }
  else if(m==='core_yr' || m==='once_core'){ qty = SV*C; unitLbl = SV + ' 台 × ' + C + ' 核'; }
  else if(m==='tb_yr'){ qty = TB; unitLbl = TB + ' TB'; }
  else if(m==='flat_yr'){ qty = 1; unitLbl = '固定總價'; }

  var isOnce = (m==='once_user' || m==='once_srv' || m==='once_core');
  var initLo, initHi, renLo = 0, renHi = 0;

  if(isOnce){
    initLo = pLo * qty;
    initHi = pHi * qty;
    var saRate = Math.max(0, cfg.sa) / 100;
    if(RY > 0 && saRate > 0){
      var saMult = 0;
      for(var k=0; k<RY; k++) saMult += Math.pow(1+r, k);
      renLo = initLo * saRate * saMult;
      renHi = initHi * saRate * saMult;
    }
  } else {
    var annLo = pLo * qty;
    var annHi = pHi * qty;
    initLo = annLo * Y;
    initHi = annHi * Y;
    if(RY > 0){
      var renMult = 0;
      for(var j=1; j<=RY; j++) renMult += Math.pow(1+r, j);
      renLo = annLo * renMult;
      renHi = annHi * renMult;
    }
  }
  return {
    hasVal: true,
    free: false,
    isOnce: isOnce,
    initLo: initLo, initHi: initHi,
    renLo: renLo, renHi: renHi,
    totLo: initLo + renLo, totHi: initHi + renHi,
    label: unitLbl + (isOnce ? '（買斷＋' + cfg.sa + '% 年維護）' : '（年費計）')
  };
}

function swMatches(f){
  if(S.swCat && f.cat!==S.swCat) return false;
  if(S.swModel && f.pm!==S.swModel) return false;
  if(S.swQ){
    var q = S.swQ.toLowerCase().split(/\\s+/).filter(Boolean);
    for(var i=0;i<q.length;i++){ if(f.hay.indexOf(q[i])<0) return false; }
  }
  return true;
}
function swFiltered(){ return SWED.filter(swMatches); }

function badgeCls(st){
  if(st==='正常'||st==='SaaS持續更新') return 'active';
  if(st==='90日內到期') return 'eos';
  if(st==='未公開') return 'eol';
  return '';
}
function priceStamp(st, cfg){
  if(cfg && cfg.custom){
    return '<span class="stamp st-pub">' + (cfg.isRange ? '自訂 Range' : '自訂報價') + '</span>';
  }
  if(cfg && cfg.isRange && st !== 'public'){
    return '<span class="stamp st-rng">參考 Range</span>';
  }
  var m = {public:['st-pub','公開價'],partial:['st-part','部分公開'],quote:['st-quote','需報價'],free:['st-free','免費'],na:['','—']};
  var x = m[st]||['','—'];
  return '<span class="stamp '+x[0]+'">'+x[1]+'</span>';
}

function edResultHtml(f, e, idx){
  var cfg = getEditionCfg(f, e, idx);
  var res = calcEditionCost(cfg);
  var key = f.id + '::' + idx;
  var isOpen = !!SW_CALC_OPEN[key];
  var html = priceStamp(e.st, cfg);
  if(res.hasVal){
    if(res.free){
      html += '<div class="ed-res"><span class="est">免費</span><span class="ren">開源／隨硬件附帶</span></div>';
    } else {
      var refNote = (!cfg.custom && cfg.isRef) ? '（參考價非官方）' : '';
      var totTxt = fmtSwRng(res.totLo, res.totHi);
      var initTxt = fmtSwRng(res.initLo, res.initHi);
      var renTxt = fmtSwRng(res.renLo, res.renHi);
      var totYrs = S.swY + S.swRY;
      var eqLo = res.totLo / Math.max(1,totYrs) / Math.max(1,S.swU) / 12;
      var eqHi = res.totHi / Math.max(1,totYrs) / Math.max(1,S.swU) / 12;
      html += '<div class="ed-res">' +
        '<span class="est">合計 ≈ ' + totTxt + '</span>' +
        '<span class="ren">首約 ' + S.swY + '年 ' + initTxt +
        (S.swRY > 0 ? ' ＋ 續約 ' + S.swRY + '年(+' + S.swRInc + '%) ' + renTxt : '') +
        ' · 約 ' + fmtSwRng(eqLo, eqHi, 1) + '/人/月' + esc(refNote) + '</span>' +
      '</div>';
    }
  } else {
    html += '<div class="ed-res"><span class="ren">未公開牌價 · 點計數機自訂試算</span></div>';
  }
  html += '<button type="button" class="ed-calc-btn" data-calctog="' + esc(key) + '" aria-expanded="' + isOpen + '">🧮 ' + (cfg.custom ? '編輯報價' : '計數機') + '</button>';
  return html;
}

function edCalcPanelHtml(f, e, idx){
  var key = f.id + '::' + idx;
  var cfg = getEditionCfg(f, e, idx);
  var isOpen = !!SW_CALC_OPEN[key];
  var isOnce = (cfg.method==='once_user' || cfg.method==='once_srv' || cfg.method==='once_core');
  var opts = SW_METHODS.map(function(m){
    return '<option value="'+m.k+'"'+(cfg.method===m.k?' selected':'')+'>'+esc(m.l)+'</option>';
  }).join('');
  var res = calcEditionCost(cfg);
  var summary = res.hasVal && !res.free
    ? '<b>試算結果：</b>首約 ' + S.swY + ' 年 ' + fmtSwRng(res.initLo, res.initHi) +
      (S.swRY > 0 ? ' ＋ 續約 ' + S.swRY + ' 年 ' + fmtSwRng(res.renLo, res.renHi) : '') +
      ' ＝ <b>' + fmtSwRng(res.totLo, res.totHi) + '</b>'
    : '請輸入單價（如有高低區間可同時填最高價作 Range）。';

  return '<div class="ed-calc'+(isOpen?' open':'')+'" data-calckey="'+esc(key)+'">'+
    '<div class="ed-calc-grid">'+
      '<label>計算方法（計費單位）<select data-cfield="method">'+opts+'</select></label>'+
      '<label>單價 / 下限<input type="number" inputmode="decimal" min="0" step="any" data-cfield="min" placeholder="填銀碼" value="'+(cfg.min!=null?cfg.min:'')+'"></label>'+
      '<label>最高價（選填 Range）<input type="number" inputmode="decimal" min="0" step="any" data-cfield="max" placeholder="選填上限" value="'+(cfg.max!=null?cfg.max:'')+'"></label>'+
      '<label>報價貨幣<select data-cfield="cur"><option value="USD"'+((cfg.cur||'USD')==='USD'?' selected':'')+'>USD</option><option value="HKD"'+(cfg.cur==='HKD'?' selected':'')+'>HKD</option></select></label>'+
      (isOnce ? '<label>年維護費 SA %<input type="number" inputmode="decimal" min="0" max="100" step="1" data-cfield="sa" value="'+cfg.sa+'"></label>' : '')+
    '</div>'+
    '<div class="ed-calc-foot">'+
      '<span data-csum>'+summary+'</span>'+
      (cfg.custom ? '<button type="button" class="ed-calc-reset" data-calcreset="'+esc(key)+'">重設回預設</button>' : '')+
    '</div>'+
  '</div>';
}

function swCard(f){
  var pinned = S.swPin.indexOf(f.id)>=0;
  var edCount = f.ed.length;
  var pub = f.ed.filter(function(e){return e.st==='public';}).length;
  var ed = f.ed.map(function(e, idx){
    return '<div class="ed">'+
      '<div class="en">'+esc(e.n)+'</div>'+
      '<div class="er">'+edResultHtml(f, e, idx)+'</div>'+
      '<div class="et">'+esc(e.txt||'')+'</div>'+
      edCalcPanelHtml(f, e, idx)+
    '</div>';
  }).join('');
  var nx = f.nx ? '<dt>下一個事件</dt><dd><b>'+esc(f.nx.d)+'</b> · '+esc(f.nx.l)+'</dd>' : '';
  return '<article class="card'+(pinned?' pinned':'')+'" data-id="'+f.id+'">'+
    '<div class="card-h">'+
      '<button type="button" class="hbtn" data-t="'+f.id+'" aria-expanded="false">'+
        '<span class="grow">'+
          '<span class="ven" style="display:inline-flex;align-items:center;gap:5px">'+(window.sesameLogoPair?window.sesameLogoPair(f.v,f.p,''):'')+'<span>'+esc(f.v)+'</span></span>'+
          '<span class="nm">'+esc(f.p)+'</span>'+
          '<span class="meta">'+
            '<span class="chip cat">'+esc(f.catZh)+'</span>'+
            '<span class="badge '+badgeCls(f.st)+'">'+esc(f.st)+'</span>'+
            '<span class="chip">'+edCount+' 版本 · '+pub+' 個公開價</span>'+
          '</span>'+
        '</span>'+
        '<span class="chev">▸</span>'+
      '</button>'+
      '<button type="button" class="pin" data-pin="'+f.id+'" aria-pressed="'+pinned+'" aria-label="釘選 '+esc(f.p)+'">📌</button>'+
    '</div>'+
    '<div class="card-b">'+
      '<dl class="kv">'+
        '<dt>授權模式</dt><dd>'+esc(f.bill||'—')+'</dd>'+
        '<dt>計量單位</dt><dd>'+esc(f.metric||'—')+'</dd>'+
        '<dt>部署</dt><dd>'+esc(f.dep||'—')+'</dd>'+
        '<dt>最新版本</dt><dd>'+esc(f.ver||'—')+'</dd>'+
        nx+
        '<dt>狀態說明</dt><dd>'+esc(f.sn||f.st)+'</dd>'+
      '</dl>'+
      '<div style="margin-top:8px;font-size:10px;letter-spacing:.1em;color:var(--ink-3);font-family:var(--mono)">EDITIONS · 版本與授權試算（可點「🧮 計數機」填報價／Range／續約）</div>'+
      ed+
      (f.url?'<div style="margin-top:7px"><a href="'+esc(f.url)+'" style="font-size:11px">官方頁面 ↗</a></div>':'')+
    '</div>'+
  '</article>';
}

function renderSw(){
  var cats = [{k:'',zh:'全部 '+META.cats.length+' 類'}].concat(META.cats.map(function(c){return {k:c.key,zh:c.zh};}));
  $('#swCat').innerHTML = cats.map(function(c){
    return '<button type="button" data-scat="'+esc(c.k)+'" aria-pressed="'+(S.swCat===c.k)+'">'+esc(c.zh)+'</button>';
  }).join('');
  $('#swModel').innerHTML = ['','買斷','訂閱','混合','免費','用量'].map(function(m){
    return '<button type="button" data-smodel="'+esc(m)+'" aria-pressed="'+(S.swModel===m)+'">'+(m?'授權 · '+m:'授權 · 全部')+'</button>';
  }).join('');
  if($('#swq').value !== S.swQ) $('#swq').value = S.swQ;
  setVal('#swU', S.swU); setVal('#swS', S.swS); setVal('#swC', S.swC);
  setVal('#swTB', S.swTB); setVal('#swY', String(S.swY));
  setVal('#swRY', String(S.swRY)); setVal('#swRInc', S.swRInc);
  setVal('#swCur', S.swCur);

  var list = swFiltered();
  $('#swTotal').textContent = list.length;
  $('#swCount').textContent = META.swFamilies + ' 家族 / ' + META.swEditions + ' 版本';
  var shown = list.slice(0, S.swLimit);
  $('#swShown').textContent = shown.length;

  var openMap = {};
  $$('#swList .card.open').forEach(function(c){ openMap[c.getAttribute('data-id')] = true; });
  $('#swList').innerHTML = shown.map(swCard).join('') || '<div class="empty">沒有符合條件的產品，試下清走篩選。</div>';
  Object.keys(openMap).forEach(function(id){
    var card = $('#swList .card[data-id="'+id+'"]');
    if(card){
      card.classList.add('open');
      var hb = card.querySelector('.hbtn');
      if(hb) hb.setAttribute('aria-expanded','true');
    }
  });

  $('#swMore').style.display = list.length > S.swLimit ? '' : 'none';
  $('#swMore').textContent = '顯示更多（尚有 '+(list.length-S.swLimit)+' 個）';
  renderSwCmp();
  renderTray();
}

function swById(id){ for(var i=0;i<SWED.length;i++){ if(SWED[i].id===id) return SWED[i]; } return null; }

function renderSwCmp(){
  var box = $('#swCmp');
  if(!S.swPin.length){ box.hidden = true; box.innerHTML = ''; return; }
  box.hidden = false;
  var fs = S.swPin.map(swById).filter(Boolean);
  var head = '<tr><th>項目</th>' + fs.map(function(f){
    return '<th><b style="font-size:11.5px;color:var(--ink);font-family:var(--sans);text-transform:none;letter-spacing:0">'+esc(f.p)+'</b>'+
      ' <button type="button" class="del" data-pin="'+f.id+'" aria-label="移除">×</button></th>';
  }).join('') + '</tr>';
  function row(label, fn){
    return '<tr><th>'+label+'</th>'+fs.map(function(f){ return '<td>'+fn(f)+'</td>'; }).join('')+'</tr>';
  }
  var body =
    row('廠牌', function(f){ return esc(f.v); })+
    row('類別', function(f){ return esc(f.catZh); })+
    row('授權模式', function(f){ return esc(f.pm); })+
    row('計量', function(f){ return esc(f.metric||'—'); })+
    row('生命週期', function(f){ return '<span class="badge '+badgeCls(f.st)+'">'+esc(f.st)+'</span>'; })+
    row('最新版本', function(f){ return esc(f.ver||'—'); })+
    row('版本／公開價', function(f){
      var pub = f.ed.filter(function(e){return e.st==='public';}).length;
      return f.ed.length+' 個版本 · '+pub+' 公開價';
    })+
    row('首約＋續約試算', function(f){
      var best = null, bestEd = null, bestCfg = null;
      for(var i=0; i<f.ed.length; i++){
        var cfg = getEditionCfg(f, f.ed[i], i);
        var res = calcEditionCost(cfg);
        if(res.hasVal && !res.free){
          if(!best || cfg.custom || res.totLo < best.totLo){
            best = res; bestEd = f.ed[i]; bestCfg = cfg;
            if(cfg.custom) break;
          }
        }
      }
      if(!best) return '<span class="stamp st-quote">需填報價</span>';
      return '<b>'+fmtSwRng(best.totLo, best.totHi)+'</b><span style="display:block;font-size:10px;color:var(--ink-3)">'+esc(bestEd.n)+(bestCfg.isRef && !bestCfg.custom ? '（參考價）' : '')+'</span>';
    })+
    row('官方', function(f){ return f.url?'<a href="'+esc(f.url)+'" style="font-size:11px">連結 ↗</a>':'—'; });
  box.innerHTML = '<div class="sheet">'+
    '<div class="cmp-head"><h3>並列比較（'+fs.length+'／3）</h3><span class="note">釘選最多 3 個家族 · 含首約 '+S.swY+' 年＋續約 '+S.swRY+' 年 · <span class="cmp-hint">左右滑動看全部</span></span></div>'+
    '<div class="cmp-scroll"><table><thead>'+head+'</thead><tbody>'+body+'</tbody></table></div>'+
  '</div>';
}

document.addEventListener('click', function(ev){
  var tog = ev.target.closest('[data-calctog]');
  if(tog){
    var key = tog.getAttribute('data-calctog');
    SW_CALC_OPEN[key] = !SW_CALC_OPEN[key];
    var edBox = tog.closest('.ed');
    var panel = edBox ? edBox.querySelector('.ed-calc') : null;
    if(panel) panel.classList.toggle('open', !!SW_CALC_OPEN[key]);
    tog.setAttribute('aria-expanded', String(!!SW_CALC_OPEN[key]));
    return;
  }
  var rst = ev.target.closest('[data-calcreset]');
  if(rst){
    var rkey = rst.getAttribute('data-calcreset');
    delete SW_CUSTOM[rkey];
    store.set('itc.sw.custom', SW_CUSTOM);
    renderSw();
    return;
  }
});

function handleCustomEdit(ev){
  var calc = ev.target.closest ? ev.target.closest('.ed-calc') : null;
  if(!calc) return;
  var key = calc.getAttribute('data-calckey');
  if(!key) return;
  var parts = key.split('::');
  var f = swById(parts[0]);
  var idx = Number(parts[1]);
  if(!f || !f.ed[idx]) return;
  var curCfg = getEditionCfg(f, f.ed[idx], idx);
  var ov = SW_CUSTOM[key] ? Object.assign({}, SW_CUSTOM[key]) : {
    method: curCfg.method,
    min: curCfg.min != null ? curCfg.min : '',
    max: curCfg.max != null ? curCfg.max : '',
    sa: curCfg.sa,
    cur: curCfg.cur || S.swCur
  };
  var field = ev.target.getAttribute('data-cfield');
  if(!field) return;
  ov[field] = ev.target.value;
  SW_CUSTOM[key] = ov;
  store.set('itc.sw.custom', SW_CUSTOM);

  var newCfg = getEditionCfg(f, f.ed[idx], idx);
  var res = calcEditionCost(newCfg);
  var edBox = calc.closest('.ed');
  if(edBox){
    var er = edBox.querySelector('.er');
    if(er) er.innerHTML = edResultHtml(f, f.ed[idx], idx);
  }
  var sumEl = calc.querySelector('[data-csum]');
  if(sumEl){
    sumEl.innerHTML = res.hasVal && !res.free
      ? '<b>試算結果：</b>首約 ' + S.swY + ' 年 ' + fmtSwRng(res.initLo, res.initHi) +
        (S.swRY > 0 ? ' ＋ 續約 ' + S.swRY + ' 年 ' + fmtSwRng(res.renLo, res.renHi) : '') +
        ' ＝ <b>' + fmtSwRng(res.totLo, res.totHi) + '</b>'
      : '請輸入單價（如有高低區間可同時填最高價作 Range）。';
  }
  renderSwCmp();
}
document.addEventListener('input', handleCustomEdit);
document.addEventListener('change', handleCustomEdit);
document.addEventListener('input', function(ev){
  var id = ev.target.id;
  if(id==='swC' || id==='swTB' || id==='swRInc'){
    if(id==='swC'){ S.swC = num(ev.target.value,16,1,256); store.set('itc.sw.c',S.swC); }
    if(id==='swTB'){ S.swTB = num(ev.target.value,10,1,100000); store.set('itc.sw.tb',S.swTB); }
    if(id==='swRInc'){ S.swRInc = num(ev.target.value,5,0,50); store.set('itc.sw.rinc',S.swRInc); }
    clearTimeout(window.__se); window.__se = setTimeout(renderSw,160);
  }
});
document.addEventListener('change', function(ev){
  var id = ev.target.id;
  if(id==='swY'){ S.swY = num(ev.target.value,3,1,10); store.set('itc.sw.y',S.swY); renderSw(); }
  if(id==='swRY'){ S.swRY = num(ev.target.value,3,0,10); store.set('itc.sw.ry',S.swRY); renderSw(); }
  if(id==='swCur'){ S.swCur = ev.target.value; store.set('itc.sw.cur',S.swCur); renderSw(); }
});
"""


def build_calculator() -> dict:
    if not os.path.exists(TEMPLATE_PATH):
        raise SystemExit(f"缺少範本：{TEMPLATE_PATH}")

    with open(TEMPLATE_PATH, encoding="utf-8") as fh:
        html = fh.read()

    data = build_data()
    meta = data["meta"]
    verified = meta["verified"] or "最新"

    # 1. 加入返回新聞中心導覽列及計數機增強樣式 + Sesame Logo & 廠商 Logo
    html = html.replace("</style>", BACK_BAR_CSS + LOGO_CSS + "</style>", 1)
    html = html.replace('<header class="top">\n', '<header class="top">\n' + BACK_BAR_HTML, 1)
    html = html.replace(
        '<div class="top-in">\n    <div>\n      <span class="kicker">Procurement Ledger · 香港 IT 採購</span>\n      <h1>IT 選型與授權計數機</h1>\n    </div>',
        '<div class="top-in">\n    <div style="display:flex;align-items:center;gap:11px">\n      <div style="flex:0 0 auto" aria-hidden="true">' + SESAME_CALC_SVG + '</div>\n      <div>\n        <span class="kicker">Procurement Ledger · 香港 IT 採購</span>\n        <h1>IT 選型與授權計數機</h1>\n      </div>\n    </div>',
        1,
    )
    logos_rel, logos_hash = logos_asset()
    logos_url = f'{logos_rel}?v={logos_hash}'
    # 2027-01-02 效能優化：logo JS 共用 publish/assets/logos.js（外部 defer）；唔再逐頁內嵌
    html = html.replace('</head>', f'<script src="{logos_url}" defer></script>\n</head>', 1)
    html = html.replace('<body>', '<body>\n' + publish_assets.BOOT_BAR_HTML, 1)

    # 1b. 升級 Tab 2 軟件授權工具列與計算機（支援自訂計法、填銀碼、Range 與續約試算）
    if TAB2_TOOLBAR_OLD in html:
        html = html.replace(TAB2_TOOLBAR_OLD, TAB2_TOOLBAR_NEW, 1)
    i0 = html.find(TAB2_JS_OLD_START)
    i1 = html.find(TAB2_JS_OLD_END)
    if i0 >= 0 and i1 > i0:
        html = html[:i0] + TAB2_JS_NEW + "\n" + html[i1:]

    # 2. 更新頁面上的日期與數量標示
    html = html.replace(
        '<div class="stamp-verified">已核價<br>2026-12-05</div>',
        f'<div class="stamp-verified">已核價<br>{verified}</div>',
    )
    html = html.replace(
        'dashboard/software-data.json（verified_on 2026-12-05）',
        f'dashboard/software-data.json（verified_on {verified}）',
    )
    html = html.replace(
        'dashboard/software-data.json（117 家族／528 版本，verified_on 2026-12-05）',
        f'dashboard/software-data.json（{meta["swFamilies"]} 家族／{meta["swEditions"]} 版本，verified_on {verified}）',
    )
    html = html.replace(
        '440 款型號取自 dashboard/data-switches／fw-router／wireless／server-hci／storage／lb.json（verified_on 2026-12-05）',
        f'{meta["hwModels"]} 款型號取自 dashboard/data-switches／fw-router／wireless／server-hci／storage／lb.json（verified_on {verified}）',
    )

    # 3. 網頁版移除 App 專用 prompt: CTA（避免瀏覽器點選無效）
    html = html.replace(
        '      <a class="cta" href="prompt:請幫我跟進我在「IT 選型與授權計數機」標記的方案"><span style="display:inline">跟進已標記方案</span><span>→</span></a>\n',
        '',
    )
    html = html.replace(
        "    '<a class=\"cta\" href=\"prompt:請幫我跟進我在「IT 選型與授權計數機」標記的方案\"><span>跟進已標記方案</span><span>→</span></a>'+\n",
        '',
    )

    # 4. 2027-01-02 效能優化：資料拆去 publish/data/calc.json（?v=<sha256_8>），
    #    #app-data 留空，app 碼包成 window.__CALC_BOOT__，等 JSON 同 logos.js 到齊才啟動。
    data_text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    data_dir = os.path.join(HERE, "data")
    os.makedirs(data_dir, exist_ok=True)
    data_bytes = data_text.encode("utf-8")
    with open(os.path.join(data_dir, "calc.json"), "wb") as fh:
        fh.write(data_bytes)
    calc_hash = publish_assets.sha8(data_bytes)
    calc_url = f"data/calc.json?v={calc_hash}"

    pattern = r'(<script type="application/json" id="app-data">).*?(</script>)'
    if not re.search(pattern, html, re.S):
        raise SystemExit("範本中找不到 #app-data script 標籤")
    html = re.sub(pattern, lambda m: m.group(1) + m.group(2), html, count=1, flags=re.S)

    m = re.search(r'<script type="application/json" id="app-data">\s*</script>\s*<script>(.*?)</script>\s*</body>', html, re.S)
    if not m:
        raise SystemExit("範本中找不到 app script（#app-data 之後）")
    app_code = m.group(1)
    app_min = publish_assets.minify_js_safe(app_code, "calc-app")
    loader_js = string.Template(CALC_LOADER_JS).substitute(data_url=calc_url)
    wrapped = ("<script>window.__CALC_BOOT__ = function(){\n" + app_min + "\n};\n</script>\n"
               "<script>" + loader_js + "</script>\n</body>")
    html = html[:m.start()] + '<script type="application/json" id="app-data"></script>\n' + wrapped + html[m.end():]

    # 5. 共用 CSS 最後過一次安全壓縮（只刪註釋與多餘空白）
    sm = re.search(r'<style>(.*?)</style>', html, re.S)
    if sm:
        css_min = publish_assets.minify_css(sm.group(1) + "\n" + publish_assets.BOOT_CSS)
        html = html[:sm.start(1)] + css_min + html[sm.end(1):]

    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        fh.write(html)

    return meta


if __name__ == "__main__":
    info = build_calculator()
    print(f"已產生 {OUT_PATH}（{info['swFamilies']} 軟件家族 / {info['swEditions']} Editions / {info['hwModels']} 硬件 / verified {info['verified']}）")
