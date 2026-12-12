# Type-C（type-companion）打字練習小寵物

給國小三到六年級學生的打字練習遊戲：學生打對越多字，桌面上的像素寵物就長得越大。只在校內網路使用，不上雲端。

## 系統組成

| 部分 | 放在哪裡 | 資料夾 | 技術 |
| --- | --- | --- | --- |
| 伺服器＋教師後台 | 學校 Synology NAS（Docker） | `server/` | Python FastAPI、SQLite |
| 學生端桌面程式 | 電腦教室每台 Windows 11 | `client/` | Electron |

## 文件

- [在 Synology NAS 上安裝伺服器](docs/NAS安裝說明.md)
- [在電腦教室安裝學生端](docs/電腦教室安裝說明.md)
- [寵物圖檔規格（換正式美術用）](client/assets/pets/README.md)

## 遊戲規則摘要

- **經驗值**：只算打對的字。文字輸入模式每打對 1 個中文字（或 1 個英文單字）得 2 點；注音輸入模式每打對 1 個字或標點（，。？！：，照微軟新注音打法：Ctrl+, 是逗號、Ctrl+. 是句號、Ctrl+Shift+/ 是問號、Ctrl+Shift+1 是驚嘆號、Ctrl+Shift+; 是冒號）得 1 點，整篇打完再加上「總字數的一半」當獎勵；字母輸入模式每個英文單字 1 點，整篇打完同樣加上「總單字數的一半」（跟中文兩種模式的比例一樣）。
- **寵物互動**：左鍵點寵物打開／收起練習視窗；按住拖曳可以放到螢幕任何地方；右鍵叫出選單（摸摸牠、餵點心、睡覺／叫醒、登出）；滑鼠在寵物身上左右來回移動就是「摸摸」。
- **等級**：最高 15 級。升到第 N 級需要累積 50 × N × (N − 1) 點，例如 Lv2 = 100、Lv6 = 1,500、Lv11 = 5,500、Lv15 = 10,500。滿級後經驗值照樣累積。
- **成長階段**：每 5 級進化一次。蛋（累積 20 點經驗值孵化，超過一半後蛋殼漸漸出現裂痕）→ 幼年期（Lv1～5）→ 成長期（Lv6～10）→ 成熟期（Lv11～15）。
- **反作弊**：以 1 分鐘為一段計算，中文超過 100 字、英文超過 400 個字母、注音／字母模式超過 300 鍵，那一分鐘不算經驗值，並記錄給老師看。

## 版本號與發布

- 版本號寫在 `server/app/version.py` 和 `client/package.json`，兩邊要一樣（自動測試會檢查）。
- 改了版本號的程式合併到 `main` 後，GitHub 會自動把伺服器做成映像檔 `ghcr.io/derbyhong/typec-server:<版本>`，並建立 Release、附上學生端安裝檔。
- 伺服器後台最下面、學生端右下角都會顯示版本號。

## 開發者

```bash
cd server
pip install -r requirements.txt
python -m pytest tests         # 自動測試
uvicorn app.main:app --reload  # http://127.0.0.1:8000

cd client
npm install
npm test                                       # 打字判讀的自動測試
TYPEC_SERVER=http://127.0.0.1:8000 npm start   # 開啟學生端
```
