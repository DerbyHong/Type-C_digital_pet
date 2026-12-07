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

小雞和蛋已換成正式圖（原圖在老師電腦的「美術素材」資料夾），用 `tools/process_ai_sprites.py` 轉換。成長期、成熟期目前只有待機和開心，走路、睡覺會自動改用待機。
