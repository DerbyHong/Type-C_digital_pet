// 寵物動畫播放器
// 圖檔規格：assets/pets/<寵物>/<階段>/<動作>.png，2×2 排列 4 格（左上→右上→左下→右下），面向右邊。
// 蛋共用 assets/pets/egg/<動作>.png；快孵化時的裂痕依序是 egg/crack1、crack2、crack3 資料夾（沒有就用沒裂痕的蛋）。每格大小不限（程式會用圖寬的一半當一格），顯示時用像素放大。
(function () {
  const FPS = { idle: 3, walk: 6, happy: 6, sleep: 2 };
  const cache = new Map();

  function load(src) {
    if (!cache.has(src)) {
      cache.set(src, new Promise((resolve) => {
        const img = new Image();
        img.onload = () => resolve(img);
        img.onerror = () => resolve(null);
        img.src = src;
      }));
    }
    return cache.get(src);
  }

  // stage 可以是 "egg"、"egg-crack1"～"egg-crack3"、"baby"、"teen"、"adult"
  // species 可以帶毛色："dog@sky" → assets/pets/dog/colors/sky/…（圖由 tools/make_pet_colors.py 產生）
  function spritePath(species, stage, action) {
    const [sp, color] = species.split("@");
    const base = color ? `${sp}/colors/${color}` : sp;
    const folder = stage === "egg" ? "egg" : stage.startsWith("egg-") ? `egg/${stage.slice(4)}` : `${base}/${stage}`;
    return `../../assets/pets/${folder}/${action}.png`;
  }

  /** 蛋的裂痕程度：一半以前完全沒有裂痕，之後越接近孵化裂得越多。 */
  function eggStage(xp, hatchXp) {
    const p = hatchXp ? xp / hatchXp : 0;
    return p >= 0.9 ? "egg-crack3" : p >= 0.75 ? "egg-crack2" : p >= 0.5 ? "egg-crack1" : "egg";
  }
  /** 寵物現在該用哪一組圖（蛋會換成有裂痕的版本）。liveXp：練習中還沒上傳的經驗值。 */
  function visualStage(pet, liveXp = 0) {
    return pet.stage === "egg" ? eggStage(pet.xp + liveXp, pet.hatch_xp || 20) : pet.stage;
  }

  // 量出一張圖第一格裡寵物的範圍（0～1）：頭頂 top、腳底 bottom、頭的水平中心 headX。
  // 用來把對話框放在頭頂、把帽子戴在頭上、圍巾圍在脖子。
  const boxCache = new Map();
  function contentBox(img) {
    if (boxCache.has(img.src)) return boxCache.get(img.src);
    const fw = img.width / 2, fh = img.height / 2;
    const c = document.createElement("canvas");
    c.width = fw; c.height = fh;
    const g = c.getContext("2d");
    g.drawImage(img, 0, 0, fw, fh, 0, 0, fw, fh);
    let box = { top: 0, bottom: 1, headX: 0.5 };
    try {
      const data = g.getImageData(0, 0, fw, fh).data;
      const solid = (x, y) => data[(y * fw + x) * 4 + 3] > 20;
      let top = -1, bottom = -1;
      for (let y = 0; y < fh; y++) for (let x = 0; x < fw; x++) if (solid(x, y)) { if (top < 0) top = y; bottom = y; }
      if (top >= 0) {
        // 頭的中心：從頭頂往下 1/8 身高內（雞冠、耳朵），有畫東西的範圍的中間
        let minX = fw, maxX = 0;
        const headRows = Math.max(2, Math.round((bottom - top) / 8));
        for (let y = top; y <= top + headRows; y++) for (let x = 0; x < fw; x++) if (solid(x, y)) { minX = Math.min(minX, x); maxX = Math.max(maxX, x); }
        box = { top: top / fh, bottom: (bottom + 1) / fh, headX: (minX + maxX + 1) / 2 / fw };
      }
    } catch { /* 讀不到就用預設值 */ }
    boxCache.set(img.src, box);
    return box;
  }

  class SpritePlayer {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      // 畫布在畫面上的大小（CSS 像素）固定成 HTML 寫的 width/height；實際畫素依螢幕縮放（125%、150%…）另外算，見 fitBacking()
      this.cssW = canvas.width; this.cssH = canvas.height;
      if (!canvas.style.width) canvas.style.width = `${this.cssW}px`;
      if (!canvas.style.height) canvas.style.height = `${this.cssH}px`;
      this.frame = 0; this.img = null; this.facingLeft = false; this.key = "";
      this.timer = null;
    }
    // hold：停在某一格不動（例如吃完點心「滿足」的表情），null 就照常播動畫
    async set(species, stage, action, hold = null) {
      const key = `${species}/${stage}/${action}#${hold}`;
      if (key === this.key) return;
      this.key = key;
      let img = await load(spritePath(species, stage, action));
      if (!img && species.includes("@")) img = await load(spritePath(species.split("@")[0], stage, action)); // 沒有這個毛色的圖就用原色
      if (!img && action !== "idle") img = await load(spritePath(species, stage, "idle")); // 沒有這個動作就用待機
      if (!img && stage.startsWith("egg-")) img = await load(spritePath(species, "egg", action)) || await load(spritePath(species, "egg", "idle"));
      if (this.key !== key) return;
      this.img = img; this.frame = hold == null ? 0 : hold;
      // 實際用到的動作（沒有這個動作的圖時，會改用待機）：配件位置要照它來放
      this.species = species.split("@")[0]; this.stage = stage;
      this.action = img && img.src.endsWith(`/${action}.png`) ? action : "idle";
      this.box = img ? contentBox(img) : { top: 0, bottom: 1, headX: 0.5 };
      this.contentTop = this.box.top;
      if (this.onchange) this.onchange();
      clearInterval(this.timer);
      this.draw();
      if (hold == null) this.timer = setInterval(() => { this.frame = (this.frame + 1) % 4; this.draw(); }, 1000 / (FPS[action] || 3));
    }
    /** 讓畫布的實際畫素 = 螢幕上真正的像素（含 Windows 縮放、練習畫面的縮放），瀏覽器就不用再放大一次（放大不整齊會糊、方塊大小不一）。 */
    fitBacking() {
      const { canvas } = this;
      const dpr = window.devicePixelRatio || 1;
      const r = canvas.getBoundingClientRect();
      const w = Math.max(1, Math.round((r.width || this.cssW) * dpr));
      const h = Math.max(1, Math.round((r.height || this.cssH) * dpr));
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    }
    draw() {
      const { ctx, canvas, img } = this;
      this.fitBacking();
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (!img) return;
      const fw = img.width / 2, fh = img.height / 2;
      const sx = (this.frame % 2) * fw, sy = Math.floor(this.frame / 2) * fh;
      // 剛好整數倍（例如 1 倍、2 倍）就保持銳利的方塊；不是整數倍（例如 1.25 倍）就用平滑縮放，方塊才不會有的寬有的窄
      const ratio = canvas.width / fw;
      ctx.imageSmoothingEnabled = Math.abs(ratio - Math.round(ratio)) > 0.01;
      ctx.imageSmoothingQuality = "high";
      ctx.save();
      if (this.facingLeft) { ctx.translate(canvas.width, 0); ctx.scale(-1, 1); }
      ctx.drawImage(img, sx, sy, fw, fh, 0, 0, canvas.width, canvas.height);
      ctx.restore();
      if (this.onframe) this.onframe(this.frame);
    }
  }

  /** 畫寵物用的 species（有換毛色就加上 @顏色）。 */
  const skin = (p) => (p.color ? `${p.species}@${p.color}` : p.species);

  window.SpritePlayer = SpritePlayer;
  window.petSkin = skin;
  window.petVisualStage = visualStage;
})();
