// 桌面上的寵物：待機、走路、開心、睡覺。
// 左鍵點一下：打開／收起練習視窗；按住左鍵拖曳：移動；右鍵：功能選單；滑鼠在牠身上來回摸：摸摸牠。
const api = window.typec;
const player = new SpritePlayer(document.getElementById("sprite"));
const petEl = document.getElementById("pet");
const bubble = document.getElementById("bubble");
const fx = document.getElementById("fx");
// 對話框跟著寵物頭頂的高度走（不同階段、不同圖的大小不一樣）
const PET_TOP = 80, PET_SIZE = 128;
player.onchange = () => {
  const head = PET_TOP + Math.round(player.contentTop * PET_SIZE);
  document.body.style.setProperty("--head", `${head}px`);
};
let pet = null;
let liveXp = 0; // 練習中、還沒上傳的經驗值（讓蛋在打字時慢慢裂開）
let action = "idle", moodUntil = 0, walkDir = 1, walkDy = 0, walkUntil = 0, nextWalk = Date.now() + 8000;
// 自己走動時，只在「家」附近約 3×2 個寵物大小的範圍內活動；拖曳到新位置後，那裡就是新的家
const ROAM_X = 128, ROAM_Y = 64; // 寵物 128×128，左右各多一隻、上下各多半隻
let home = null;

const IDLE_LINES = ["要不要來打字給我聽？", "今天也一起加油！", "點我一下就可以開始練習喔", "我好想長大喔～", "摸摸我好不好？"];
const EGG_LINES = ["（蛋動了一下）", "打完第一篇文章，我就會孵出來喔！"];
const PET_LINES = {
  egg: ["（蛋輕輕晃了一下，好像很開心）", "（蛋暖暖的）"],
  baby: ["嘻嘻，好癢喔！", "再摸一下嘛～", "我最喜歡你了！"],
  teen: ["謝謝你陪我！", "好舒服喔～", "我們是好朋友對吧！"],
  adult: ["有你在真好。", "今天也一起努力吧！", "我會一直陪著你的。"],
};
const FOOD = { chick: "🌽", cat: "🐟", dog: "🦴" };
const FOOD_LINES = ["好好吃！謝謝你！", "哇～是我最喜歡的！", "吃飽了，有力氣陪你練習了！"];
const EAT_LINES = ["嗯嗯～飼料好香！", "吃飽飽，長大大！", "謝謝你努力打字換來的飼料！", "好好吃！我覺得自己變強了！"];
const HUNGRY_LINES = ["我肚子餓了～右鍵選「餵飼料」餵我好不好？", "你打字換來的飼料，可以餵我吃嗎？", "咕嚕咕嚕……好想吃飼料喔！"];
const food = () => (pet && pet.hatched ? pet.food || 0 : 0);
const pick = (a) => a[Math.floor(Math.random() * a.length)];
const stageKey = () => (pet.stage === "egg" ? "egg" : pet.stage);

function render() {
  if (!pet) return;
  player.set(pet.species, petVisualStage(pet, liveXp), pet.stage === "egg" && action === "walk" ? "idle" : action);
  document.getElementById("lv").textContent = pet.stage === "egg" ? "蛋" : `Lv.${pet.level}`;
  const fb = document.getElementById("food");
  fb.hidden = !food(); fb.textContent = `🥣${food()}`;
  const max = pet.level_xp_next == null;
  const span = max ? 1 : pet.level_xp_next - pet.level_xp_start;
  document.getElementById("xpbar").style.width = max ? "100%" : `${Math.min(100, ((pet.xp - pet.level_xp_start) / span) * 100)}%`;
  petEl.title = `${pet.name}｜${pet.stage_name}｜經驗值 ${pet.xp}（${max ? "已滿級" : `下一級 ${pet.level_xp_next}`}）${food() ? `｜飼料 ${food()} 顆` : ""}\n左鍵：打開／收起練習視窗　右鍵：選單　滑鼠來回摸：摸摸牠`;
}

let bubbleTimer;
function say(text, ms = 5000) {
  bubble.textContent = text; bubble.hidden = false;
  clearTimeout(bubbleTimer); bubbleTimer = setTimeout(() => (bubble.hidden = true), ms);
}

function setMood(m, ms) { action = m; moodUntil = Date.now() + ms; walkUntil = 0; render(); }

function hearts(n = 4) {
  for (let i = 0; i < n; i++) {
    const h = document.createElement("div");
    h.className = "heart"; h.textContent = "❤";
    h.style.color = "#e64a5a";
    const head = PET_TOP + Math.round((player.contentTop || 0) * PET_SIZE);
    h.style.left = `${70 + Math.random() * 70}px`; h.style.top = `${head - 10 + Math.random() * 25}px`;
    h.style.animationDelay = `${i * 0.15}s`;
    fx.appendChild(h); setTimeout(() => h.remove(), 1600);
  }
}

// ---------- 互動 ----------
const interact = {
  pet() {
    if (!pet) return;
    if (action === "sleep") return interact.wake();
    setMood("happy", 2500); hearts();
    say(pick(PET_LINES[stageKey()]), 3000);
  },
  feed() {
    if (!pet) return;
    if (pet.stage === "egg") { say("蛋還不會吃東西喔！先打字讓我孵出來吧！", 3000); return; }
    const f = document.createElement("div");
    f.className = "food"; f.textContent = FOOD[pet.species] || "🍪";
    fx.appendChild(f);
    setTimeout(() => { f.remove(); setMood("happy", 3000); hearts(3); say(pick(FOOD_LINES), 3000); }, 700);
  },
  // 餵飼料：飼料會變成經驗值（amount 是 null 就全部餵完）
  async eat(amount) {
    if (!pet) return;
    if (pet.stage === "egg") { say("蛋還不會吃東西喔！先打字讓我孵出來吧！", 3000); return; }
    if (!food()) { say("沒有飼料了……去打字幫我賺飼料吧！", 3000); return; }
    if (action === "sleep") interact.wake();
    const bowl = document.createElement("div");
    bowl.className = "food"; bowl.textContent = "🥣";
    fx.appendChild(bowl);
    let res;
    try { res = await api.invoke("feed-food", amount); }
    catch (err) { bowl.remove(); say(err.message || "現在連不上學校伺服器，等一下再餵我吧！", 4000); return; }
    setTimeout(() => {
      bowl.remove(); setMood("happy", 3500); hearts(res.level_up ? 8 : 4);
      const p = res.pet;
      say(res.stage_up ? `我長大了！變成${p.stage_name}了！謝謝你！` : res.level_up ? `升級了！我現在是 Lv.${p.level}！（經驗值 +${res.fed}）` : `${pick(EAT_LINES)}（經驗值 +${res.fed}）`, 4000);
    }, 700);
  },
  sleep() { if (pet) { setMood("sleep", 60000); say("呼……我睡一下喔……Zzz", 3000); } },
  wake() { if (pet) { setMood("happy", 2000); say("嗯？早安！我醒了！", 3000); } },
};

api.on("state", (s) => {
  const before = pet;
  pet = s.user && s.user.pet;
  liveXp = 0;
  if (before && pet && pet.level > before.level) { setMood("happy", 4000); hearts(6); }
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
api.on("pet:act", ({ a, arg }) => interact[a] && interact[a](arg));
api.invoke("get-state").then((s) => { pet = s.user && s.user.pet; render(); });
api.invoke("pet-pos").then((r) => { if (r) { home = { x: r.x, y: r.y }; applyMove(r); } });

function applyMove(r) {
  if (!r) return;
  document.body.classList.toggle("bubble-below", !!r.bubbleBelow);
  return r;
}

// 行為：偶爾左右走來走去
setInterval(async () => {
  if (!pet || dragging) return;
  const now = Date.now();
  if (moodUntil && now < moodUntil) return;
  if (moodUntil && now >= moodUntil) { moodUntil = 0; action = "idle"; render(); }
  if (action === "walk") {
    if (now > walkUntil) { action = "idle"; nextWalk = now + 6000 + Math.random() * 12000; render(); return; }
    const r = applyMove(await api.invoke("pet-move-by", { dx: walkDir * 2, dy: walkDy }));
    if (!r) return;
    if (!home) home = { x: r.x, y: r.y };
    // 走到範圍邊緣（或螢幕邊緣）就轉身
    if (r.x <= Math.max(r.minX, home.x - ROAM_X) || r.x >= Math.min(r.maxX, home.x + ROAM_X)) {
      walkDir = r.x <= home.x ? 1 : -1; player.facingLeft = walkDir < 0;
    }
    if (r.y <= Math.max(r.minY, home.y - ROAM_Y)) walkDy = 1;
    else if (r.y >= Math.min(r.maxY, home.y + ROAM_Y)) walkDy = -1;
  } else if (now > nextWalk && pet.stage !== "egg") {
    walkDir = Math.random() < 0.5 ? -1 : 1; player.facingLeft = walkDir < 0;
    walkDy = [-1, 0, 0, 1][Math.floor(Math.random() * 4)];
    action = "walk"; walkUntil = now + 2000 + Math.random() * 3000; render();
  } else if (now > nextWalk) {
    nextWalk = now + 15000;
  }
}, 60);

// 每隔幾分鐘說一句話
setInterval(() => {
  if (!pet || !bubble.hidden || action === "sleep") return;
  say(pick(pet.stage === "egg" ? EGG_LINES : food() ? HUNGRY_LINES : IDLE_LINES));
}, 3 * 60 * 1000);

// ---------- 滑鼠 ----------
// 只有在寵物身上才接收滑鼠，其他透明的地方讓滑鼠穿過去
petEl.addEventListener("mouseenter", () => api.invoke("pet-mouse", true));
petEl.addEventListener("mouseleave", () => { if (!dragging) api.invoke("pet-mouse", false); rub.turns = 0; });

let dragging = false, moved = 0, lastX = 0, lastY = 0;
petEl.addEventListener("mousedown", (e) => {
  if (e.button !== 0) return;
  dragging = true; moved = 0; lastX = e.screenX; lastY = e.screenY;
});
window.addEventListener("mousemove", (e) => {
  if (!dragging) return rubCheck(e);
  const dx = e.screenX - lastX, dy = e.screenY - lastY;
  if (!dx && !dy) return;
  moved += Math.abs(dx) + Math.abs(dy); lastX = e.screenX; lastY = e.screenY;
  if (moved >= 5) petEl.classList.add("dragging");
  api.invoke("pet-move-by", { dx, dy }).then(applyMove);
});
window.addEventListener("mouseup", async (e) => {
  if (e.button !== 0 || !dragging) return;
  dragging = false; petEl.classList.remove("dragging");
  if (moved >= 5) { // 拖曳，不算點擊；放下的地方就是新的家
    const r = await api.invoke("pet-pos");
    if (r) home = { x: r.x, y: r.y };
    return;
  }
  if (action === "sleep") interact.wake();
  const opened = await api.invoke("toggle-main");
  if (opened && pet && action !== "sleep") { setMood("happy", 1500); say(pet.stage === "egg" ? "咚咚！" : `我是${pet.name}！一起來練習吧！`, 2500); }
});
petEl.addEventListener("contextmenu", (e) => {
  e.preventDefault();
  api.invoke("pet-menu", { sleeping: action === "sleep" });
});

// 摸摸：滑鼠（不按鍵）在寵物身上左右來回移動幾次
const rub = { dir: 0, x: 0, turns: 0, since: 0, cooldown: 0 };
function rubCheck(e) {
  if (!petEl.matches(":hover") || e.buttons) return;
  const now = Date.now();
  const dx = e.screenX - rub.x;
  rub.x = e.screenX;
  if (Math.abs(dx) < 2) return;
  const dir = Math.sign(dx);
  if (dir !== rub.dir) {
    if (now - rub.since > 1500) { rub.turns = 0; rub.since = now; }
    rub.dir = dir; rub.turns++;
    if (rub.turns >= 4 && now > rub.cooldown) { rub.turns = 0; rub.cooldown = now + 3000; interact.pet(); }
  }
}
