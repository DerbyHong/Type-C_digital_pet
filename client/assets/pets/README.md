# 寵物圖檔規格

目前的圖是程式畫的**佔位圖**（`tools/make_placeholder_sprites.py`）。正式美術完成後，照下面的檔名直接覆蓋就好，不用改程式。

| 項目 | 規格 |
| --- | --- |
| 一張圖 | 一個動作，2×2 排列 4 格動畫，順序：左上 → 右上 → 左下 → 右下 |
| 每格大小 | 32×32 或 64×64 像素（程式會用圖寬的一半當一格，四格要一樣大）。小雞正式圖用 64×64 |
| 背景 | 透明 PNG |
| 方向 | 面向右邊（往左走時程式會自動左右翻轉） |
| 動作 | `idle` 待機、`walk` 走路、`happy` 開心、`sleep` 睡覺 |

## 檔名

```
assets/pets/egg/idle.png  happy.png  sleep.png        ← 三種寵物共用的蛋（沒有臉、沒有裂痕，蛋不會走路）
assets/pets/egg/crack1/idle.png happy.png sleep.png   ← 快孵化時的裂痕：經驗值到孵化門檻的 50%
assets/pets/egg/crack2/...                            ← 75%
assets/pets/egg/crack3/...                            ← 90%（快出來了）
assets/pets/chick/baby/idle.png walk.png happy.png sleep.png
assets/pets/chick/teen/...
assets/pets/chick/adult/...
assets/pets/cat/baby|teen|adult/...
assets/pets/dog/baby|teen|adult/...
```

蛋累積 20 點經驗值（大約打完一首短詩）就會孵化。裂痕的圖沒有放的話，程式會一直用沒裂痕的蛋。

`baby` 幼年期、`teen` 成長期、`adult` 成熟期。少了某個動作的圖時，程式會改用 `idle`。

## 正式美術

原圖在老師電腦的「美術素材」資料夾，用 `tools/process_ai_sprites.py` 轉換（每格 64×64）。

**生圖流程**：老師用「Type-C 生圖一鍵複製」頁面，每隻寵物一個 ChatGPT 對話，先貼總設定、再一張一張按「複製」貼上短指令。要生的圖和代號（E1～E3 蛋的裂痕、C1～C8 小雞、K01～K15 小貓、D01～D15 小狗、I1～I6 道具、B1～B2 背景）都列在 `tools/ai_art_manifest.json`。

**免改檔名**：下載的圖直接放進「美術素材」，轉換程式會辨認：

```
python tools/process_ai_sprites.py <美術素材> assets/pets --log 進度紀錄.json --preview 預覽.png
```

- `--log`：頁面「複製進度紀錄」的內容。下載的圖依檔案時間排序，照紀錄裡第一次複製的順序一張對一個代號。圖比代號多（重畫又都下載）時會列出來，看預覽圖人工確認。
- 沒有 `--log`：依檔案時間，照清單順序對到還沒有圖的代號。
- 認出來的圖會複製到「美術素材/已整理/<代號>.png」，之後就固定。要手動指定或換掉某張，把檔名改成代號開頭（例如 `D13-new.png`），會優先採用並取代已整理裡的舊圖。
- 先加 `--dry-run` 只看辨認結果不輸出。沒有原圖的項目不會覆蓋，佔位圖會保留。
- 道具（I1～I6）輸出到 `assets/items/`，32×32、最長邊 30 像素，帽子貼齊最下列、其他置中；背景（B1～B2）裁成 16:10 後縮成 480×300，輸出到 `assets/backgrounds/`。
- 某階段只有設計稿時，自動用設計稿做待機和開心；走路、睡覺沒有圖時程式會改用待機。
