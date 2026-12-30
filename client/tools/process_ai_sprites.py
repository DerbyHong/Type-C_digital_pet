"""把 ChatGPT 產生的「假像素」寵物圖（美術素材資料夾）轉成程式用的 2×2 動畫表。

用法：
  python process_ai_sprites.py <美術素材資料夾> <輸出資料夾 assets/pets> [--log 紀錄.json] [--preview 預覽.png] [--dry-run]

辨認圖片（老師不用改檔名）：
1. 舊檔名（例如「小雞-待機動畫.png」）和「已整理/<代號>.png」直接認得。
2. 其他新下載的圖（ChatGPT 給的亂數檔名）依檔案時間排序：
   - 有「一鍵複製頁面」的複製紀錄（--log）：照紀錄裡第一次複製的順序，一張對一個代號。
   - 沒有紀錄：照 ai_art_manifest.json 的順序，依序對到「還沒有圖的代號」。
   - 圖比代號多（重畫過又都下載）時，多的會列出來，由人看預覽圖確認。
3. 認出來的新圖會複製一份到「美術素材/已整理/<代號>.png」，下次就固定了。

轉換規則：
- 每格 128×128（v0.7.1 起兩倍解析度；寵物畫布 128 像素剛好 1:1），透明背景，貼底置中。
  下面的身高、位移等數字都是用以前 64 格的單位寫的，程式會自動乘上 K = 格子大小 / 64。
- 大圖用「每格取最多的顏色」縮成真像素，外框深色優先，避免外框斷掉。
- 某階段沒有待機/開心的動作表、但有設計稿時：用設計稿自動做待機（上下起伏）和開心（小跳）。
- 蛋：初始圖做待機/開心/睡覺；裂痕 1～3 優先用 E1～E3 的圖，沒有的話用舊的孵化動畫表前 3 格。
- 只輸出有原圖的項目，沒有原圖的不會覆蓋（佔位圖保留）。
"""
import sys, os, re, json, shutil, argparse, hashlib
from PIL import Image, ImageDraw
import numpy as np
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
DARK = float(os.environ.get('DARK', 0.5))
F = int(os.environ.get("FRAME", 128))
K = F // 64   # 解析度倍數（64 格 = 1、128 格 = 2）
H_EGG, H_BABY, H_TEEN, H_ADULT = [int(v) * K for v in os.environ.get('SIZES', '32,30,46,56').split(',')]
STAGE_H = {'baby': H_BABY, 'teen': H_TEEN, 'adult': H_ADULT}
SORTED = '已整理'
# 河豚身體比較圓、開心時會鼓成約 1.6 倍的球，身高設小一點才放得進 64px 格子
FLOAT_H = {'pufferfish': {'baby': 24 * K, 'teen': 30 * K, 'adult': 36 * K}}
# 這些動作直接用待機的放大倍率（ChatGPT 畫的大小本來就一致；企鵝睡覺是坐著睡，用寬度對齊會變太大）
SLEEP_SHRINK = {'pufferfish': 0.85}   # 河豚睡覺時縮小一點
SAME_SCALE = {'pufferfish': ('walk', 'happy', 'sleep'), 'penguin': ('sleep',)}

# 舊檔名 → 內部鍵（species/stage/action，設計稿 action = design）
LEGACY = {
    '小雞-幼年期.png': 'chick/baby/design', '小雞-成長期.png': 'chick/teen/design', '小雞-成熟期.png': 'chick/adult/design',
    '小雞-待機動畫.png': 'chick/baby/idle', '小雞-行走動畫.png': 'chick/baby/walk',
    '小雞-開心動畫.png': 'chick/baby/happy', '小雞-睡覺動畫.png': 'chick/baby/sleep',
    '蛋-初始.png': 'egg/plain/design', '蛋-孵化動畫.png': 'egg/hatch/sheet',
}

def item_key(it):
    if it['kind'] == 'item': return f"item/{it['stage']}"
    if it['kind'] == 'bg': return f"bg/{it['stage']}"
    if it['kind'] == 'egg_still': return f"egg/{it['stage']}/design"
    if it['kind'] == 'design': return f"{it['species']}/{it['stage']}/design"
    return f"{it['species']}/{it['stage']}/{it['action']}"

def load_manifest():
    with open(os.path.join(HERE, 'ai_art_manifest.json'), encoding='utf-8') as f:
        return json.load(f)['items']

def load_log(path):
    """一鍵複製頁面的紀錄：{"log":[{"id":"K03","t":毫秒}, ...]} 或直接是陣列。"""
    if not path: return []
    with open(path, encoding='utf-8') as f: data = json.load(f)
    ev = data['log'] if isinstance(data, dict) else data
    return sorted(((e['t'] / 1000.0, e['id']) for e in ev if 'id' in e and 't' in e))

# ---------------- 辨認 ----------------
def identify(src, items, log):
    ids = {it['id'] for it in items}
    by_id = {it['id']: it for it in items}
    known, new, named = {}, [], {}   # named：老師自己用代號開頭命名的圖（例如 D13-new.png），優先採用
    sdir = os.path.join(src, SORTED)
    for name in sorted(os.listdir(src)):
        p = os.path.join(src, name)
        if not name.lower().endswith('.png') or not os.path.isfile(p): continue
        if name in LEGACY: known[LEGACY[name]] = p; continue
        m = re.match(r'^([A-Za-z]\d+)(?![0-9])', name)   # 大小寫都可以（k11-new.png = K11）
        if m and m.group(1).upper() in ids: named[m.group(1).upper()] = p; continue
        new.append(p)
    if os.path.isdir(sdir):   # 已整理的圖優先於舊檔名
        for name in sorted(os.listdir(sdir)):
            m = re.match(r'^([A-Z]\d+)\.png$', name)
            if m and m.group(1) in ids: known[item_key(by_id[m.group(1)])] = os.path.join(sdir, name)
            elif name.lower().endswith('.png'): new.append(os.path.join(sdir, name))   # 不小心下載到 已整理/ 的新圖也算
    # 已經整理過的原圖（內容和 已整理/ 裡某張一樣）不再當新圖
    digest = lambda p: hashlib.sha1(open(p, 'rb').read()).hexdigest()
    done = {digest(p) for p in known.values() if os.path.dirname(p) == sdir}
    new = [p for p in new if digest(p) not in done]
    new.sort(key=os.path.getmtime)
    assigned = {}   # id -> path
    report = []
    for iid, p in named.items():
        sp = os.path.join(sdir, f'{iid}.png')
        if not (os.path.exists(sp) and open(sp, 'rb').read() == open(p, 'rb').read()):
            assigned[iid] = p   # 會複製到 已整理/，取代舊圖
        else:
            known[item_key(by_id[iid])] = sp
    # 有紀錄：用紀錄裡「第一次複製」的順序（已經有圖的代號跳過）；沒有紀錄：清單裡還沒有圖的代號。
    # 依下載時間的先後一張對一張（ChatGPT 生圖要一段時間，常常是複製下一張之後才下載上一張，所以不用時間點硬配）。
    if log:
        seq = []
        for _, iid in log:
            if iid in by_id and iid not in seq and item_key(by_id[iid]) not in known: seq.append(iid)
    else:
        seq = [it['id'] for it in items if item_key(it) not in known]
    seq = [i for i in seq if i not in assigned]
    for p, iid in zip(new, seq): assigned[iid] = p
    for p in new[len(seq):]: report.append((os.path.basename(p), None, '多出來的圖（可能是重畫的），請人工確認'))
    for iid, p in assigned.items():
        report.append((os.path.basename(p), iid, by_id[iid]['label'] if iid in by_id else '?'))
    return known, assigned, report

# ---------------- 影像處理 ----------------
def load(p): return clear_bg(np.asarray(Image.open(p).convert('RGBA')))

def clear_bg(a):
    """ChatGPT 有時給白底、淺灰底或「畫出來的透明格子」：從邊緣灌水，把連到邊緣的淺色、低彩度像素變透明。
    角色有深色外框擋著，肚子的白色不會被清掉。原本就透明的圖不受影響。"""
    a = a.copy(); rgb = a[..., :3].astype(int); op = a[..., 3] > 0
    border = np.concatenate([op[0], op[-1], op[:, 0], op[:, -1]])
    if border.mean() < 0.5: return a
    magenta = (rgb[..., 0] > 190) & (rgb[..., 2] > 190) & (rgb[..., 1] < 90)   # 不能透明時指定的桃紅底
    bgish = op & (((rgb.min(-1) > 175) & (rgb.max(-1) - rgb.min(-1) < 30)) | magenta)
    lab, _ = ndimage.label(bgish)
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    if edge: a[np.isin(lab, list(edge)), 3] = 0
    return a

def components(rgba):
    m = rgba[..., 3] > 100
    lab, n = ndimage.label(m, structure=np.ones((3, 3)))
    sizes = ndimage.sum(m, lab, range(1, n + 1))
    return lab, sizes

def keep(rgba, mode, thr=0.03):
    """mode: 'all' | 'main' (largest component only) | 'big' (components >= thr of largest)"""
    lab, sizes = components(rgba)
    if mode == 'all' or len(sizes) == 0:
        m = rgba[..., 3] > 100
    else:
        big = sizes.max()
        ids = [i + 1 for i, s in enumerate(sizes) if (s == big if mode == 'main' else s >= thr * big)]
        m = np.isin(lab, ids)
    out = rgba.copy(); out[~m] = 0
    return out

def bbox(rgba):
    ys, xs = np.nonzero(rgba[..., 3] > 100)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1

PALETTE = None   # 一張圖 16 格共用的調色盤（stage_sheet 用）；None = 每格自己算
def sheet_palette(rgba, gap=26):
    """整張 4×4 圖共用一個調色盤：腮紅、舌頭、金角這種小面積的顏色不會被併掉，每格顏色也一致（不會閃爍）。"""
    px = rgba[rgba[..., 3] > 100][:, :3].astype(int)
    bins, inv, cnt = np.unique((px // 8) @ [1024, 32, 1], return_inverse=True, return_counts=True)
    mean = np.stack([np.bincount(inv, px[:, i]) for i in range(3)], 1) / cnt[:, None]
    pal = []
    for i in np.argsort(-cnt):   # 從最多的顏色開始，跟已選的差夠多才收
        if cnt[i] < 0.0004 * len(px): break
        if all(np.linalg.norm(mean[i] - c) > gap for c in pal): pal.append(mean[i])
    # 第二輪：剩下離調色盤還很遠的像素（紅鼻子、項圈、藍色的 z，面積小、深淺又分散）用比較粗的格子再找一次
    for _ in range(12):
        far = px[np.min([((px - c) ** 2).sum(1) for c in pal], axis=0) > 45 ** 2]
        if len(far) < 0.0001 * len(px): break
        _, inv, cnt = np.unique((far // 32) @ [64, 8, 1], return_inverse=True, return_counts=True)
        if cnt.max() < 0.0001 * len(px): break
        pal.append(np.median(far[inv == cnt.argmax()], axis=0))
    return np.round(pal).astype(int)

def downsample(rgba, scale):
    """把 AI 假像素圖縮成真像素：每格取最多的顏色，外框深色優先。"""
    h, w = rgba.shape[:2]
    tw, th = max(1, round(w * scale)), max(1, round(h * scale))
    rgb = Image.fromarray(rgba).convert('RGB')
    q = rgb.quantize(colors=28, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = np.array(q.getpalette()[:28 * 3]).reshape(-1, 3)
    if ACCENT:   # 小面積的特色色（項圈、鈴鐺、綠眼睛）會被大面積的毛色吃掉：另外用八叉樹找出差很多的顏色補進調色盤
        oc = rgb.quantize(colors=28, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
        opal = np.array(oc.getpalette()[:28 * 3]).reshape(-1, 3)
        extra = [c for c in opal if np.sqrt(((pal - c) ** 2).sum(1)).min() > 45]
        if extra:
            pal = np.vstack([pal] + extra)
            pi = Image.new('P', (1, 1)); pi.putpalette([int(v) for v in pal.ravel()] + [0] * (768 - pal.size))
            q = rgb.quantize(palette=pi, dither=Image.Dither.NONE)
    if PALETTE is not None:
        pal = PALETTE
        px = rgba[..., :3].astype(int)
        qi = np.stack([((px - c) ** 2).sum(-1) for c in pal]).argmin(0)
    else:
        qi = np.asarray(q).astype(int)
    qi = np.where(rgba[..., 3] > 100, qi, -1)
    dark = pal.sum(1) < 230
    if PALETTE is not None: dark &= np.ptp(pal, axis=1) < 60   # 深綠項圈、深紅繩子不算外框
    out = np.zeros((th, tw, 4), np.uint8)
    for y in range(th):
        y0, y1 = int(y * h / th), max(int(y * h / th) + 1, int((y + 1) * h / th))
        for x in range(tw):
            x0, x1 = int(x * w / tw), max(int(x * w / tw) + 1, int((x + 1) * w / tw))
            cell = qi[y0:y1, x0:x1].ravel()
            vals, cnt = np.unique(cell, return_counts=True)
            if (cell >= 0).sum() < 0.45 * len(cell): continue
            dmask = np.array([v >= 0 and dark[v] for v in vals])
            if dmask.any() and cnt[dmask].sum() >= DARK * len(cell):
                v = vals[dmask][cnt[dmask].argmax()]
            else:
                ov = vals[vals >= 0]; oc = cnt[vals >= 0]
                v = ov[oc.argmax()]
            out[y, x, :3] = pal[v]; out[y, x, 3] = 255
    return out

def sheet_rows(rgba):
    h, w = rgba.shape[:2]
    return [0, 0, 1, 1] if w < 1.4 * h else [0, 0, 0, 0]

def trim_edges(cell):
    """切線剛好切到隔壁格的小裝飾（驚嘆號、Zzz）時，碰到左右邊的小碎片拿掉。"""
    lab, sizes = components(cell)
    if len(sizes) == 0: return cell
    bad = [i + 1 for i, sz in enumerate(sizes) if sz < 0.03 * sizes.max() and
           ((lab[:, 0] == i + 1).any() or (lab[:, -1] == i + 1).any())]
    if not bad: return cell
    out = cell.copy(); out[np.isin(lab, bad)] = 0
    return out

def quads(rgba, pick=None):
    """取出 4 格動畫。正方形圖 = 2×2；橫長條 = 一排 N 格（自動判斷 4/6/8 格，多於 4 格就平均挑 4 格）。"""
    h, w = rgba.shape[:2]
    if w < 1.4 * h:
        hh, hw = h // 2, w // 2
        return [rgba[:hh, :hw], rgba[:hh, hw:], rgba[hh:, :hw], rgba[hh:, hw:]]
    col = (rgba[..., 3] > 100).sum(0)
    on = np.concatenate([[False], col > 0, [False]]).astype(int)
    starts, ends = np.nonzero(np.diff(on) == 1)[0], np.nonzero(np.diff(on) == -1)[0]
    widths = ends - starts
    gaps = starts[1:] - ends[:-1]
    pitch = np.median(widths) + (np.median(gaps) if len(gaps) else 0)
    x0, x1 = starts[0], ends[-1]
    n = max(1, int(round((x1 - x0) / pitch)))
    step = (x1 - x0) / n
    cuts = [x0]
    for k in range(1, n):   # 每條切線找附近最空的那一欄（格子間的空隙）
        b = x0 + k * step; lo, hi = int(b - step / 4), int(b + step / 4)
        win = col[lo:hi]; m = win.min(); idx = np.nonzero(win == m)[0]
        cuts.append(lo + int(idx[len(idx) // 2]))
    cuts.append(x1)
    cells = [trim_edges(rgba[:, cuts[k]:cuts[k + 1]]) for k in range(n)]
    if pick and max(pick) < n: pass   # 指定要哪 4 格（見 FRAME_PICK）
    else: pick = [round(i * n / 4) for i in range(4)] if n > 4 else list(range(n)) + [n - 1] * (4 - n)
    return [cells[i] for i in pick]

def grid4(rgba):
    """一個階段一張圖（4×4：每列一個動作，待機／走路／開心／睡覺，每列 4 格）→ {動作: [4 格]}。
    ChatGPT 的格子不一定平均，每條切線在理想位置附近找最空的地方。"""
    def cuts(count):
        n = len(count); out = [0]
        for k in range(1, 4):
            b, r = k * n // 4, n // 14
            win = count[b - r:b + r]; idx = np.nonzero(win == win.min())[0]
            out.append(b - r + int(idx[np.abs(idx - r).argmin()]))   # 一樣空的話，選最靠近平均切線的
        return out + [n]
    m = rgba[..., 3] > 100
    ys = cuts(m.sum(1)); res = {}
    for r, a in enumerate(('idle', 'walk', 'happy', 'sleep')):
        band = rgba[ys[r]:ys[r + 1]]; xs = cuts((band[..., 3] > 100).sum(0))
        res[a] = [trim_edges(band[:, xs[c]:xs[c + 1]]) for c in range(4)]
    return res

def place(frames_src, scale, mode='big', thr=0.03, _fit=False, rows=None):
    """把格子放進 F×F，每格各自對齊（ChatGPT 的 4 格位置常常沒對準，直接照切會上下左右跳）：
    - 左右：每格主體的中心對到畫布中央。
    - 上下：同一列的格子以「腳最低的那格」為地面，其他格保留離地高度（開心的跳躍）；地面貼底。"""
    rows = rows or [0] * len(frames_src)
    info = []
    for fr in frames_src:
        k = keep(fr, mode, thr)
        if not (k[..., 3] > 100).any():
            info.append(None); continue
        x0, y0, x1, y1 = bbox(k); mx0, my0, mx1, my1 = bbox(keep(fr, 'main'))
        info.append((downsample(k[y0:y1, x0:x1], scale), x0, y0, mx0, mx1, my1))
    base = {}
    for r, it in zip(rows, info):
        if it: base[r] = max(base.get(r, 0), it[5])
    placed = []
    for r, it in zip(rows, info):
        if not it: placed.append(None); continue
        sm, x0, y0, mx0, mx1, my1 = it
        cx = ((mx0 + mx1) / 2 - x0) * scale; foot = (my1 - y0) * scale; lift = (base[r] - my1) * scale
        placed.append((sm, F / 2 - cx, (F - 2 * K) - lift - foot))
    ok = [q for q in placed if q]
    lx = min(px for sm, px, py in ok); rx = max(px + sm.shape[1] for sm, px, py in ok)
    ty = min(py for sm, px, py in ok)
    over = max((rx - lx) / (F - 2 * K), (F - ty) / (F - K))
    if over > 1 and not _fit:   # 超出畫布（跳很高、身體很長）：整組縮小到放得下
        return place(frames_src, scale / over * 0.98, mode, thr, True, rows)
    res = []
    for q in placed:
        c = Image.new('RGBA', (F, F))
        if q: c.alpha_composite(Image.fromarray(q[0]), (int(round(q[1])), int(round(q[2]))))
        res.append(c)
    return res

def still(rgba, scale, mode='big'): return place([rgba], scale, mode)[0]
def shift(im, dx, dy):
    c = Image.new('RGBA', im.size); c.paste(im, (dx, dy), im); return c
def scale_for(rgba, target_h, mode='main'):
    x0, y0, x1, y1 = bbox(keep(rgba, mode)); return target_h / (y1 - y0)
def scale_for_frames(frames, target_h):
    """用 4 格主體高度的中位數（避免第 1 格剛好蹲下或跳起來時比例跑掉）。"""
    hs = [bbox(keep(f, 'main'))[3] - bbox(keep(f, 'main'))[1] for f in frames if (f[..., 3] > 100).any()]
    return target_h / float(np.median(hs))
def sheet(frames):
    s = Image.new('RGBA', (F * 2, F * 2))
    for i, f in enumerate(frames): s.paste(f, ((i % 2) * F, (i // 2) * F))
    return s

def bob_frames(b): return [b, shift(b, 0, K), b, shift(b, 0, K)]          # 待機：上下輕微起伏
def hop_frames(b): return [b, shift(b, 0, -2 * K), shift(b, 0, -3 * K), shift(b, 0, -K)]  # 開心：小跳
def wobble(b): return [b, shift(b, K, 0), b, shift(b, -K, 0)]              # 蛋：左右晃

# 要保留小面積特色色的寵物階段（畫了項圈、鈴鐺的新圖）。其他維持原本的顏色處理，避免已經做好的圖變樣。
ACCENT_STAGES = {'cat/adult'}
ACCENT = False

# 長條動畫表（8 格）指定用哪 4 格（從 0 數）。沒列的就平均挑。
# 成年小貓睡覺 K15：第 1～2 格是「眼睛張開→慢慢閉上」的入睡過程，循環播放時不能出現睜眼，
# 所以只用閉眼的第 3、4、7、8 格（4、8 有 Zzz，交替出現）。
FRAME_PICK = {'cat/adult/sleep': [2, 3, 6, 7],
              'cat/adult/happy': [1, 2, 3, 4]}   # 開心 K14：瞇眼→起跳→跳最高→落地（第 1 格瞇眼，吃餅乾的滿足臉也用它）

def build(src_by_key):
    """回傳 {輸出相對路徑: PIL 圖}。"""
    global ACCENT, PALETTE
    out = {}
    for sp in ('chick', 'cat', 'dog', 'penguin', 'pufferfish', 'nian', 'reindeer'):
        for st, H in STAGE_H.items():
            g = lambda a: src_by_key.get(f'{sp}/{st}/{a}')
            ACCENT = f'{sp}/{st}' in ACCENT_STAGES
            if sp in FLOAT_H: H = FLOAT_H[sp][st]
            if g('all'):   # 四個動作在同一張圖：大小本來就一致，全部用待機的放大倍率
                src = load(g('all')); PALETTE = sheet_palette(src); acts = grid4(src); sc = scale_for(acts['idle'][0], H)
                for a, q in acts.items():   # 待機和走路只留身體（ChatGPT 偶爾會多畫動作線，循環播放會一閃一閃）
                    out[f'{sp}/{st}/{a}.png'] = place(q, sc, 'main' if a in ('idle', 'walk') else 'big', 0.004)
                PALETTE = None
                continue
            idle_scale = None
            if g('idle'):
                src = load(g('idle')); q = quads(src); idle_scale = scale_for(q[0], H)
                out[f'{sp}/{st}/idle.png'] = place(q, idle_scale, thr=0.004, rows=sheet_rows(src))
            same = SAME_SCALE.get(sp, ()) if idle_scale else ()
            for a in same:   # 同一張圖裡的大小變化（河豚鼓成球）會保留；每張圖用第 1 格（正常大小）對齊身高
                if g(a):
                    src = load(g(a)); q = quads(src)
                    sc = scale_for(q[0], H * SLEEP_SHRINK.get(sp, 1) if a == 'sleep' else H) if sp in FLOAT_H else idle_scale
                    out[f'{sp}/{st}/{a}.png'] = place(q, sc, thr=0.004, rows=sheet_rows(src))
            for a in ('walk', 'happy'):
                if a in same: continue
                if g(a):
                    src = load(g(a)); q = quads(src, FRAME_PICK.get(f'{sp}/{st}/{a}')); out[f'{sp}/{st}/{a}.png'] = place(q, scale_for_frames(q, H), thr=0.004, rows=sheet_rows(src))
            if g('sleep') and 'sleep' not in same:   # 躺下比較矮：用寬度對齊（睡姿寬度 ≈ 站姿寬度 × 1.15），每張圖的放大倍率不同也不怕
                src = load(g('sleep')); q = quads(src, FRAME_PICK.get(f'{sp}/{st}/sleep'))
                if g('idle'):
                    iq = quads(load(g('idle'))); bx = bbox(keep(iq[0], 'main'))
                    target_w = (bx[2] - bx[0]) * idle_scale * 1.15
                    sx = bbox(keep(q[0], 'main')); sc = target_w / (sx[2] - sx[0])
                else:
                    sc = scale_for(q[0], H * 0.65)
                out[f'{sp}/{st}/sleep.png'] = place(q, sc, thr=0.004, rows=sheet_rows(src))
            if g('design') and (not g('idle') or not g('happy')):
                d = load(g('design')); base = still(d, scale_for(d, H))
                if not g('idle'): out[f'{sp}/{st}/idle.png'] = bob_frames(base)
                if not g('happy'): out[f'{sp}/{st}/happy.png'] = hop_frames(base)
    ACCENT = False
    if src_by_key.get('egg/plain/design'):
        e = load(src_by_key['egg/plain/design']); egg = still(e, scale_for(e, H_EGG))
        out['egg/idle.png'] = [egg, egg, shift(egg, K, 0), egg]
        out['egg/happy.png'] = hop_frames(egg)
        out['egg/sleep.png'] = [egg] * 4
    hatch = src_by_key.get('egg/hatch/sheet')
    hq = quads(load(hatch)) if hatch else None
    for i, k in enumerate(['crack1', 'crack2', 'crack3']):
        p = src_by_key.get(f'egg/{k}/design')
        if p:
            r = load(p); b = still(r, scale_for(r, H_EGG), mode='big')
        elif hq is not None:
            b = place([hq[i]], scale_for(hq[0], H_EGG), mode='main' if i < 2 else 'big')[0]
        else:
            continue
        out[f'egg/{k}/idle.png'] = wobble(b)
        out[f'egg/{k}/happy.png'] = hop_frames(b)
        out[f'egg/{k}/sleep.png'] = [b] * 4
    res = {k: sheet(v) for k, v in out.items()}
    for k in PINK_MOUTH & set(res): res[k] = pink_mouth(res[k])
    for k in set(SPECKS) & set(res): res[k] = drop_specks(res[k], SPECKS[k])
    for key, p in src_by_key.items():   # 道具 32×32、背景 480×300，放在 pets 旁邊的 items/、backgrounds/
        if key.startswith('item/'):
            name = key[5:]
            res['../items/' + name + '.png'] = item_fit(load(p), ITEM_FIT[name]) if name in ITEM_FIT else item_sprite(load(p), bottom=name == 'hat')
        elif key.startswith('bg/'):
            res['../backgrounds/' + key[3:] + '.png'] = background(Image.open(p), top=key[3:] in BG_TOP, colors=256 if key[3:] in BG_RICH else 32)
    return res

def pink_mouth(sheet_img):
    """河豚張開的小嘴巴：改成深色小圈圈、中間一格肉色（老師要的）。閉著的嘴（一點或一條橫線）不動。"""
    im=np.array(sheet_img.convert('RGBA')).astype(int)
    H,W=im.shape[:2]; fw=W//2
    for fy in range(2):
      for fx in range(2):
        a=im[fy*fw:(fy+1)*fw, fx*fw:(fx+1)*fw]
        op=a[...,3]>100
        dark=op&(a[...,:3].sum(-1)<200)
        # 內部：四周都不透明
        inner=ndimage.binary_erosion(op,iterations=2)
        lab,n=ndimage.label(dark&inner)
        comps=[(np.argwhere(lab==i)) for i in range(1,n+1)]
        big=[c for c in comps if len(c)>=6*K*K]
        # 兩隻眼睛：差不多高、左右隔開、大小相近的一對（高解析度時魚鰭的外框也很大，不能只挑最大的兩塊）
        pairs=[(len(a_)+len(b_),a_,b_) for i,a_ in enumerate(big) for b_ in big[i+1:]
               if abs(a_[:,0].mean()-b_[:,0].mean())<3*K and 4*K<=abs(a_[:,1].mean()-b_[:,1].mean())<=20*K
               and max(np.ptp(a_[:,0]),np.ptp(b_[:,0]))<10*K and 0.5<len(a_)/len(b_)<2]
        if not pairs: continue
        eyes=list(max(pairs,key=lambda t:t[0])[1:])
        ey=np.mean([c[:,0].mean() for c in eyes]); ex0,ex1=sorted(c[:,1].mean() for c in eyes)
        cand=[c for c in comps if 2<=len(c)<6*K*K and c[:,0].mean()>ey and ex0<c[:,1].mean()<ex1]   # 嘴巴：兩眼中間、比眼睛低的小黑點
        if not cand: continue
        m=min(cand,key=lambda c:c[:,0].min())
        h=m[:,0].max()-m[:,0].min()+1; w=m[:,1].max()-m[:,1].min()+1
        if len(m)>=2*K*K and h>K and w<=h+K:   # 張開的小圓嘴（不是一條橫線）
            cy=int(round(m[:,0].mean())); cx=int(round(m[:,1].mean()))
            D=a[m[0][0],m[0][1]].copy()
            fill=a[cy,cx-3*K].copy()
            for y,x in m: a[y,x]=fill  # 先擦掉
            c0=cy-K//2; c1=cx-K//2   # 中間一格（K×K）肉色，上下左右各一格深色
            for dy,dx in ((-1,0),(1,0),(0,-1),(0,1)): a[c0+dy*K:c0+dy*K+K, c1+dx*K:c1+dx*K+K]=D
            a[c0:c0+K, c1:c1+K]=[232,128,120,255]
    return Image.fromarray(im.astype('uint8'))

# 要清掉零星小點（ChatGPT 畫的 z 縮小後只剩 1、2 格，看起來像髒點）的動作表
SPECKS = {'pufferfish/adult/sleep.png': (0,)}   # 動作表 → 要清的格（0 = 左上那格）
def drop_specks(img, frames, max_px=8 * K * K):
    a = np.array(img.convert('RGBA')); fw = a.shape[1] // 2
    for f in frames:
        cell = a[(f // 2) * fw:(f // 2 + 1) * fw, (f % 2) * fw:(f % 2 + 1) * fw]
        lab, n = ndimage.label(cell[..., 3] > 0)
        for i in range(1, n + 1):
            if (lab == i).sum() <= max_px: cell[lab == i] = 0
    return Image.fromarray(a)

# 要把張開的嘴巴改成肉色的動作表
PINK_MOUTH = {'pufferfish/adult/idle.png', 'pufferfish/adult/walk.png'}

IT = int(os.environ.get('ITEM', 32))
def item_sprite(rgba, bottom=False):
    """道具：縮成 32×32 真像素，最長邊 30 像素；帽子貼齊最下列，其他置中。"""
    r = keep(rgba, 'big'); x0, y0, x1, y1 = bbox(r)
    sc = (IT - 2) / max(x1 - x0, y1 - y0)
    sm = Image.fromarray(downsample(r[y0:y1, x0:x1], sc))
    c = Image.new('RGBA', (IT, IT))
    x = (IT - sm.width) // 2; y = IT - sm.height if bottom else (IT - sm.height) // 2
    c.alpha_composite(sm, (x, y)); return c

# 寵物專用配件：照 pet.js 的掛點擺（帽子 = 圓頂中間 x13、底部 y30、寬 23；圍巾類 = 中間 x16、上緣 y2、寬 30）
ITEM_FIT = {'hat-fish': (23, 13, 'bottom', 30), 'scarf-fish': (30, 16, 'top', 2)}
def item_fit(rgba, fit):
    w, cx, mode, yy = fit
    r = keep(rgba, 'big'); x0, y0, x1, y1 = bbox(r)
    sm = Image.fromarray(downsample(r[y0:y1, x0:x1], w / (x1 - x0)))
    c = Image.new('RGBA', (IT, IT))
    c.alpha_composite(sm, (max(0, cx - sm.width // 2), yy - sm.height if mode == 'bottom' else yy)); return c

BG_W, BG_H = 480, 300
BG_RICH = {'christmas', 'newyear', 'lantern', 'dragonboat'}   # 顏色多：32 色會讓紅燈籠、粉紅花褪色
BG_TOP = {'christmas'}   # 裁切時保留最上面（聖誕樹頂的星星），只裁下面
def background(im, top=False, colors=32):
    """背景：裁成 16:10 置中，縮成 480×300，限制顏色數維持像素風。"""
    im = im.convert('RGB'); w, h = im.size
    if w / h > BG_W / BG_H: nw = round(h * BG_W / BG_H); im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else: nh = round(w * BG_H / BG_W); y = 0 if top else (h - nh) // 2; im = im.crop((0, y, w, y + nh))
    im = im.resize((BG_W, BG_H), Image.BOX)
    return im.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert('RGBA')

def preview(sheets, path):
    keys = sorted(k for k in sheets if not k.startswith('..')); cols = 6; cw, ch = F * 2 + 8, F * 2 + 22
    rows = (len(keys) + cols - 1) // cols
    img = Image.new('RGBA', (cols * cw, max(1, rows) * ch), (236, 236, 236, 255)); d = ImageDraw.Draw(img)
    for i, k in enumerate(keys):
        x, y = (i % cols) * cw, (i // cols) * ch
        d.text((x + 4, y + 4), k.replace('.png', ''), fill=(0, 0, 0, 255))
        img.alpha_composite(sheets[k], (x + 4, y + 18))
    img.save(path)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('out')
    ap.add_argument('--log'); ap.add_argument('--preview'); ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    items = load_manifest(); by_id = {it['id']: it for it in items}
    known, assigned, report = identify(a.src, items, load_log(a.log))
    print('辨認結果：')
    for name, iid, note in report: print(f'  {name}  →  {iid or "（未使用）"}  {note}')
    if a.dry_run: return
    sdir = os.path.join(a.src, SORTED); os.makedirs(sdir, exist_ok=True)
    for iid, p in assigned.items():
        dst = os.path.join(sdir, f'{iid}.png'); shutil.copy2(p, dst)
        known[item_key(by_id[iid])] = dst
    sheets = build(known)
    for rel, im in sheets.items():
        p = os.path.normpath(os.path.join(a.out, rel)); os.makedirs(os.path.dirname(p), exist_ok=True); im.save(p)
    if a.preview: preview(sheets, a.preview)
    missing = [f"{it['id']} {it['label']}" for it in items if item_key(it) not in known]
    print(f'輸出 {len(sheets)} 張動作表。還沒有圖的代號（{len(missing)}）：' + '、'.join(missing))

if __name__ == '__main__':
    main()
