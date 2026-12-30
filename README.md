# HACHIMAN STUDIO 八萬工作室 · 官方網站

HACHIMAN STUDIO 八萬工作室是八萬爸一個人的工作室：自己做遊戲，也接案做小工具。品牌名與吉祥物來自家裡的兩隻貓八萬與歐雷，目前沒有登記營業。

網址：**https://hachimanstudio.com**（GitHub Pages 自訂網域；舊網址 `duicn187532.github.io/HachimanStudio/` 會自動轉過來）。
遊戲可以放在子網域（另外的專案，部署在 Cloudflare Workers）。

提供繁體中文與英文（`en/`）兩種語系，導覽列右上角可切換。

| 頁面 | 內容 |
| --- | --- |
| 首頁 | 遊戲、最新消息、接案服務、作品案例、工作室 |
| `games/` 遊戲庫 | 每款遊戲的狀態（正式／試玩／試做）、單機或線上、類型，可以篩選；點進去是介紹頁，附公告與更新日誌 |
| `news/` 最新消息 | 所有遊戲與工作室的公告、上線、更新，可以依遊戲和種類篩選 |
| `services.html` 接案服務 | 接哪些案子、做過的例子、怎麼進行、常見問題 |
| `works.html` 作品案例 | 遊戲以外的作品，標示來源與能不能實際使用 |
| `about.html` 關於、`growth.html` 成長時間線、`contact.html` 聯絡、`privacy.html` 隱私權政策、404 頁 | |

## 玩家手冊

遊戲攻略、互動圖鑑與開發誌的來源是 `content/handbook.json`。每篇有一組中英文標題、摘要、章節與段落。`game` 對應遊戲代號，`photo` 和 `extra` 從 1 起算，對應遊戲畫面順序。填 0 表示主圖改用封面或省略內文配圖。`featured` 決定是否出現在首頁。隱藏遊戲時，相關文章也隨之隱藏。

發布使用原來的 `python tools/build_site.py`。中英文的 `guides/`、`wiki/`、`devlog/` 都是產出目錄，請修改內容或模板。圖鑑資料在 `content/atlas.json`，翻譯在 `content/atlas_labels.json`，互動程式在 `assets/js/atlas.js`。建置不需要遊戲專案。

遊戲有改版時，開發機可以用 `python tools/refresh_atlas.py` 從同層專案更新圖鑑。先核對牧場與谷境已公開的版本，再更新工具裡固定的版本號。呼嚕號取自公開版打包資料，稱號和任務人數取自遊戲規則。重建前比對資料順序和中英文標籤，並複查以下規則。

- 牧場的食材櫃與研發看 `pantry.gd`，內用價格看 `guests.gd` 與 `fame.gd`，補種及成長看 `duty_work.gd` 和 `night.gd`。
- 谷境的武器與主線看 `src/data.js`，星等順序依遊戲的攻擊、速度、距離、失衡。
- 聖誕窗邊看 `rules.js`、`wish/rules.js` 和 `wish/game.js`，特別確認稱號順序與時間邊界。
- 呼嚕號的船員與波次看 `dist/data.js`，喵瓦隆的投票和派遣人數看 `lib/game.mjs`，貓俠客棧的旗陣看 `banners.json` 和 `war_banner.gd`。

## 遊戲有更新，官網就要更新

遊戲只要**上線、更新、改狀態、上架、換網址、停止服務或要公告**，同一次工作就要更新官網。做法有兩種，選一種：

- **後台**：`admin/` →「消息與更新」→「寫一則」。
- **指令**（中英文一起寫，寫完自動重建網站）：

  ```bash
  python3 tools/add_news.py --game hachiman-farm --type update \
      --title "修好佈告欄" --title-en "Noticeboard fixed" \
      --item "字條再多也關得掉" --item-en "It closes again, however many notes there are"
  ```

  從試做變成可以玩的時候，加上 `--type release --stage demo --play 遊戲網址`。

一則消息只寫一次，會同時出現在最新消息頁、首頁和那款遊戲的介紹頁。寫玩家感覺得到的改變，不用寫程式細節。

有沒有漏掉，用這個檢查（會去看每款遊戲現在的線上版本，和官網上次寫的比對）：

```bash
python3 tools/check_games.py
```

⚠ **這個儲存庫是公開的。** 還沒公開的遊戲不要寫進來，連 `hidden` 的草稿也不行，檔案和提交紀錄別人都看得到。

純靜態網站：訪客打開的是已經產生好的 HTML、CSS 與一支資料 JS，沒有後端、不需要額外的 API 請求。

## 內容後台（admin/）

網址：`https://hachimanstudio.com/admin/`（不在導覽列上，也不會被搜尋引擎收錄）。

可以寫消息與更新日誌、改遊戲資料（狀態、連結、圖片）、新增與排序作品、改每一頁的文字，以及網站設定（Email、社群連結、GoatCounter、AdSense、搜尋與分享描述）。中文與英文並排編輯，英文留空時英文版會先顯示中文。遊戲介紹頁的內文是 HTML 檔，要在 `content/games/` 改。

運作方式（沒有後端伺服器）：

1. 後台本身也是靜態網頁，用你的 GitHub 權杖直接呼叫 GitHub API，把修改提交到 `main`：只會改 `content/` 裡的 `site.json`、`games.json`、`news.json`、`works.json`，以及新上傳的圖片（`assets/img/works/`、`assets/img/games/`）。
2. 上傳的圖片在瀏覽器裡就縮到 1600px 寬並轉成 WebP，不會把手機原圖放上網站。
3. `.github/workflows/build.yml` 偵測到提交後執行 `tools/build_site.py` 產生頁面，提交回 `main` 並請 GitHub Pages 重新部署，大約 1–2 分鐘上線。
4. 還沒發布的修改會自動存成這台電腦的草稿，不小心關掉分頁也不會不見（新上傳的圖片除外）。下次打開只套回草稿裡改過的檔案；同一個檔案在那之後也有更新時，確認視窗會寫出是哪一個。
5. 按「儲存並發布」時，後台先檢查常見的錯：缺圖、網址漏了 `https://`、接案服務的例子指到不存在或已隱藏的作品等，有問題就不讓發布。完整的檢查仍然在建置時（`tools/build_site.py`）。
6. 後台頁面設了 Content-Security-Policy，只執行本站的程式與樣式，只連本站和 api.github.com。要在後台用別的來源，得一起改 `admin/index.html`。

第一次使用：到 GitHub → Settings → Developer settings → [Fine-grained tokens](https://github.com/settings/personal-access-tokens/new) 產生權杖，Repository access 只選 `HachimanStudio`，Repository permissions 的 **Contents** 設為 Read and write（想在後台看到上線進度，再把 **Actions** 設為 Read-only）。權杖只會送到 api.github.com；沒勾「記住」時關掉分頁就會忘記。

## 檔案分工

| 想改什麼 | 改哪裡 |
| --- | --- |
| 消息、更新日誌、公告 | 後台、`tools/add_news.py`，或 `content/news.json` |
| 遊戲的狀態、類型、連結、圖片 | 後台，或 `content/games.json` |
| 遊戲介紹頁的內文 | `content/games/<代號>.zh.html`、`.en.html` |
| 頁面文字、接案服務、時間線、聯絡方式 | 後台，或 `content/site.json`（每個文字欄位是 `{"zh": …, "en": …}`） |
| 作品 | 後台，或 `content/works.json`；獨立頁面的內文在 `content/articles/` |
| 版面與 HTML 結構 | `templates/*.html`（Jinja2） |
| 導覽列、按鈕等固定介面文字 | `tools/build_site.py` 的 `UI` |
| 隱私權政策 | `templates/privacy.html`（中英文直接寫在模板裡，改了記得改「最後更新」日期） |
| 互動行為（手機選單、篩選、作品詳細視窗） | `assets/js/site.js` |
| 顏色、字體 | `assets/css/style.css` 最上方的 `:root` |
| 會動的遊戲主視覺 | `tools/make_motion.py`（哪裡會動）、`assets/js/alive.js`（怎麼動），說明見下面「會動的主視覺」 |
| 作品封面 | 後台上傳，或放在 `assets/img/works/`；多數是實際畫面截圖（`*-shot*.webp`、手機框 `*-phone-*.webp`），抽獎與輿情用 `python3 tools/gen_covers.py` 產生的示意圖 |

以下檔案由建置產生，**不要直接修改**（會被覆蓋）：根目錄、`games/`、`news/`、`projects/`、`en/` 裡所有的 `.html`，以及 `assets/js/works.js`、`assets/js/works.en.js`、`sitemap.xml`、`ads.txt`。

遊戲欄位：`stage` 是正式（full）、試玩（demo）或試做（dev，還不能玩）；`mode` 是單機（single）或線上（online）；`play` 是遊玩連結，第一個是主要按鈕；`watch` 是 `tools/check_games.py` 要看的網址；`tone` 是介紹頁頂端的底色和文字顏色；`featured` 是首頁最大的那一格；`shots` 是介紹頁上方的遊戲畫面，`src_en` 可以讓英文頁換成另一張；`og_image` 是分享到社群時的預覽圖。遊戲改代號、隱藏或移除之後，建置會把舊的介紹頁一起刪掉。

`before_play` 是介紹頁「開始玩」下面的一行提醒（中英各一句：手機怎麼拿、要下載多少、App 內建瀏覽器跑不動等），只寫確定的事，沒有就不顯示。後台沒有這一欄，直接改 `content/games.json`（後台存檔不會把它弄掉）。

`games.json` 的每款遊戲和 `site.json` 的每一頁可以填 `updated`（YYYY-MM-DD，內容最後改的日期），用在 `sitemap.xml`；沒填就用相關消息的日期。

沒有獨立頁面的作品，詳細視窗裡的做法與連結也會寫進 `works.html`（搜尋引擎和沒開 JavaScript 的訪客看得到）；任職單位內部工具和校園抽獎除外，只放在視窗裡。

作品欄位：`featured` 會出現在首頁；`hidden` 先不公開（它的獨立頁面也一起下架）；`date`（YYYY-MM）決定在成長時間線的位置；`access` 是可實際使用（live）、線上示範（demo）或僅介紹（none）；`origin` 是自主開發（own）、與夥伴合作（partner）、任職單位內部工具（workplace）或課程專案（course），接案頁的例子會標出來；連到 github.com 的連結會自動標示原始碼。作品在 `works.json` 裡的順序就是作品案例頁的順序。

## 會動的主視覺

遊戲主視覺本身沒有重畫。每張圖另外有一張很小的控制圖，記著哪裡會擺動（披風、尾巴、花草）、哪裡的光會明暗、哪裡有霧，由 `assets/js/alive.js` 在瀏覽器裡讓它動起來。角色的臉、手和身體不動。

- 首頁最大的那一格和遊戲介紹頁的主圖會自己動，右下角可以暫停，網站會記住。其他封面在滑鼠移上去時才動。
- 訪客的系統設了「減少動態效果」、開了省流量模式，或瀏覽器不支援 WebGL，就只看到原本的圖。
- **換了主視覺，要重做它的控制圖**，不然建置會提醒，那一張先不動：

  ```bash
  pip install numpy opencv-python Pillow
  python3 tools/make_motion.py 遊戲代號
  ```

  新遊戲要先在 `tools/make_motion.py` 寫一個函式，用 1280×720 的座標說明哪裡會動；沒有寫也沒關係，只是不會動。

## 圖片的小尺寸副本

列表和小格子用的是縮小過的副本（`<名稱>-s`、`<名稱>-t`），作品文章分享到社群用的是 1200×630 的 `<名稱>-og.jpg`。**換圖或加圖之後跑一次**：

```bash
pip install Pillow
python3 tools/make_thumbs.py
```

`content/thumbs.json` 記著每個副本是用哪一版原圖做的。原圖換過、副本沒重做時，建置改用原圖並提醒。後台新上傳的圖沒有副本也能用，只是載入比較慢。

## 在自己電腦上修改

```bash
pip install -r tools/requirements.txt   # 只需要 jinja2
python3 tools/build_site.py             # 改完 content/、templates/、CSS 或 JS 後執行
python3 -m http.server 8000             # 預覽：http://localhost:8000（後台：/admin/，可選「不登入，只看看」）
```

- 建置會列出沒填英文的欄位（warning），不會中斷。內容一定不對的時候（消息指到不存在的遊戲、缺圖、頁面之間的連結斷掉、可以玩卻沒有連結）會停下來，不會動到已經產生的頁面。
- 所有頁面引用 `style.css`、`works.js`、`works.en.js`、`site.js`、`alive.js` 時都帶 `?v=<內容雜湊>`，檔案一改，瀏覽器就會重新下載。
- 推到 `main` 後 GitHub Action 也會自動建置一次，忘了在本機建置也沒關係。

## 部署（GitHub Pages＋自訂網域）

Settings → Pages → Build and deployment → Source 選「Deploy from a branch」，Branch 選 `main`、資料夾 `/ (root)`。

自訂網域 `hachimanstudio.com`（2026-12-07 起）：

- 網域在 Cloudflare 買、DNS 也在 Cloudflare。根網域是 4 筆 A（`185.199.108.153`～`185.199.111.153`）和 4 筆 AAAA（`2606:50c0:8000::153`～`2606:50c0:8003::153`），`www` 是 CNAME 指到 `duicn187532.github.io`。全部設成「只限 DNS」（灰色雲朵），GitHub 才能自己申請 HTTPS 憑證。
- repo 根目錄的 `CNAME` 檔寫著網域，Settings → Pages 勾「Enforce HTTPS」。
- `tools/build_site.py` 的 `BASE` 是 `https://hachimanstudio.com/`（canonical、hreflang、分享圖用）；`404.html` 的 `<base href="/">`。
- 遊戲子網域是 Cloudflare Workers 的自訂網域，跟這個 repo 無關，DNS 不要動到它們。

## 廣告（AdSense）

網站本身不放廣告。遊戲裡可以有玩家自己按了才播的獎勵廣告，AdSense 要求驗證網站和放 `ads.txt` 在根網域，所以這兩樣放在這裡：

- 後台「網站設定 → 廣告」或 `content/site.json` 的 `settings.adsense` 填發布商 ID（`ca-pub-` 加 16 位數字）。
- 建置時每頁加上 `<meta name="google-adsense-account">`，並產生根目錄的 `ads.txt`。留空就不加，`ads.txt` 也會刪掉。

## 訪客統計（GoatCounter）

使用 [GoatCounter](https://www.goatcounter.com/)：免費、不使用 cookie，不需要隱私同意視窗。統計網站的每一頁；線上示範（`demos/`）和遊戲不統計。

1. 到 goatcounter.com 註冊，設定一個代碼（例如 `hachiman`，後台網址就是 `https://hachiman.goatcounter.com`）。
2. 在後台「網站設定」填入代碼（或改 `content/site.json` 的 `settings.goatcounter`）。
3. 要在頁尾顯示「累計瀏覽 N 次」：GoatCounter 後台 → Settings → 勾選「Allow adding visitor counts on your website」。沒開啟時頁尾不會顯示數字，但統計照常進行。

留空代碼時完全不統計。本機預覽（localhost）不會被計入。

## 線上示範（demos/）

不能公開正式入口或原始碼的作品，提供「原本介面＋虛構資料」的離線示範版。示範版都不發出任何 API 請求，資料只存在瀏覽者自己的瀏覽器。

| 示範 | 來源 | 做法 |
| --- | --- | --- |
| `demos/meetbook/` | MeetBook 前端（`demos-src/meetbook`） | 複製原本的 React 前端；會議室名稱、照片、部門改為通用的虛構內容；`src/api/meetingApi.ts` 換成瀏覽器內的虛構預約資料，`backend.ts` 改為一律拒絕連線 |
| `demos/avalon/` | avalon（私人 repo） | HAVALON 改名前的舊示範版，網站上不再連過去，只讓以前分享的連結還能開。只放建置結果，不放原始碼。以原本的頁面與遊戲邏輯建置，`/api/*` 在瀏覽器內模擬，只能開單人測試房 |
| `demos/learning-pass/` | 學習通行證前端（`demos-src/learning-pass`） | 沿用原本的前端，名稱與課程改為虛構內容；`src/api/api.ts` 回傳虛構的「示範學員」，問卷改為本機頁面 |
| `demos/voteright/` | VoteRight（Magenga/VoteRight，公開 repo） | 原本的 Flask 頁面改為靜態版；題庫取自原專案，候選人以 A／B／C 匿名，不載入廣告與 Facebook，作答不送出 |
| `demos/tongling/` | tongling-alpha 正式版前端（`demos-src/tongling`） | 前端程式碼未改動；`src/demo/` 重播在本機用正式版後端載入虛構範例專案後錄下的回應，不執行 AI、不儲存 |

重新建置某個示範（輸出會覆蓋 `demos/<名稱>/`）：

```bash
cd demos-src/meetbook && npm ci && npx vite build
# vite.config.ts 會拿掉字型的 .woff 備援檔，只留 woff2
```

### 關於 MeetBook（正式營運中）

MeetBook 是正式營運中的系統，本網站**不使用任何正式環境資源**：不放正式站網址、不嵌入、不呼叫正式 API，也沒有正式站截圖。示範版的封面截圖來自上面的離線示範，會議與預約者都是虛構的。

## 素材授權

- 八萬、歐雷角色、標誌與插圖：© 八萬爸 / HACHIMAN STUDIO 八萬工作室，未經同意請勿重製（來源：AutoML repo 的 `src/assets/brand/`）。
- Lato 字型：SIL Open Font License 1.1（`assets/fonts/OFL-Lato.txt`）。
