"""把 ChatGPT 產生的「假像素」小雞圖（美術素材資料夾）轉成程式用的 2×2 動畫表。

用法：python process_ai_sprites.py <美術素材資料夾> <輸出資料夾>
- 每格 64×64（畫布 128 像素剛好放大 2 倍），透明背景，貼底置中。
- 大圖用「每格取最多的顏色」縮成真像素，外框深色優先，避免外框斷掉。
- 成長期、成熟期目前只有一張靜態圖：自動做待機（上下起伏）和開心（小跳）。
- 孵化動畫表的前 3 格當作蛋的裂痕 1～3。
"""
import sys, os
from PIL import Image
import numpy as np
from scipy import ndimage

SRC = sys.argv[1]; OUT = sys.argv[2]
DARK = float(os.environ.get('DARK', 0.5))
F = int(os.environ.get("FRAME", 64))
def load(n): return np.asarray(Image.open(os.path.join(SRC, n)).convert('RGBA'))

def components(rgba, min_frac=0.0):
    m = rgba[..., 3] > 100
    lab, n = ndimage.label(m, structure=np.ones((3, 3)))
    sizes = ndimage.sum(m, lab, range(1, n + 1))
    return lab, sizes

def keep(rgba, mode, thr=0.03):
    """mode: 'all' | 'main' (largest component only) | 'big' (components >= 3% of largest)"""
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

def main_bbox(rgba): return bbox(keep(rgba, 'main'))

def downsample(rgba, scale):
    """把 AI 假像素圖縮成真像素：每格取最多的顏色，外框深色優先。"""
    h, w = rgba.shape[:2]
    tw, th = max(1, round(w * scale)), max(1, round(h * scale))
    img = Image.fromarray(rgba)
    rgb = img.convert('RGB')
    q = rgb.quantize(colors=28, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = np.array(q.getpalette()[:28 * 3]).reshape(-1, 3)
    qi = np.asarray(q).astype(int)
    alpha = rgba[..., 3] > 100
    qi = np.where(alpha, qi, -1)
    dark = pal.sum(1) < 230
    out = np.zeros((th, tw, 4), np.uint8)
    for y in range(th):
        y0, y1 = int(y * h / th), max(int(y * h / th) + 1, int((y + 1) * h / th))
        for x in range(tw):
            x0, x1 = int(x * w / tw), max(int(x * w / tw) + 1, int((x + 1) * w / tw))
            cell = qi[y0:y1, x0:x1].ravel()
            vals, cnt = np.unique(cell, return_counts=True)
            opaque = cell[cell >= 0]
            if len(opaque) < 0.45 * len(cell): continue
            dmask = np.array([v >= 0 and dark[v] for v in vals])
            if dmask.any() and cnt[dmask].sum() >= DARK * len(cell):
                v = vals[dmask][cnt[dmask].argmax()]
            else:
                ov = vals[vals >= 0]; oc = cnt[vals >= 0]
                v = ov[oc.argmax()]
            out[y, x, :3] = pal[v]; out[y, x, 3] = 255
    return out

def quads(rgba):
    h, w = rgba.shape[:2]; hh, hw = h // 2, w // 2
    return [rgba[:hh, :hw], rgba[:hh, hw:], rgba[hh:, :hw], rgba[hh:, hw:]]

def place(frames_src, scale, mode='big', bottom=None, thr=0.03):
    """frames_src: 同一張表裡的原始格子（座標一致）。用共同的位移放進 48x48，保留原圖的動作位移。"""
    small = []
    for fr in frames_src:
        fr = keep(fr, mode, thr)
        x0, y0, x1, y1 = bbox(fr)
        s = downsample(fr[y0:y1, x0:x1], scale)
        small.append((s, x0 * scale, y0 * scale))
    # 共同位移：以所有格子主體（main）的範圍置中、貼底
    mx0 = min(ox for s, ox, oy in small); mx1 = max(ox + s.shape[1] for s, ox, oy in small)
    my1 = max(oy + s.shape[0] for s, ox, oy in small)
    dx = (F - (mx1 - mx0)) / 2 - mx0; dy = (F - 2 if bottom is None else bottom) - my1
    res = []
    for s, ox, oy in small:
        c = Image.new('RGBA', (F, F))
        c.alpha_composite(Image.fromarray(s), (int(round(ox + dx)), int(round(oy + dy))))
        res.append(c)
    return res

def still(rgba, scale, mode='big'):
    return place([rgba], scale, mode)[0]

def shift(im, dx, dy):
    c = Image.new('RGBA', im.size); c.paste(im, (dx, dy), im); return c

def sheet(frames):
    s = Image.new('RGBA', (F * 2, F * 2))
    for i, f in enumerate(frames): s.paste(f, ((i % 2) * F, (i // 2) * F))
    return s

def save(path, frames):
    p = os.path.join(OUT, path); os.makedirs(os.path.dirname(p), exist_ok=True)
    sheet(frames).save(p)

def scale_for(rgba, target_h, mode='main'):
    x0, y0, x1, y1 = bbox(keep(rgba, mode)); return target_h / (y1 - y0)

H_EGG, H_BABY, H_TEEN, H_ADULT = [int(v) for v in os.environ.get('SIZES', '32,30,46,56').split(',')]
# ---------- 幼年期（4 張動作表）----------
idle_q = quads(load('小雞-待機動畫.png'))
s_baby = scale_for(idle_q[0], H_BABY)
for act, fn in [('idle', '小雞-待機動畫.png'), ('walk', '小雞-行走動畫.png'), ('happy', '小雞-開心動畫.png'), ('sleep', '小雞-睡覺動畫.png')]:
    q = quads(load(fn))
    s = scale_for(q[0], H_BABY) if act != 'sleep' else s_baby
    save(f'chick/baby/{act}.png', place(q, s, thr=0.004))

# ---------- 成長期、成熟期（只有一張靜態圖 → 自動做待機微動、開心跳跳）----------
def bob_frames(base):   # 待機：上下輕微起伏
    return [base, shift(base, 0, 1), base, shift(base, 0, 1)]
def hop_frames(base):   # 開心：小跳
    return [base, shift(base, 0, -2), shift(base, 0, -3), shift(base, 0, -1)]
for stage, fn, h in [('teen', '小雞-成長期.png', H_TEEN), ('adult', '小雞-成熟期.png', H_ADULT)]:
    src = load(fn)
    base = still(src, scale_for(src, h))
    save(f'chick/{stage}/idle.png', bob_frames(base))
    save(f'chick/{stage}/happy.png', hop_frames(base))

# ---------- 蛋 ----------
egg_src = load('蛋-初始.png')
egg = still(egg_src, scale_for(egg_src, H_EGG))
def wobble(b): return [b, shift(b, 1, 0), b, shift(b, -1, 0)]
save('egg/idle.png', [egg, egg, shift(egg, 1, 0), egg])
save('egg/happy.png', hop_frames(egg))
save('egg/sleep.png', [egg] * 4)
hq = quads(load('蛋-孵化動畫.png'))
s_h = scale_for(hq[0], H_EGG)
hatch = place(hq, s_h, mode='big')
for i, k in enumerate(['crack1', 'crack2', 'crack3']):
    b = place([hq[i]], s_h, mode='main' if i < 2 else 'big')[0]
    save(f'egg/{k}/idle.png', wobble(b))
    save(f'egg/{k}/happy.png', hop_frames(b))
    save(f'egg/{k}/sleep.png', [b] * 4)
save('_extra/egg_hatch.png', hatch)   # 孵化瞬間動畫（程式目前沒用到，先留著）
print('done')
