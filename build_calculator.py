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

__version__ = "1.0.0"

import glob
import json
import os
import re
import sys

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DASH = os.path.join(ROOT, "dashboard")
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
"""

BACK_BAR_HTML = """<div class="back-bar">
  <a href="index.html">← 返回新聞中心</a>
  <span class="subnote">Sesame Dashboard · 每日 08:30 同步</span>
</div>
"""


def build_calculator() -> dict:
    if not os.path.exists(TEMPLATE_PATH):
        raise SystemExit(f"缺少範本：{TEMPLATE_PATH}")

    with open(TEMPLATE_PATH, encoding="utf-8") as fh:
        html = fh.read()

    data = build_data()
    meta = data["meta"]
    verified = meta["verified"] or "最新"

    # 1. 加入返回新聞中心導覽列
    html = html.replace("</style>", BACK_BAR_CSS + "</style>", 1)
    html = html.replace('<header class="top">\n', '<header class="top">\n' + BACK_BAR_HTML, 1)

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

    # 4. 注入即時 app-data JSON
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    pattern = r'(<script type="application/json" id="app-data">).*?(</script>)'
    if not re.search(pattern, html, re.S):
        raise SystemExit("範本中找不到 #app-data script 標籤")
    html = re.sub(pattern, lambda m: m.group(1) + data_json + m.group(2), html, count=1, flags=re.S)

    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        fh.write(html)

    return meta


if __name__ == "__main__":
    info = build_calculator()
    print(f"已產生 {OUT_PATH}（{info['swFamilies']} 軟件家族 / {info['swEditions']} Editions / {info['hwModels']} 硬件 / verified {info['verified']}）")
