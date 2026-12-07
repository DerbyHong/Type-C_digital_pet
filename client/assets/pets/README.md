# 寵物圖檔規格

目前的圖是程式畫的**佔位圖**（`tools/make_placeholder_sprites.py`）。正式美術完成後，照下面的檔名直接覆蓋就好，不用改程式。

| 項目 | 規格 |
| --- | --- |
| 一張圖 | 一個動作，2×2 排列 4 格動畫，順序：左上 → 右上 → 左下 → 右下 |
| 每格大小 | 32×32 像素（其他大小也可以，程式會用圖寬的一半當一格，但四格要一樣大） |
| 背景 | 透明 PNG |
| 方向 | 面向右邊（往左走時程式會自動左右翻轉） |
| 動作 | `idle` 待機、`walk` 走路、`happy` 開心、`sleep` 睡覺 |

## 檔名

```
assets/pets/egg/idle.png  happy.png  sleep.png        ← 三種寵物共用的蛋（蛋不會走路）
assets/pets/chick/baby/idle.png walk.png happy.png sleep.png
assets/pets/chick/teen/...
assets/pets/chick/adult/...
assets/pets/cat/baby|teen|adult/...
assets/pets/dog/baby|teen|adult/...
```

`baby` 幼年期、`teen` 成長期、`adult` 成熟期。少了某個動作的圖時，程式會改用 `idle`。
