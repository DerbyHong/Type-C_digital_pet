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
  placeAccessories();
};
const T = window.TypeC;
const bodyEl = document.getElementById("body");
let pet = null, userName = "", questCount = 0;
// 配件（帽子、圍巾）戴不戴，記在這台電腦
const wear = JSON.parse(localStorage.getItem("wear") || "{}");
// 配件圖（32×32）自己的掛點：帽子 = 帽子圓頂的中間、最底下；圍巾 = 圈圈的中間、最上緣（跟 tools/make_accessory_anchors.py 一樣）
const ITEM_ANCHOR = { hat: [13, 30, 23], scarf: [16, 2, 30] };
const ANCHORS = window.PET_ACCESSORIES || {};
function anchorFor(kind) {
  // 每隻寵物、每個階段、每個動作、每一格動畫，各自量好的位置（x, y, 寬，以一格的大小為 1）
  const a = (((ANCHORS[player.species] || {})[player.stage] || {})[player.action] || {})[kind];
  if (a) return a[player.frame] || a[0];
  // 沒量過的圖（以後新增的寵物）：用圖的輪廓大概估
  const b = player.box || { top: 0, bottom: 1, headX: 0.5 };
  const h = b.bottom - b.top;
  return kind === "hat" ? [b.headX, b.top + Math.max(0.05, h * 0.12), 0.3] : [b.headX, b.top + h * 0.45, 0.25];
}
// 有些寵物用自己的配件圖（例如企鵝的扁圍巾），清單在 accessories.js
const ACC_IMAGES = window.PET_ACCESSORY_IMAGES || {};
function placeOne(el, kind) {
  if (el.hidden) return;
  const file = (ACC_IMAGES[player.species] || {})[kind] || `${kind}.png`;
  if (el.dataset.file !== file) { el.dataset.file = file; el.src = `../../assets/items/${file}`; }
  const [x, y, w] = anchorFor(kind);
  const [ax, ay, aw] = ITEM_ANCHOR[kind];
  const size = (w * PET_SIZE * 32) / aw, k = size / 32;
  const left = player.facingLeft ? (1 - x) * PET_SIZE - (32 - ax) * k : x * PET_SIZE - ax * k;
  el.style.width = el.style.height = `${size}px`;
  el.style.left = `${left}px`; el.style.top = `${y * PET_SIZE - ay * k}px`;
  el.classList.toggle("flip", player.facingLeft);
}
function placeAccessories() {
  const hat = document.getElementById("acc-hat"), scarf = document.getElementById("acc-scarf");
  const none = !pet || pet.stage === "egg" || !T.wearsAccessories(pet.species);
  hat.hidden = none || !wear.hat || !T.unlocked(pet, "hat");
  scarf.hidden = none || !wear.scarf || !T.unlocked(pet, "scarf");
  placeOne(hat, "hat"); placeOne(scarf, "scarf");
}
player.onframe = () => placeAccessories();
let liveXp = 0; // 練習中、還沒上傳的經驗值（讓蛋在打字時慢慢裂開）
let action = "idle", moodUntil = 0, walkDir = 1, walkUntil = 0, nextWalk = Date.now() + 8000;
// 自己走動時，只在「家」附近約 3×2 個寵物大小的範圍內活動；拖曳到新位置後，那裡就是新的家
// 自己走動時，只在「家」（放下牠的位置）附近約 1.5×1 個寵物大小的範圍內活動：
// 寵物 128×128，左右各多走 1/4 隻（32px），上下不動。拖曳到新位置後，那裡就是新的家。
// 位置由這裡記住、每次用絕對座標移動（不用「目前位置＋一點點」），避免 Windows 顯示縮放的小數誤差越積越多、慢慢飄走。
const ROAM_X = 32, ROAM_Y = 0;
let home = null, pos = null, walkDy = 0;

const IDLE_LINES = ["要不要來打字給我聽？", "今天也一起加油！", "點我一下就可以開始練習喔", "我好想長大喔～", "摸摸我好不好？"];
const EGG_LINES = ["（蛋動了一下）", "打完第一篇文章，我就會孵出來喔！"];
const PET_LINES = {
  egg: ["（蛋輕輕晃了一下，好像很開心）", "（蛋暖暖的）"],
  baby: ["嘻嘻，好癢喔！", "再摸一下嘛～", "我最喜歡你了！"],
  teen: ["謝謝你陪我！", "好舒服喔～", "我們是好朋友對吧！"],
  adult: ["有你在真好。", "今天也一起努力吧！", "我會一直陪著你的。"],
};
const COOKIE_LINES = ["喀滋喀滋～小餅乾好香！", "餅乾屑掉滿地了，嘻嘻！", "再一片好不好？"];
const COOKIE_DONE_LINES = ["呼～吃飽了，好滿足～", "嗯～餅乾真好吃～", "（滿足地瞇起眼睛）"];
const CAKE_LINES = ["哇！是蛋糕耶！今天是什麼好日子？", "好甜好幸福～我最喜歡你了！", "蛋糕好好吃，我開心到要飛起來了！"];
// Lv3 解鎖：會叫你的名字、幫你加油
const TALK_LINES = ["{name}，今天也一起練習打字吧！", "{name}，你打字越來越快了耶！", "加油加油！{name}最棒了！", "{name}，累了就休息一下喔。", "有{name}陪我，我好開心！"];
const named = (line) => line.replaceAll("{name}", userName || "你");
const EAT_LINES = ["嗯嗯～飼料好香！", "吃飽飽，長大大！", "謝謝你努力打字換來的飼料！", "好好吃！我覺得自己變強了！"];
const HUNGRY_LINES = ["我肚子餓了～右鍵選「餵飼料」餵我好不好？", "你打字換來的飼料，可以餵我吃嗎？", "咕嚕咕嚕……好想吃飼料喔！"];
const food = () => (pet && pet.hatched ? pet.food || 0 : 0);
// 「滿足」的表情：停在開心動畫裡眼睛瞇成 ^^ 的那一格（大部分是第 1 格；下面這些第 1 格眼睛張開，改用別格）
const CONTENT_FRAME = { "dog/adult": 2, "penguin/adult": 1, "pufferfish/baby": 1, "pufferfish/teen": 1, "pufferfish/adult": 1 };
const pick = (a) => a[Math.floor(Math.random() * a.length)];
const stageKey = () => (pet.stage === "egg" ? "egg" : pet.stage);

// 不會走路的寵物（河豚）：「走路」時只在原地游動，不移動位置；平常身體會輕輕上下漂浮
const FLOATERS = new Set(["pufferfish"]);
const floats = () => !!(pet && pet.stage !== "egg" && FLOATERS.has(pet.species));

function render() {
  if (!pet) return;
  bodyEl.classList.toggle("float", floats() && action !== "sleep" && action !== "content");
  const stage = petVisualStage(pet, liveXp);
  if (action === "content") player.set(petSkin(pet), stage, "happy", CONTENT_FRAME[`${pet.species}/${stage}`] ?? 0);
  else player.set(petSkin(pet), stage, pet.stage === "egg" && action === "walk" ? "idle" : action);
  bodyEl.classList.toggle("content", action === "content");
  document.getElementById("lv").textContent = pet.stage === "egg" ? "蛋" : `Lv.${pet.level}`;
  const qb = document.getElementById("quests");
  qb.hidden = !questCount; qb.textContent = `📜${questCount}`;
  const fb = document.getElementById("food");
  fb.hidden = !food(); fb.textContent = `🥣${food()}`;
  const max = pet.level_xp_next == null;
  const span = max ? 1 : pet.level_xp_next - pet.level_xp_start;
  document.getElementById("xpbar").style.width = max ? "100%" : `${Math.min(100, ((pet.xp - pet.level_xp_start) / span) * 100)}%`;
  petEl.title = `${questCount ? `限時任務 ${questCount} 個（打開練習視窗看看）\n` : ""}${pet.name}｜${pet.stage_name}｜經驗值 ${pet.xp}（${max ? "已滿級" : `下一級 ${pet.level_xp_next}`}）${food() ? `｜飼料 ${food()} 顆` : ""}\n左鍵：打開／收起練習視窗　右鍵：選單　滑鼠來回摸：摸摸牠`;
}

let bubbleTimer;
function say(text, ms = 5000) {
  bubble.textContent = text; bubble.hidden = false;
  clearTimeout(bubbleTimer); bubbleTimer = setTimeout(() => (bubble.hidden = true), ms);
}

function setMood(m, ms) { action = m; moodUntil = Date.now() + ms; walkUntil = 0; render(); }

// big：蛋糕用，愛心比較大、從頭頂上方冒出來
function hearts(n = 4, big = false) {
  for (let i = 0; i < n; i++) {
    const h = document.createElement("div");
    h.className = big ? "heart big" : "heart"; h.textContent = "❤";
    h.style.color = "#e64a5a";
    const head = PET_TOP + Math.round((player.contentTop || 0) * PET_SIZE);
    if (big) { h.style.left = `${62 + (i % 4) * 22 + Math.random() * 10}px`; h.style.top = `${head - 28 + Math.random() * 14}px`; }
    else { h.style.left = `${70 + Math.random() * 70}px`; h.style.top = `${head - 10 + Math.random() * 25}px`; }
    h.style.animationDelay = `${i * 0.15}s`;
    fx.appendChild(h); setTimeout(() => h.remove(), 2600);
  }
}

function replay(el, cls) { el.classList.remove(cls); void el.offsetWidth; el.classList.add(cls); setTimeout(() => el.classList.remove(cls), 3200); }
function dropItem(name, then) {
  if (!pet || pet.stage === "egg") { say("蛋還不會吃東西喔！", 2500); return; }
  if (action === "sleep") interact.wake();
  const it = document.createElement("img");
  it.className = "item drop"; it.src = `../../assets/items/${name}.png`;
  fx.appendChild(it);
  setTimeout(() => { it.remove(); then(); }, 700);
}
function mouthY() { return PET_TOP + Math.round(((player.box || {}).top || 0.3) * PET_SIZE) + 30; }
function feetY() { return PET_TOP + Math.round(((player.box || {}).bottom || 0.95) * PET_SIZE); }
// 餅乾屑：從嘴巴掉下來，落在寵物腳邊的地上，留一陣子再慢慢消失
function crumbs(n) {
  const from = mouthY(), ground = feetY();
  for (let i = 0; i < n; i++) {
    const c = document.createElement("div");
    c.className = "crumb";
    const size = 3 + Math.floor(Math.random() * 3);
    c.style.width = c.style.height = `${size}px`;
    if (Math.random() < 0.4) c.style.background = "#d9a35b";
    c.style.left = `${104 + Math.random() * 12}px`; c.style.top = `${from}px`;
    c.style.setProperty("--dx", `${(Math.random() - 0.5) * 90}px`);
    c.style.setProperty("--dy", `${ground - from - size + Math.random() * 6}px`);
    c.style.animationDelay = `${Math.random() * 1.2}s, ${7 + Math.random()}s`;
    fx.appendChild(c); setTimeout(() => c.remove(), 9500);
  }
}
function stars(n, ch = "✦") {
  for (let i = 0; i < n; i++) {
    const s = document.createElement("div");
    s.className = "star"; s.textContent = ch;
    s.style.left = `${50 + Math.random() * 120}px`; s.style.top = `${mouthY() - 30 + Math.random() * 40}px`;
    s.style.animationDelay = `${i * 0.12}s`;
    fx.appendChild(s); setTimeout(() => s.remove(), 1800);
  }
}

// ---------- 互動 ----------
const interact = {
  pet() {
    if (!pet) return;
    if (action === "sleep") return interact.wake();
    setMood("happy", 2500); hearts();
    say(T.unlocked(pet, "talk") && Math.random() < 0.4 ? named(pick(TALK_LINES)) : pick(PET_LINES[stageKey()]), 3000);
  },
  // 點心（不加經驗值，只是讓寵物開心）
  // 小餅乾：喀滋喀滋吃，餅乾屑掉在地上 → 吃完露出滿足的表情（瞇眼、輕輕呼吸）
  cookie() {
    if (!T.unlocked(pet, "cookie")) return;
    dropItem("cookie", () => {
      setMood("happy", 2200); crumbs(12); say(pick(COOKIE_LINES), 2200);
      const until = moodUntil;
      setTimeout(() => {
        if (action !== "happy" || moodUntil !== until) return; // 中途被摸、被叫去做別的事，就不演了
        setMood("content", 3500); stars(1, "♪"); say(pick(COOKIE_DONE_LINES), 3500);
      }, 2200);
    });
  },
  // 蛋糕：吃完頭上冒出愛心，開心地跳一下
  cake() {
    if (!T.unlocked(pet, "cake")) return;
    dropItem("cake", () => {
      setMood("happy", 4500);
      bubble.hidden = true; // 愛心會冒在頭頂上，先把對話框收起來，愛心飄完再說話
      setTimeout(() => say(pick(CAKE_LINES), 3500), 2800);
      hearts(6, true);
      setTimeout(() => replay(bodyEl, "hop"), 250);
      setTimeout(() => hearts(4, true), 1300);
    });
  },
  spin() {
    if (!T.unlocked(pet, "spin")) return;
    setMood("happy", 1300); replay(bodyEl, "spin"); say("轉～圈～圈～", 2000);
  },
  dance() {
    if (!T.unlocked(pet, "dance")) return;
    setMood("happy", 3000); replay(bodyEl, "dance"); say("♪ 啦啦啦～一起跳舞吧！♪", 3000);
    for (let w = 0; w < 3; w++) setTimeout(() => stars(2, "♪"), w * 900);
  },
  ball() {
    if (!T.unlocked(pet, "ball")) return;
    const b = document.createElement("img");
    b.className = "ball"; b.src = "../../assets/items/ball.png";
    fx.appendChild(b); setTimeout(() => b.remove(), 3700);
    setMood("happy", 3800); say("球來了！接住！", 3000);
    setTimeout(() => { hearts(4); say("好好玩！再玩一次！", 2500); }, 3600);
  },
  wear(item) {
    if (!T.unlocked(pet, item) || !T.wearsAccessories(pet.species)) return;
    wear[item] = !wear[item]; localStorage.setItem("wear", JSON.stringify(wear));
    placeAccessories();
    if (wear[item]) { setMood("happy", 2500); hearts(3); say(item === "hat" ? "戴上帽子，好看嗎？" : "圍巾暖暖的～謝謝你！", 3000); }
  },
  // 餵飼料：飼料會變成經驗值（amount 是 null 就全部餵完）
  async eat(amount) {
    if (!pet) return;
    if (pet.stage === "egg") { say("蛋還不會吃東西喔！先打字讓我孵出來吧！", 3000); return; }
    if (!food()) { say("沒有飼料了……去打字幫我賺飼料吧！", 3000); return; }
    if (action === "sleep") interact.wake();
    const bowl = document.createElement("img");
    bowl.className = "item drop"; bowl.src = "../../assets/items/food.png";
    fx.appendChild(bowl);
    let res;
    const levelBefore = pet.level;
    try { res = await api.invoke("feed-food", amount); }
    catch (err) { bowl.remove(); say(err.message || "現在連不上學校伺服器，等一下再餵我吧！", 4000); return; }
    setTimeout(() => {
      bowl.remove(); setMood("happy", 3500); hearts(res.level_up ? 8 : 4);
      const p = res.pet;
      const news = res.level_up ? T.newUnlocks(levelBefore, p.level).filter((u) => u.level > 1) : [];
      const extra = news.length ? ` 解鎖了：${news.map((u) => u.name).join("、")}！` : "";
      say((res.stage_up ? `我長大了！變成${p.stage_name}了！` : res.level_up ? `升級了！我現在是 Lv.${p.level}！` : `${pick(EAT_LINES)}（經驗值 +${res.fed}）`) + extra, news.length ? 7000 : 4000);
    }, 700);
  },
  sleep() { if (pet) { setMood("sleep", 60000); say("呼……我睡一下喔……Zzz", 3000); api.invoke("quest-event", "sleep"); } },
  wake() { if (pet) { setMood("happy", 2000); say("嗯？早安！我醒了！", 3000); api.invoke("quest-event", "wake"); } },
};

api.on("state", (s) => {
  const before = pet;
  pet = s.user && s.user.pet;
  userName = s.user ? s.user.display_name || "" : "";
  questCount = (s.quests || []).length;
  liveXp = 0;
  if (before && pet && pet.level > before.level) { setMood("happy", 4000); hearts(6); }
  render(); placeAccessories();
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
api.invoke("get-state").then((s) => { pet = s.user && s.user.pet; userName = s.user ? s.user.display_name || "" : ""; questCount = (s.quests || []).length; render(); placeAccessories(); });
api.invoke("pet-pos").then((r) => { if (r) { home = { x: r.x, y: r.y }; pos = { ...home }; applyMove(r); } });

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
    if (!home || !pos || floats()) return; // 河豚原地游泳
    const want = Math.min(home.x + ROAM_X, Math.max(home.x - ROAM_X, pos.x + walkDir));
    const wantY = Math.min(home.y + ROAM_Y, Math.max(home.y - ROAM_Y, pos.y + walkDy));
    const r = applyMove(await api.invoke("pet-move-to", { x: want, y: wantY }));
    if (!r) return;
    pos = { x: r.x, y: r.y };
    // 走到範圍邊緣（或螢幕邊緣）就轉身
    if (r.x !== want || want <= home.x - ROAM_X || want >= home.x + ROAM_X) {
      walkDir = r.x <= home.x ? 1 : -1; player.facingLeft = walkDir < 0; placeAccessories();
    }
    if (wantY <= home.y - ROAM_Y) walkDy = ROAM_Y ? 1 : 0;
    else if (wantY >= home.y + ROAM_Y) walkDy = ROAM_Y ? -1 : 0;
  } else if (now > nextWalk && pet.stage !== "egg") {
    walkDir = Math.random() < 0.5 ? -1 : 1; player.facingLeft = walkDir < 0; placeAccessories();
    walkDy = ROAM_Y ? [-1, 0, 0, 1][Math.floor(Math.random() * 4)] : 0;
    action = "walk"; walkUntil = now + 2000 + Math.random() * 3000; render();
  } else if (now > nextWalk) {
    nextWalk = now + 15000;
  }
}, 60);

// 每隔幾分鐘說一句話
setInterval(() => {
  if (!pet || !bubble.hidden || action === "sleep") return;
  say(pet.stage === "egg" ? pick(EGG_LINES) : food() ? pick(HUNGRY_LINES)
    : T.unlocked(pet, "talk") && Math.random() < 0.5 ? named(pick(TALK_LINES)) : pick(IDLE_LINES));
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
    if (r) { home = { x: r.x, y: r.y }; pos = { ...home }; }
    api.invoke("quest-event", "drag");
    return;
  }
  if (action === "sleep") interact.wake();
  const opened = await api.invoke("toggle-main");
  if (opened && pet && action !== "sleep") { setMood("happy", 1500); say(pet.stage === "egg" ? "咚咚！" : `我是${pet.name}！一起來練習吧！`, 2500); }
});
petEl.addEventListener("contextmenu", (e) => {
  e.preventDefault();
  api.invoke("pet-menu", { sleeping: action === "sleep", hat: !!wear.hat, scarf: !!wear.scarf });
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
    if (rub.turns >= 4 && now > rub.cooldown) { rub.turns = 0; rub.cooldown = now + 3000; interact.pet(); api.invoke("quest-event", "pet"); }
  }
}

// 河豚偶爾吐泡泡
setInterval(() => {
  if (!floats() || action === "sleep" || Math.random() < 0.5) return;
  const b = document.createElement("div");
  b.className = "bubble-fx";
  const head = PET_TOP + Math.round(((player.box || {}).top || 0.3) * PET_SIZE);
  b.style.left = `${player.facingLeft ? 50 : 160}px`; b.style.top = `${head + 20}px`;
  fx.appendChild(b); setTimeout(() => b.remove(), 2000);
}, 1500);
