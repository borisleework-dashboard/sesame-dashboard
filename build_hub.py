#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""由 dashboard/ 的資料產生 publish/index.html —— Sesame Dashboard 4-Tab「新聞中心」。

資料來源（全部為單一真相，唔會喺本檔另存副本）：
  dashboard/data-*.json                      硬件 440 款（規格、EOL／EOS、狀態）
  dashboard/firmware-history.json            92 個 OS／韌體家族（只取 meta 計數）
  dashboard/whats-new-hw.json                硬件最新消息（157 則）
  dashboard/security-hw.json                 硬件資安事件（64 宗）
  dashboard/software-data.json               軟件 131 家族、1,291 版本、最新消息（155 則）
  dashboard/software-build/security_data.py  軟件資安事件 EVENTS（43 宗，單一真相）
  dashboard/hub-extra.json                   庫外重要產品資安事件＋主流品牌業界新聞
                                             （可選；不存在時自動建立空嘅標準結構）

用法：
  python3 publish/build_hub.py            # 重新產生 publish/index.html
  python3 publish/build_hub.py --dry-run  # 只印統計，唔寫檔

正常由 publish/sync.py 喺複製 hardware.html／software.html 之後自動呼叫。
"""

from __future__ import annotations

__version__ = "1.0.3"

import datetime as dt
import importlib.util
import json
import os
import re
import sys
from urllib.parse import quote

sys.dont_write_bytecode = True  # 首頁生成器唔應該喺公開 repo 留 __pycache__

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DASH = os.path.join(ROOT, "dashboard")
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from logo_utils import (
    SESAME_HUB_SVG, SESAME_HW_SVG, SESAME_SW_SVG, SESAME_CALC_SVG,
    LOGO_CSS, build_logo_js, logos_asset,
)
import publish_assets

HKT = dt.timezone(dt.timedelta(hours=8))
NOW = dt.datetime.now(HKT)
TODAY = NOW.date()
RECENT_DAYS = 30
RECENT_FROM = TODAY - dt.timedelta(days=RECENT_DAYS)

OUT_PATH = os.path.join(HERE, "index.html")
DATA_DIR = os.path.join(HERE, "data")
HUB_EXTRA = os.path.join(DASH, "hub-extra.json")
PROGRAM_STATE = os.path.join(ROOT, "scripts", "program_versions.json")

# 2027-01-02 效能優化：首頁資料拆分為三個 JSON（全部 ?v=<sha256_8> 快取版本）
#   data/hub-core.json        首頁／搜尋所需精簡資料（安全事件去掉 timeline／summary／patched／source；
#                             硬件產品去掉 spec／note）
#   data/hub-sec-detail.json  資安事件 id → {timeline, summary, patched, source}（展開時才 lazy fetch）
#   data/hub-prod-detail.json 硬件產品 p<i> → {spec, note}（打開產品詳情時才 lazy fetch）
SEC_DETAIL_FIELDS = ("timeline", "summary", "patched", "source")
PROD_DETAIL_FIELDS = ("spec", "note")


def program_version() -> str:
    """程式版本：讀 scripts/program_versions.json 的 bundle_version；讀不到就用本檔 __version__。"""
    try:
        with open(PROGRAM_STATE, encoding="utf-8") as fh:
            v = (json.load(fh) or {}).get("bundle_version") or ""
        if str(v).strip():
            return str(v).strip().lstrip("vV")
    except (OSError, ValueError):
        pass
    return __version__

# --------------------------------------------------------------------------
# 深層連結：新聞中心 → 兩個 Dashboard 內嘅「同一件產品／同一宗資安事件」
# 硬件 Dashboard 以型號（model）定位（440 款無重複），軟件以家族 id（sw-0xx）定位。
# --------------------------------------------------------------------------

HW_PAGE = "hardware.html"
SW_PAGE = "software.html"


def hw_href(model, vendor=""):
    """硬件產品深層連結：hardware.html?product=<型號>&vendor=<廠商>&from=hub"""
    q = "product=" + quote(str(model or "").strip(), safe="")
    if str(vendor or "").strip():
        q += "&vendor=" + quote(str(vendor).strip(), safe="")
    return f"{HW_PAGE}?{q}&from=hub"


def sw_href(pid):
    """軟件家族深層連結：software.html?product=<sw-0xx>&from=hub"""
    return f"{SW_PAGE}?product={quote(str(pid or '').strip(), safe='')}&from=hub"


def sec_href(src, sid):
    """資安事件深層連結：hardware.html?sec=<事件id>&from=hub（庫外事件無 Dashboard 頁）"""
    page = {"hw": HW_PAGE, "sw": SW_PAGE}.get(src, "")
    if not page or not sid:
        return ""
    return f"{page}?sec={quote(str(sid).strip(), safe='')}&from=hub"

# --------------------------------------------------------------------------
# 固定詞彙表
# --------------------------------------------------------------------------

HW_CATEGORY = {
    "Switch": ("交換機", "🔀"),
    "Firewall": ("防火牆", "🧱"),
    "Router": ("路由器", "🛰️"),
    "Server": ("伺服器", "🖥️"),
    "HCI": ("超融合（HCI）", "🧩"),
    "Load Balancer": ("負載平衡", "⚖️"),
    "Wireless AP": ("無線 AP", "📶"),
    "Wireless Controller": ("無線控制器", "🎛️"),
    "Storage": ("儲存", "💾"),
}

SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
SEV_LABEL = {"critical": "Critical", "high": "High", "medium": "Medium",
             "low": "Low", "info": "Info"}

STATUS_LABEL = {
    "patched": "已修補", "partial": "部分修補", "mitigated": "僅緩解",
    "not_affected": "不受影響", "wont_fix": "不會解決（永久脆弱）",
    "unpatched": "未修補",
}

SRC_LABEL = {"hw": "硬件庫", "sw": "軟件庫", "ext": "庫外重要產品"}

NEWS_CATEGORY = {
    "ma": "併購 M&A",
    "license": "授權與定價",
    "brand": "品牌與策略",
    "launch": "重大發布",
}

DEFAULT_EXTRA = {
    "meta": {
        "title": "新聞中心補充資料：庫外重要產品資安事件＋主流品牌業界新聞",
        "schema_version": 1,
        "updated_on": None,
        "note": "由每日排程／人手補充；缺欄位會以 null 顯示，唔會猜測。",
        "field_schema": {
            "external_security[]": {
                "id": "可選；缺省自動編 sec-ext-00N",
                "advisory_id": "公告編號（KB／PSIRT／CVE 皆可）",
                "title": "事件標題",
                "cves": "CVE 陣列（或單一字串）",
                "cvss": "數字或 null",
                "severity": "critical／high／medium／low／info",
                "exploited_kev": "true／false",
                "kev_due": "YYYY-MM-DD",
                "status": "patched／partial／mitigated／unpatched／wont_fix／not_affected",
                "first_seen": "YYYY-MM-DD",
                "patch_date": "YYYY-MM-DD 或 null",
                "patched_versions": "修補版本說明",
                "timeline": "[{date, event, detail}] 或 [[date, event, detail]]",
                "summary": "一段摘要",
                "products": "[{vendor, model}] 或 [\"廠商 型號\"]",
                "source": "{label, url} 或 URL 字串",
            },
            "industry_news[]": {
                "id": "可選；缺省自動編 news-ext-00N",
                "date": "YYYY-MM-DD",
                "category": "ma／license／brand／launch（亦可寫中文：併購／授權與定價／品牌與策略／重大發布）",
                "title": "新聞標題",
                "summary": "摘要（可用 **粗體**）",
                "products": "[{vendor, model}]、[\"廠商\"] 或家族 id（sw-0xx）",
                "source": "{label, url} 或 URL 字串",
            },
        },
    },
    "external_security": [],
    "industry_news": [],
}


# --------------------------------------------------------------------------
# 讀取工具
# --------------------------------------------------------------------------

def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (ValueError, OSError) as exc:
        print(f"[build_hub] 警告：讀取 {os.path.basename(path)} 失敗（{exc}），略過。",
              file=sys.stderr)
        return default


def _clip(text, limit):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # 避免斬開一個 URL 或括號內容
    for sep in ("；", "。", "，", " "):
        pos = cut.rfind(sep)
        if pos >= limit * 0.6:
            cut = cut[:pos]
            break
    return cut.rstrip("，；、 ") + "…"


def _parse_max_date(text):
    """同硬件 Dashboard 的 parseMaxDate 一致：字串須以 4 位年份開頭，取字串內最晚日期。"""
    if not text:
        return None
    s = str(text).lstrip()
    if not re.match(r"^\d{4}", s):
        return None
    best = None
    for m in re.finditer(r"(\d{4})-(\d{2})(?:-(\d{2}))?", s):
        try:
            d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 1))
        except ValueError:
            continue
        if best is None or d > best:
            best = d
    return best


def _parse_date(text):
    """單純解析一個 YYYY-MM[-DD] 字串（容許 'YYYY-MM'）。"""
    if not text:
        return None
    m = re.match(r"^\s*(\d{4})-(\d{2})(?:-(\d{2}))?", str(text))
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 1))
    except ValueError:
        return None


def _days(date):
    if date is None:
        return None
    return (date - TODAY).days


def _valid_href(url):
    url = str(url or "").strip()
    return url if re.match(r"^https?://", url) else ""


# --------------------------------------------------------------------------
# hub-extra.json
# --------------------------------------------------------------------------

def ensure_hub_extra():
    """檔案唔存在就建立空嘅標準結構；存在就原樣保留（唔覆寫人手／排程寫入嘅內容）。"""
    if os.path.exists(HUB_EXTRA):
        data = _read_json(HUB_EXTRA, {}) or {}
        if not isinstance(data, dict):
            print(f"[build_hub] 警告：{os.path.basename(HUB_EXTRA)} 頂層唔係 object，"
                  "今次當作空資料處理（檔案原樣保留）。", file=sys.stderr)
            return {}
        return data
    data = json.loads(json.dumps(DEFAULT_EXTRA))  # deep copy
    try:
        with open(HUB_EXTRA, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[build_hub] 已建立空白 {os.path.basename(HUB_EXTRA)}（標準結構：external_security／industry_news）。")
    except OSError as exc:
        print(f"[build_hub] 警告：無法建立 {HUB_EXTRA}（{exc}），今次以空資料處理。",
              file=sys.stderr)
    return data


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _norm_products(raw):
    out = []
    for item in _as_list(raw):
        if isinstance(item, dict):
            vendor = str(item.get("vendor") or item.get("brand") or "").strip()
            model = str(item.get("model") or item.get("product") or item.get("name") or "").strip()
            if vendor or model:
                out.append({"v": vendor, "m": model})
        elif isinstance(item, str) and item.strip():
            out.append({"v": "", "m": item.strip()})
    return out


def _norm_timeline(raw):
    out = []
    for item in _as_list(raw):
        if isinstance(item, dict):
            out.append({
                "date": str(item.get("date") or ""),
                "event": str(item.get("event") or item.get("title") or ""),
                "detail": str(item.get("detail") or item.get("note") or ""),
            })
        elif isinstance(item, (list, tuple)):
            parts = list(item) + ["", "", ""]
            out.append({"date": str(parts[0] or ""), "event": str(parts[1] or ""),
                        "detail": str(parts[2] or "")})
        elif isinstance(item, str):
            out.append({"date": "", "event": "", "detail": item})
    out.sort(key=lambda x: x["date"])
    return out


def _norm_source(raw, fallback_url=""):
    if isinstance(raw, dict):
        return {"label": str(raw.get("label") or raw.get("title") or ""),
                "url": _valid_href(raw.get("url"))}
    if isinstance(raw, str):
        if _valid_href(raw):
            return {"label": "", "url": _valid_href(raw)}
        return {"label": raw, "url": _valid_href(fallback_url)}
    return {"label": "", "url": _valid_href(fallback_url)}


def _event_latest(ev):
    """最新一則「已發生」嘅事件／更新日期（只計 <= TODAY）。

    timeline 會同時載住未來嘅期限（例如 CISA KEV BOD 修補限期 2026-12-23），
    呢啲未來日期唔可以當成最新更新日，否則事件會排到未來、蓋過今日嘅更新。
    未來日期仍然保留喺 timeline（顯示作限期），只係唔參與 latest。
    若全部日期都喺未來，退回最早嘅日期，唔會回傳空值。
    """
    dates = [_parse_date(t.get("date")) for t in ev.get("timeline") or []]
    dates += [_parse_date(ev.get("last_update")), _parse_date(ev.get("patch_date")),
              _parse_date(ev.get("first_seen"))]
    dates = [d for d in dates if d]
    if not dates:
        return None
    past = [d for d in dates if d <= TODAY]
    return max(past) if past else min(dates)


# 已修補／不適用嘅狀態：唔再算「未修補高危」
FIXED_STATES = ("patched", "mitigated", "not_affected")
LIGHT_DAYS = 7


def _event_light(ev, latest):
    """紅／黃／綠燈：以 TODAY 計，7 日內嘅高風險事件。

    red    = 7 日內有更新，而且「不會解決」，或者 Critical／CISA KEV 而仍未修補。
    yellow = 7 日內有更新、屬 Critical／High／KEV 而唔係 red（例如已修補，或 High 未修）。
    green  = 其餘（7 日內無更新，或 7 日內只有 Medium／Low／Info）。
    """
    if latest is None:
        return "green"
    age = (TODAY - latest).days
    if age < 0 or age > LIGHT_DAYS:
        return "green"
    status = (ev.get("status") or "").strip().lower()
    sev = (ev.get("severity") or "").strip().lower()
    kev = bool(ev.get("kev"))
    high = sev in ("critical", "high") or kev
    if status == "wont_fix":
        return "red"
    if not high:
        return "green"
    patched = (ev.get("patched") or "").strip()
    fixed = status in FIXED_STATES or (not status and bool(patched))
    if sev == "critical" or kev:
        return "green" if fixed else "red"
    return "yellow"


def _patch_label(status, patch_date):
    if status == "patched":
        return f"官方 Patch {patch_date}" if patch_date else "官方 Patch（日期未公布）"
    if status == "partial":
        return f"部分修補 {patch_date}" if patch_date else "部分修補"
    if status == "mitigated":
        return "僅緩解 · 無 Patch"
    if status == "wont_fix":
        return "不會解決 · 無 Patch"
    if status == "not_affected":
        return "不適用"
    return "未發布 Patch"


# --------------------------------------------------------------------------
# 硬件
# --------------------------------------------------------------------------

def load_hardware():
    products = []
    files = sorted(f for f in os.listdir(DASH)
                   if re.match(r"^data-.*\.json$", f))
    for name in files:
        rows = _read_json(os.path.join(DASH, name), []) or []
        for row in rows:
            if not isinstance(row, dict):
                continue
            cat = row.get("category") or ""
            zh, icon = HW_CATEGORY.get(cat, (cat, "🔧"))
            specs = row.get("key_specs") or {}
            spec_list = []
            if isinstance(specs, dict):
                for key, val in specs.items():
                    spec_list.append(_clip(f"{key}：{val}", 200))
                    if len(spec_list) >= 12:
                        break
            elif isinstance(specs, str):
                spec_list.append(_clip(specs, 400))
            eos_raw = row.get("eos_date") or ""
            eol_raw = row.get("eol_date") or ""
            eos = _parse_max_date(eos_raw)
            eol = _parse_max_date(eol_raw)
            future = [x for x in (eos, eol) if x and x >= TODAY]
            nearest = min(future) if future else None
            products.append({
                "vendor": str(row.get("vendor") or ""),
                "model": str(row.get("model") or ""),
                "category": cat,
                "cat": zh,
                "icon": icon,
                "tier": str(row.get("tier") or ""),
                "status": str(row.get("status") or ""),
                "latest": str(row.get("latest_version") or ""),
                "ga": str(row.get("ga_date") or ""),
                "eos": str(eos_raw),
                "eol": str(eol_raw),
                "eos_iso": eos.isoformat() if eos else "",
                "eol_iso": eol.isoformat() if eol else "",
                "near": bool(nearest and (nearest - TODAY).days <= 90),
                "days": (nearest - TODAY).days if nearest else None,
                "spec": spec_list,
                "note": _clip(row.get("notes"), 240),
                "datasheet": _valid_href(row.get("datasheet_url")),
                "lifecycle": _valid_href(row.get("lifecycle_url")),
                "verified": str(row.get("verified_on") or ""),
                "src_file": name,
                # 深層連結目標：硬件 Dashboard 用型號（+廠商）定位
                "target": str(row.get("model") or ""),
                "href": hw_href(row.get("model"), row.get("vendor")),
            })
    return products


# --------------------------------------------------------------------------
# 軟件
# --------------------------------------------------------------------------

def load_software_blob():
    return _read_json(os.path.join(DASH, "software-data.json"), {}) or {}


def load_software_families(blob):
    cats = {}
    for c in (blob.get("meta") or {}).get("categories") or []:
        cats[c.get("key")] = (c.get("zh") or c.get("key"), c.get("icon") or "📦")
    families = []
    for p in blob.get("products") or []:
        zh, icon = cats.get(p.get("category"), (p.get("category") or "", "📦"))
        nxt = p.get("next_event") or None
        nxt_norm = None
        if isinstance(nxt, dict) and nxt.get("date"):
            nxt_norm = {
                "date": str(nxt.get("date")),
                "kind": str(nxt.get("kind") or ""),
                "version": str(nxt.get("version") or ""),
                "label": str(nxt.get("label") or ""),
                "note": str(nxt.get("note") or ""),
                "passed": bool(nxt.get("passed")),
            }
        families.append({
            "id": str(p.get("id") or ""),
            "vendor": str(p.get("vendor") or ""),
            "product": str(p.get("product") or ""),
            "category": str(p.get("category") or ""),
            "cat": zh,
            "icon": icon,
            "deployment": str(p.get("deployment") or ""),
            "latest": str(p.get("latest_version") or ""),
            "status": str(p.get("eol_status") or ""),
            "status_note": _clip(p.get("status_note"), 260),
            "next": nxt_norm,
            "versions": int(p.get("count") or len(p.get("versions") or [])),
            "red": bool(p.get("is_red_alert")),
            "sec_count": int(p.get("security_event_count") or 0),
            "aliases": "、".join(_as_list(p.get("aliases")))[:160],
            "verified": str(p.get("verified_on") or ""),
            # 深層連結目標：軟件 Dashboard 用家族 id（sw-0xx）定位
            "target": str(p.get("id") or ""),
            "href": sw_href(p.get("id")),
        })
    return families


# --------------------------------------------------------------------------
# 資安事件
# --------------------------------------------------------------------------

def load_software_events(blob):
    """由 software-build/security_data.py 讀 EVENTS（單一真相），再以 software-data.json 嘅
    中文標籤與產品名補齊。"""
    path = os.path.join(DASH, "software-build", "security_data.py")
    events = []
    if os.path.exists(path):
        try:
            spec = importlib.util.spec_from_file_location("_sw_security_data", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            events = list(getattr(mod, "EVENTS", []) or [])
        except Exception as exc:  # noqa: BLE001 - 任何匯入問題都退回 JSON 版本
            print(f"[build_hub] 警告：讀取 security_data.py 失敗（{exc}），改用 software-data.json。",
                  file=sys.stderr)
    if not events:
        events = list(blob.get("security_events") or [])
    enriched = {e.get("id"): e for e in blob.get("security_events") or []}
    names = {p.get("id"): p for p in blob.get("products") or []}
    out = []
    for e in events:
        extra = enriched.get(e.get("id"), {})
        prods = []
        for pid in _as_list(e.get("products")):
            if isinstance(pid, dict):
                prods.extend(_norm_products([pid]))
            elif pid in names:
                prods.append({"v": str(names[pid].get("vendor") or ""),
                              "m": str(names[pid].get("product") or ""),
                              "id": str(pid),
                              "href": sw_href(pid)})
            elif str(pid).strip():
                prods.append({"v": "", "m": str(pid).strip()})
        status = str(e.get("status") or "")
        out.append({
            "src": "sw",
            "id": str(e.get("id") or ""),
            "adv": str(e.get("advisory_id") or ""),
            "title": str(e.get("title") or ""),
            "cves": [str(c) for c in _as_list(e.get("cves"))],
            "cvss": e.get("cvss"),
            "severity": str(e.get("severity") or "info"),
            "kev": bool(e.get("exploited_kev")),
            "kev_due": str(e.get("kev_due") or ""),
            "status": status,
            "status_label": str(extra.get("status_label") or STATUS_LABEL.get(status, status)),
            "patch_label": str(extra.get("patch_status_label")
                               or _patch_label(status, e.get("patch_date"))),
            "first_seen": str(e.get("first_seen") or ""),
            "patch_date": str(e.get("patch_date") or ""),
            "patched": str(e.get("patched_versions") or ""),
            "timeline": _norm_timeline(e.get("timeline")),
            "summary": str(e.get("summary") or ""),
            "products": prods,
            "source": _norm_source(e.get("source")),
            "pdf": str(e.get("pdf_file") or ""),
            "last_update": str(e.get("last_update") or ""),
        })
    return out


def load_hardware_events():
    blob = _read_json(os.path.join(DASH, "security-hw.json"), {}) or {}
    out = []
    for e in blob.get("events") or []:
        status = str(e.get("status") or "")
        hw_prods = _norm_products(e.get("products"))
        for hp in hw_prods:
            if hp.get("m") or hp.get("v"):
                hp["href"] = hw_href(hp.get("m"), hp.get("v"))
        out.append({
            "src": "hw",
            "id": str(e.get("id") or ""),
            "adv": str(e.get("advisory_id") or ""),
            "title": str(e.get("title") or ""),
            "cves": [str(c) for c in _as_list(e.get("cves"))],
            "cvss": e.get("cvss"),
            "severity": str(e.get("severity") or "info"),
            "kev": bool(e.get("exploited_kev")),
            "kev_due": str(e.get("kev_due") or ""),
            "status": status,
            "status_label": STATUS_LABEL.get(status, status),
            "patch_label": _patch_label(status, e.get("patch_date")),
            "first_seen": str(e.get("first_seen") or ""),
            "patch_date": str(e.get("patch_date") or ""),
            "patched": str(e.get("patched_versions") or ""),
            "timeline": _norm_timeline(e.get("timeline")),
            "summary": str(e.get("summary") or ""),
            "products": hw_prods,
            "source": _norm_source(e.get("source")),
            "pdf": str(e.get("pdf_file") or ""),
            "last_update": str(e.get("last_update") or ""),
        })
    return out


def load_external_events(extra):
    out = []
    for i, e in enumerate(_as_list(extra.get("external_security"))):
        if not isinstance(e, dict):
            continue
        status = str(e.get("status") or "").strip().lower() or "unpatched"
        if status not in STATUS_LABEL:
            status = "unpatched"
        sev = str(e.get("severity") or "").strip().lower() or "high"
        if sev not in SEV_LABEL:
            sev = "high"
        out.append({
            "src": "ext",
            "id": str(e.get("id") or f"sec-ext-{i + 1:03d}"),
            "adv": str(e.get("advisory_id") or e.get("advisory") or ""),
            "title": str(e.get("title") or ""),
            "cves": [str(c) for c in _as_list(e.get("cves") or e.get("cve"))],
            "cvss": e.get("cvss"),
            "severity": sev,
            "kev": bool(e.get("exploited_kev") or e.get("kev")),
            "kev_due": str(e.get("kev_due") or e.get("due_date") or ""),
            "status": status,
            "status_label": str(e.get("status_label") or STATUS_LABEL.get(status, status)),
            "patch_label": str(e.get("patch_label")
                               or _patch_label(status, e.get("patch_date"))),
            "first_seen": str(e.get("first_seen") or ""),
            "patch_date": str(e.get("patch_date") or ""),
            "patched": str(e.get("patched_versions") or ""),
            "timeline": _norm_timeline(e.get("timeline")),
            "summary": str(e.get("summary") or ""),
            "products": _norm_products(e.get("products")),
            "source": _norm_source(e.get("source"), e.get("url")),
            "pdf": str(e.get("pdf_file") or ""),
            "last_update": str(e.get("last_update") or ""),
        })
    return out


# --------------------------------------------------------------------------
# 業界新聞
# --------------------------------------------------------------------------

MA_RE = re.compile(r"收購|併購|合併|私有化|全股票|收購價|買下|入股|分拆|剝離")
BRAND_RE = re.compile(r"更名|改名|品牌|重整|轉型|策略|合作|聯盟|整合|代理|夥伴|重組")
LICENSE_RE = re.compile(r"加價|漲價|定價|價格|授權|計費|續約|促銷|牌價|漲幅|按年計|credits", re.I)
LAUNCH_RE = re.compile(r"發表|推出|發布|上市|出貨|供貨|開賣|轉為 Official|正式推出|首度")


def classify_news(text, default="brand"):
    if MA_RE.search(text):
        return "ma"
    if LICENSE_RE.search(text):
        return "license"
    if BRAND_RE.search(text):
        return "brand"
    return default


def load_industry_news(hw_news, sw_news, extra, sw_names=None):
    sw_names = sw_names or {}
    out = []

    def resolve(raw):
        """軟件新聞嘅 products 係家族 id（sw-0xx），硬件新聞則已係 vendor／model。"""
        prods = []
        for item in _as_list(raw):
            if isinstance(item, str) and item in sw_names:
                prods.append({"v": sw_names[item][0], "m": sw_names[item][1]})
            else:
                prods.extend(_norm_products([item]))
        return prods

    # 軟件：market＝策略／併購類，price＝授權與定價類（Dashboard 已分類）
    for n in sw_news:
        kind = str(n.get("kind") or "")
        if kind not in ("market", "price"):
            continue
        title = str(n.get("title") or "")
        cat = "license" if kind == "price" else classify_news(title, "brand")
        out.append({
            "id": str(n.get("id") or ""),
            "date": str(n.get("date") or ""),
            "src": "sw",
            "cat": cat,
            "title": title,
            "summary": str(n.get("summary") or ""),
            "products": resolve(n.get("products")),
            "source": _norm_source(n.get("source")),
        })

    # 硬件：只收「新產品／系列發布」類，避免把資安公告與掃描紀錄當新聞
    for n in hw_news:
        if str(n.get("kind") or "") != "product":
            continue
        title = str(n.get("title") or "")
        if not LAUNCH_RE.search(title):
            continue
        out.append({
            "id": str(n.get("id") or ""),
            "date": str(n.get("date") or ""),
            "src": "hw",
            "cat": "launch",
            "title": title,
            "summary": str(n.get("summary") or ""),
            "products": resolve(n.get("products")),
            "source": _norm_source(n.get("source")),
        })

    # hub-extra.json：人手／排程補入嘅主流品牌新聞
    for i, n in enumerate(_as_list(extra.get("industry_news"))):
        if not isinstance(n, dict):
            continue
        title = str(n.get("title") or "")
        raw_cat = str(n.get("category") or n.get("cat") or "").strip()
        cat = raw_cat if raw_cat in NEWS_CATEGORY else classify_news(
            f"{title} {n.get('summary') or ''}", "brand")
        out.append({
            "id": str(n.get("id") or f"news-ext-{i + 1:03d}"),
            "date": str(n.get("date") or ""),
            "src": "ext",
            "cat": cat,
            "title": title,
            "summary": str(n.get("summary") or ""),
            "products": resolve(n.get("products") or n.get("vendors")),
            "source": _norm_source(n.get("source"), n.get("url")),
        })

    # 去重（同標題）並按日期新到舊
    seen = set()
    uniq = []
    for n in sorted(out, key=lambda x: (x["date"], x["id"]), reverse=True):
        key = (n["title"].strip(), n["date"])
        if key in seen or not n["title"]:
            continue
        seen.add(key)
        uniq.append(n)
    return uniq


# --------------------------------------------------------------------------
# EOL／EOS 列
# --------------------------------------------------------------------------

def build_eol_rows(products, families):
    rows = []
    for i, p in enumerate(products):
        status = p["status"]
        if status not in ("EOL", "EOS Announced"):
            continue
        flags = ["EOL"] if status == "EOL" else ["EOS"]
        if p["near"]:
            flags.append("NEAR90")
        rows.append({
            "id": f"hw-{i}",
            "src": "hw",
            "name": p["model"],
            "vendor": p["vendor"],
            "cat": p["cat"],
            "icon": p["icon"],
            "status": status,
            "flags": flags,
            "version": p["latest"],
            "eos": p["eos"],
            "eol": p["eol"],
            "eos_iso": p["eos_iso"],
            "eol_iso": p["eol_iso"],
            "days": p["days"],
            "note": p["note"],
            "link": "hardware.html",
            "target": p["model"],
            "href": hw_href(p["model"], p["vendor"]),
            "verified": p["verified"],
        })

    for i, f in enumerate(families):
        nxt = f.get("next")
        status = f["status"]
        flags = []
        if status == "90日內到期":
            flags.append("NEAR90")
        eos = eol = ""
        eos_iso = eol_iso = ""
        note = f["status_note"]
        days = None
        if nxt:
            d = _parse_date(nxt["date"])
            kind = nxt["kind"].upper()
            passed = bool(d and d < TODAY) or bool(nxt.get("passed"))
            if kind == "EOS":
                flag = "EOL" if passed else "EOS"
                eos, eos_iso = nxt["date"], (d.isoformat() if d else "")
            elif kind == "EOL":
                # 未來嘅終止支援日＝已宣布（EOS Announced），過去嘅才算已 EOL
                flag = "EOL" if passed else "EOS"
                eol, eol_iso = nxt["date"], (d.isoformat() if d else "")
            else:
                flag = "EVENT"
            if flag not in flags:
                flags.append(flag)
            if d:
                days = (d - TODAY).days
                if not nxt.get("passed") and 0 <= days <= 90 and "NEAR90" not in flags:
                    flags.append("NEAR90")
            if nxt.get("label"):
                note = _clip(f"{nxt['label']}｜{nxt.get('note') or ''}", 240)
        if status in ("SaaS持續更新", "未公開") and not nxt:
            continue
        if status == "正常" and not nxt:
            continue
        rows.append({
            "id": f"sw-{i}",
            "src": "sw",
            "name": f["product"],
            "vendor": f["vendor"],
            "cat": f["cat"],
            "icon": f["icon"],
            "status": status,
            "flags": flags or ["EOS"],
            "version": f["latest"],
            "eos": eos,
            "eol": eol,
            "eos_iso": eos_iso,
            "eol_iso": eol_iso,
            "days": days,
            "note": note,
            "link": "software.html",
            "target": f["id"],
            "href": sw_href(f["id"]),
            "verified": f["verified"],
        })

    def sort_key(r):
        if r["days"] is None:
            return (1, 0, r["src"], r["name"])
        # 已過去嘅排最後，但仍然有日期者按日子排
        return (0 if r["days"] >= 0 else 2, r["days"], r["src"], r["name"])

    rows.sort(key=sort_key)
    return rows


# --------------------------------------------------------------------------
# 入口卡片
# --------------------------------------------------------------------------

def dashboard_cards(hw_count, sw_families, sw_versions, hw_news, sw_news,
                    hw_sec, sw_sec, hw_families, sw_editions=588):
    cards = []
    specs = [
        ("hardware.html", "Dashboard", False, "企業 IT 硬件 Dashboard",
         "最新消息 × 規格 × 生命週期 × 全頁對比 × Gartner／Forrester／IDC 版圖 × 資安事件",
         f"{hw_count} 款產品 · 9 大類別 · {hw_families} 個 OS／韌體家族 · {hw_news} 則消息 · {hw_sec} 宗資安事件",
         "Gartner 32 份 · Forrester 10 份 · IDC 11 份｜每日 08:30 更新"),
        ("software.html", "Dashboard", False, "企業軟件 Dashboard",
         "最新消息 × 規格 × 生命週期（EOL／EOS） × 5＋5 版本與授權 × 市場版圖 × 資安事件",
         f"{sw_families} 個家族 · 12 類別 · {sw_versions:,} 條版本 · {sw_news} 則消息 · {sw_sec} 宗資安事件",
         f"5＋5 版本與授權 · Editions {sw_editions}｜每日 08:30 更新"),
        ("calculator.html", "小工具", True, "⚖️ IT 選型與授權計數機",
         "Microsoft 2027 地端加價試算 × 軟件授權計算與並列對比 × 硬件規格與生命週期選型",
         f"{sw_families} 個軟件家族 · {sw_editions:,} 個 Editions · {hw_count} 款硬件｜共用即時資料庫",
         "本地試算 · 支援貨幣匯率與釘選對比｜每日 08:30 同步"),
    ]
    for href, tag, wide, title, desc, stats, meta in specs:
        path = os.path.join(HERE, href)
        if os.path.exists(path):
            mtime = dt.datetime.fromtimestamp(os.path.getmtime(path), HKT)
            size = os.path.getsize(path) / 1048576
            updated = mtime.strftime("%Y-%m-%d %H:%M")
            size_txt = f"{size:.1f} MB"
        else:
            updated, size_txt = "未同步", "—"
        cards.append({"href": href, "tag": tag, "wide": wide, "title": title, "desc": desc,
                      "stats": stats, "meta": meta,
                      "updated": updated, "size": size_txt})
    return cards


# --------------------------------------------------------------------------
# Payload
# --------------------------------------------------------------------------

def build_payload():
    extra = ensure_hub_extra()
    products = load_hardware()
    sw_blob = load_software_blob()
    families = load_software_families(sw_blob)
    hw_news = (_read_json(os.path.join(DASH, "whats-new-hw.json"), {}) or {}).get("items") or []
    sw_news = sw_blob.get("whats_new") or []
    hw_events = load_hardware_events()
    sw_events = load_software_events(sw_blob)
    ext_events = load_external_events(extra)
    security = hw_events + sw_events + ext_events

    for ev in security:
        latest = _event_latest(ev)
        ev["latest"] = latest.isoformat() if latest else ""
        ev["recent"] = bool(latest and latest >= RECENT_FROM)
        ev["light"] = _event_light(ev, latest)
        # 深層連結：庫內事件可直接在對應 Dashboard 的資安事件分頁開啟
        ev["href"] = sec_href(ev.get("src"), ev.get("id"))
        ev["dash"] = {"hw": HW_PAGE, "sw": SW_PAGE}.get(ev.get("src"), "")
        ev["dash_label"] = {"hw": "硬件 Dashboard", "sw": "軟件 Dashboard"}.get(ev.get("src"), "")
        # 預先計好「最新動態」（原本由前端從 timeline 抽最後一筆；拆走 timeline 後仍可顯示）
        tl = ev.get("timeline") or []
        pick = None
        for t in tl:
            td = _parse_date(t.get("date"))
            if td is not None and td <= TODAY:
                pick = t
        if pick is None and tl:
            pick = tl[-1]
        ev["tl_last"] = (" · ".join([str(x) for x in ((pick or {}).get("date"), (pick or {}).get("event")) if x])) if pick else ""

    industry = load_industry_news(hw_news, sw_news, extra,
                                   {f["id"]: (f["vendor"], f["product"]) for f in families})
    eol_rows = build_eol_rows(products, families)

    fw_meta = (_read_json(os.path.join(DASH, "firmware-history.json"), {}) or {}).get("meta") or {}
    hw_families = int(fw_meta.get("family_count") or 0)
    hw_verified = ((_read_json(os.path.join(DASH, "whats-new-hw.json"), {}) or {}).get("meta") or {}).get("verified_on") or ""
    sw_meta = sw_blob.get("meta") or {}
    sw_versions = int(sw_meta.get("version_count") or sum(f["versions"] for f in families))

    # 首頁三欄用嘅排序
    sec_recent = sorted([e for e in security if e["recent"]],
                        key=lambda e: (0 if e["kev"] else 1,
                                       SEV_ORDER.get(e["severity"], 9),
                                       tuple(-ord(c) for c in (e["latest"] or ""))))
    news_recent = [n for n in industry
                   if (_parse_date(n["date"]) or dt.date(1970, 1, 1)) >= RECENT_FROM]

    meta = {
        "built": NOW.strftime("%Y-%m-%d %H:%M HKT"),
        "prog_version": program_version(),
        "today": TODAY.isoformat(),
        "today_ms": int(dt.datetime(TODAY.year, TODAY.month, TODAY.day,
                                    tzinfo=dt.timezone.utc).timestamp() * 1000),
        "recent_days": RECENT_DAYS,
        "recent_from": RECENT_FROM.isoformat(),
        "hw": {"products": len(products), "families": hw_families,
               "news": len(hw_news), "security": len(hw_events),
               "verified": hw_verified},
        "sw": {"families": len(families), "versions": sw_versions,
               "news": len(sw_news), "security": len(sw_events),
               "verified": str(sw_meta.get("verified_on") or "")},
        "ext": {"security": len(ext_events),
                "news": len([n for n in industry if n["src"] == "ext"])},
        "security_total": len(security),
        "security_recent": len(sec_recent),
        "light_days": LIGHT_DAYS,
        "lights": {
            "red": len([e for e in security if e["light"] == "red"]),
            "yellow": len([e for e in security if e["light"] == "yellow"]),
            "green": len([e for e in security if e["light"] == "green"]),
        },
        "industry_total": len(industry),
        "eol_total": len(eol_rows),
        "eol_hw": len([r for r in eol_rows if r["src"] == "hw"]),
        "eol_sw": len([r for r in eol_rows if r["src"] == "sw"]),
        "eol_near": len([r for r in eol_rows if "NEAR90" in r["flags"]]),
        "dashboards": dashboard_cards(len(products), len(families), sw_versions,
                                      len(hw_news), len(sw_news),
                                      len(hw_events), len(sw_events), hw_families,
                                      sum(len(f.get("editions") or []) for f in families)),
        "categories": list(NEWS_CATEGORY.items()),
        "sev_labels": SEV_LABEL,
        "src_labels": SRC_LABEL,
        "note": "資安事件時間線、EOL／EOS 日期與產品規格均直接取自兩個 Dashboard 的資料檔；"
                "廠商未公開者如實標示「未公布」，不以推測補值。",
    }

    return {
        "meta": meta,
        "products": products,
        "software": families,
        "security": security,
        "eol": eol_rows,
        "industry": industry,
        "home": {
            "sec": [e["id"] for e in sec_recent[:9]],
            "news": [n["id"] for n in news_recent[:9]],
        },
    }


# --------------------------------------------------------------------------
# HTML
# --------------------------------------------------------------------------

CSS = r"""
:root{
  --bg:#f4f5f7;--card:#fff;--ink:#171a21;--ink2:#3b4250;--muted:#6b7280;
  --line:#e3e6eb;--line2:#eff1f5;--blue:#1d4ed8;--blue-soft:#e8eefc;
  --red:#b42318;--red-soft:#fdeceb;--amber:#94600b;--amber-soft:#fff4e0;
  --green:#0d7a4d;--green-soft:#e7f6ee;--purple:#6d28d9;--purple-soft:#f2eafe;
  --slate:#334155;--slate-soft:#eef2f7;
  --shadow:0 1px 2px rgba(16,24,40,.06),0 4px 12px rgba(16,24,40,.05);
  --radius:12px;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans TC","PingFang HK","Microsoft JhengHei",Arial,sans-serif;
  font-size:14px;line-height:1.55;padding-bottom:48px}
a{color:var(--blue);text-decoration:none}
a:hover{text-decoration:underline}
button{font-family:inherit;font-size:inherit;color:inherit;cursor:pointer}
[hidden]{display:none !important}
.wrap{max-width:1240px;margin:0 auto;padding:0 16px}
.mono{font-family:var(--mono);font-size:12px}

/* header */
header.top{padding:22px 0 12px}
.brand{display:flex;gap:12px;align-items:center}
.brand .logo{width:42px;height:42px;border-radius:11px;display:grid;place-items:center;flex:0 0 auto}
.row{cursor:pointer}
.dcard-head{display:flex;align-items:center;gap:9px;margin-bottom:4px}
.dcard-logo{width:28px;height:28px;flex:0 0 auto;display:grid;place-items:center}
.dcard-logo svg{width:28px;height:28px}
.brand h1{font-size:19px;margin:0;line-height:1.25;letter-spacing:.2px}
.brand .sub{color:var(--muted);font-size:12.5px;margin:2px 0 0}
/* header status line：只有更新時間＋手動檢查 */
.topline{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:10px}
.stamp{font-size:12px;color:var(--muted);display:inline-flex;align-items:center;gap:6px}
.stamp b{color:var(--ink);font-family:var(--mono);font-size:11.5px;font-weight:600}
.chkbtn{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:#fff;
  border-radius:999px;padding:4px 12px;font-size:12.5px;font-weight:650;color:var(--ink2);
  box-shadow:var(--shadow)}
.chkbtn:hover{border-color:#b9cbf5;color:var(--blue)}
.chkbtn[disabled]{opacity:.6;cursor:default}
.chkmsg{flex-basis:100%;font-size:12px;color:var(--ink2);background:#f7f9fc;border:1px solid var(--line2);
  border-radius:8px;padding:6px 10px;line-height:1.5;margin-top:2px}
.chkmsg.ok{background:var(--green-soft);border-color:#c8e9d8;color:var(--green)}
.chkmsg.warn{background:var(--amber-soft);border-color:#f3e0b8;color:var(--amber)}

/* tabs */
nav.tabs{position:sticky;top:0;z-index:30;display:flex;gap:6px;overflow-x:auto;padding:9px 0 8px;
  background:rgba(244,245,247,.94);backdrop-filter:blur(8px);border-bottom:1px solid var(--line);
  scrollbar-width:none}
nav.tabs::-webkit-scrollbar{display:none}
nav.tabs button{flex:0 0 auto;border:1px solid var(--line);background:#fff;border-radius:999px;
  padding:7px 14px;font-size:13.5px;font-weight:600;color:var(--ink2);display:inline-flex;align-items:center;gap:7px}
nav.tabs button .cnt{font-size:11px;font-weight:700;background:var(--slate-soft);color:var(--slate);
  border-radius:999px;padding:1px 7px}
nav.tabs button.on{background:#1d2433;border-color:#1d2433;color:#fff}
nav.tabs button.on .cnt{background:rgba(255,255,255,.18);color:#fff}

main{padding-top:16px}
section.tab{display:none}
section.tab.on{display:block}

/* tabs on narrow screens */
@media(max-width:560px){
  body{font-size:13.5px}
  .wrap{padding:0 12px}
  nav.tabs{gap:5px}
  nav.tabs button{padding:6px 8px;font-size:12px;gap:4px}
  nav.tabs button .cnt{display:none}
  header.top{padding:16px 0 8px}
  .lightbtn .s{display:none}
}

/* generic panel / card */
.panel{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
  box-shadow:var(--shadow);overflow:hidden}
.panel-h{display:flex;align-items:center;gap:9px;padding:13px 15px;border-bottom:1px solid var(--line2);flex-wrap:wrap;
  cursor:pointer;-webkit-user-select:none;user-select:none}
.panel-h:hover h2{color:var(--blue)}
.panel-h:focus-visible{outline:2px solid #8aa8e8;outline-offset:-2px}
.panel-h h2{font-size:14.5px;margin:0;font-weight:750}
.panel-h .n{font-size:11.5px;color:var(--muted)}
.panel-h .grow{flex:1}
.panel-h .caret{margin-left:auto;color:var(--muted);font-size:11px;line-height:1}
.panel-b{padding:4px 0}
.panel-f{padding:10px 15px 13px;border-top:1px solid var(--line2)}
.panel.closed .panel-h{border-bottom:0}
.panel.closed .panel-b,.panel.closed .panel-f{display:none}
.rowmore{padding:8px 15px;font-size:11.5px;color:var(--muted)}
/* 時間範圍 segmented bar */
.winbar{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin:0 0 13px}
.winlab{font-size:11.5px;font-weight:700;color:var(--muted);letter-spacing:.03em}
.more{display:inline-flex;align-items:center;gap:6px;background:none;border:0;padding:0;
  color:var(--blue);font-weight:650;font-size:13px}
.more:hover{text-decoration:underline}

/* search */
.searchbox{background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);
  padding:14px 14px 12px;margin-bottom:16px}
.searchrow{display:flex;align-items:center;gap:9px;border:1px solid #cdd5e2;border-radius:11px;
  padding:9px 12px;background:#fbfcfe}
.searchrow:focus-within{border-color:#8aa8e8;box-shadow:0 0 0 3px rgba(29,78,216,.1)}
.searchrow .mag{font-size:15px;color:var(--muted)}
.searchrow input{flex:1;border:0;outline:0;background:transparent;font-size:14.5px;min-width:0;color:var(--ink)}
.searchrow .clear{border:0;background:var(--slate-soft);border-radius:999px;padding:2px 8px;font-size:11.5px;color:var(--ink2)}

.results{margin-top:13px;border-top:1px solid var(--line2);padding-top:11px}
.res-group{margin-bottom:12px}
.res-group:last-child{margin-bottom:0}
.res-head{display:flex;align-items:center;gap:8px;font-size:12px;font-weight:700;color:var(--ink2);
  letter-spacing:.02em;margin-bottom:6px}
.res-head .n{font-weight:600;color:var(--muted)}
.res{display:block;width:100%;text-align:left;border:1px solid var(--line2);background:#fff;
  border-radius:9px;padding:8px 11px;margin-bottom:5px}
.res:hover{border-color:#c7d2e5;background:#fbfcff}
.res .t{font-size:13.3px;font-weight:600;line-height:1.45}
.res .m{font-size:11.5px;color:var(--muted);margin-top:2px;display:flex;flex-wrap:wrap;gap:8px}
.res .m .mono{font-size:11px}
.res-empty{font-size:13px;color:var(--muted);padding:6px 2px}
a.res{color:var(--ink);text-decoration:none}
a.res:hover{text-decoration:none;border-color:#9fb6e6;background:#f3f7ff}
.res .go{color:var(--blue);font-weight:700;font-size:11.8px}
.res-more{font-size:12px;color:var(--muted);padding:2px 2px 4px;display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.res-go2{font-weight:700;font-size:12px;color:var(--blue)}
.res.is-viewed{opacity:.78}

/* 已看／上次查看 */
.b.b-viewed{background:#eef2f7;color:#5b6a80;border-color:#dfe5ee}
.b.b-last{background:#1d2433;color:#fff;border-color:#1d2433}
.row.is-viewed{opacity:.8}
.row.is-last-viewed{background:linear-gradient(90deg,#fff8e6,rgba(255,255,255,0));box-shadow:inset 3px 0 0 #d99a1a}
article.ev.is-viewed,article.eol.is-viewed,article.news.is-viewed{opacity:.86}
article.ev.is-last-viewed,article.eol.is-last-viewed,article.news.is-last-viewed{box-shadow:inset 3px 0 0 #d99a1a,var(--shadow)}

/* 由主頁跳入分頁時的返回條（sticky 喺 tabs 下面） */
.backhome{position:sticky;top:var(--tabsH,52px);z-index:26;display:flex;align-items:center;gap:10px;flex-wrap:wrap;
  background:linear-gradient(180deg,#fff8e6,#fffdf7);border:1px solid #ecd9a8;border-radius:11px;
  padding:8px 11px;margin:0 0 12px;box-shadow:0 4px 14px rgba(120,90,10,.08)}
.backhome-btn{display:inline-flex;align-items:center;gap:7px;border:1px solid #d99a1a;background:#fff;
  color:#7a5200;border-radius:999px;padding:6px 13px;font-size:13px;font-weight:750;white-space:nowrap}
.backhome-btn:hover{background:#fff6dd}
.backhome-last{font-size:11.5px;color:#8a7135;line-height:1.4;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1}
@media(max-width:560px){.backhome{padding:7px 9px;gap:7px}.backhome-last{flex-basis:100%;white-space:normal}}

/* 模態框主鏈接（直接開 Dashboard 內嘅產品／家族） */
.modal-go{display:inline-flex;align-items:center;gap:6px;background:#1d4ed8;color:#fff !important;
  border-radius:10px;padding:9px 14px;font-size:13.5px;font-weight:750;text-decoration:none}
.modal-go:hover{background:#1a44bd;text-decoration:none}
.golink{font-weight:700}

/* three columns */
.cols3{display:grid;gap:14px;grid-template-columns:repeat(3,minmax(0,1fr));align-items:start}
@media(max-width:1000px){.cols3{grid-template-columns:1fr}}

/* compact rows (home columns) */
.row{display:block;width:100%;text-align:left;border:0;border-bottom:1px solid var(--line2);
  background:none;padding:9px 15px}
.row:last-child{border-bottom:0}
.row:hover{background:#fafbff}
.row .l1{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:11.5px;color:var(--muted)}
.row .l2{font-size:13.2px;font-weight:600;line-height:1.45;margin-top:3px;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.row .l3{font-size:11.5px;color:var(--muted);margin-top:3px;display:flex;gap:8px;flex-wrap:wrap}

/* badges */
.b{display:inline-flex;align-items:center;gap:4px;border-radius:999px;padding:1px 8px;
  font-size:11px;font-weight:650;white-space:nowrap;border:1px solid transparent}
.b-crit{background:var(--red-soft);color:var(--red);border-color:#f6cdc9}
.b-high{background:#fff0e8;color:#b8490f;border-color:#f8d6c3}
.b-med{background:var(--amber-soft);color:var(--amber);border-color:#f3e0b8}
.b-low{background:#eef6ff;color:#1d4ed8;border-color:#d3e2f8}
.b-info{background:var(--slate-soft);color:var(--slate);border-color:#dbe3ee}
.b-kev{background:#b42318;color:#fff;border-color:#b42318}
.b-eol{background:#1d2433;color:#fff}
.b-eos{background:var(--amber-soft);color:var(--amber);border-color:#f3e0b8}
.b-near{background:var(--red-soft);color:var(--red);border-color:#f6cdc9}
.b-event{background:#f1f3f7;color:#475569;border-color:#e2e8f0}
.b-src{background:var(--blue-soft);color:var(--blue);border-color:#cfdcf5}
.b-src.ext{background:var(--purple-soft);color:var(--purple);border-color:#e0d0fb}
.b-st{background:#f3f5f9;color:var(--ink2);border-color:#e3e8f0}
.b-ok{background:var(--green-soft);color:var(--green);border-color:#c8e9d8}
.b-warn{background:var(--amber-soft);color:var(--amber);border-color:#f3e0b8}
.b-cat{background:#fff;color:var(--ink2);border-color:var(--line)}

/* 紅／黃／綠燈 */
.b-lt.red{background:var(--red-soft);color:var(--red);border-color:#f6cdc9}
.b-lt.yellow{background:var(--amber-soft);color:var(--amber);border-color:#f3e0b8}
.b-lt.green{background:var(--green-soft);color:var(--green);border-color:#c8e9d8}
.lights{display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:var(--card);
  border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);
  padding:10px 12px;margin-bottom:12px}
.lights .lab{font-size:11.5px;font-weight:700;color:var(--muted);letter-spacing:.03em}
.lightbtn{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:#fff;
  border-radius:999px;padding:5px 12px;font-size:12.5px;font-weight:700;color:var(--ink2)}
.lightbtn .s{font-weight:500;font-size:11px;color:var(--muted)}
.lightbtn .n{font-size:11.5px;font-weight:800;background:#f1f3f7;border-radius:999px;padding:0 7px}
.lightbtn.red .n{background:var(--red-soft);color:var(--red)}
.lightbtn.yellow .n{background:var(--amber-soft);color:var(--amber)}
.lightbtn.green .n{background:var(--green-soft);color:var(--green)}
.lightbtn.red.on{background:var(--red-soft);border-color:#f0b8b3;color:var(--red)}
.lightbtn.yellow.on{background:var(--amber-soft);border-color:#f0d49a;color:var(--amber)}
.lightbtn.green.on{background:var(--green-soft);border-color:#b9e2cb;color:var(--green)}
.lights .clearhint{font-size:11px;color:var(--muted)}

/* dashboard entry cards */
.dash{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));margin-top:18px}
a.dcard{display:block;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
  padding:16px 17px 14px;color:inherit;box-shadow:var(--shadow);transition:transform .12s,border-color .12s}
a.dcard:hover{transform:translateY(-2px);border-color:#c7d2e5;text-decoration:none}
@media(min-width:720px){a.dcard.dcard-wide{grid-column:1 / -1}}
a.dcard .tag{display:inline-block;font-size:11px;font-weight:650;color:var(--blue);background:var(--blue-soft);
  border-radius:999px;padding:2px 9px;margin-bottom:9px}
a.dcard .t{font-size:16px;font-weight:750;margin:0 0 4px}
a.dcard .d{color:var(--ink2);font-size:13px;margin:0 0 9px}
a.dcard .s{font-size:12.5px;color:var(--ink);background:#f7f9fc;border:1px solid var(--line2);
  border-radius:8px;padding:7px 10px;margin:0 0 8px;line-height:1.5}
a.dcard .m{font-size:11.5px;color:var(--muted);margin:0}

/* security events */
.toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:var(--card);
  border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);padding:11px 12px;margin-bottom:13px}
.toolbar .q{display:flex;align-items:center;gap:7px;border:1px solid #cdd5e2;border-radius:9px;
  padding:6px 10px;background:#fbfcfe;min-width:190px;flex:1}
.toolbar .q input{border:0;outline:0;background:transparent;font-size:13px;width:100%;min-width:0}
.seg{display:inline-flex;flex-wrap:wrap;gap:5px}
.seg button{border:1px solid var(--line);background:#fff;border-radius:999px;padding:4px 10px;font-size:12px;color:var(--ink2)}
.seg button.on{background:#1d2433;border-color:#1d2433;color:#fff;font-weight:650}
.fgroup{display:inline-flex;align-items:center;gap:7px;flex-wrap:nowrap}
.seglabel{font-size:11.5px;color:var(--muted);font-weight:700;letter-spacing:.03em;white-space:nowrap}
.seg button.on .n{color:#dbe3f0}
.seg .n{font-size:10.5px;color:var(--muted);margin-left:3px}
.b-adv{background:#f2f4f8;color:#334155;border-color:#dbe3ee;font-family:var(--mono);font-size:10.5px;font-weight:600}
.toggle{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;color:var(--ink2);
  border:1px solid var(--line);border-radius:999px;padding:4px 10px;background:#fff}
.toggle input{accent-color:#1d4ed8;margin:0}
.count{font-size:12.5px;color:var(--muted);margin:0 0 10px 2px}
.count b{color:var(--ink)}

.ev{background:var(--card);border:1px solid var(--line);border-radius:11px;box-shadow:var(--shadow);
  margin-bottom:9px;overflow:hidden;border-left:3px solid #cbd5e1}
.ev.sev-critical{border-left-color:#d92d20}
.ev.sev-high{border-left-color:#f0762b}
.ev.sev-medium{border-left-color:#e5a50a}
.ev.sev-low{border-left-color:#3b82f6}
.ev.sev-info{border-left-color:#94a3b8}
.ev.hl{box-shadow:0 0 0 3px rgba(29,78,216,.22),var(--shadow)}
.ev-h{display:block;width:100%;text-align:left;border:0;background:none;padding:11px 13px}
.ev-h:hover{background:#fafbff}
.ev-h .l1{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:11.5px;color:var(--muted)}
.ev-h .t{font-size:13.6px;font-weight:650;line-height:1.5;margin-top:4px}
.ev-h .t .caret{color:var(--muted);font-size:11px;margin-right:5px}
.ev-b{display:none;padding:0 14px 14px;border-top:1px dashed var(--line2)}
.ev.open .ev-b{display:block}
.ev-b .sum{font-size:13px;color:var(--ink2);margin:11px 0 10px}
.kv{display:grid;grid-template-columns:88px minmax(0,1fr);gap:5px 10px;font-size:12.5px;margin:0 0 10px}
.kv dt{color:var(--muted)}
.kv dd{margin:0;color:var(--ink)}
.tl{list-style:none;margin:0 0 11px;padding:0}
.tl li{position:relative;padding:0 0 9px 15px;font-size:12.5px}
.tl li::before{content:"";position:absolute;left:1px;top:6px;width:7px;height:7px;border-radius:50%;background:#9db2d4}
.tl li::after{content:"";position:absolute;left:4px;top:14px;bottom:0;width:1px;background:#e3e9f2}
.tl li:last-child{padding-bottom:0}
.tl li:last-child::after{display:none}
.tl .d{font-family:var(--mono);font-size:11.5px;color:var(--blue);margin-right:6px}
.tl .e{font-weight:650;margin-right:5px}
.tl .x{color:var(--ink2)}
.prods{display:flex;flex-wrap:wrap;gap:5px;margin:0 0 10px}
.prod-chip{font-size:11.5px;background:#f6f8fb;border:1px solid var(--line);border-radius:6px;padding:2px 7px;color:var(--ink2)}
.prod-chip b{font-weight:650;color:var(--ink)}
.srcline{font-size:12px;color:var(--muted);display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.tags{display:flex;flex-wrap:wrap;gap:5px;margin:9px 0 0}

/* eol rows */
.eol{background:var(--card);border:1px solid var(--line);border-radius:11px;box-shadow:var(--shadow);
  padding:11px 13px;margin-bottom:9px;border-left:3px solid #cbd5e1}
.eol.f-EOL{border-left-color:#1d2433}
.eol.f-EOS{border-left-color:#e5a50a}
.eol.f-NEAR90{border-left-color:#d92d20}
.eol.f-EVENT{border-left-color:#94a3b8}
.eol.hl{box-shadow:0 0 0 3px rgba(29,78,216,.22),var(--shadow)}
.eol .l1{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:11.5px;color:var(--muted)}
.eol .t{font-size:13.6px;font-weight:650;line-height:1.45;margin-top:3px}
.eol .meta{font-size:12px;color:var(--ink2);margin-top:3px}
.eol .dates{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:var(--ink2);margin-top:5px}
.eol .dates b{font-weight:650;color:var(--ink)}
.eol .note{font-size:12px;color:var(--muted);margin-top:5px;line-height:1.5}
.eol .note.clamp{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.eol .foot{display:flex;gap:10px;align-items:center;margin-top:6px;font-size:11.5px}
.eol button.more2{border:0;background:none;color:var(--blue);padding:0;font-weight:600}

/* news */
.news{background:var(--card);border:1px solid var(--line);border-radius:11px;box-shadow:var(--shadow);
  padding:12px 14px;margin-bottom:9px}
.news.hl{box-shadow:0 0 0 3px rgba(29,78,216,.22),var(--shadow)}
.news .l1{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:11.5px;color:var(--muted)}
.news h3{font-size:14px;font-weight:700;margin:5px 0 4px;line-height:1.45}
.news p{margin:0;font-size:12.8px;color:var(--ink2)}
.news p.clamp{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.news .foot{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:7px;font-size:11.5px}
.news button.more2{border:0;background:none;color:var(--blue);padding:0;font-weight:600}

/* modal */
.modal{position:fixed;inset:0;z-index:60;background:rgba(15,23,42,.42);display:flex;align-items:flex-end;
  justify-content:center;padding:0}
@media(min-width:720px){.modal{align-items:center;padding:24px}}
.modal-card{background:#fff;width:100%;max-width:760px;max-height:88vh;overflow:auto;
  border-radius:16px 16px 0 0;box-shadow:0 24px 60px rgba(15,23,42,.3)}
@media(min-width:720px){.modal-card{border-radius:16px}}
.modal-h{display:flex;align-items:flex-start;gap:10px;padding:15px 16px 11px;border-bottom:1px solid var(--line2);
  position:sticky;top:0;background:#fff}
.modal-h .t{font-size:15px;font-weight:750;margin:0;line-height:1.4;flex:1}
.modal-h .x{border:0;background:var(--slate-soft);border-radius:999px;width:30px;height:30px;font-size:15px;color:var(--ink2);flex:0 0 auto}
.modal-b{padding:13px 16px 20px}
.modal-b .kv{grid-template-columns:96px minmax(0,1fr)}
.modal-b .lab{font-size:11.5px;font-weight:700;color:var(--muted);letter-spacing:.04em;margin:14px 0 5px}
.modal-b ul{margin:0;padding-left:18px;font-size:12.8px;color:var(--ink2)}
.modal-b ul li{margin-bottom:3px}

footer.foot{margin-top:26px;padding-top:14px;border-top:1px solid var(--line);
  font-size:11.5px;color:var(--muted);line-height:1.6}
footer.foot b{color:var(--ink2)}
"""

JS = r"""
"use strict";
(function () {
  var D = DATA, M = D.meta;
  var STATE_KEY = 'sesame_hub_state_v1';
  var VIEW_KEY = 'sesame_hub_viewed_v1';
  var S = {tab:'home', hubQ:'', hubChip:'', secQ:'', secSrc:'all', secSev:'all',
           secKev:false, secWont:false, secLight:'', secOpen:{}, eolQ:'', eolSrc:'all',
           eolStatus:'all', eolOpen:{}, newsQ:'', newsCat:'all', newsOpen:{}, hubLimit:6,
           hubShow:{sec:50, product:50, eol:50, news:50}, hubGroups:null,
           secLimit:50, eolLimit:50, newsLimit:50, secFocus:'',
           homeWin:'7d', homeOpen:{sec:true, eol:true, news:true},
           rendered:{home:true},
           /* 狀態記憶（Fix 3）：已看／上次查看／主頁捲動位置／是否由主頁跳入 */
           viewed:{}, lastItem:null, homeScrollY:0, cameFromHome:false};
  var BOOTED = false;
  var RETURN_FROM_DASH = false;
  var PAGE_LIMIT = 50;   /* 漸進式渲染：每次顯示 50 筆 + 「顯示更多」 */
  var CFG = (typeof window !== 'undefined' && window.__HUB_CFG__) ? window.__HUB_CFG__ : {};

  /* ---------------- helpers ---------------- */
  function $(id){ return document.getElementById(id); }
  function esc(s){
    return String(s == null ? '' : s).replace(/[&<>"']/g, function(c){
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
    });
  }
  /* 來源摘要帶 Markdown 粗體（**x**），只轉粗體，不引入其他 HTML */
  function fmt(s){
    return esc(s).replace(/\*\*([^*]{1,120})\*\*/g, '<b>$1</b>');
  }
  function parseDate(s){
    if(!s) return null;
    var m = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(String(s));
    if(!m) return null;
    return Date.UTC(+m[1], +m[2]-1, +(m[3] || 1));
  }
  function daysFrom(s){
    var t = parseDate(s);
    if(t === null) return null;
    return Math.round((t - M.today_ms) / 86400000);
  }
  function daysTxt(d){
    if(d === null || d === undefined) return '—';
    if(d < 0) return '已過 ' + Math.abs(d) + ' 日';
    if(d === 0) return '今日';
    return '剩 ' + d + ' 日';
  }
  function norm(s){ return String(s == null ? '' : s).toLowerCase(); }
  function tokens(q){
    return norm(q).split(/\s+/).filter(function(t){ return t.length > 0; });
  }
  function allMatch(hay, toks){
    for(var i = 0; i < toks.length; i++){ if(hay.indexOf(toks[i]) < 0){ return false; } }
    return true;
  }
  function setHTML(id, html){ var el = $(id); if(el){ el.innerHTML = html; } }
  function setText(id, txt){ var el = $(id); if(el){ el.textContent = txt; } }

  /* ---------------- Phase A：150ms debounce + IME composition guard ---------------- */
  function bindSearchInput(el, apply){
    if(!el){ return; }
    var t = null, composing = false;
    function fire(){
      t = null;
      apply(el.value);
    }
    function schedule(){
      if(t){ clearTimeout(t); }
      t = setTimeout(fire, 150);
    }
    el.addEventListener('compositionstart', function(){ composing = true; });
    el.addEventListener('compositionend', function(){ composing = false; schedule(); });
    el.addEventListener('input', function(ev){
      if(composing || (ev && ev.isComposing)){ return; }
      schedule();
    });
    el.__cancelDebounce = function(){ if(t){ clearTimeout(t); t = null; } };
  }

  /* ---------------- Phase B：lazy detail loading (split JSON) ---------------- */
  var DETAIL = {sec:null, secErr:'', secPending:false, secCbs:[], prod:null, prodErr:'', prodPending:false, prodCbs:[]};
  function jsonFetch(url){
    return fetch(url).then(function(r){
      if(!r.ok){ throw new Error('HTTP ' + r.status); }
      return r.json();
    });
  }
  function runCbs(list){
    var cbs = list.splice(0, list.length);
    for(var i = 0; i < cbs.length; i++){
      try{ cbs[i](); }catch(e){}
    }
  }
  function loadSecDetail(cb){
    if(typeof cb === 'function'){ DETAIL.secCbs.push(cb); }
    if(DETAIL.sec){ runCbs(DETAIL.secCbs); return; }
    if(DETAIL.secPending){ return; }
    DETAIL.secErr = '';
    DETAIL.secPending = true;
    jsonFetch(CFG.secDetail || 'data/hub-sec-detail.json').then(function(map){
      DETAIL.secPending = false;
      DETAIL.sec = map || {};
      for(var i = 0; i < D.security.length; i++){
        var e = D.security[i], d = DETAIL.sec[e.id];
        if(d){
          if(d.timeline){ e.timeline = d.timeline; }
          if(d.summary !== undefined){ e.summary = d.summary; }
          if(d.patched !== undefined){ e.patched = d.patched; }
          if(d.source !== undefined){ e.source = d.source; }
          e._detail = true;
        }
      }
      runCbs(DETAIL.secCbs);
    }).catch(function(err){
      DETAIL.secPending = false;
      DETAIL.secErr = String((err && err.message) || err);
      runCbs(DETAIL.secCbs);
    });
  }
  function loadProdDetail(cb){
    if(typeof cb === 'function'){ DETAIL.prodCbs.push(cb); }
    if(DETAIL.prod){ runCbs(DETAIL.prodCbs); return; }
    if(DETAIL.prodPending){ return; }
    DETAIL.prodErr = '';
    DETAIL.prodPending = true;
    jsonFetch(CFG.prodDetail || 'data/hub-prod-detail.json').then(function(map){
      DETAIL.prodPending = false;
      DETAIL.prod = map || {};
      for(var id in DETAIL.prod){
        if(Object.prototype.hasOwnProperty.call(DETAIL.prod, id)){
          var p = PROD_BY_ID[id];
          if(p){
            var d = DETAIL.prod[id];
            if(d.spec !== undefined){ p.spec = d.spec; }
            if(d.note !== undefined){ p.note = d.note; }
            p._detail = true;
          }
        }
      }
      runCbs(DETAIL.prodCbs);
    }).catch(function(err){
      DETAIL.prodPending = false;
      DETAIL.prodErr = String((err && err.message) || err);
      runCbs(DETAIL.prodCbs);
    });
  }

  /* ---------------- 狀態記憶：sessionStorage（唔支援時暫存喺記憶體） ---------------- */
  var MEM = {};
  function storeGet(k){
    try{
      if(typeof sessionStorage !== 'undefined' && sessionStorage){
        var t = sessionStorage.getItem(k);
        if(t){ return JSON.parse(t); }
      }
    }catch(e){}
    return MEM[k] || null;
  }
  function storeSet(k, v){
    MEM[k] = v;
    try{
      if(typeof sessionStorage !== 'undefined' && sessionStorage){
        sessionStorage.setItem(k, JSON.stringify(v));
      }
    }catch(e){}
  }
  function saveState(){
    /* homePeriod 與 homeWin 同值（1d／7d(1w)／30d(1m)），保留兩個名稱方便閱讀舊紀錄 */
    storeSet(STATE_KEY, {hubQ:S.hubQ, hubChip:S.hubChip, homeWin:S.homeWin, homePeriod:S.homeWin,
      homeOpen:S.homeOpen, homeScrollY:S.homeScrollY, lastItem:S.lastItem, tab:S.tab});
  }
  function saveViewed(){
    storeSet(VIEW_KEY, {viewed:S.viewed, lastItem:S.lastItem});
  }
  function viewKey(kind, id){ return String(kind) + ':' + String(id); }
  function markViewed(kind, id, title){
    if(!id){ return; }
    S.viewed[viewKey(kind, id)] = 1;
    S.lastItem = {kind:String(kind), id:String(id), title:String(title || '')};
    saveViewed(); saveState();
  }
  function isViewed(kind, id){ return !!S.viewed[viewKey(kind, id)]; }
  function isLast(kind, id){
    return !!(S.lastItem && S.lastItem.kind === String(kind) && String(S.lastItem.id) === String(id));
  }
  function seenBadge(kind, id){
    if(!id){ return ''; }
    if(isLast(kind, id)){ return '<span class="b b-last">上次查看</span>'; }
    if(isViewed(kind, id)){ return '<span class="b b-viewed">已看</span>'; }
    return '';
  }
  function rowCls(kind, id){
    return 'row' + (isViewed(kind, id) ? ' is-viewed' : '') + (isLast(kind, id) ? ' is-last-viewed' : '');
  }
  function seenCls(kind, id){
    return (isViewed(kind, id) ? ' is-viewed' : '') + (isLast(kind, id) ? ' is-last-viewed' : '');
  }
  function scrollY(){
    return (typeof window.pageYOffset === 'number') ? window.pageYOffset : 0;
  }
  function captureScroll(){
    if(S.tab === 'home'){ S.homeScrollY = scrollY(); }
  }
  function restoreSaved(){
    var st = storeGet(STATE_KEY);
    if(st && typeof st === 'object'){
      if(typeof st.hubQ === 'string'){ S.hubQ = st.hubQ; }
      if(typeof st.hubChip === 'string'){ S.hubChip = st.hubChip; }
      var win0 = st.homeWin || st.homePeriod;
      if(win0 && WIN_DEF[win0]){ S.homeWin = win0; }
      if(st.homeOpen && typeof st.homeOpen === 'object'){
        ['sec','eol','news'].forEach(function(k){
          if(typeof st.homeOpen[k] === 'boolean'){ S.homeOpen[k] = st.homeOpen[k]; }
        });
      }
      if(typeof st.homeScrollY === 'number'){ S.homeScrollY = st.homeScrollY; }
      if(st.lastItem && st.lastItem.id){ S.lastItem = st.lastItem; }
    }
    var vw = storeGet(VIEW_KEY);
    if(vw && typeof vw === 'object'){
      if(vw.viewed && typeof vw.viewed === 'object'){ S.viewed = vw.viewed; }
      if(vw.lastItem && vw.lastItem.id){ S.lastItem = vw.lastItem; }
    }
  }
  function restoreHomeView(){
    var q = $('hubSearch');
    if(q && q.value !== S.hubQ){ q.value = S.hubQ; }
    renderHome();
    runHub();
    var y = S.homeScrollY || 0;
    if(y > 0){
      setTimeout(function(){ try{ window.scrollTo(0, y); }catch(e){} }, 30);
    }
  }
  function leaveForDash(){
    /* 去 hardware.html／software.html 之前，記住主頁位置與已看狀態 */
    captureScroll(); saveState(); saveViewed();
  }
  function sevBadge(sev){
    var map = {critical:'b-crit', high:'b-high', medium:'b-med', low:'b-low', info:'b-info'};
    return '<span class="b ' + (map[sev] || 'b-info') + '">' + esc(M.sev_labels[sev] || sev) + '</span>';
  }
  function srcBadge(src){
    return '<span class="b b-src' + (src === 'ext' ? ' ext' : '') + '">' +
      esc(M.src_labels[src] || src) + '</span>';
  }
  function catBadge(cat){
    var lab = '';
    for(var i = 0; i < M.categories.length; i++){ if(M.categories[i][0] === cat){ lab = M.categories[i][1]; } }
    return '<span class="b b-cat">' + esc(lab || cat) + '</span>';
  }
  function hashish(){
    var h = (location.hash || '').replace('#', '');
    h = /^(sec|eol|news|home)$/.test(h) ? h : 'home';
    if(h !== S.tab){ setTab(h, true, true); if(h === 'home'){ restoreHomeView(); } }
  }

  /* ---------------- tabs ---------------- */
  var TAB_IDS = {home:'tab-home', sec:'tab-sec', eol:'tab-eol', news:'tab-news'};
  function setTab(name, skipScroll, noHistory){
    if(!TAB_IDS[name]){ name = 'home'; }
    var prev = S.tab;
    if(prev === 'home' && name !== 'home'){ captureScroll(); }
    S.tab = name;
    S.cameFromHome = (name !== 'home' && prev === 'home');
    var btns = document.querySelectorAll('nav.tabs button');
    for(var i = 0; i < btns.length; i++){
      btns[i].className = (btns[i].getAttribute('data-tab') === name) ? 'on' : '';
    }
    for(var k in TAB_IDS){
      var el = $(TAB_IDS[k]);
      if(el){ el.className = 'tab' + (k === name ? ' on' : ''); }
    }
    if(!S.rendered[name]){
      if(name === 'sec'){ renderSec(); }
      else if(name === 'eol'){ renderEol(); }
      else if(name === 'news'){ renderNews(); }
    }
    /* 瀏覽器／Android 返回鍵：每次轉分頁都留一條 history 記錄，返回時返到上一頁 */
    if(!noHistory){
      var hashNow = (location.hash || '').replace('#', '');
      try{
        if(!BOOTED){
          history.replaceState({hubTab:name}, '', '#' + name);
        }else if(prev !== name || hashNow !== name){
          history.pushState({hubTab:name}, '', '#' + name);
        }
      }catch(e){}
    }
    updateBackBars();
    saveState();
    if(!skipScroll){ window.scrollTo({top:0, behavior:'smooth'}); }
  }

  /* 由主頁跳入分頁時的「← 返回主頁（剛才位置）」條 */
  function updateBackBars(){
    ['sec','eol','news'].forEach(function(k){
      var bar = $('backHome-' + k);
      if(!bar){ return; }
      var show = (S.tab === k && S.cameFromHome);
      if(bar.hidden !== !show){ bar.hidden = !show; }
      if(!show){ return; }
      var lab = $('backHomeLast-' + k);
      if(lab){
        lab.innerHTML = (S.lastItem && S.lastItem.title)
          ? '已記住主頁位置 · 上次查看：' + esc(S.lastItem.title)
          : '主頁的搜尋、時間範圍與捲動位置已記住';
      }
    });
  }

  function backHome(){
    setTab('home', true);
    restoreHomeView();
  }

  /* 返回條黏在 tabs 下面：量度 tabs 實際高度寫入 --tabsH（旋轉／改字體大小都跟） */
  function syncTabsHeight(){
    try{
      var nav = document.querySelector('nav.tabs');
      var root = document.documentElement;
      if(!nav || !root || !root.style || !root.style.setProperty || !nav.getBoundingClientRect){ return; }
      var h = nav.getBoundingClientRect().height;
      if(h > 0){ root.style.setProperty('--tabsH', Math.round(h) + 'px'); }
    }catch(e){}
  }

  function onPopState(ev){
    var tab = (ev && ev.state && ev.state.hubTab) ? ev.state.hubTab
      : ((location.hash || '').replace('#', '') || 'home');
    if(!TAB_IDS[tab]){ tab = 'home'; }
    setTab(tab, true, true);
    if(tab === 'home'){ restoreHomeView(); }
  }

  /* ---------------- index ---------------- */
  var IDX = [];
  var PROD_BY_ID = {};
  function buildIndex(){
    var i, e, n, p;
    /* Phase A：資料載入時一次過預建小寫搜尋索引 _q；每次按鍵只做 indexOf，不再逐次 concat／lowercase */
    for(i = 0; i < D.security.length; i++){
      e = D.security[i];
      e._q = norm([e.title, e.adv, e.cves.join(' '), e.status_label, e.patch_label, e.severity,
                   e.src, e.dash_label,
                   e.products.map(function(x){ return x.v + ' ' + x.m; }).join(' ')].join(' '));
      IDX.push({t:'sec', id:e.id, title:e.title, sub:[e.adv].concat(e.cves).slice(0,4).join(' · '),
        date:e.latest, sev:e.severity, kev:!!e.kev, st:e.status_label || '', cat:'', hay:e._q});
    }
    for(i = 0; i < D.products.length; i++){
      p = D.products[i]; p._id = 'p' + i; PROD_BY_ID[p._id] = p;
      p._q = norm([p.vendor, p.model, p.cat, p.category, p.tier, p.status, p.latest, p.port || ''].join(' '));
      IDX.push({t:'product', id:p._id, title:p.vendor + ' ' + p.model, st:p.status || '',
        sub:[p.cat, p.status, p.latest].filter(Boolean).join(' · '), date:p.verified, sev:'', kev:false, cat:'',
        href:p.href || '', go:'在硬件 Dashboard 開啟此產品', hay:p._q});
    }
    for(i = 0; i < D.software.length; i++){
      p = D.software[i]; p._id = 's' + i;
      p._q = norm([p.vendor, p.product, p.cat, p.category, p.status, p.latest, p.aliases,
                   p.status_note, p.next ? (p.next.version + ' ' + p.next.label) : ''].join(' '));
      IDX.push({t:'product', id:p._id, title:p.vendor + ' ' + p.product, st:p.status || '',
        sub:[p.cat, p.status, p.latest].filter(Boolean).join(' · '), date:p.verified, sev:'', kev:false, cat:'',
        href:p.href || '', go:'在軟件 Dashboard 開啟此家族', hay:p._q});
    }
    for(i = 0; i < D.eol.length; i++){
      e = D.eol[i];
      e._q = norm([e.name, e.vendor, e.cat, e.status, e.version, e.eos, e.eol, e.note, e.flags.join(' ')].join(' '));
      IDX.push({t:'eol', id:e.id, title:e.name, sub:[e.vendor, e.cat, e.status].filter(Boolean).join(' · '),
        date:e.eos_iso || e.eol_iso, sev:'', kev:false, cat:'', st:e.status || '',
        href:e.href || '', go:(e.src === 'sw' ? '在軟件 Dashboard 開啟此家族' : '在硬件 Dashboard 開啟此產品'),
        hay:e._q});
    }
    for(i = 0; i < D.industry.length; i++){
      n = D.industry[i];
      n._q = norm([n.title, n.summary, n.products.map(function(x){ return x.v + ' ' + x.m; }).join(' ')].join(' '));
      IDX.push({t:'news', id:n.id, title:n.title, sub:[n.date, n.vendor || ''].filter(Boolean).join(' · '),
        date:n.date, sev:'', kev:false, cat:n.cat, st:'', hay:n._q});
    }
  }

  /* ---------------- home search ---------------- */
  function facetMatch(it){
    var h = it.hay;
    switch(S.hubChip){
      case 'kev': return it.t === 'sec' && it.kev;
      case 'kb': return /kb\d{4,}/.test(h);
      case 'cve': return /cve-\d{4}-\d{3,}/.test(h);
      case 'eol': return it.t === 'eol' || (it.t === 'product' && /^(EOL|EOS Announced|90日內到期|已過期)$/.test(it.st || ''));
      case 'ma': return it.t === 'news' && it.cat === 'ma';
      default: return true;
    }
  }
  var GROUP_LABEL = {sec:'🛡️ 資安事件', product:'📦 產品規格', eol:'⏳ EOL · EOS', news:'📰 業界新聞'};
  var GROUP_TAB = {sec:'資安中心', eol:'EOL／EOS', news:'業界新聞'};

  /* ---------------- Phase C：Web Worker 搜尋（不可用時自動退回主執行緒） ---------------- */
  var WORKER = {w:null, ready:false, failed:false, seq:0, answered:0, timer:null};
  var HUB_DEBUG = {worker:false, workerReady:0, workerResult:0, workerFallback:0};
  if(typeof window !== 'undefined'){ window.__HUB_DEBUG__ = HUB_DEBUG; }
  function initWorker(){
    if(typeof Worker !== 'function' || !CFG.worker){ WORKER.failed = true; return; }
    try{
      var w = new Worker(CFG.worker);
      WORKER.w = w;
      w.onmessage = function(ev){
        var msg = ev && ev.data;
        if(!msg){ return; }
        if(msg.type === 'ready'){ WORKER.ready = true; HUB_DEBUG.workerReady++; return; }
        if(msg.type === 'result'){
          WORKER.answered = msg.id;
          HUB_DEBUG.workerResult++;
          if(WORKER.timer){ clearTimeout(WORKER.timer); WORKER.timer = null; }
          if(msg.id === WORKER.seq){ applyHubMatches(msg.ids || []); }
        }
      };
      w.onerror = function(){
        WORKER.failed = true; WORKER.ready = false; WORKER.w = null; HUB_DEBUG.workerFallback++;
        if(S.hubQ || S.hubChip){ runHubSync(); }
      };
      var rows = [];
      for(var i = 0; i < IDX.length; i++){
        var it = IDX[i];
        rows.push([it.t, it.id, it.hay, it.kev ? 1 : 0, it.st || '', it.cat || '']);
      }
      w.postMessage({type:'init', rows:rows});
    }catch(e){
      WORKER.failed = true; WORKER.w = null;
    }
  }
  function runHub(){
    var toks = tokens(S.hubQ);
    var active = toks.length > 0 || S.hubChip !== '';
    var box = $('hubResults');
    if(!active){ box.hidden = true; box.innerHTML = ''; S.hubGroups = null; return; }
    if(WORKER.w && WORKER.ready && !WORKER.failed){
      var seq = ++WORKER.seq;
      WORKER.w.postMessage({type:'search', id:seq, q:S.hubQ, chip:S.hubChip});
      if(WORKER.timer){ clearTimeout(WORKER.timer); }
      WORKER.timer = setTimeout(function(){
        if(WORKER.seq === seq && WORKER.answered !== seq){
          WORKER.failed = true; WORKER.w = null; HUB_DEBUG.workerFallback++; runHubSync();   /* worker 無回應 → 即時退回主執行緒 */
        }
      }, 900);
      return;
    }
    runHubSync();
  }
  function runHubSync(){
    var toks = tokens(S.hubQ);
    var ids = [];
    for(var i = 0; i < IDX.length; i++){
      var it = IDX[i];
      if(!facetMatch(it)){ continue; }
      if(toks.length && !allMatch(it.hay, toks)){ continue; }
      ids.push(i);
    }
    applyHubMatches(ids);
  }
  function applyHubMatches(ids){
    var groups = {sec:[], product:[], eol:[], news:[]};
    for(var i = 0; i < ids.length; i++){
      var it = IDX[ids[i]];
      if(it && groups[it.t]){ groups[it.t].push(it); }
    }
    S.hubGroups = groups;
    renderHubResults();
  }
  function renderHubResults(){
    var groups = S.hubGroups;
    var box = $('hubResults');
    if(!groups){ return; }
    var total = groups.sec.length + groups.product.length + groups.eol.length + groups.news.length;
    var out = [];
    out.push('<div class="res-head">搜尋結果<span class="n">' + total + ' 筆' +
      (S.hubChip ? ' · 快篩：' + chipLabel(S.hubChip) : '') +
      (S.hubQ ? ' · 「' + esc(S.hubQ) + '」' : '') + '</span></div>');
    if(!total){
      out.push('<div class="res-empty">無符合結果。可試：產品型號（如 FortiGate 60F）、CVE 編號、KB 編號、' +
        '廠商名（Cisco／HPE）、EOL、併購。</div>');
    }
    ['sec','product','eol','news'].forEach(function(k){
      var list = groups[k];
      if(!list.length){ return; }
      var lim = S.hubShow[k] || PAGE_LIMIT;
      out.push('<div class="res-group"><div class="res-head">' + GROUP_LABEL[k] +
        ' <span class="n">' + list.length + ' 筆</span></div>');
      var shown = list.slice(0, lim);
      shown.forEach(function(it){
        var meta = [];
        if(it.t === 'sec'){ meta.push(sevBadge(it.sev)); if(it.kev){ meta.push('<span class="b b-kev">CISA KEV</span>'); } }
        if(it.date){ meta.push('<span class="mono">' + (it.t === 'product' ? '查證 ' : '') + esc(it.date) + '</span>'); }
        if(seenBadge(it.t, it.id)){ meta.push(seenBadge(it.t, it.id)); }
        var seenCls = isViewed(it.t, it.id) ? ' is-viewed' : '';
        var inner = '<div class="t" style="display:flex;align-items:center;gap:6px">' +
          sesameLogoPair(it.sub || '', it.title || '', '') + '<span>' + esc(it.title) + '</span></div>' +
          '<div class="m"><span>' + esc(it.sub || '') + '</span>' + meta.join('') + '</div>';
        /* Fix 1：產品／EOL 搜尋結果直達 Dashboard 內嘅同一件產品（唔再只開首頁頁面） */
        if(it.href){
          out.push('<a class="res res-go' + seenCls + '" href="' + esc(it.href) + '" data-hub-go' +
            ' data-kind="' + esc(it.t) + '" data-id="' + esc(it.id) + '" data-title="' + esc(it.title) + '">' +
            inner + '<div class="m"><span class="go">' + esc(it.go || '開啟詳情') + ' →</span></div></a>');
        }else{
          out.push('<button class="res' + seenCls + '" data-act="res" data-t="' + it.t + '" data-id="' + esc(it.id) + '">' +
            inner + '</button>');
        }
      });
      if(list.length > shown.length){
        out.push('<button class="res list-more" type="button" data-act="hubmore" data-t="' + k + '">▼ 顯示更多' +
          GROUP_LABEL[k].replace(/^\S+\s/, '') + '（還有 ' + (list.length - shown.length) + ' 筆，每次載入 50 筆）</button>');
      }
      if(k === 'product'){
        if(list.length > 6){
          /* 產品搜尋：亦可直接去兩個 Dashboard 用同一關鍵字搜尋（?q= 深層連結） */
          var qEnc = encodeURIComponent(S.hubQ || '');
          out.push('<div class="res-more">共 ' + list.length + ' 筆 — 在 Dashboard 睇全部：' +
            '<a class="res-go2" href="hardware.html?q=' + qEnc + '&from=hub" data-hub-go data-kind="product" data-id="">' +
            '硬件 Dashboard 搜尋 →</a>' +
            '<a class="res-go2" href="software.html?q=' + qEnc + '&from=hub" data-hub-go data-kind="product" data-id="">' +
            '軟件 Dashboard 搜尋 →</a></div>');
        }
      }else if(GROUP_TAB[k]){
        out.push('<div class="res-more">在' + GROUP_TAB[k] + '分頁睇全部：' +
          '<button class="res-go2" type="button" style="border:0;background:none;padding:0" data-act="resmore" data-t="' + k + '">切換到' +
          GROUP_TAB[k] + '查看全部 →</button></div>');
      }
      out.push('</div>');
    });
    box.innerHTML = out.join('');
    box.hidden = false;
  }
  function chipLabel(c){
    return {kev:'CISA KEV', kb:'KB', cve:'CVE', eol:'EOL', ma:'併購'}[c] || c;
  }

  /* ---------------- home columns ---------------- */
  var SEC_BY_ID = {}, EOL_BY_ID = {}, NEWS_BY_ID = {};
  var WIN_DEF = {'1d':{w:1, label:'1 日'}, '7d':{w:7, label:'7 日'}, '1w':{w:7, label:'1 星期'},
                 '30d':{w:30, label:'30 日'}, '1m':{w:30, label:'1 個月'}};
  var SEV_RANK = {critical:0, high:1, medium:2, low:3, info:4};
  var LIGHT_RANK = {red:0, yellow:1, green:2};
  var HOME_LIMIT = 12;

  function winCfg(){ return WIN_DEF[S.homeWin] || WIN_DEF['7d']; }
  function withinWin(dateStr, w){
    var d = daysFrom(dateStr);
    return d !== null && Math.abs(d) <= w;
  }
  function lightBadge(l){
    var t = {red:'🔴 紅燈', yellow:'🟡 黃燈', green:'🟢 綠燈'}[l];
    return t ? '<span class="b b-lt ' + l + '">' + t + '</span>' : '';
  }
  function homeSecRows(w){
    var list = D.security.filter(function(e){ return withinWin(e.latest, w); });
    list.sort(function(a, b){
      var la = LIGHT_RANK[a.light] === undefined ? 3 : LIGHT_RANK[a.light];
      var lb = LIGHT_RANK[b.light] === undefined ? 3 : LIGHT_RANK[b.light];
      if(la !== lb){ return la - lb; }
      if(a.kev !== b.kev){ return a.kev ? -1 : 1; }
      var sa = SEV_RANK[a.severity] === undefined ? 9 : SEV_RANK[a.severity];
      var sb = SEV_RANK[b.severity] === undefined ? 9 : SEV_RANK[b.severity];
      if(sa !== sb){ return sa - sb; }
      return String(a.latest) < String(b.latest) ? 1 : (String(a.latest) > String(b.latest) ? -1 : 0);
    });
    return list;
  }
  function homeEolRows(w){
    var out = [];
    D.eol.forEach(function(r){
      var best = null;
      function consider(d){
        if(d === null || d === undefined){ return; }
        if(Math.abs(d) > w){ return; }
        if(best === null || Math.abs(d) < Math.abs(best)){ best = d; }
      }
      consider(daysFrom(r.eos_iso));
      consider(daysFrom(r.eol_iso));
      consider((r.days === null || r.days === undefined) ? null : r.days);
      if(best !== null){ out.push({r:r, k:best}); }
    });
    out.sort(function(a, b){
      var fa = a.k < 0 ? 1 : 0, fb = b.k < 0 ? 1 : 0;   // 未來到期排先，再按距今日遠近
      if(fa !== fb){ return fa - fb; }
      if(Math.abs(a.k) !== Math.abs(b.k)){ return Math.abs(a.k) - Math.abs(b.k); }
      return String(a.r.name) < String(b.r.name) ? -1 : 1;
    });
    return out.map(function(x){ return x.r; });
  }
  function homeNewsRows(w){
    return D.industry.filter(function(n){ return withinWin(n.date, w); })
      .sort(function(a, b){ return String(a.date) < String(b.date) ? 1 : -1; });
  }
  function renderHome(){
    var i;
    var cfg = winCfg(), w = cfg.w, lab = cfg.label;

    ['sec','eol','news'].forEach(function(k){
      var p = $('panel-' + k);
      if(p){ p.className = 'panel' + (S.homeOpen[k] ? '' : ' closed'); }
      var h = $('panelh-' + k);
      if(h){ h.setAttribute('aria-expanded', S.homeOpen[k] ? 'true' : 'false'); }
      var c = $('caret-' + k);
      if(c){ c.textContent = S.homeOpen[k] ? '▾' : '▸'; }
    });
    setSecSeg('homeWin', S.homeWin);

    for(i = 0; i < D.security.length; i++){ SEC_BY_ID[D.security[i].id] = D.security[i]; }
    for(i = 0; i < D.eol.length; i++){ EOL_BY_ID[D.eol[i].id] = D.eol[i]; }
    for(i = 0; i < D.industry.length; i++){ NEWS_BY_ID[D.industry[i].id] = D.industry[i]; }

    // 資安：先按燈號（紅→黃→綠），再 KEV、嚴重度、日期新→舊
    function prodHrefFallback(v, m, srcHint){
      var vn = String(v || '').toLowerCase(), i;
      if(srcHint !== 'sw'){
        for(i = 0; i < D.products.length; i++){
          var hp = D.products[i];
          if(vn && String(hp.vendor||'').toLowerCase().indexOf(vn) >= 0){
            if(m && String(hp.model||'').toLowerCase().indexOf(String(m).toLowerCase()) >= 0){
              return hp.href;
            }
          }
        }
        if(vn){
          for(i = 0; i < D.products.length; i++){
            if(String(D.products[i].vendor||'').toLowerCase().indexOf(vn) >= 0){
              return 'hardware.html?q=' + encodeURIComponent(v) + '&from=hub';
            }
          }
        }
      }
      if(srcHint !== 'hw'){
        for(i = 0; i < D.software.length; i++){
          var sp = D.software[i];
          if(vn && String(sp.vendor||'').toLowerCase().indexOf(vn) >= 0){
            if(m && String(sp.product||'').toLowerCase().indexOf(String(m).toLowerCase()) >= 0){
              return sp.href;
            }
          }
        }
        if(vn){
          for(i = 0; i < D.software.length; i++){
            if(String(D.software[i].vendor||'').toLowerCase().indexOf(vn) >= 0){
              return 'software.html?q=' + encodeURIComponent(v) + '&from=hub';
            }
          }
        }
      }
      return '';
    }
    function makeLogoTag(v, m, href, srcHint, kind, id, title){
      var label = [v, m].filter(Boolean).join(' · ') || v || m;
      if(!label){ return ''; }
      var url = href || prodHrefFallback(v, m, srcHint);
      var icon = sesameLogoPair(v, m, '');
      if(url){
        return '<a class="logo-tag" href="' + esc(url) + '" data-hub-go data-kind="' + esc(kind||'') +
          '" data-id="' + esc(id||'') + '" data-title="' + esc(title||label) + '" title="前往 Dashboard 查看 ' + esc(label) + '">' +
          icon + '<span class="lt-name">' + esc(label) + '</span><span class="lt-arr">↗</span></a>';
      }
      return '<span class="logo-tag">' + icon + '<span class="lt-name">' + esc(label) + '</span></span>';
    }
    function itemLogoTags(item, maxTags, kind){
      var prods = item.products || [];
      var seen = {}, tags = [];
      for(var j = 0; j < prods.length; j++){
        var p = prods[j];
        var key = (p.v||'') + '|' + (p.m||'');
        if(seen[key]){ continue; }
        seen[key] = true;
        var t = makeLogoTag(p.v, p.m, p.href, item.src, kind, item.id, item.title);
        if(t){ tags.push(t); }
        if(maxTags && tags.length >= maxTags){ break; }
      }
      if(!tags.length){
        var fallbackIcon = sesameLogoPair(item.title || '', item.adv || '', '');
        if(fallbackIcon){
          var slug = window.sesameLogoSlug ? window.sesameLogoSlug(item.title || '') : '';
          var url2 = slug ? prodHrefFallback(slug, '', item.src) : '';
          if(url2){
            tags.push('<a class="logo-tag" href="' + esc(url2) + '" data-hub-go data-kind="' + esc(kind||'') +
              '" data-id="' + esc(item.id||'') + '" data-title="' + esc(item.title||'') + '">' +
              fallbackIcon + '<span class="lt-name">' + esc(slug.toUpperCase()) + '</span><span class="lt-arr">↗</span></a>');
          }
        }
      }
      if(maxTags && prods.length > maxTags){
        tags.push('<span class="logo-tag">+' + (prods.length - maxTags) + '</span>');
      }
      return tags.length ? '<div class="logo-tags">' + tags.join('') + '</div>' : '';
    }
    window.__makeLogoTag = makeLogoTag;
    window.__itemLogoTags = itemLogoTags;

    var secList = homeSecRows(w);
    var secEl = secList.slice(0, HOME_LIMIT).map(function(x){
      var leadLogo = (x.products && x.products.length)
        ? sesameLogoPair(x.products[0].v, x.products[0].m, '')
        : sesameLogoImg(x.title, '', x.title);
      return '<div class="' + rowCls('sec', x.id) + '" role="button" tabindex="0" data-act="open-sec" data-id="' + esc(x.id) + '">' +
        '<div class="l1">' + leadLogo + lightBadge(x.light) + sevBadge(x.severity) +
        (x.kev ? '<span class="b b-kev">KEV</span>' : '') +
        '<span class="mono">' + esc(x.latest) + '</span>' +
        '<span class="b b-st">' + esc(x.status_label) + '</span>' + seenBadge('sec', x.id) + '</div>' +
        '<div class="l2">' + esc(x.title) + '</div>' +
        itemLogoTags(x, 2, 'sec') +
        '<div class="l3"><span>' + esc(x.adv) + '</span><span>' + esc(SRC_LABEL(x.src)) + '</span>' +
        (x.cves.length && x.cves[0] !== x.adv ? '<span>' + esc(x.cves[0]) + (x.cves.length > 1 ? ' +' + (x.cves.length - 1) : '') + '</span>' : '') +
        (tlLast(x) ? '<span>最新：' + esc(tlLast(x)) + '</span>' : '') +
        '</div></div>';
    });
    if(secList.length > HOME_LIMIT){
      secEl.push('<div class="rowmore">另有 ' + (secList.length - HOME_LIMIT) + ' 宗，按下方「查看全部資安事件」。</div>');
    }
    setHTML('homeSec', secEl.join('') || '<div class="res-empty" style="padding:12px 15px">近 ' + lab + '無更新嘅資安事件。</div>');

    // EOL／EOS：eos／eol 日期（或生命週期事件日期）喺窗內
    var eolRows = homeEolRows(w);
    var eolEl = eolRows.slice(0, HOME_LIMIT).map(function(r){
      var noDate = !r.eos && !r.eol;
      var eolTag = makeLogoTag(r.vendor, r.name, r.href, r.src, 'eol', r.id, r.vendor + ' ' + r.name);
      return '<div class="' + rowCls('eol', r.id) + '" role="button" tabindex="0" data-act="open-eol" data-id="' + esc(r.id) + '">' +
        '<div class="l1">' + sesameLogoPair(r.vendor, r.name, '') + flagBadge(r) + '<span>' + esc(r.icon) + ' ' + esc(r.cat) + '</span>' +
        '<span>' + esc(r.vendor) + '</span>' + seenBadge('eol', r.id) + '</div>' +
        '<div class="l2">' + esc(r.name) + '</div>' +
        (eolTag ? '<div class="logo-tags">' + eolTag + '</div>' : '') +
        '<div class="l3">' + (noDate ? '' : dateSummary(r)) +
        (noDate && r.verified ? '<span>查證 <b class="mono">' + esc(r.verified) + '</b></span>' : '') + '</div></div>';
    });
    if(eolRows.length > HOME_LIMIT){
      eolEl.push('<div class="rowmore">另有 ' + (eolRows.length - HOME_LIMIT) + ' 項，按下方「查看全部 EOL／EOS」。</div>');
    }
    setHTML('homeEol', eolEl.join('') || '<div class="res-empty" style="padding:12px 15px">近 ' + lab + '無到期或新增 EOL／EOS 項目</div>');

    var newsRows = homeNewsRows(w);
    var newsEl = newsRows.slice(0, HOME_LIMIT).map(function(n){
      var leadN = (n.products && n.products.length)
        ? sesameLogoPair(n.products[0].v, n.products[0].m, '')
        : sesameLogoImg(n.title, '', n.title);
      return '<div class="' + rowCls('news', n.id) + '" role="button" tabindex="0" data-act="open-news" data-id="' + esc(n.id) + '">' +
        '<div class="l1">' + leadN + catBadge(n.cat) + '<span class="mono">' + esc(n.date) + '</span>' + seenBadge('news', n.id) + '</div>' +
        '<div class="l2">' + esc(n.title) + '</div>' +
        itemLogoTags(n, 2, 'news') +
        '<div class="l3"><span>' + esc(vendorLine(n)) + '</span><span>' + esc(SRC_LABEL(n.src)) + '</span></div></div>';
    });
    if(newsRows.length > HOME_LIMIT){
      newsEl.push('<div class="rowmore">另有 ' + (newsRows.length - HOME_LIMIT) + ' 則，按下方「查看全部業界新聞」。</div>');
    }
    setHTML('homeNews', newsEl.join('') || '<div class="res-empty" style="padding:12px 15px">近 ' + lab + '無業界新聞。</div>');

    setText('homeSecN', secList.length + ' 宗 · ' + lab + '內');
    setText('homeEolN', eolRows.length + ' 項 · ' + lab + '內');
    setText('homeNewsN', newsRows.length + ' 則 · ' + lab + '內');
    setText('cntSec', M.security_total);
    setText('cntEol', M.eol_total);
    setText('cntNews', M.industry_total);

    var DASH_SVGS = {
      'hardware.html': window.__DASH_SVGS.hw,
      'software.html': window.__DASH_SVGS.sw,
      'calculator.html': window.__DASH_SVGS.calc
    };
    var cards = M.dashboards.map(function(c){
      return '<a class="dcard' + (c.wide ? ' dcard-wide' : '') + '" href="' + esc(c.href) + '">' +
        '<div class="dcard-head"><span class="dcard-logo">' + (DASH_SVGS[c.href] || '') + '</span>' +
        '<span class="tag">' + esc(c.tag || 'Dashboard') + '</span></div>' +
        '<p class="t">' + esc(c.title) + '</p>' +
        '<p class="d">' + esc(c.desc) + '</p>' +
        '<p class="s">' + esc(c.stats) + '</p>' +
        '<p class="m">' + esc(c.meta) + ' · 更新 ' + esc(c.updated) + ' · ' + esc(c.size) + '</p></a>';
    });
    setHTML('dashCards', cards.join(''));
  }
  function togglePanel(name){
    if(!S.homeOpen.hasOwnProperty(name)){ return; }
    S.homeOpen[name] = !S.homeOpen[name];
    renderHome();
  }
  function tlLast(e){
    /* timeline 已拆去 hub-sec-detail.json：核心資料用預先計好的 tl_last；詳情載入後用完整 timeline */
    if(!e.timeline){ return e.tl_last || ''; }
    var tl = e.timeline;
    if(!tl.length){ return e.tl_last || ''; }
    var pick = null;
    for(var i = 0; i < tl.length; i++){
      var d = daysFrom(tl[i].date);
      if(d !== null && d <= 0){ pick = tl[i]; }   // 未來嘅限期唔算「最新動態」
    }
    if(!pick){ pick = tl[tl.length - 1]; }
    return [pick.date, pick.event].filter(Boolean).join(' · ');
  }
  function SRC_LABEL(s){ return M.src_labels[s] || s; }
  function vendorLine(n){
    var vs = [];
    n.products.forEach(function(p){ if(p.v && vs.indexOf(p.v) < 0){ vs.push(p.v); } });
    if(!vs.length && n.products.length === 1){ return n.products[0].m; }
    return vs.slice(0, 4).join(' · ');
  }
  function flagBadge(r){
    var out = [];
    if(r.flags.indexOf('EOL') >= 0){ out.push('<span class="b b-eol">EOL 終止支援</span>'); }
    if(r.flags.indexOf('EOS') >= 0){ out.push('<span class="b b-eos">EOS Announced</span>'); }
    if(r.flags.indexOf('NEAR90') >= 0){ out.push('<span class="b b-near">90 日內</span>'); }
    if(r.flags.indexOf('EVENT') >= 0 && r.flags.length === 1){ out.push('<span class="b b-event">生命週期事件</span>'); }
    if(!out.length){ out.push('<span class="b b-st">' + esc(r.status) + '</span>'); }
    return out.join(' ');
  }
  function dateSummary(r){
    var out = [];
    if(r.eos){ out.push('<span>EoS <b class="mono" title="' + esc(r.eos) + '">' + esc(shortD(r.eos)) + '</b></span>'); }
    if(r.eol){ out.push('<span>EoL <b class="mono" title="' + esc(r.eol) + '">' + esc(shortD(r.eol)) + '</b></span>'); }
    if(r.days !== null && r.days !== undefined && r.flags.indexOf('EOL') < 0){ out.push('<span>' + daysTxt(r.days) + '</span>'); }
    if(!out.length){ out.push('<span>日期未公布</span>'); }
    return out.join('');
  }
  function shortD(s){
    s = String(s || '');
    return s.length > 40 ? s.slice(0, 38) + '…' : s;
  }

  /* ---------------- security tab ---------------- */
  function secFiltered(ignoreSev, ignoreLight){
    var toks = tokens(S.secQ);
    return D.security.filter(function(e){
      if(S.secSrc !== 'all' && e.src !== S.secSrc){ return false; }
      if(!ignoreSev && S.secSev !== 'all' && e.severity !== S.secSev){ return false; }
      if(!ignoreLight && S.secLight && e.light !== S.secLight){ return false; }
      if(S.secKev && !e.kev){ return false; }
      if(S.secWont && e.status !== 'wont_fix'){ return false; }
      if(toks.length && !allMatch(e._q || '', toks)){ return false; }
      return true;
    });
  }
  function renderSec(){
    S.rendered['sec'] = true;
    var list = secFiltered();
    var total = list.length;
    var lim = Math.min(S.secLimit || PAGE_LIMIT, total);
    setText('secCount', '顯示 ' + lim + ' / ' + total + ' 宗' + (total !== D.security.length ? '（庫內共 ' + D.security.length + ' 宗）' : ''));
    var html = list.slice(0, lim).map(function(e){
      var isOpen = !!S.secOpen[e.id];
      var open = isOpen ? ' open' : '';
      var leadSec = (e.products && e.products.length)
        ? sesameLogoPair(e.products[0].v, e.products[0].m, '')
        : sesameLogoImg(e.title, '', e.title);
      var body = '';
      if(isOpen){
        if(e._detail){
          var tl = (e.timeline || []).map(function(t){
            return '<li><span class="d">' + esc(t.date || '—') + '</span>' +
              (t.event ? '<span class="e">' + esc(t.event) + '</span>' : '') +
              '<span class="x">' + esc(t.detail) + '</span></li>';
          }).join('');
          var prods = e.products.slice(0, 40).map(function(p){
            if(window.__makeLogoTag){
              return window.__makeLogoTag(p.v, p.m, p.href, e.src, 'sec', e.id, e.title);
            }
            return '<span class="prod-chip">' + (p.v ? '<b>' + esc(p.v) + '</b> ' : '') + esc(p.m) + '</span>';
          }).join('');
          if(e.products.length > 40){ prods += '<span class="prod-chip">+' + (e.products.length - 40) + '</span>'; }
          var tags = [];
          if(e.kev){ tags.push('<span class="b b-kev">CISA KEV' + (e.kev_due ? ' · 限期 ' + esc(e.kev_due) : '') + '</span>'); }
          e.cves.slice(0, 8).forEach(function(c){ tags.push('<span class="b b-info mono">' + esc(c) + '</span>'); });
          if(e.cves.length > 8){ tags.push('<span class="b b-info">+' + (e.cves.length - 8) + '</span>'); }
          var src = e.source && e.source.url
            ? '<a href="' + esc(e.source.url) + '" target="_blank" rel="noopener">' + esc(e.source.label || e.source.url) + '</a>'
            : esc((e.source && e.source.label) || '');
          body = '<p class="sum">' + fmt(e.summary) + '</p>' +
            '<dl class="kv">' +
              '<dt>首次發現</dt><dd>' + esc(e.first_seen || '未公布') + '</dd>' +
              '<dt>修補狀態</dt><dd>' + esc(e.patch_label) + '</dd>' +
              (e.patched ? '<dt>修補版本</dt><dd>' + esc(e.patched) + '</dd>' : '') +
              (e.cvss !== null && e.cvss !== undefined ? '<dt>CVSS</dt><dd>' + esc(e.cvss) + '</dd>' : '') +
              (e.kev_due ? '<dt>KEV 限期</dt><dd>' + esc(e.kev_due) + '</dd>' : '') +
              '<dt>最後更新</dt><dd>' + esc(e.latest || '未公布') + '</dd>' +
            '</dl>' +
            (tl ? '<div class="lab" style="font-size:11.5px;font-weight:700;color:#6b7280;margin:0 0 6px">完整時間線</div><ol class="tl">' + tl + '</ol>' : '') +
            (prods ? '<div class="lab" style="font-size:11.5px;font-weight:700;color:#6b7280;margin:0 0 6px">受影響產品（' + e.products.length + '）</div><div class="prods">' + prods + '</div>' : '') +
            (tags.length ? '<div class="tags">' + tags.join('') + '</div>' : '') +
            '<div class="srcline" style="margin-top:10px">來源：' + (src || '未提供') + '</div>' +
            (e.href ? '<div class="srcline" style="margin-top:8px"><a class="golink" href="' + esc(e.href) + '"' +
              ' data-hub-go data-kind="sec" data-id="' + esc(e.id) + '" data-title="' + esc(e.title) + '">' +
              '在' + esc(e.dash_label || 'Dashboard') + ' 開啟此公告 →</a></div>' : '');
        }else{
          body = '<div class="ev-load">' + (DETAIL.secErr
            ? '完整內容載入失敗：' + esc(DETAIL.secErr)
            : '⏳ 正在載入完整時間線與詳情…') + '</div>';
        }
      }
      return '<article class="ev sev-' + esc(e.severity) + open + seenCls('sec', e.id) + '" id="ev-' + esc(e.id) + '">' +
        '<button class="ev-h" data-act="ev" data-id="' + esc(e.id) + '">' +
          '<div class="l1"><span class="caret">' + (open ? '▾' : '▸') + '</span>' +
            leadSec + lightBadge(e.light) + sevBadge(e.severity) + srcBadge(e.src) +
            (e.adv ? '<span class="b b-adv">' + esc(e.adv) + '</span>' : '') +
            (e.kev ? '<span class="b b-kev">KEV</span>' : '') +
            '<span class="b b-st">' + esc(e.status_label) + '</span>' +
            '<span>' + esc(e.latest) + '</span>' + seenBadge('sec', e.id) + '</div>' +
          '<div class="t">' + esc(e.title) + '</div>' +
        '</button>' +
        '<div class="ev-b">' + body + '</div></article>';
    });
    if(total > lim){
      html.push('<button class="list-more" type="button" data-act="listmore" data-list="sec">▼ 顯示更多資安事件（還有 ' + (total - lim) + ' 宗，每次載入 50 宗）</button>');
    }
    setHTML('secList', html.join('') || '<div class="res-empty">無符合條件嘅資安事件。</div>');
    var sevCounts = {critical:0, high:0, medium:0, low:0, info:0};
    secFiltered(true).forEach(function(e){ if(sevCounts[e.severity] !== undefined){ sevCounts[e.severity]++; } });
    Object.keys(sevCounts).forEach(function(k){
      var el = $('sevN_' + k);
      if(el){ if(el.parentNode){ el.parentNode.hidden = sevCounts[k] === 0; } }
      setText('sevN_' + k, sevCounts[k]);
    });
    setText('secSrcN_hw', D.meta.hw.security);
    setText('secSrcN_sw', D.meta.sw.security);
    setText('secSrcN_ext', D.meta.ext.security);

    // 紅／黃／綠燈：數字跟隨其他篩選（來源、搜尋、KEV…），但不受燈號本身影響
    var lc = {red:0, yellow:0, green:0};
    secFiltered(true, true).forEach(function(e){ if(lc[e.light] !== undefined){ lc[e.light]++; } });
    ['red','yellow','green'].forEach(function(k){
      setText('lightN_' + k, lc[k]);
      var b = $('lightBtn_' + k);
      if(b){ b.className = 'lightbtn ' + k + (S.secLight === k ? ' on' : ''); }
    });
    var hint = $('lightHint');
    if(hint){ hint.hidden = !S.secLight; }
  }

  /* ---------------- eol tab ---------------- */
  function eolFiltered(){
    var toks = tokens(S.eolQ);
    return D.eol.filter(function(r){
      if(S.eolSrc !== 'all' && r.src !== S.eolSrc){ return false; }
      if(S.eolStatus !== 'all' && r.flags.indexOf(S.eolStatus) < 0){ return false; }
      if(toks.length && !allMatch(r._q || '', toks)){ return false; }
      return true;
    });
  }
  function renderEol(){
    S.rendered['eol'] = true;
    var list = eolFiltered();
    var total = list.length;
    var lim = Math.min(S.eolLimit || PAGE_LIMIT, total);
    setText('eolCount', '顯示 ' + lim + ' / ' + total + ' 項' + (total !== D.eol.length ? '（庫內共 ' + D.eol.length + ' 項）' : '') +
      '（硬件 ' + M.eol_hw + ' · 軟件 ' + M.eol_sw + '）');
    var html = list.slice(0, lim).map(function(r){
      var open = S.eolOpen[r.id];
      var cls = 'eol f-' + (r.flags.indexOf('NEAR90') >= 0 ? 'NEAR90'
        : (r.flags.indexOf('EOL') >= 0 ? 'EOL'
        : (r.flags.indexOf('EOS') >= 0 ? 'EOS' : 'EVENT')));
      return '<article class="' + cls + seenCls('eol', r.id) + '" id="eol-' + esc(r.id) + '">' +
        '<div class="l1">' + sesameLogoPair(r.vendor, r.name, '') + flagBadge(r) +
          '<span class="b b-src' + (r.src === 'ext' ? ' ext' : '') + '">' + (r.src === 'hw' ? '硬件庫' : '軟件庫') + '</span>' +
          '<span>' + esc(r.icon) + ' ' + esc(r.cat) + '</span><span>' + esc(r.vendor) + '</span>' +
          seenBadge('eol', r.id) + '</div>' +
        '<div class="t">' + esc(r.name) + '</div>' +
        '<div class="meta">版本線：' + esc(r.version || '未公布') + '</div>' +
        '<div class="dates">' + dateSummary(r) + '</div>' +
        (r.note ? '<div class="note' + (open ? '' : ' clamp') + '">' + esc(r.note) + '</div>' : '') +
        '<div class="foot"><a class="golink" href="' + esc(r.href || r.link) + '" data-hub-go' +
          ' data-kind="eol" data-id="' + esc(r.id) + '" data-title="' + esc(r.vendor + ' ' + r.name) + '">' +
          '在' + (r.src === 'hw' ? '硬件' : '軟件') + ' Dashboard 開啟' + (r.src === 'hw' ? '此產品' : '此家族') + ' →</a>' +
          (r.note && r.note.length > 70 ? '<button class="more2" data-act="eol-note" data-id="' + esc(r.id) + '">' + (open ? '收起' : '展開備註') + '</button>' : '') +
        '</div></article>';
    });
    if(total > lim){
      html.push('<button class="list-more" type="button" data-act="listmore" data-list="eol">▼ 顯示更多 EOL／EOS（還有 ' + (total - lim) + ' 項，每次載入 50 項）</button>');
    }
    setHTML('eolList', html.join('') || '<div class="res-empty">無符合條件嘅 EOL／EOS 項目。</div>');
    setText('eolN_all', D.eol.length);
    setText('eolN_hw', M.eol_hw);
    setText('eolN_sw', M.eol_sw);
    setText('eolN_NEAR90', M.eol_near);
    setText('eolN_EOS', D.eol.filter(function(r){ return r.flags.indexOf('EOS') >= 0; }).length);
    setText('eolN_EOL', D.eol.filter(function(r){ return r.flags.indexOf('EOL') >= 0; }).length);
    var noteEl = $('eolNote');
    if(noteEl){
      noteEl.innerHTML = '硬件 ' + M.eol_hw + ' 款（' + M.hw.products + ' 款中已 EOL／EOS Announced 者）· ' +
        '軟件 ' + M.eol_sw + ' 個家族（' + M.sw.families + ' 個中已公布未來生命週期日期者；' +
        'SaaS 持續更新與廠商未公布日期者見軟件 Dashboard 全表）· 日期與狀態直接取自兩個 Dashboard 的資料檔，未公布者如實標示。';
    }
  }

  /* ---------------- news tab ---------------- */
  function newsFiltered(){
    var toks = tokens(S.newsQ);
    return D.industry.filter(function(n){
      if(S.newsCat !== 'all' && n.cat !== S.newsCat){ return false; }
      if(toks.length && !allMatch(n._q || '', toks)){ return false; }
      return true;
    });
  }
  function renderNews(){
    S.rendered['news'] = true;
    var list = newsFiltered();
    var total = list.length;
    var lim = Math.min(S.newsLimit || PAGE_LIMIT, total);
    setText('newsCount', '顯示 ' + lim + ' / ' + total + ' 則' + (total !== D.industry.length ? '（庫內共 ' + D.industry.length + ' 則）' : ''));
    var html = list.slice(0, lim).map(function(n){
      var open = S.newsOpen[n.id];
      var src = n.source && n.source.url
        ? '<a href="' + esc(n.source.url) + '" target="_blank" rel="noopener">' + esc(n.source.label || '來源連結') + '</a>'
        : esc((n.source && n.source.label) || '');
      var leadNews = (n.products && n.products.length)
        ? sesameLogoPair(n.products[0].v, n.products[0].m, '')
        : sesameLogoImg(n.title, '', n.title);
      var newsTags = window.__itemLogoTags ? window.__itemLogoTags(n, 4, 'news') : '';
      return '<article class="news' + seenCls('news', n.id) + '" id="news-' + esc(n.id) + '">' +
        '<div class="l1">' + leadNews + catBadge(n.cat) +
          '<span class="b b-src' + (n.src === 'ext' ? ' ext' : '') + '">' + esc(SRC_LABEL(n.src)) + '</span>' +
          '<span class="mono">' + esc(n.date) + '</span>' + seenBadge('news', n.id) + '</div>' +
        '<h3>' + esc(n.title) + '</h3>' +
        '<p class="' + (open ? '' : 'clamp') + '">' + fmt(n.summary) + '</p>' +
        newsTags +
        '<div class="foot">' +
          (n.products.length ? '<span style="color:#6b7280">' + esc(vendorLine(n)) + '</span>' : '') +
          (n.summary && n.summary.length > 90 ? '<button class="more2" data-act="news-more" data-id="' + esc(n.id) + '">' + (open ? '收起' : '閱讀全文') + '</button>' : '') +
          (src ? '<span style="color:#6b7280">' + src + '</span>' : '') +
        '</div></article>';
    });
    if(total > lim){
      html.push('<button class="list-more" type="button" data-act="listmore" data-list="news">▼ 顯示更多業界新聞（還有 ' + (total - lim) + ' 則，每次載入 50 則）</button>');
    }
    setHTML('newsList', html.join('') || '<div class="res-empty">無符合條件嘅業界新聞。</div>');
    var cats = {all:D.industry.length};
    D.industry.forEach(function(n){ cats[n.cat] = (cats[n.cat] || 0) + 1; });
    Object.keys(cats).forEach(function(k){
      var el = $('newsN_' + k);
      if(el){ el.textContent = cats[k]; if(el.parentNode){ el.parentNode.hidden = (k !== 'all' && !cats[k]); } }
    });
  }

  /* ---------------- detail modal (hardware / software) ---------------- */
  function scrollToEl(el){
    if(!el){ return; }
    window.scrollTo({top: el.getBoundingClientRect().top + window.pageYOffset - 70, behavior:'smooth'});
    el.classList.add('hl');
    setTimeout(function(){ el.classList.remove('hl'); }, 2600);
  }
  function buildProductModal(p, loading){
    var isHw = !!p.model;
    var title = p.vendor + ' ' + (p.model || p.product);
    var rows = [];
    function kv(k, v){ if(v){ rows.push('<dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd>'); } }
    if(isHw){
      kv('廠商', p.vendor); kv('類別', p.cat); kv('定位', p.tier);
      kv('狀態', p.status); kv('現行版本', p.latest); kv('GA 日期', p.ga);
      kv('EoS', p.eos); kv('EoL', p.eol);
    }else{
      kv('廠商', p.vendor); kv('類別', p.cat); kv('部署', p.deployment);
      kv('生命週期', p.status); kv('現行版本', p.latest); kv('版本記錄', p.versions + ' 條');
      if(p.next){ kv('最近事件', p.next.label + '（' + p.next.date + '）'); }
    }
    var links = [];
    if(isHw){
      if(p.datasheet){ links.push('<a href="' + esc(p.datasheet) + '" target="_blank" rel="noopener">官方 Datasheet</a>'); }
      if(p.lifecycle){ links.push('<a href="' + esc(p.lifecycle) + '" target="_blank" rel="noopener">生命週期公告</a>'); }
      links.push('<a href="hardware.html">硬件 Dashboard 首頁</a>');
    }else{
      links.push('<a href="software.html">軟件 Dashboard 首頁</a>');
    }
    var go = p.href
      ? '<div style="margin:0 0 12px"><a class="modal-go" href="' + esc(p.href) + '" data-hub-go' +
        ' data-kind="product" data-id="' + esc(p._id) + '" data-title="' + esc(title) + '">' +
        (isHw ? '在硬件 Dashboard 開啟此產品 →' : '在軟件 Dashboard 開啟此家族 →') + '</a></div>'
      : '';
    var specHtml = '';
    if(isHw){
      if(p._detail || DETAIL.prod){
        if(p.spec && p.spec.length){
          specHtml = '<div class="lab">主要規格</div><ul>' +
            p.spec.map(function(x){ return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>';
        }
        if(p.note){ specHtml += '<div class="lab">備註</div><p style="font-size:12.8px;color:#3b4250;margin:0">' + esc(p.note) + '</p>'; }
      }else if(loading){
        specHtml = '<div class="lab">主要規格</div><div class="res-empty">⏳ 正在載入完整規格…</div>';
      }else if(DETAIL.prodErr){
        specHtml = '<div class="lab">主要規格</div><div class="res-empty">完整規格載入失敗：' + esc(DETAIL.prodErr) + '</div>';
      }
    }
    var html = '<div class="modal-h"><p class="t" style="display:flex;align-items:center;gap:8px">' +
      sesameLogoPair(p.vendor, p.model || p.product, 'vlogo-md') + '<span>' + esc(title) + '</span></p>' +
      '<button class="x" data-act="close-modal">✕</button></div>' +
      '<div class="modal-b">' + go + '<dl class="kv">' + rows.join('') + '</dl>' + specHtml +
      (p.status_note ? '<div class="lab">生命週期備註</div><p style="font-size:12.8px;color:#3b4250;margin:0">' + esc(p.status_note) + '</p>' : '') +
      '<div class="lab">連結</div><div style="display:flex;flex-wrap:wrap;gap:12px;font-size:12.5px">' + links.join('') + '</div>' +
      (p.verified ? '<p style="font-size:11.5px;color:#6b7280;margin-top:14px">查證日：' + esc(p.verified) + '</p>' : '') +
      '</div>';
    var m = $('modal');
    if(!m){ return; }
    m.innerHTML = '<div class="modal-card">' + html + '</div>';
    m.hidden = false;
    document.body.style.overflow = 'hidden';
  }
  function openProduct(id){
    var p = PROD_BY_ID[id];
    if(!p){ return; }
    var isHw = !!p.model;
    var title = p.vendor + ' ' + (p.model || p.product);
    markViewed('product', id, title);
    /* 硬件產品：spec／note 已拆去 hub-prod-detail.json，第一次打開才 lazy fetch */
    if(isHw && !p._detail && DETAIL.prod === null){
      buildProductModal(p, true);
      loadProdDetail(function(){ buildProductModal(p, false); });
      return;
    }
    buildProductModal(p, false);
  }
  function closeModal(){
    var m = $('modal');
    if(!m){ return; }
    m.hidden = true; m.innerHTML = '';
    document.body.style.overflow = '';
  }

  /* ---------------- navigation from search / home ---------------- */
  function openSec(id){
    captureScroll();
    var ev0 = SEC_BY_ID[id];
    markViewed('sec', id, ev0 ? ev0.title : '');
    S.secQ = ''; S.secSrc = 'all'; S.secSev = 'all';
    var sq = $('secQ');
    if(sq){ if(sq.__cancelDebounce){ sq.__cancelDebounce(); } sq.value = ''; }
    setSecSeg('secSrc', 'all'); setSecSeg('secSev', 'all');
    S.secKev = false; S.secWont = false; S.secLight = '';
    $('secKev').checked = false; $('secWont').checked = false;
    S.secOpen[id] = true;
    /* 漸進式渲染：目標事件若在第 50 宗之後，先把上限擴到包含它 */
    var idx = 0;
    for(var i = 0; i < D.security.length; i++){ if(D.security[i].id === id){ idx = i; break; } }
    if(idx >= (S.secLimit || PAGE_LIMIT)){ S.secLimit = Math.ceil((idx + 1) / PAGE_LIMIT) * PAGE_LIMIT; }
    renderSec();
    setTab('sec', true);
    scrollToEl($('ev-' + id));
    if(ev0 && !ev0._detail){
      loadSecDetail(function(){ renderSec(); scrollToEl($('ev-' + id)); });
    }
  }
  function openEol(id){
    var r = EOL_BY_ID[id];
    if(!r){ return; }
    captureScroll();
    markViewed('eol', id, r.vendor + ' ' + r.name);
    S.eolQ = ''; S.eolSrc = 'all'; S.eolStatus = 'all';
    var eq = $('eolQ');
    if(eq){ if(eq.__cancelDebounce){ eq.__cancelDebounce(); } eq.value = ''; }
    setSecSeg('eolSrc', 'all'); setSecSeg('eolStatus', 'all');
    S.eolOpen[id] = true;
    var fl = eolFiltered(), idx = -1;
    for(var i = 0; i < fl.length; i++){ if(fl[i].id === id){ idx = i; break; } }
    if(idx >= (S.eolLimit || PAGE_LIMIT)){ S.eolLimit = Math.ceil((idx + 1) / PAGE_LIMIT) * PAGE_LIMIT; }
    renderEol(); setTab('eol', true);
    scrollToEl($('eol-' + id));
  }
  function openNews(id){
    var n = NEWS_BY_ID[id];
    if(!n){ return; }
    captureScroll();
    markViewed('news', id, n.title);
    S.newsQ = ''; S.newsCat = 'all';
    var nq = $('newsQ');
    if(nq){ if(nq.__cancelDebounce){ nq.__cancelDebounce(); } nq.value = ''; }
    setSecSeg('newsCat', 'all');
    S.newsOpen[id] = true;
    var fl = newsFiltered(), idx = -1;
    for(var i = 0; i < fl.length; i++){ if(fl[i].id === id){ idx = i; break; } }
    if(idx >= (S.newsLimit || PAGE_LIMIT)){ S.newsLimit = Math.ceil((idx + 1) / PAGE_LIMIT) * PAGE_LIMIT; }
    renderNews(); setTab('news', true);
    scrollToEl($('news-' + id));
  }
  function setSecSeg(group, val){
    var btns = document.querySelectorAll('[data-seg="' + group + '"] button');
    for(var i = 0; i < btns.length; i++){
      btns[i].className = btns[i].getAttribute('data-val') === val ? 'on' : '';
    }
  }

  /* ---------------- 手動檢查更新 ---------------- */
  var chkTimer = null;
  function chkSay(text, kind){
    var el = $('chkMsg');
    if(!el){ return; }
    el.textContent = text;
    el.className = 'chkmsg' + (kind ? ' ' + kind : '');
    el.hidden = false;
    if(chkTimer){ clearTimeout(chkTimer); }
    chkTimer = setTimeout(function(){ el.hidden = true; }, 14000);
  }
  function builtStamp(txt){
    var m = /data-built="([^"]+)"/.exec(txt || '');
    if(!m){ m = /頁面產生時間：([^｜<\n]+)/.exec(txt || ''); }
    return m ? m[1].replace(/\s+/g, ' ').trim() : '';
  }
  function checkUpdate(){
    var btn = $('chkBtn');
    var label = btn ? btn.textContent : '';
    if(btn){ btn.disabled = true; btn.textContent = '檢查中…'; }
    var done = function(){
      if(btn){ btn.disabled = false; btn.textContent = label || '🔄 檢查更新'; }
    };
    if(typeof fetch !== 'function'){
      chkSay('此瀏覽器不支援自動檢查；現時版本 ' + M.built + '。', 'warn');
      done();
      return;
    }
    fetch(location.pathname + '?t=' + Date.now(), {cache:'no-store'})
      .then(function(r){ if(!r.ok){ throw new Error('HTTP ' + r.status); } return r.text(); })
      .then(function(txt){
        var built = builtStamp(txt);
        if(!built){
          chkSay('已是最新版本（' + M.built + '）；未能讀取線上版本時間戳。');
        }else if(built > M.built){
          chkSay('發現新版本（' + built + '），正在重新載入…', 'ok');
          setTimeout(function(){
            location.replace(location.pathname + '?t=' + Date.now() + (location.hash || ''));
          }, 700);
        }else if(built < M.built){
          chkSay('你而家已經係最新（' + M.built + '）；線上版本較舊（' + built + '），可能仲喺部署中。');
        }else{
          chkSay('已是最新版本（' + M.built + '）；如需即時全量重掃，請在對話同 Sesame 講「更新 Dashboard」');
        }
        done();
      })
      .catch(function(){
        chkSay('暫時連接唔到線上版本（現時 ' + M.built + '）；如需即時全量重掃，請在對話同 Sesame 講「更新 Dashboard」', 'warn');
        done();
      });
  }

  /* ---------------- wiring ---------------- */
  function onAct(ev){
    var t = ev.target;
    while(t && t !== document.body && !t.getAttribute){ t = t.parentNode; }
    var act = null;
    while(t && t !== document.body){
      if(t.getAttribute && t.getAttribute('data-act')){ act = t; break; }
      t = t.parentNode;
    }
    if(!act){ return; }
    var a = act.getAttribute('data-act');
    if(a === 'res'){
      var kind = act.getAttribute('data-t'), id = act.getAttribute('data-id');
      if(kind === 'sec'){ openSec(id); }
      else if(kind === 'product'){ openProduct(id); }
      else if(kind === 'eol'){ openEol(id); }
      else if(kind === 'news'){ openNews(id); }
    }else if(a === 'resmore'){
      var k2 = act.getAttribute('data-t');
      setTab(k2);
      if(k2 === 'sec'){ S.secQ = S.hubQ; $('secQ').value = S.hubQ; S.secLimit = PAGE_LIMIT; renderSec(); }
      if(k2 === 'eol'){ S.eolQ = S.hubQ; $('eolQ').value = S.hubQ; S.eolLimit = PAGE_LIMIT; renderEol(); }
      if(k2 === 'news'){ S.newsQ = S.hubQ; $('newsQ').value = S.hubQ; S.newsLimit = PAGE_LIMIT; renderNews(); }
    }else if(a === 'hubmore'){
      var hk = act.getAttribute('data-t');
      if(hk && S.hubShow[hk]){ S.hubShow[hk] = (S.hubShow[hk] || PAGE_LIMIT) + PAGE_LIMIT; renderHubResults(); }
    }else if(a === 'listmore'){
      var lk = act.getAttribute('data-list');
      if(lk === 'sec'){ S.secLimit = (S.secLimit || PAGE_LIMIT) + PAGE_LIMIT; renderSec(); }
      else if(lk === 'eol'){ S.eolLimit = (S.eolLimit || PAGE_LIMIT) + PAGE_LIMIT; renderEol(); }
      else if(lk === 'news'){ S.newsLimit = (S.newsLimit || PAGE_LIMIT) + PAGE_LIMIT; renderNews(); }
    }else if(a === 'open-sec'){ openSec(act.getAttribute('data-id')); }
    else if(a === 'open-eol'){ openEol(act.getAttribute('data-id')); }
    else if(a === 'open-news'){ openNews(act.getAttribute('data-id')); }
    else if(a === 'ev'){
      var eid = act.getAttribute('data-id');
      var evObj = SEC_BY_ID[eid];
      markViewed('sec', eid, evObj ? evObj.title : '');
      S.secOpen[eid] = !S.secOpen[eid];
      if(S.secOpen[eid] && evObj && !evObj._detail){
        renderSec();
        loadSecDetail(function(){ renderSec(); });
      }else{
        renderSec();
      }
    }else if(a === 'back-home'){ backHome(); }
    else if(a === 'eol-note'){
      var rid = act.getAttribute('data-id');
      S.eolOpen[rid] = !S.eolOpen[rid];
      renderEol();
    }else if(a === 'news-more'){
      var nid = act.getAttribute('data-id');
      S.newsOpen[nid] = !S.newsOpen[nid];
      renderNews();
    }else if(a === 'close-modal'){ closeModal(); }
    else if(a === 'panel'){ togglePanel(act.getAttribute('data-panel')); }
    else if(a === 'light'){
      var lv = act.getAttribute('data-val');
      S.secLight = (S.secLight === lv) ? '' : lv;   // 再點同一盞燈＝取消篩選
      S.secLimit = PAGE_LIMIT;
      renderSec();
    }
    else if(a === 'expand-sec'){
      var open = act.getAttribute('data-open') === '1';
      D.security.forEach(function(e){ S.secOpen[e.id] = !open; });
      act.setAttribute('data-open', open ? '0' : '1');
      act.textContent = open ? '全部展開' : '全部收起';
      renderSec();
      if(!open){
        loadSecDetail(function(){ renderSec(); });
      }
    }
  }

  function init(){
    restoreSaved();
    try{
      RETURN_FROM_DASH = /(\?|&)from=dashboard/.test(String((typeof location !== 'undefined' && location && location.search) || ''));
    }catch(e){ RETURN_FROM_DASH = false; }
    buildIndex();
    initWorker();
    if(typeof window !== 'undefined'){ window.__HUB_OPEN_PRODUCT__ = openProduct; window.__HUB_OPEN_SEC__ = openSec; }
    document.addEventListener('click', function(ev){
      var t = ev.target;
      /* Fix 1：由主頁直接跳去 Dashboard 內嘅產品／家族／公告——記住位置與「上次查看」再放行 */
      var goA = (t && t.closest) ? t.closest('a[data-hub-go]') : null;
      if(goA){
        markViewed(goA.getAttribute('data-kind'), goA.getAttribute('data-id'), goA.getAttribute('data-title'));
        leaveForDash();
        return;
      }
      // tab buttons
      var el = t;
      while(el && el !== document.body){
        if(el.getAttribute && el.getAttribute('data-tab')){ setTab(el.getAttribute('data-tab')); return; }
        if(el.getAttribute && (el.getAttribute('data-act') || el.closest && el.closest('[data-act]'))){
          break;
        }
        el = el.parentNode;
      }
      onAct(ev);
    });
    document.querySelectorAll('nav.tabs button').forEach(function(b){
      b.addEventListener('click', function(){ setTab(b.getAttribute('data-tab')); });
    });
    document.querySelectorAll('.more[data-goto]').forEach(function(b){
      b.addEventListener('click', function(){ setTab(b.getAttribute('data-goto')); });
    });
    // home search（150ms debounce + IME composition guard）
    var q = $('hubSearch');
    bindSearchInput(q, function(val){
      S.hubQ = val;
      S.hubShow = {sec:PAGE_LIMIT, product:PAGE_LIMIT, eol:PAGE_LIMIT, news:PAGE_LIMIT};
      runHub();
    });
    var clr = $('hubClear');
    if(clr){ clr.addEventListener('click', function(){
      S.hubQ = ''; S.hubChip = ''; q.value = '';
      if(q.__cancelDebounce){ q.__cancelDebounce(); }
      S.hubShow = {sec:PAGE_LIMIT, product:PAGE_LIMIT, eol:PAGE_LIMIT, news:PAGE_LIMIT};
      runHub(); q.focus();
    }); }
    // home time window
    document.querySelectorAll('[data-seg="homeWin"] button').forEach(function(b){
      b.addEventListener('click', function(){
        S.homeWin = b.getAttribute('data-val');
        renderHome();
      });
    });
    // manual update check
    var chk = $('chkBtn');
    if(chk){ chk.addEventListener('click', checkUpdate); }
    // sec filters
    bindSearchInput($('secQ'), function(val){ S.secQ = val; S.secLimit = PAGE_LIMIT; renderSec(); });
    document.querySelectorAll('[data-seg="secSrc"] button').forEach(function(b){
      b.addEventListener('click', function(){ S.secSrc = b.getAttribute('data-val'); setSecSeg('secSrc', S.secSrc); S.secLimit = PAGE_LIMIT; renderSec(); });
    });
    document.querySelectorAll('[data-seg="secSev"] button').forEach(function(b){
      b.addEventListener('click', function(){ S.secSev = b.getAttribute('data-val'); setSecSeg('secSev', S.secSev); S.secLimit = PAGE_LIMIT; renderSec(); });
    });
    $('secKev').addEventListener('change', function(){ S.secKev = $('secKev').checked; S.secLimit = PAGE_LIMIT; renderSec(); });
    $('secWont').addEventListener('change', function(){ S.secWont = $('secWont').checked; S.secLimit = PAGE_LIMIT; renderSec(); });
    // eol filters
    bindSearchInput($('eolQ'), function(val){ S.eolQ = val; S.eolLimit = PAGE_LIMIT; renderEol(); });
    document.querySelectorAll('[data-seg="eolSrc"] button').forEach(function(b){
      b.addEventListener('click', function(){ S.eolSrc = b.getAttribute('data-val'); setSecSeg('eolSrc', S.eolSrc); S.eolLimit = PAGE_LIMIT; renderEol(); });
    });
    document.querySelectorAll('[data-seg="eolStatus"] button').forEach(function(b){
      b.addEventListener('click', function(){ S.eolStatus = b.getAttribute('data-val'); setSecSeg('eolStatus', S.eolStatus); S.eolLimit = PAGE_LIMIT; renderEol(); });
    });
    // news filters
    bindSearchInput($('newsQ'), function(val){ S.newsQ = val; S.newsLimit = PAGE_LIMIT; renderNews(); });
    document.querySelectorAll('[data-seg="newsCat"] button').forEach(function(b){
      b.addEventListener('click', function(){ S.newsCat = b.getAttribute('data-val'); setSecSeg('newsCat', S.newsCat); S.newsLimit = PAGE_LIMIT; renderNews(); });
    });
    // modal
    $('modal').addEventListener('click', function(ev){
      if(ev.target === $('modal')){ closeModal(); }
    });
    document.addEventListener('keydown', function(ev){
      if(ev.key === 'Escape'){ closeModal(); }
      // 鍵盤開合分類面板
      var t = ev.target;
      if((ev.key === 'Enter' || ev.key === ' ' || ev.key === 'Spacebar') && t && t.getAttribute
         && t.getAttribute('data-act') === 'panel'){
        ev.preventDefault();
        togglePanel(t.getAttribute('data-panel'));
      }
    });

    renderHome();
    var q0 = $('hubSearch');
    if(q0 && q0.value !== S.hubQ){ q0.value = S.hubQ; }
    runHub();
    hashish();
    BOOTED = true;
    updateBackBars();
    syncTabsHeight();
    window.addEventListener('hashchange', hashish);
    window.addEventListener('resize', syncTabsHeight);
    window.addEventListener('popstate', onPopState);
    window.addEventListener('pagehide', function(){ captureScroll(); saveState(); saveViewed(); });
    window.addEventListener('beforeunload', function(){ captureScroll(); saveState(); saveViewed(); });
    /* 由 Dashboard 按「返回新聞中心」回來：回到離開時嘅分頁，主頁亦還原位置 */
    if(RETURN_FROM_DASH){
      var st0 = storeGet(STATE_KEY);
      var backTab = (st0 && st0.tab && TAB_IDS[st0.tab]) ? st0.tab : 'home';
      if(backTab !== 'home'){ setTab(backTab, true, true); }
      else { restoreHomeView(); }
    }else if(S.homeScrollY > 0){ restoreHomeView(); }
  }

  if(document.readyState === 'loading'){
    document.addEventListener('DOMContentLoaded', init);
  }else{
    init();
  }
})();
"""


HUB_LOADER_JS = r"""
(function(){
  var cfg = window.__HUB_CFG__ || {};
  var bar = document.getElementById('bootBar');
  var started = false, dataDone = false, dataErr = '', payload = null;
  var logosReady = (typeof window.sesameLogoImg === 'function');
  function say(msg, err){ if(bar){ bar.textContent = msg; if(err){ bar.className = 'bootbar err'; } } }
  function hideBar(){ if(bar && bar.parentNode){ bar.parentNode.removeChild(bar); } }
  function tryStart(){
    if(started || !dataDone || !logosReady){ return; }
    if(dataErr){ say('資料載入失敗：' + dataErr + '（請重新整理或檢查網絡）', true); return; }
    started = true;
    try{ window.__HUB_BOOT__(payload); hideBar(); }
    catch(err){ say('頁面初始化失敗：' + ((err && err.message) || err), true); if(window.console && console.error){ console.error(err); } }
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
  if(typeof fetch !== 'function'){ dataDone = true; dataErr = '此瀏覽器不支援 fetch'; tryStart(); return; }
  fetch(cfg.core).then(function(r){ if(!r.ok){ throw new Error('HTTP ' + r.status); } return r.json(); })
    .then(function(obj){ payload = obj; dataDone = true; tryStart(); })
    .catch(function(e){ dataDone = true; dataErr = (e && e.message) ? e.message : String(e); tryStart(); });
})();
"""

HUB_EXTRA_CSS = (
    ".ev-load{padding:12px 0;font-size:12.5px;color:#6b7280}\n"
)


def render_html(payload, cfg):
    meta = payload["meta"]
    hw = meta["hw"]
    sw = meta["sw"]
    css_all = publish_assets.minify_css(CSS + "\n" + LOGO_CSS + "\n" + publish_assets.BOOT_CSS + HUB_EXTRA_CSS)
    js_min = publish_assets.minify_js_safe(JS, "hub-js")
    logos_url = cfg["logos"]
    cfg_json = json.dumps({k: cfg[k] for k in ("core", "secDetail", "prodDetail", "worker")}, ensure_ascii=False)
    boot_css_bar = publish_assets.BOOT_BAR_HTML

    def seg(group, items, first_all=None, label=""):
        out = []
        for val, text, count_id in items:
            cnt = f'<span class="n" id="{count_id}"></span>' if count_id else ""
            cls = ' class="on"' if val == first_all else ""
            out.append(f'<button data-val="{val}"{cls}>{text}{cnt}</button>')
        lab = f'<span class="seglabel">{label}</span>' if label else ""
        return (f'<div class="fgroup">{lab}<div class="seg" data-seg="{group}">'
                + "".join(out) + "</div></div>")

    sec_src_seg = seg("secSrc", [
        ("all", "全部", None),
        ("hw", "硬件庫", "secSrcN_hw"),
        ("sw", "軟件庫", "secSrcN_sw"),
        ("ext", "庫外重要產品", "secSrcN_ext"),
    ], first_all="all", label="來源")
    sec_sev_seg = seg("secSev", [
        ("all", "全部", None),
        ("critical", "Critical", "sevN_critical"),
        ("high", "High", "sevN_high"),
        ("medium", "Medium", "sevN_medium"),
        ("low", "Low", "sevN_low"),
        ("info", "Info", "sevN_info"),
    ], first_all="all", label="嚴重度")
    eol_src_seg = seg("eolSrc", [
        ("all", "全部", "eolN_all"),
        ("hw", "硬件", "eolN_hw"),
        ("sw", "軟件", "eolN_sw"),
    ], first_all="all", label="來源")
    eol_status_seg = seg("eolStatus", [
        ("all", "全部", None),
        ("EOL", "EOL", "eolN_EOL"),
        ("EOS", "EOS Announced", "eolN_EOS"),
        ("NEAR90", "90 日內到期", "eolN_NEAR90"),
    ], first_all="all", label="狀態")
    news_cat_seg = seg("newsCat", [
        ("all", "全部", "newsN_all"),
        ("ma", "併購 M&A", "newsN_ma"),
        ("license", "授權與定價", "newsN_license"),
        ("brand", "品牌與策略", "newsN_brand"),
        ("launch", "重大發布", "newsN_launch"),
    ], first_all="all", label="類別")

    body = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light">
<meta name="description" content="Sesame Dashboard 新聞中心：硬件 {hw['products']} 款與軟件 {sw['families']} 個家族的最新消息、{meta['security_total']} 宗資安事件（含完整時間線）、EOL／EOS 與業界併購授權新聞，可即時搜尋產品、CVE、KB、CISA KEV。">
<title>Sesame Dashboard｜企業 IT 新聞中心</title>
<style>{css_all}</style>\n<script src="{logos_url}" defer></script>
</head>
<body data-built="{meta['built']}">
{boot_css_bar}<div class="wrap">
  <header class="top">
    <div class="brand">
      <div class="logo" aria-hidden="true">{SESAME_HUB_SVG}</div>
      <div>
        <h1>Sesame Dashboard · 新聞中心</h1>
        <p class="sub">企業 IT 硬件 × 軟件 × 資安 × 生命週期 × 業界動態｜每日 08:30 自動更新</p>
      </div>
    </div>
    <div class="topline">
      <span class="stamp">更新 <b>{meta['built']}</b> · 程式 v{meta['prog_version']}</span>
      <button class="chkbtn" id="chkBtn" type="button">🔄 檢查更新</button>
      <span class="chkmsg" id="chkMsg" role="status" aria-live="polite" hidden></span>
    </div>
  </header>

  <nav class="tabs">
    <button data-tab="home" class="on">🏠 主頁</button>
    <button data-tab="sec">🛡️ 資安中心 <span class="cnt" id="cntSec">–</span></button>
    <button data-tab="eol">⏳ EOL / EOS <span class="cnt" id="cntEol">–</span></button>
    <button data-tab="news">📰 業界新聞 <span class="cnt" id="cntNews">–</span></button>
  </nav>

  <main>
    <section id="tab-home" class="tab on">
      <div class="searchbox">
        <div class="searchrow">
          <span class="mag">🔍</span>
          <input id="hubSearch" type="search" autocomplete="off" spellcheck="false"
                 placeholder="搜尋產品型號、廠商、CVE、KB、CISA KEV、EOL／EOS、業界新聞（多個關鍵字用空格分隔）">
          <button class="clear" id="hubClear" type="button">清除</button>
        </div>
        <div class="results" id="hubResults" hidden></div>
      </div>

      <div class="winbar">
        <span class="winlab">時間範圍</span>
        <div class="seg" data-seg="homeWin">
          <button data-val="1d">1日</button>
          <button data-val="7d" class="on">1星期</button>
          <button data-val="30d">1個月</button>
        </div>
      </div>

      <div class="cols3">
        <section class="panel" id="panel-sec">
          <div class="panel-h" id="panelh-sec" data-act="panel" data-panel="sec" role="button" tabindex="0" aria-expanded="true" title="按此收合／展開">
            <h2>🛡️ 資安中心</h2><span class="n" id="homeSecN"></span><span class="caret" id="caret-sec">▾</span></div>
          <div class="panel-b" id="homeSec"></div>
          <div class="panel-f"><button class="more" data-goto="sec">查看全部資安事件 →</button></div>
        </section>
        <section class="panel" id="panel-eol">
          <div class="panel-h" id="panelh-eol" data-act="panel" data-panel="eol" role="button" tabindex="0" aria-expanded="true" title="按此收合／展開">
            <h2>⏳ EOL / EOS</h2><span class="n" id="homeEolN"></span><span class="caret" id="caret-eol">▾</span></div>
          <div class="panel-b" id="homeEol"></div>
          <div class="panel-f"><button class="more" data-goto="eol">查看全部 EOL／EOS →</button></div>
        </section>
        <section class="panel" id="panel-news">
          <div class="panel-h" id="panelh-news" data-act="panel" data-panel="news" role="button" tabindex="0" aria-expanded="true" title="按此收合／展開">
            <h2>📰 業界新聞</h2><span class="n" id="homeNewsN"></span><span class="caret" id="caret-news">▾</span></div>
          <div class="panel-b" id="homeNews"></div>
          <div class="panel-f"><button class="more" data-goto="news">查看全部業界新聞 →</button></div>
        </section>
      </div>

      <div class="dash" id="dashCards"></div>
    </section>

    <section id="tab-sec" class="tab">
      <div class="backhome" id="backHome-sec" hidden>
        <button class="backhome-btn" type="button" data-act="back-home">← 返回主頁（剛才位置）</button>
        <span class="backhome-last" id="backHomeLast-sec"></span>
      </div>
      <div class="lights" id="secLights">
        <span class="lab">7 日內風險</span>
        <button class="lightbtn red" id="lightBtn_red" data-act="light" data-val="red" type="button">🔴 紅燈<span class="s">7 日內未修補高危</span><span class="n" id="lightN_red">–</span></button>
        <button class="lightbtn yellow" id="lightBtn_yellow" data-act="light" data-val="yellow" type="button">🟡 黃燈<span class="s">7 日內高風險／已修</span><span class="n" id="lightN_yellow">–</span></button>
        <button class="lightbtn green" id="lightBtn_green" data-act="light" data-val="green" type="button">🟢 綠燈<span class="s">其餘／7 日內無高危</span><span class="n" id="lightN_green">–</span></button>
        <span class="clearhint" id="lightHint" hidden>再點同一盞燈可取消篩選</span>
      </div>
      <div class="toolbar">
        <div class="q"><span>🔍</span><input id="secQ" type="search" autocomplete="off" placeholder="搜尋事件標題、CVE、KB、廠商、產品…"></div>
        {sec_src_seg}
        {sec_sev_seg}
        <label class="toggle"><input type="checkbox" id="secKev">僅看 CISA KEV</label>
        <label class="toggle"><input type="checkbox" id="secWont">僅看「不會解決」</label>
        <button class="toggle" data-act="expand-sec" data-open="0">全部展開</button>
      </div>
      <p class="count" id="secCount"></p>
      <div id="secList"></div>
    </section>

    <section id="tab-eol" class="tab">
      <div class="backhome" id="backHome-eol" hidden>
        <button class="backhome-btn" type="button" data-act="back-home">← 返回主頁（剛才位置）</button>
        <span class="backhome-last" id="backHomeLast-eol"></span>
      </div>
      <div class="toolbar">
        <div class="q"><span>🔍</span><input id="eolQ" type="search" autocomplete="off" placeholder="搜尋產品、家族、廠商、版本線…"></div>
        {eol_src_seg}
        {eol_status_seg}
      </div>
      <p class="count" id="eolCount"></p>
      <p class="note" id="eolNote" style="font-size:11.5px;color:#6b7280;margin:-4px 0 10px 2px;line-height:1.6"></p>
      <div id="eolList"></div>
    </section>

    <section id="tab-news" class="tab">
      <div class="backhome" id="backHome-news" hidden>
        <button class="backhome-btn" type="button" data-act="back-home">← 返回主頁（剛才位置）</button>
        <span class="backhome-last" id="backHomeLast-news"></span>
      </div>
      <div class="toolbar">
        <div class="q"><span>🔍</span><input id="newsQ" type="search" autocomplete="off" placeholder="搜尋新聞標題、廠商、品牌…"></div>
        {news_cat_seg}
      </div>
      <p class="count" id="newsCount"></p>
      <div id="newsList"></div>
    </section>
  </main>

  <footer class="foot">
    <b>資料來源：</b>硬件 {hw['products']} 款（查證 {hw['verified'] or '—'}）· 軟件 {sw['families']} 家族（查證 {sw['verified'] or '—'}）·
    硬件資安 {hw['security']} 宗 · 軟件資安 {sw['security']} 宗 · 庫外補充 {meta['ext']['security']} 宗。
    <br>{meta['note']}
    <br>頁面產生時間：{meta['built']}｜程式 v{meta['prog_version']}｜由 <span class="mono">publish/build_hub.py</span> 自動產生，請勿直接編輯本檔。
  </footer>
</div>

<div id="modal" class="modal" hidden></div>

<script>window.__DASH_SVGS = {json.dumps({"hw": SESAME_HW_SVG, "sw": SESAME_SW_SVG, "calc": SESAME_CALC_SVG})};
window.__HUB_CFG__ = {cfg_json};</script>
<script>window.__HUB_BOOT__ = function (DATA) {{
{js_min}
}};</script>
<script>{HUB_LOADER_JS}</script>
<noscript><p style="padding:16px">此頁需要 JavaScript 才能顯示互動內容。</noscript>
</body>
</html>
"""
    return body


# --------------------------------------------------------------------------
# 入口
# --------------------------------------------------------------------------

def split_payload(payload):
    """Split the hub payload into (core, sec_detail, prod_detail).

    core keeps everything the home page, search index and card lists need.
    sec_detail  : security event id -> {timeline, summary, patched, source}
    prod_detail : hardware product id ('p<i>') -> {spec, note}
    Both detail maps are fetched lazily by index.html on demand.
    """
    sec_detail = {}
    for ev in payload.get("security", []):
        d = {}
        for k in SEC_DETAIL_FIELDS:
            if k in ev:
                d[k] = ev.pop(k)
        sec_detail[ev["id"]] = d
    prod_detail = {}
    for i, p in enumerate(payload.get("products", [])):
        d = {}
        for k in PROD_DETAIL_FIELDS:
            if k in p:
                d[k] = p.pop(k)
        if d:
            prod_detail["p%d" % i] = d
    return payload, sec_detail, prod_detail


def write_data_file(name, obj):
    """Write publish/data/<name>.json compactly; returns (relative_url, sha256_8)."""
    os.makedirs(DATA_DIR, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    data = text.encode("utf-8")
    with open(os.path.join(DATA_DIR, name), "wb") as f:
        f.write(data)
    return "data/" + name, publish_assets.sha8(data)


def build_hub(out_path=None, dry_run=False):
    payload = build_payload()
    core, sec_detail, prod_detail = split_payload(payload)
    meta = payload["meta"]
    if dry_run:
        print(f"[build_hub] 資安 {meta['security_total']} 宗（硬件 {meta['hw']['security']}／"
              f"軟件 {meta['sw']['security']}／庫外 {meta['ext']['security']}）· "
              f"EOL/EOS {meta['eol_total']} 項（90 日內 {meta['eol_near']}）· "
              f"業界新聞 {meta['industry_total']} 則 · 硬件 {meta['hw']['products']} 款 · "
              f"軟件 {meta['sw']['families']} 家族（dry-run，未寫檔）")
        return out_path or OUT_PATH

    core_url, core_hash = write_data_file("hub-core.json", core)
    sec_url, sec_hash = write_data_file("hub-sec-detail.json", sec_detail)
    prod_url, prod_hash = write_data_file("hub-prod-detail.json", prod_detail)
    logos_rel, logos_hash = logos_asset()
    worker_hash = publish_assets.search_worker_hash()
    cfg = {
        "core": f"{core_url}?v={core_hash}",
        "secDetail": f"{sec_url}?v={sec_hash}",
        "prodDetail": f"{prod_url}?v={prod_hash}",
        "worker": f"search-worker.js?v={worker_hash}",
        "logos": f"{logos_rel}?v={logos_hash}",
    }
    html_text = render_html(payload, cfg)
    with open(out_path or OUT_PATH, "w", encoding="utf-8") as f:
        f.write(html_text)
    size = len(html_text.encode("utf-8")) / 1048576
    print(f"[build_hub] 資安 {meta['security_total']} 宗（硬件 {meta['hw']['security']}／"
          f"軟件 {meta['sw']['security']}／庫外 {meta['ext']['security']}）· "
          f"EOL/EOS {meta['eol_total']} 項（90 日內 {meta['eol_near']}）· "
          f"業界新聞 {meta['industry_total']} 則 · 硬件 {meta['hw']['products']} 款 · "
          f"軟件 {meta['sw']['families']} 家族")
    print(f"[build_hub] 已產生 {os.path.relpath(out_path or OUT_PATH, ROOT)}（{size:.2f} MB）— {meta['built']}")
    print(f"[build_hub] 拆分資料：{cfg['core']} · {cfg['secDetail']} · {cfg['prodDetail']}")
    return out_path or OUT_PATH


def main(argv):
    dry = "--dry-run" in argv
    build_hub(dry_run=dry)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
