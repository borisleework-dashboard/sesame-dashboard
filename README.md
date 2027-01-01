# Dashboard

兩個自帶資料、無外部依賴的單頁 Dashboard，加上一個 4-Tab 新聞中心首頁，透過 GitHub Pages 發佈：

- `index.html` — **Sesame Dashboard · 新聞中心**（由 `build_hub.py` 產生，勿手改）
  - 🏠 主頁：全局搜尋（產品／CVE／KB／CISA KEV／EOL／新聞）＋ 1日／1星期／1個月 時間範圍切換 ＋ 可摺疊三欄速覽（資安・EOL/EOS・業界新聞）＋ 雙 Dashboard 入口；頂部只有更新時間與「🔄 檢查更新」
  - 🛡️ 資安中心：硬件庫 68 ＋ 軟件庫 45 ＋ 庫外補充 20；紅／黃／綠燈（7 日內高風險，可點燈篩選）、嚴重度分色、CVE／KB／KEV 標記、完整時間線
  - ⏳ EOL / EOS：硬件 440 款與軟件 131 家族的已 EOL／EOS Announced／90 日內到期（105 項）
  - 📰 業界新聞：併購 M&A／授權與定價／品牌與策略／重大發布
- `hardware.html` — 企業 IT 硬件：最新消息 × 規格 × 生命週期（EOL／EOS）× 對比 × 市場版圖
- `software.html` — 企業軟件：最新消息 × 規格 × 生命週期 × 5+5 版本與授權 × 市場版圖

網址：https://borisleework-dashboard.github.io/sesame-dashboard/

## 導覽：深層連結、返回鍵與狀態記憶（2026-12-13）

三個頁面之間可以「點一次就到我睇嘅嗰件產品／嗰宗公告」，唔使再由首頁搵一次：

- 新聞中心搜尋結果（產品／EOL）→ `hardware.html?product=<型號>&vendor=<廠商>&from=hub`
  或 `software.html?product=<sw-0xx>&from=hub`，**直接開該產品／家族詳情**並切到「產品規格」。
- 新聞中心資安事件卡 → `hardware.html?sec=<事件id>&from=hub`／`software.html?sec=…`，
  直接開「資安事件」分頁、只顯示該宗公告並高亮。
- 兩個 Dashboard 的 header 都有 `← 返回新聞中心`（`index.html?from=dashboard`）。
- 新聞中心記住主頁狀態（`sessionStorage`）：搜尋字、時間範圍、三欄摺疊、捲動位置、
  「上次查看」項目（`sesame_hub_state_v1`）與已看過的項目 `已看／上次查看` 標記
  （`sesame_hub_viewed_v1`）。由主頁跳入任何分頁，頂部有 `← 返回主頁（剛才位置）` 條；
  Android／瀏覽器返回鍵亦會回主頁而唔會離開頁面（`history.pushState`／`popstate`）。

深層連結參數（兩個 Dashboard 都接受 query 與 `#` 兩種寫法）：

| 參數 | 作用 |
| --- | --- |
| `product=<型號／家族 id>` | 硬件用型號（可加 `vendor=`），軟件用 `sw-0xx` 或家族名稱；找唔到就退回預填搜尋，唔會亂開 |
| `sec=<事件 id>` | 開資安事件分頁並只顯示該宗（如 `sec-hw-028`、`sec-048`） |
| `q=<關鍵字>` | 預填產品搜尋 |

## 2027-01-02 效能優化（A＋B＋C）

- **拆分資料**：`hardware.html`／`software.html`／`calculator.html`／`index.html` 變成薄外殼，
  資料放 `data/`（全部用 `?v=<sha256_8>` 版本查詢）：
  `hw.json`、`sw.json`、`calc.json`、`hub-core.json`，以及首頁 lazy 載入的
  `hub-sec-detail.json`（打開／展開資安事件才 fetch 完整時間線與摘要）、
  `hub-prod-detail.json`（打開硬件產品詳情才 fetch spec／note）。
- **共用 `assets/logos.js?v=<hash>`**：4 頁不再各自內嵌 ~24KB 同一段 logo JS；
  `dashboard/*.html` 單檔離線版仍然內嵌，唔受影響。
- **`search-worker.js`**：首頁全局搜尋用 Web Worker（`Worker` 不可用時自動退回主執行緒）。
- **`sw.js`**：Service Worker——HTML 導覽 Network-First、版本化 JSON／assets／worker Cache-First，
  `activate` 清舊 `sesame-cache-*`；只在 https／localhost／127.0.0.1 註冊。
- **搜尋框**：4 頁全部搜尋輸入 150ms debounce ＋ IME composition guard；索引字串（`_q`／`_f.text`／`_fq`）
  於資料載入時一次過建好；首頁長列表（資安／EOL／新聞／搜尋結果）漸進式渲染（每次 50 筆＋「顯示更多」）。
- **CSS／JS 安全壓縮**：`publish/publish_assets.py` 只刪註釋與多餘空白（保留字串、regex、換行），
  每段 JS 用 dukpy 做語法檢查，失敗自動用原文。
- 以上全部由 `python3 publish/sync.py` 每次自動重產（含清除陳舊 `data/*.json`）。

## 更新方式

```bash
python3 publish/sync.py          # 複製兩個 Dashboard → 產生 index.html（新聞中心）
publish/publish.sh --push        # 再跑一次 sync，commit 並推送 GitHub Pages
```

`sync.py` 會呼叫 `build_hub.build_hub()`；首頁資料直接讀 `dashboard/` 的
`data-*.json`、`whats-new-hw.json`、`security-hw.json`、`software-data.json`、
`software-build/security_data.py`，唔會另存副本。庫外補充（庫外重要產品資安事件與
主流品牌業界新聞）放 `dashboard/hub-extra.json`，檔案唔存在時 `build_hub.py` 會自動
建立空嘅標準結構（欄位說明寫在檔內 `meta.field_schema`）。

內容由本機每日排程更新後推送，資料來源為各廠商官方網站、Datasheet、Release Notes、
EOL／EOS 公告，以及 Gartner／Forrester／IDC 公開報告。

## 程式版本與備份（每次改完程式必做）

改完任何程式（`scripts/`、`publish/`、`checks/`、`dashboard/build/`、
`dashboard/software-build/`、`dashboard/build-compatible-xlsx.py`）之後跑一次：

```bash
python3 scripts/backup_programs.py          # 有改動才升版＋打包上傳 Google Drive
python3 scripts/backup_programs.py --check  # 只想睇有無未備份改動
```

- 版本號：每個程式檔各自有版本（`1.0.0` → `1.0.1` …），內容（SHA-256）一變就遞增，
  `bundle_version` 同步遞增；檔案內若有 `__version__ = "..."` 標記會自動改寫成新版本號。
- 備份：全部程式檔打包成 `sesame-programs-v<bundle>-<YYYYMMDD-HHMM>.zip`，上傳到
  Google Drive 的 **IT_Program_Backups**（`15PqzSiu1pWR2MygV4BHFRe-HCo29s2xz`），
  上傳後核對 MD5；雲端與本機（`work/program-backups/`）都只保留最新 **10** 個版本。
- 版本紀錄：`scripts/program_versions.json`（bundle_version、每個檔案的版本／SHA-256／
  大小、最近 20 次備份歷史），Drive 上亦有一份最新副本可即時查閱。
- 首頁頂部「更新 … · 程式 v1.0.x」顯示的就是 `bundle_version`。
- 其他指令：`--init`（重建 v1.0.0 基準）、`--force`（無改動也備份）、`--dry-run`（預覽）、
  `--self-test`（驗證保留 10 個的刪除邏輯）。
