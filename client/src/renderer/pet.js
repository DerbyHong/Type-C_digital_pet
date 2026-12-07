// 桌面上的寵物：待機、走路、開心、睡覺，點一下打開練習視窗，可以拖曳移動
const api = window.typec;
const player = new SpritePlayer(document.getElementById("sprite"));
const petEl = document.getElementById("pet");
const bubble = document.getElementById("bubble");
let pet = null;
let liveXp = 0; // 練習中、還沒上傳的經驗值（讓蛋在打字時慢慢裂開）
let action = "idle", moodUntil = 0, walkDir = 1, walkUntil = 0, nextWalk = Date.now() + 8000;

const IDLE_LINES = ["要不要來打字給我聽？", "今天也一起加油！", "點我一下就可以開始練習喔", "我好想長大喔～"];
const EGG_LINES = ["（蛋動了一下）", "打完第一篇文章，我就會孵出來喔！"];

function render() {
  if (!pet) return;
  player.set(pet.species, petVisualStage(pet, liveXp), pet.stage === "egg" && action === "walk" ? "idle" : action);
  document.getElementById("lv").textContent = pet.stage === "egg" ? "蛋" : `Lv.${pet.level}`;
  const span = pet.level_xp_next - pet.level_xp_start;
  document.getElementById("xpbar").style.width = `${Math.min(100, ((pet.xp - pet.level_xp_start) / span) * 100)}%`;
  petEl.title = `${pet.name}｜${pet.stage_name}｜經驗值 ${pet.xp}（下一級 ${pet.level_xp_next}）`;
}

let bubbleTimer;
function say(text, ms = 5000) {
  bubble.textContent = text; bubble.hidden = false;
  clearTimeout(bubbleTimer); bubbleTimer = setTimeout(() => (bubble.hidden = true), ms);
}

api.on("state", (s) => {
  const before = pet;
  pet = s.user && s.user.pet;
  liveXp = 0;
  if (before && pet && pet.level > before.level) { setMood("happy", 4000); }
  render();
});
api.on("pet:say", ({ text, mood }) => { say(text); if (mood) setMood(mood, 4000); });
api.on("pet:live", (xp) => {
  if (!pet || pet.stage !== "egg") return;
  const was = petVisualStage(pet, liveXp);
  liveXp = xp; render();
  const now = petVisualStage(pet, liveXp);
  if (now !== was && now !== "egg") say(now === "egg-crack3" ? "喀啦喀啦……我快出來了！" : "（蛋殼裂開了一點點！）", 3000);
});
api.on("pet:mood", (m) => setMood(m, m === "sleep" ? 60000 : 4000));
api.invoke("get-state").then((s) => { pet = s.user && s.user.pet; render(); });

function setMood(m, ms) { action = m; moodUntil = Date.now() + ms; walkUntil = 0; render(); }

// 行為：偶爾在螢幕底部走來走去
setInterval(async () => {
  if (!pet || dragging) return;
  const now = Date.now();
  if (moodUntil && now < moodUntil) return;
  if (moodUntil && now >= moodUntil) { moodUntil = 0; action = "idle"; render(); }
  if (action === "walk") {
    if (now > walkUntil) { action = "idle"; nextWalk = now + 6000 + Math.random() * 12000; render(); return; }
    const r = await api.invoke("pet-move-by", { dx: walkDir * 2, dy: 0 });
    if (r && (r.x <= r.minX || r.x >= r.maxX)) { walkDir = -walkDir; player.facingLeft = walkDir < 0; }
  } else if (now > nextWalk && pet.stage !== "egg") {
    walkDir = Math.random() < 0.5 ? -1 : 1; player.facingLeft = walkDir < 0;
    action = "walk"; walkUntil = now + 2000 + Math.random() * 3000; render();
  } else if (now > nextWalk) {
    nextWalk = now + 15000;
  }
}, 60);

// 每隔幾分鐘說一句話
setInterval(() => {
  if (!pet || !bubble.hidden || action === "sleep") return;
  const lines = pet.stage === "egg" ? EGG_LINES : IDLE_LINES;
  say(lines[Math.floor(Math.random() * lines.length)]);
}, 3 * 60 * 1000);

// 滑鼠：只有在寵物身上才接收點擊，其他透明的地方讓滑鼠穿過去
petEl.addEventListener("mouseenter", () => api.invoke("pet-mouse", true));
petEl.addEventListener("mouseleave", () => { if (!dragging) api.invoke("pet-mouse", false); });

let dragging = false, moved = 0, lastX = 0, lastY = 0;
petEl.addEventListener("mousedown", (e) => { dragging = true; moved = 0; lastX = e.screenX; lastY = e.screenY; });
window.addEventListener("mousemove", (e) => {
  if (!dragging) return;
  const dx = e.screenX - lastX, dy = e.screenY - lastY;
  if (!dx && !dy) return;
  moved += Math.abs(dx) + Math.abs(dy); lastX = e.screenX; lastY = e.screenY;
  api.invoke("pet-move-by", { dx, dy });
});
window.addEventListener("mouseup", () => {
  if (!dragging) return;
  dragging = false;
  if (moved < 5) {
    api.invoke("show-main");
    if (pet) { setMood("happy", 2000); say(pet.stage === "egg" ? "咚咚！" : `我是${pet.name}！一起來練習吧！`, 3000); }
  }
});
