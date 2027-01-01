#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sesame Dashboard publish-layer helpers (2027-01-02 performance upgrade).

Shared by publish/build_hub.py, publish/build_calculator.py and publish/sync.py:

* content hashes (sha256 first 8 hex) for ?v=<hash> cache-busting URLs
* safe pure-Python CSS minifier (comments + whitespace only, strings/url() kept)
* safe pure-Python JS minifier (comments + indentation/whitespace only, strings /
  regex literals / newlines kept so ASI is untouched); every minified script is
  syntax-checked with dukpy and falls back to the original text if anything
  looks off.
* search-worker.js source (hub Web Worker search index)
* service-worker sw.js source (network-first HTML, cache-first versioned assets)
* shared boot loader + service-worker registration snippets for the 4 pages.
"""
__version__ = "1.0.0"

import hashlib
import re

# ---------------------------------------------------------------------------
# hashes
# ---------------------------------------------------------------------------


def sha8(data):
    """First 8 hex chars of sha256 for a str or bytes payload."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()[:8]


# ---------------------------------------------------------------------------
# CSS minifier (conservative: only strips comments + whitespace)
# ---------------------------------------------------------------------------

_CSS_NO_SPACE_AFTER = "{};,>:"


def minify_css(css):
    out = []
    i = 0
    n = len(css)
    pending_space = False
    while i < n:
        c = css[i]
        if c == "/" and i + 1 < n and css[i + 1] == "*":
            j = css.find("*/", i + 2)
            i = (j + 2) if j >= 0 else n
            pending_space = True
            continue
        if c in " \t\r\n\f":
            pending_space = True
            i += 1
            continue
        if c in ('"', "'"):
            j = i + 1
            while j < n:
                if css[j] == "\\":
                    j += 2
                    continue
                if css[j] == c:
                    j += 1
                    break
                j += 1
            tok = css[i:j]
            if pending_space and out and out[-1] and out[-1][-1] not in _CSS_NO_SPACE_AFTER and c != ":":
                out.append(" ")
            pending_space = False
            out.append(tok)
            i = j
            continue
        if c == "\\" and i + 1 < n:
            if pending_space and out and out[-1] and out[-1][-1] not in _CSS_NO_SPACE_AFTER and c != ":":
                out.append(" ")
            pending_space = False
            out.append(css[i:i + 2])
            i += 2
            continue
        if (c == "u" or c == "U") and css[i:i + 4].lower() == "url(":
            j = i + 4
            depth = 1
            while j < n and depth > 0:
                ch = css[j]
                if ch in ('"', "'"):
                    q = ch
                    j += 1
                    while j < n:
                        if css[j] == "\\":
                            j += 2
                            continue
                        if css[j] == q:
                            j += 1
                            break
                        j += 1
                    continue
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                j += 1
            if pending_space and out and out[-1] and out[-1][-1] not in _CSS_NO_SPACE_AFTER:
                out.append(" ")
            pending_space = False
            out.append(css[i:j])
            i = j
            continue
        if pending_space:
            prev = out[-1][-1] if (out and out[-1]) else ""
            if prev and prev not in _CSS_NO_SPACE_AFTER and c != ":":
                out.append(" ")
            pending_space = False
        out.append(c)
        i += 1
    return "".join(out)


# ---------------------------------------------------------------------------
# JS minifier (conservative line/whitespace/comment trimmer)
# ---------------------------------------------------------------------------

_JS_REGEX_PREV_CHARS = "(,=:[!&|?{};+-*%<>~^"
_JS_REGEX_KEYWORDS = {
    "return", "typeof", "instanceof", "in", "of", "new", "delete", "void",
    "throw", "case", "do", "else", "yield", "await",
}


def minify_js(src):
    """Strip comments, indentation and redundant whitespace; keep every
    statement newline (ASI) and copy string/regex literals verbatim."""
    out = []
    last_char = ""       # last emitted significant character
    last_word = ""       # last emitted identifier/keyword token
    pending_newlines = 0
    pending_space = False
    i = 0
    n = len(src)
    started = False

    def emit(tok, kind):
        nonlocal last_char, last_word, pending_newlines, pending_space, started
        if not tok:
            return
        if pending_newlines > 0:
            if started:
                # keep statement newlines: ASI safety costs almost nothing
                out.append("\n")
            pending_newlines = 0
            pending_space = False
        elif pending_space:
            if started and need_space(last_char, tok[0]):
                out.append(" ")
            pending_space = False
        out.append(tok)
        started = True
        if kind == "ident":
            last_word = tok
        else:
            last_word = ""
        last_char = tok[-1]

    while i < n:
        c = src[i]
        if c == "\n":
            pending_newlines += 1
            i += 1
            continue
        if c in " \t\r\f":
            pending_space = True
            i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            j = src.find("\n", i + 2)
            i = n if j < 0 else j
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2)
            if j < 0:
                break
            if "\n" in src[i:j]:
                pending_newlines += 1
            else:
                pending_space = True
            i = j + 2
            continue
        if c == "/" and regex_allowed(last_char, last_word, started):
            # regex literal
            j = i + 1
            in_cls = False
            while j < n:
                ch = src[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch == "[":
                    in_cls = True
                elif ch == "]":
                    in_cls = False
                elif ch == "/" and not in_cls:
                    j += 1
                    break
                elif ch == "\n":
                    break
                j += 1
            while j < n and (src[j].isalpha()):
                j += 1
            tok = src[i:j]
            emit(tok, "regex")
            i = j
            continue
        if c in ('"', "'"):
            j = i + 1
            while j < n:
                ch = src[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch == c:
                    j += 1
                    break
                if ch == "\n":
                    break
                j += 1
            tok = src[i:j]
            emit(tok, "string")
            i = j
            continue
        if c.isalnum() or c in "_$" or ord(c) > 127:
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] in "_$" or ord(src[j]) > 127):
                j += 1
            tok = src[i:j]
            emit(tok, "ident")
            i = j
            continue
        # punctuation / operator char
        emit(c, "punct")
        i += 1
    return "".join(out).strip()


def need_space(prev, nxt):
    if not prev or not nxt:
        return False
    w = lambda ch: ch.isalnum() or ch in "_$" or ord(ch) > 127
    if w(prev) and w(nxt):
        return True
    if prev == nxt and prev in "+-":
        return True
    if prev == "/" and nxt in "/*":
        return True
    return False


def regex_allowed(last_char, last_word, started):
    if not started:
        return True
    if last_word in _JS_REGEX_KEYWORDS:
        return True
    if not last_char:
        return True
    return last_char in _JS_REGEX_PREV_CHARS


_DUKPY = None


def _js_syntax_ok(src):
    global _DUKPY
    try:
        if _DUKPY is None:
            import dukpy
            _DUKPY = dukpy
        interp = _DUKPY.JSInterpreter()
        interp.evaljs("(function(){\n" + src + "\n});\n0")
        return True
    except Exception:  # noqa: BLE001
        return False


def minify_js_safe(src, label=""):
    """Minify JS and verify the result parses; fall back to src on any doubt."""
    if not src or len(src) < 200:
        return src
    try:
        mini = minify_js(src)
    except Exception as exc:  # noqa: BLE001
        print("[minify_js] %s: minify failed (%s) — using original" % (label, exc))
        return src
    if len(mini) >= len(src):
        return src
    if _js_syntax_ok(mini) and _js_syntax_ok(src):
        return mini
    print("[minify_js] %s: syntax check failed on minified output — using original" % label)
    return src


# ---------------------------------------------------------------------------
# shared page snippets
# ---------------------------------------------------------------------------

SW_REGISTER_HTML = (
    "<script>\n"
    "(function(){\n"
    "  try{\n"
    "    if('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')){\n"
    "      navigator.serviceWorker.register('sw.js').catch(function(){});\n"
    "    }\n"
    "  }catch(e){}\n"
    "})();\n"
    "</script>\n"
)

BOOT_CSS = (
    ".bootbar{position:sticky;top:0;z-index:80;background:#e8eefc;color:#1d4ed8;border-bottom:1px solid #c7d7f7;"
    "padding:8px 14px;font-size:13px;font-weight:600;text-align:center}\n"
    ".bootbar.err{background:#fdeceb;color:#b42318;border-bottom-color:#f6cdc9}\n"
    ".list-more{display:block;width:100%;margin:10px 0 4px;padding:10px 14px;border:1px dashed #c7d2e5;border-radius:10px;"
    "background:#fff;color:#1d4ed8;font-weight:700;font-size:13px;cursor:pointer}\n"
    ".list-more:hover{background:#f3f7ff;border-color:#9fb6e6}\n"
)

BOOT_BAR_HTML = (
    '<div id="bootBar" class="bootbar" role="status" aria-live="polite">⏳ 正在載入資料…</div>\n'
)


def boot_script(page_id, data_url, global_keys, app_global):
    """Return the inline boot loader script for hardware / software pages.

    Waits for BOTH the data JSON fetch and assets/logos.js (deferred), then
    copies every key of the JSON object onto window and calls app_global().
    """
    import json as _json
    cfg_js = _json.dumps({"page": page_id, "data": data_url, "keys": list(global_keys), "app": app_global})
    return (
        "<script>\n"
        "(function(){\n"
        "  var cfg = " + cfg_js + ";\n"
        "  var dataObj = null, dataDone = false, dataErr = '', started = false;\n"
        "  var logosReady = (typeof window.sesameLogoImg === 'function');\n"
        "  var bar = document.getElementById('bootBar');\n"
        "  function say(msg, err){ if(bar){ bar.textContent = msg; if(err){ bar.className = 'bootbar err'; } } }\n"
        "  function hideBar(){ if(bar && bar.parentNode){ bar.parentNode.removeChild(bar); } }\n"
        "  function swReg(){ try{ if('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')){ navigator.serviceWorker.register('sw.js').catch(function(){}); } }catch(e){} }\n"
        "  function tryStart(){\n"
        "    if(started || !dataDone || !logosReady){ return; }\n"
        "    if(dataErr){ say('資料載入失敗：' + dataErr + '（請重新整理或檢查網絡）', true); return; }\n"
        "    started = true;\n"
        "    try{\n"
        "      for(var i = 0; i < cfg.keys.length; i++){ var k = cfg.keys[i]; window[k] = dataObj[k]; }\n"
        "      window[cfg.app]();\n"
        "      hideBar();\n"
        "    }catch(err){\n"
        "      say('頁面初始化失敗：' + ((err && err.message) || err), true);\n"
        "      if(window.console && console.error){ console.error(err); }\n"
        "    }\n"
        "    swReg();\n"
        "  }\n"
        "  var tries = 0;\n"
        "  function pollLogos(){\n"
        "    if(logosReady || typeof window.sesameLogoImg === 'function'){ logosReady = true; tryStart(); return; }\n"
        "    tries++;\n"
        "    if(tries > 120){\n"
        "      if(typeof window.sesameLogoImg !== 'function'){\n"
        "        window.sesameLogoImg = function(){ return ''; };\n"
        "        window.sesameLogoPair = function(){ return ''; };\n"
        "        window.sesameLogoSlug = function(){ return ''; };\n"
        "        window.sesameOrigin = function(){ return ''; };\n"
        "        window.sesameOriginTag = function(){ return ''; };\n"
        "      }\n"
        "      logosReady = true; tryStart(); return;\n"
        "    }\n"
        "    setTimeout(pollLogos, 50);\n"
        "  }\n"
        "  pollLogos();\n"
        "  if(typeof fetch !== 'function'){ dataDone = true; dataErr = '此瀏覽器不支援 fetch'; tryStart(); return; }\n"
        "  fetch(cfg.data).then(function(r){ if(!r.ok){ throw new Error('HTTP ' + r.status); } return r.json(); })\n"
        "    .then(function(obj){ dataObj = obj; dataDone = true; tryStart(); })\n"
        "    .catch(function(e){ dataDone = true; dataErr = (e && e.message) ? e.message : String(e); tryStart(); });\n"
        "})();\n"
        "</script>\n"
    )


# ---------------------------------------------------------------------------
# Web Worker for hub search
# ---------------------------------------------------------------------------

SEARCH_WORKER_JS = r"""/* Sesame Dashboard — hub search Web Worker (generated by publish/publish_assets.py) */
var ROWS = [];
function norm(s){ return String(s == null ? '' : s).toLowerCase(); }
function tokens(q){ return norm(q).split(/\s+/).filter(function(t){ return t.length > 0; }); }
function facetMatch(r, chip){
  var t = r[0], hay = r[2], kev = r[3], st = r[4], cat = r[5];
  switch(chip){
    case 'kev': return t === 'sec' && !!kev;
    case 'kb': return /kb\d{4,}/.test(hay);
    case 'cve': return /cve-\d{4}-\d{3,}/.test(hay);
    case 'eol': return t === 'eol' || (t === 'product' && /^(EOL|EOS Announced|90日內到期|已過期)$/.test(st));
    case 'ma': return t === 'news' && cat === 'ma';
    default: return true;
  }
}
self.onmessage = function(ev){
  var msg = ev && ev.data;
  if(!msg){ return; }
  if(msg.type === 'init'){
    ROWS = msg.rows || [];
    self.postMessage({type:'ready', n: ROWS.length});
    return;
  }
  if(msg.type === 'search'){
    var toks = tokens(msg.q || '');
    var chip = msg.chip || '';
    var out = [];
    if(!toks.length && !chip){ self.postMessage({type:'result', id: msg.id, ids: out}); return; }
    for(var i = 0; i < ROWS.length; i++){
      var r = ROWS[i];
      if(chip && !facetMatch(r, chip)){ continue; }
      var hay = r[2], ok = true;
      for(var j = 0; j < toks.length; j++){ if(hay.indexOf(toks[j]) < 0){ ok = false; break; } }
      if(ok){ out.push(i); }
    }
    self.postMessage({type:'result', id: msg.id, ids: out});
  }
};
"""


def search_worker_source():
    return SEARCH_WORKER_JS


def search_worker_hash():
    return sha8(SEARCH_WORKER_JS)


# ---------------------------------------------------------------------------
# Service Worker (generated by publish/sync.py with a fresh cache version)
# ---------------------------------------------------------------------------

SW_JS_TEMPLATE = r"""/* Sesame Dashboard service worker — generated by publish/sync.py (do not edit) */
var CACHE_VERSION = '__CACHE_VERSION__';
var PRECACHE = __PRECACHE__;
self.addEventListener('install', function(ev){
  ev.waitUntil(caches.open(CACHE_VERSION).then(function(c){
    return Promise.all(PRECACHE.map(function(u){
      return fetch(new Request(u, {cache:'reload'})).then(function(res){
        if(res && res.ok){ return c.put(new Request(u), res); }
      }).catch(function(){});
    }));
  }).then(function(){ return self.skipWaiting(); }));
});
self.addEventListener('activate', function(ev){
  ev.waitUntil(caches.keys().then(function(keys){
    return Promise.all(keys.filter(function(k){
      return k.indexOf('sesame-cache-') === 0 && k !== CACHE_VERSION;
    }).map(function(k){ return caches.delete(k); }));
  }).then(function(){ return self.clients.claim(); }));
});
self.addEventListener('fetch', function(ev){
  var req = ev.request;
  if(!req || req.method !== 'GET'){ return; }
  var url = new URL(req.url);
  if(url.origin !== self.location.origin){ return; }
  /* never serve the "check update" probe from cache */
  if(req.cache === 'no-store' || url.searchParams.has('t')){ return; }
  var scopePath = new URL(self.registration.scope).pathname;
  var rel = url.pathname.indexOf(scopePath) === 0 ? url.pathname.slice(scopePath.length) : url.pathname.replace(/^\//, '');
  var isHtml = req.mode === 'navigate' || rel === '' || rel === 'index.html' || /\.html$/.test(rel);
  if(isHtml){
    var key = rel || 'index.html';
    ev.respondWith(fetch(req).then(function(res){
      if(res && res.ok){
        var copy = res.clone();
        caches.open(CACHE_VERSION).then(function(c){ c.put(new Request(key), copy); });
      }
      return res;
    }).catch(function(){
      return caches.open(CACHE_VERSION).then(function(c){
        return c.match(new Request(key)).then(function(hit){ return hit || c.match(new Request('index.html')); });
      }).then(function(hit){
        return hit || new Response('<!doctype html><meta charset="utf-8"><p>離線：未能載入頁面，請檢查網絡後重試。</p>', {status: 503, headers: {'Content-Type': 'text/html; charset=utf-8'}});
      });
    }));
    return;
  }
  var isAsset = rel.indexOf('data/') === 0 || rel.indexOf('assets/') === 0 || rel === 'search-worker.js';
  if(isAsset){
    ev.respondWith(caches.open(CACHE_VERSION).then(function(c){
      return c.match(req).then(function(hit){
        if(hit){ return hit; }
        return fetch(req).then(function(res){
          if(res && res.ok){ c.put(req, res.clone()); }
          return res;
        });
      });
    }));
  }
});
"""


def service_worker_source(cache_version, precache):
    import json as _json
    return (SW_JS_TEMPLATE
            .replace("__CACHE_VERSION__", cache_version)
            .replace("__PRECACHE__", _json.dumps(precache, ensure_ascii=False)))
