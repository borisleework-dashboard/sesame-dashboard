#!/usr/bin/env python3
"""把兩個 Dashboard 產生為 publish/ 內的「薄外殼 + 拆分 JSON」，再由 build_hub 重新產生
4-Tab「新聞中心」首頁。

用法： python3 publish/sync.py

2027-01-02 效能優化（Phase B/C）：
  * dashboard/network-server-dashboard.html → publish/hardware.html（薄外殼）
    + publish/data/hw.json?v=<sha256_8>
  * dashboard/software-dashboard.html → publish/software.html（薄外殼）
    + publish/data/sw.json?v=<sha256_8>
  * assets/logos.js?v=<sha256_8> 共用一次；search-worker.js、sw.js 由本 script 產生
  * data/*.json 全部用 ?v=<hash> 快取；陳舊 JSON 自動清除
  * dashboard/*.html 單檔離線副本唔受影響（validate.py 用嘅仍然係它）

來源永遠係 dashboard/ 內兩個 HTML（單一真相），publish/ 內嘅副本由本 script 改寫；
index.html 由 build_hub.py 用 dashboard/ 嘅資料檔即時產生，唔會喺其他地方另存副本。
"""
__version__ = "1.0.2"

import gzip
import hashlib
import json
import os
import re
import shutil
import sys
import traceback
from datetime import datetime, timedelta, timezone

sys.dont_write_bytecode = True  # 唔好喺公開 repo 留 __pycache__

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DASH = os.path.join(ROOT, "dashboard")
DATA_DIR = os.path.join(HERE, "data")

if HERE not in sys.path:
    sys.path.insert(0, HERE)

import publish_assets  # noqa: E402
import logo_utils  # noqa: E402

HKT = timezone(timedelta(hours=8))

# publish 內檔名, dashboard 內來源檔, data JSON 名, 期望嘅 JS 全域變數
ITEMS = [
    ("hardware.html", "network-server-dashboard.html", "hw.json",
     ["DATA", "GARTNER", "GARTNER_META", "GARTNER_MOVES", "ANALYST", "WHATSNEW", "SECURITY", "FIRMWARE"]),
    ("software.html", "software-dashboard.html", "sw.json",
     ["SOFTWARE", "GARTNER", "FORRESTER"]),
]

EXPECTED_DATA_FILES = {
    "hub-core.json", "hub-sec-detail.json", "hub-prod-detail.json",
    "hw.json", "sw.json", "calc.json",
}


def sha8_bytes(data):
    return hashlib.sha256(data).hexdigest()[:8]


def gz_size(data: bytes) -> int:
    return len(gzip.compress(data, 9))


def parse_js_vars(data_js: str) -> dict:
    """Parse the inline data block: one `var NAME = <json>;` per line."""
    out = {}
    for line in data_js.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^var\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+);$", line)
        if not m:
            raise SystemExit("無法解析 data script 行：" + line[:120])
        out[m.group(1)] = json.loads(m.group(2))
    return out


def split_dashboard(href: str, src_name: str, json_name: str, expected_keys):
    """Turn a single-file dashboard HTML into a thin publish shell + data/<json_name>."""
    sp = os.path.join(DASH, src_name)
    if not os.path.exists(sp):
        raise SystemExit(f"缺少來源檔：{sp}")
    html = open(sp, encoding="utf-8").read()

    i = html.index("<script>")
    j = html.index("</script>", i)
    data_js = html[i + len("<script>"):j]
    data_obj = parse_js_vars(data_js)
    missing = [k for k in expected_keys if k not in data_obj]
    if missing:
        raise SystemExit(f"{src_name}: data script 缺少變數 {missing}")

    k = html.index("<script>", j)
    m = html.index("</script>", k)
    app_block = html[k + len("<script>"):m]
    logo_js = logo_utils.build_logo_js()
    if not app_block.startswith("\n" + logo_js):
        raise SystemExit(f"{src_name}: app script 開頭唔似 build_logo_js()（版本唔同步？）")
    app_src = app_block[len("\n" + logo_js):]
    if app_src.startswith("\n"):
        app_src = app_src[1:]

    data_bytes = json.dumps(data_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, json_name), "wb") as f:
        f.write(data_bytes)
    data_url = f"data/{json_name}?v={sha8_bytes(data_bytes)}"

    prefix = html[:i]
    tail = html[m + len("</script>"):]

    # 1) minify inline CSS + add boot bar CSS
    sm = re.search(r"<style>(.*?)</style>", prefix, re.S)
    if sm:
        css_min = publish_assets.minify_css(sm.group(1) + "\n" + publish_assets.BOOT_CSS)
        prefix = prefix[:sm.start(1)] + css_min + prefix[sm.end(1):]
    else:
        raise SystemExit(f"{src_name}: 找不到 <style>")

    # 2) boot bar right after <body ...>
    bm = re.search(r"<body[^>]*>", prefix)
    if not bm:
        raise SystemExit(f"{src_name}: 找不到 <body>")
    prefix = prefix[:bm.end()] + "\n" + publish_assets.BOOT_BAR_HTML + prefix[bm.end():]

    # 3) shared logos.js (deferred) + boot config, replacing the inline data script
    logos_url = LOGOS_URL
    app_min = publish_assets.minify_js_safe(app_src, href + " app")
    keys = list(data_obj.keys())
    cfg_script = (
        '<script id="logos-js" src="' + logos_url + '" defer></script>\n'
        '<script>window.__SESAME_CFG__ = ' +
        json.dumps({"page": href.split(".")[0], "data": data_url, "keys": keys, "app": "__SESAME_APP__"},
                   ensure_ascii=False) + ';</script>\n'
    )

    # 4) app inside a named function; boot loader runs it after data + logos are ready
    page_id = href.split(".")[0]
    wrapped = ('<script>window.__SESAME_APP__ = function () {\n' + app_min + '\n};\n</script>\n' +
               publish_assets.boot_script(page_id, data_url, keys, "__SESAME_APP__"))

    new_html = prefix + cfg_script + wrapped + tail
    out_path = os.path.join(HERE, href)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(new_html)
    print(f"[sync] {href}：{len(data_obj)} 組資料已拆去 {json_name}（{len(data_bytes):,} B）；"
          f"HTML {len(html.encode('utf-8')):,} → {len(new_html.encode('utf-8')):,} B")
    return new_html


def write_worker_and_sw():
    """Write search-worker.js and sw.js (with a fresh cache version)."""
    worker_src = publish_assets.search_worker_source()
    with open(os.path.join(HERE, "search-worker.js"), "w", encoding="utf-8") as f:
        f.write(worker_src)

    # cache version derived from every generated artifact (excluding sw.js itself)
    parts = []
    names = ["index.html", "hardware.html", "software.html", "calculator.html",
             "assets/logos.js", "search-worker.js"]
    if os.path.isdir(DATA_DIR):
        for n in sorted(os.listdir(DATA_DIR)):
            if n.endswith(".json"):
                names.append("data/" + n)
    for rel in names:
        p = os.path.join(HERE, rel)
        if not os.path.exists(p):
            continue
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        parts.append(rel + ":" + h)
    cache_version = "sesame-cache-" + sha8_bytes("\n".join(parts).encode("utf-8"))

    logos_url = LOGOS_URL
    worker_hash = publish_assets.search_worker_hash()
    precache = [
        "index.html", "hardware.html", "software.html", "calculator.html",
        logos_url, f"search-worker.js?v={worker_hash}",
    ]
    # hub-core.json is fetched before the service worker takes control on the first
    # visit, so pre-cache it at install to make the hub work offline straight away.
    core_path = os.path.join(DATA_DIR, "hub-core.json")
    if os.path.exists(core_path):
        core_hash = sha8_bytes(open(core_path, "rb").read())
        precache.append(f"data/hub-core.json?v={core_hash}")
    sw_src = publish_assets.service_worker_source(cache_version, precache)
    with open(os.path.join(HERE, "sw.js"), "w", encoding="utf-8") as f:
        f.write(sw_src)
    return cache_version


def cleanup_stale_data():
    removed = []
    if os.path.isdir(DATA_DIR):
        for n in sorted(os.listdir(DATA_DIR)):
            if n not in EXPECTED_DATA_FILES:
                p = os.path.join(DATA_DIR, n)
                try:
                    os.remove(p)
                    removed.append(n)
                except OSError:
                    pass
    return removed


def print_size_report():
    print("[sync] 大小報告（raw / gzip-9）：")
    targets = ["index.html", "hardware.html", "software.html", "calculator.html",
               "assets/logos.js", "assets/logo-manifest.json", "sw.js", "search-worker.js"]
    if os.path.isdir(DATA_DIR):
        for n in sorted(os.listdir(DATA_DIR)):
            if n.endswith(".json"):
                targets.append("data/" + n)
    for rel in targets:
        p = os.path.join(HERE, rel)
        if not os.path.exists(p):
            continue
        b = open(p, "rb").read()
        print(f"  {rel:<32} {len(b):>10,} B  gzip {gz_size(b):>9,} B  (v={sha8_bytes(b)})")


LOGOS_URL = "assets/logos.js"
WORKER_URL = "search-worker.js"


def main() -> None:
    global LOGOS_URL
    # 1) shared logo JS first (its hash goes into every page)
    logos_rel, logos_hash = logo_utils.emit_logos_js()
    LOGOS_URL = f"{logos_rel}?v={logos_hash}"
    print(f"[sync] {LOGOS_URL}（{os.path.getsize(os.path.join(HERE, logos_rel)):,} B）")

    # 2) hardware + software thin shells & split JSON
    for href, src, json_name, keys in ITEMS:
        split_dashboard(href, src, json_name, keys)

    # 3) 計數機網頁版：由即時資料庫產生 publish/calculator.html + data/calc.json
    try:
        import build_calculator
        build_calculator.build_calculator()
    except Exception as exc:  # noqa: BLE001 - 計數機失敗唔應該阻住 Dashboard 發佈
        print(f"[sync] 警告：build_calculator 產生計數機失敗（{exc}）；calculator.html 維持上一版。",
              file=sys.stderr)
        traceback.print_exc()

    # 4) 首頁：4-Tab 新聞中心（硬件 × 軟件 × 資安 × EOL/EOS × 業界新聞）
    try:
        import build_hub
        build_hub.build_hub()
    except Exception as exc:  # noqa: BLE001 - 首頁失敗唔應該阻住 Dashboard 發佈
        print(f"[sync] 警告：build_hub 產生首頁失敗（{exc}）；index.html 維持上一版。",
              file=sys.stderr)
        traceback.print_exc()

    # 5) remove stale split JSON files, write worker + sw
    removed = cleanup_stale_data()
    if removed:
        print(f"[sync] 清除陳舊 data 檔：{', '.join(removed)}")
    cache_version = write_worker_and_sw()
    print(f"[sync] search-worker.js + sw.js（{cache_version}）")

    open(os.path.join(HERE, ".nojekyll"), "w").close()
    print_size_report()
    built = datetime.now(HKT).strftime("%Y-%m-%d %H:%M HKT")
    print(f"已更新 {HERE}（hardware.html／software.html 薄外殼、calculator.html、index.html 新聞中心、"
          f"assets/logos.js、data/*.json、search-worker.js、sw.js、.nojekyll）— {built}")


if __name__ == "__main__":
    main()
