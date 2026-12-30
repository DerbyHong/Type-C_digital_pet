// Type-C 學生端：主程式（管理視窗、登入狀態、和伺服器溝通、斷線暫存）
const { app, BrowserWindow, ipcMain, screen, Tray, Menu, nativeImage } = require("electron");
const path = require("path");
const fs = require("fs");
const crypto = require("crypto");
const net = require("net");
const os = require("os");
const { unlocked, UNLOCKS, wearsAccessories } = require("./shared/unlocks.js");
// 寵物可以換的毛色（assets/pets/colors.js 是給網頁用的，這裡把 JSON 那段讀出來）
let PET_COLORS = {};
try {
  const js = fs.readFileSync(path.join(__dirname, "..", "assets", "pets", "colors.js"), "utf8");
  PET_COLORS = JSON.parse(js.slice(js.indexOf("=") + 1).trim().replace(/;$/, ""));
} catch { /* 沒有顏色檔就不顯示換毛色 */ }

app.setAppUserModelId("tw.edu.typec.client");
if (!app.requestSingleInstanceLock()) app.quit();

const ROOT = path.join(__dirname, "..");
const ASSETS = path.join(ROOT, "assets");
let mainWin = null, petWin = null, tray = null;
let session = null; // { token, user }
let quitting = false;
let petHidden = false; // 學生按了「隱藏寵物」：程式照常執行，只是桌面上看不到寵物

// ---------- 設定（伺服器網址） ----------
// 伺服器網址存在「整台電腦共用」的設定檔：C:\ProgramData\TypeC\config.json
// 這個位置不在安裝資料夾裡，所以安裝新版、移除重裝都不會被蓋掉，電腦上每個 Windows 帳號也都會用到同一個設定。
// 讀取順序：
//   1. 這個 Windows 帳號自己的設定（舊版「⚙ 伺服器設定」存的，仍然有效）
//   2. 整台電腦共用的 C:\ProgramData\TypeC\config.json
//   3. 安裝資料夾裡的 config.json（舊版的位置）
//   4. 程式內建的預設值
function readJSON(file, fallback) {
  try { return JSON.parse(fs.readFileSync(file, "utf8")); } catch { return fallback; }
}
function userSettingsFile() { return path.join(app.getPath("userData"), "settings.json"); }
function machineConfigFile() {
  const base = process.platform === "win32" ? (process.env.ProgramData || "C:\\ProgramData") : path.join(app.getPath("appData"), "TypeC-shared");
  return process.platform === "win32" ? path.join(base, "TypeC", "config.json") : path.join(base, "config.json");
}
const DEFAULT_SERVER = (readJSON(path.join(ROOT, "config.json"), {}) || {}).server || "http://127.0.0.1:8000";

function getServer() {
  if (process.env.TYPEC_SERVER) return process.env.TYPEC_SERVER; // 開發測試用
  const user = readJSON(userSettingsFile(), {});
  if (user.server) return user.server;
  const machine = readJSON(machineConfigFile(), {});
  if (machine && machine.server) return machine.server;
  const legacy = readJSON(path.join(path.dirname(app.getPath("exe")), "config.json"), null);
  if (legacy && legacy.server) return legacy.server;
  return DEFAULT_SERVER;
}

/** 儲存伺服器網址：優先存成整台電腦共用；沒有權限寫入時，才只存給這個 Windows 帳號。 */
function setServer(url) {
  const server = url.trim().replace(/\/+$/, "");
  let scope = "machine";
  try {
    fs.mkdirSync(path.dirname(machineConfigFile()), { recursive: true });
    const c = readJSON(machineConfigFile(), {}) || {};
    c.server = server;
    fs.writeFileSync(machineConfigFile(), JSON.stringify(c, null, 2));
  } catch {
    scope = "user";
  }
  const u = readJSON(userSettingsFile(), {}) || {};
  if (scope === "machine") delete u.server; // 不要讓舊的個人設定蓋過共用設定
  else u.server = server;
  fs.writeFileSync(userSettingsFile(), JSON.stringify(u, null, 2));
  return scope;
}

// ---------- 和伺服器溝通 ----------
class ApiError extends Error { constructor(msg, status) { super(msg); this.status = status; } }
async function call(method, p, body, token = session && session.token) {
  let r;
  try {
    r = await fetch(getServer() + p, {
      method, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body), signal: AbortSignal.timeout(8000),
    });
  } catch {
    throw new ApiError("連不上學校的伺服器，請檢查網路，或請老師確認伺服器網址", 0);
  }
  let data = null;
  try { data = await r.json(); } catch { /* 空的回應 */ }
  if (!r.ok) {
    const d = data && data.detail;
    throw new ApiError(typeof d === "string" ? d : "資料格式不對，請再試一次", r.status);
  }
  return data;
}

// 這台電腦連到伺服器時用的 IP（登入時告訴伺服器，老師才查得到是哪一台電腦；NAS 的 Docker 常常看不到真正的 IP）
function localIp() {
  return new Promise((resolve) => {
    let u;
    try { u = new URL(getServer()); } catch { return resolve(""); }
    const sock = net.connect({ host: u.hostname, port: +u.port || (u.protocol === "https:" ? 443 : 80) });
    const done = (ip) => { resolve(ip); sock.destroy(); };
    sock.setTimeout(2000, () => done(""));
    sock.once("connect", () => done(sock.localAddress || ""));
    sock.once("error", () => done(""));
  });
}

// ---------- 斷線暫存：練習紀錄先存在這台電腦，連上線再補傳 ----------
function queueFile() { return path.join(app.getPath("userData"), "pending.json"); }
function loadQueue() { return readJSON(queueFile(), []); }
function saveQueue(q) { fs.writeFileSync(queueFile(), JSON.stringify(q)); }
let flushing = false;
async function flushQueue() {
  if (flushing) return;
  flushing = true;
  try {
    let q = loadQueue();
    for (const item of [...q]) {
      try {
        const res = await call("POST", "/api/practice", item.payload, item.token);
        q = q.filter((x) => x.payload.client_id !== item.payload.client_id);
        saveQueue(q);
        if (session && session.user.username === item.username) { session.user.pet = res.pet; broadcast(); }
      } catch (e) {
        if (e.status === 0) break; // 還是連不上，下次再試
        if (e.status === 401) continue; // 登入過期，等這位學生下次登入再補傳
        q = q.filter((x) => x.payload.client_id !== item.payload.client_id); // 伺服器拒收（例如文章被刪），丟掉
        saveQueue(q);
      }
    }
  } finally { flushing = false; }
}
setInterval(flushQueue, 60 * 1000);

// ---------- 視窗 ----------
function createMainWindow() {
  mainWin = new BrowserWindow({
    width: 1100, height: 760, minWidth: 900, minHeight: 640, title: "Type-C 打字寵物",
    icon: path.join(ASSETS, "icon.png"), autoHideMenuBar: true, backgroundColor: "#fff8ea",
    webPreferences: { preload: path.join(__dirname, "preload.js"), spellcheck: false },
  });
  mainWin.removeMenu();
  mainWin.maximize(); // 電腦教室螢幕不大，直接放到最大
  mainWin.loadFile(path.join(__dirname, "renderer", "app.html"));
  mainWin.on("close", (e) => {
    // 登入後關掉視窗只是縮起來，寵物還留在桌面
    if (session && !quitting) { e.preventDefault(); mainWin.hide(); say("我在這裡等你，點我就可以繼續練習喔！"); }
  });
  mainWin.on("closed", () => { mainWin = null; });
}

// 寵物視窗的版面：寬 220、高 300；寵物本身在視窗裡 x 46～174、y 80～230，上下各留空間給對話框
const PET = { W: 220, H: 300, left: 46, right: 174, top: 80, bottom: 230 };

/** 把寵物視窗放到 (x, y)，限制在螢幕範圍內：寵物本身可以碰到螢幕的上下左右邊緣。 */
function placePet(x, y) {
  const center = { x: Math.round(x + (PET.left + PET.right) / 2), y: Math.round(y + (PET.top + PET.bottom) / 2) };
  const b = screen.getDisplayNearestPoint(center).bounds;
  const minX = b.x - PET.left, maxX = b.x + b.width - PET.right;
  const minY = b.y - PET.top, maxY = b.y + b.height - PET.bottom;
  const nx = Math.round(Math.min(Math.max(minX, x), maxX));
  const ny = Math.round(Math.min(Math.max(minY, y), maxY));
  petWin.setBounds({ x: nx, y: ny, width: PET.W, height: PET.H });
  // 寵物太靠近螢幕上緣時，對話框改放在寵物下面
  return { x: nx, y: ny, minX, maxX, minY, maxY, bubbleBelow: ny < b.y - 20 };
}

function createPetWindow() {
  const area = screen.getPrimaryDisplay().workArea;
  petWin = new BrowserWindow({
    width: PET.W, height: PET.H, x: area.x + area.width - PET.W - 40, y: area.y + area.height - PET.bottom,
    transparent: true, frame: false, resizable: false, alwaysOnTop: true, skipTaskbar: true,
    hasShadow: false, focusable: false, show: false, backgroundColor: "#00000000",
    webPreferences: { preload: path.join(__dirname, "preload.js") },
  });
  petWin.setAlwaysOnTop(true, "floating");
  petWin.setIgnoreMouseEvents(true, { forward: true });
  petWin.loadFile(path.join(__dirname, "renderer", "pet.html"));
  petWin.once("ready-to-show", () => { if (!petHidden) petWin.showInactive(); broadcast(); });
  petWin.on("closed", () => { petWin = null; });
}

// ---------- 限時任務 ----------
async function loadQuests() {
  if (!session || session.user.must_change_password || !session.user.pet) { if (session) session.quests = []; return; }
  try { session.quests = await call("GET", "/api/quests"); } catch { /* 連不上就先不顯示 */ }
}
// 有任務完成時，讓寵物說一聲（只用對話框，不跳視窗打擾上課）
function announceQuests(done) {
  if (!done || !done.length) return;
  const coins = done.reduce((a, d) => a + (d.coins || 0), 0);
  say(`任務完成：${done.map((d) => d.title).join("、")}！得到 ${done.reduce((a, d) => a + d.reward, 0)} 顆飼料${coins ? `和 ${coins} 枚金幣` : ""}！`, "happy");
}
// 寵物身上的動作（摸摸、拖曳、右鍵、哄睡、叫醒）：只有剛好有對應的任務時才告訴伺服器
async function questEvent(ev) {
  if (!session || !(session.quests || []).some((q) => q.event === ev)) return;
  try {
    const r = await call("POST", "/api/quests/event", { event: ev });
    session.user.pet = r.pet; session.quests = r.quests; setCoins(r.coins);
    announceQuests(r.quests_done);
    broadcast();
  } catch { /* 連不上就算了 */ }
}

// 跟伺服器重新拿一次帳號和寵物資料（管理者用測試工具改了寵物，學生端也會更新）
let refreshing = false;
async function refreshMe() {
  if (!session || refreshing) return;
  refreshing = true;
  try {
    const user = await call("GET", "/api/auth/me");
    if (!session) return;
    session.user = user;
    await loadQuests();
    if (user.pet && !user.must_change_password) { if (!petWin) createPetWindow(); else if (!petWin.isVisible() && !petHidden) petWin.showInactive(); }
    else if (petWin) petWin.hide();
    broadcast();
    if (tray) tray.rebuild();
  } catch { /* 連不上就先用舊資料 */ } finally { refreshing = false; }
}

async function setColor(color) {
  const pet = await call("PUT", "/api/pet/color", { color });
  session.user.pet = pet;
  broadcast();
  say("換新顏色了！好看嗎？", "happy");
  return pet;
}

// 金幣（伺服器回傳的最新數字）
function setCoins(coins) { if (session && typeof coins === "number") session.user.coins = coins; }

function showMain() {
  refreshMe();
  if (!mainWin) createMainWindow();
  if (mainWin.isMinimized()) mainWin.restore();
  mainWin.show(); mainWin.focus();
}

function broadcast() {
  const state = { user: session ? session.user : null, server: getServer(), pending: loadQueue().length, petHidden, quests: session ? session.quests || [] : [] };
  for (const w of [mainWin, petWin]) if (w && !w.isDestroyed()) w.webContents.send("state", state);
}
function say(text, mood) { if (petWin && !petWin.isDestroyed()) petWin.webContents.send("pet:say", { text, mood }); }

// 工作列圖示和寵物右鍵共用的選單項目
function setPetHidden(hidden) {
  petHidden = hidden;
  if (petWin) { if (hidden) petWin.hide(); else petWin.showInactive(); }
  if (tray) tray.rebuild();
  broadcast();
}
function trayItems() {
  const hasPet = !!(session && session.user.pet);
  return [
    { label: "打開練習視窗", click: showMain },
    petHidden
      ? { label: "🐾 叫出寵物", enabled: hasPet, click: () => setPetHidden(false) }
      : { label: "🙈 隱藏寵物", enabled: hasPet, click: () => setPetHidden(true) },
    { label: "登出", enabled: !!session, click: logout },
    { type: "separator" },
    { label: "結束程式", click: () => { quitting = true; app.quit(); } },
  ];
}

function createTray() {
  tray = new Tray(nativeImage.createFromPath(path.join(ASSETS, "icon.png")).resize({ width: 16, height: 16 }));
  tray.setToolTip("Type-C 打字寵物");
  const rebuild = () => tray.setContextMenu(Menu.buildFromTemplate(trayItems()));
  rebuild();
  tray.on("click", showMain);
  tray.rebuild = rebuild;
}

function logout() {
  session = null;
  petHidden = false;
  if (petWin) petWin.hide();
  broadcast();
  showMain();
  if (tray) tray.rebuild();
}

function onLoggedIn(data) {
  session = { token: data.token, user: data.user, quests: [] };
  loadQuests().then(broadcast);
  // 這位學生之前沒傳成功的紀錄，換上新的登入憑證再補傳
  const q = loadQueue().map((x) => (x.username === data.user.username ? { ...x, token: data.token } : x));
  saveQueue(q);
  flushQueue();
  if (data.user.pet && !data.user.must_change_password) {
    if (!petWin) createPetWindow(); else if (!petHidden) petWin.showInactive();
  }
  if (tray) tray.rebuild();
  broadcast();
  return data.user;
}

// ---------- 給畫面呼叫的功能 ----------
const handlers = {
  "get-state": () => ({ user: session ? session.user : null, server: getServer(), pending: loadQueue().length, petHidden, quests: session ? session.quests || [] : [] }),
  "quest-event": (ev) => questEvent(ev),
  "quest-answer": async ({ id, choice }) => {
    const r = await call("POST", `/api/quests/${id}/answer`, { choice });
    session.user.pet = r.pet; session.quests = r.quests; setCoins(r.coins);
    announceQuests(r.quests_done);
    broadcast();
    return r;
  },
  "set-pet-hidden": (hidden) => setPetHidden(!!hidden),
  "app-version": () => app.getVersion(),
  "set-server": (url) => { const scope = setServer(url); broadcast(); return { server: getServer(), scope }; },
  "test-server": async () => call("GET", "/api/health"),
  "login": async ({ username, password }) => onLoggedIn(await call("POST", "/api/auth/login",
    { username, password, client_ip: await localIp(), computer: os.hostname() }, null)),
  "logout": () => logout(),
  "hint-questions": () => call("GET", "/api/auth/hint-questions", undefined, null),
  "get-hint": (username) => call("GET", `/api/auth/hint?username=${encodeURIComponent(username)}`, undefined, null),
  "reset-by-hint": (body) => call("POST", "/api/auth/reset-by-hint", body, null),
  "setup": async (body) => onLoggedIn(await call("POST", "/api/auth/setup", body)),
  "change-password": async (body) => onLoggedIn(await call("POST", "/api/auth/change-password", body)),
  "choose-pet": async (body) => {
    const pet = await call("POST", "/api/pet", body);
    session.user.pet = pet;
    loadQuests().then(broadcast);
    if (!petWin) createPetWindow();
    broadcast();
    return pet;
  },
  "texts": (language) => call("GET", `/api/texts?language=${language}`),
  "recent": () => call("GET", "/api/practice/recent"),
  "submit-practice": async (payload) => {
    payload.client_id = payload.client_id || crypto.randomUUID();
    try {
      const res = await call("POST", "/api/practice", payload);
      session.user.pet = res.pet; setCoins(res.coins);
      if (res.quests_done && res.quests_done.length) await loadQuests();
      broadcast();
      return res;
    } catch (e) {
      if (e.status === 0 || e.status >= 500) {
        const q = loadQueue();
        q.push({ username: session.user.username, token: session.token, payload });
        saveQueue(q);
        broadcast();
        return { offline: true };
      }
      throw e;
    }
  },
  // 把飼料餵給寵物（amount 不填 = 全部餵完）。飼料要餵了才會變成經驗值
  "feed-food": async (amount) => {
    const res = await call("POST", "/api/pet/feed", amount ? { amount } : {});
    session.user.pet = res.pet; setCoins(res.coins);
    if (res.quests_done && res.quests_done.length) { await loadQuests(); announceQuests(res.quests_done); }
    broadcast();
    if (tray) tray.rebuild();
    return res;
  },
  "rename-pet": async (name) => {
    const pet = await call("PUT", "/api/pet/name", { name });
    session.user.pet = pet;
    broadcast();
    return pet;
  },
  "adopt-pet": async (body) => {
    const res = await call("POST", "/api/pet/adopt", body);
    session.user.pet = res.pet; session.user.album = res.album;
    broadcast();
    return res;
  },
  "set-color": (color) => setColor(color),
  "swap-pet": async (albumId) => {
    const res = await call("POST", "/api/pet/swap", { album_id: albumId });
    session.user.pet = res.pet; session.user.album = res.album;
    broadcast();
    return res;
  },
  // 金幣商店
  "shop": async () => {
    const r = await call("GET", "/api/shop");
    setCoins(r.coins);
    return r;
  },
  "shop-buy": async ({ id, price }) => {
    const r = await call("POST", "/api/shop/buy", { item_id: id, price });
    setCoins(r.coins); session.user.owned = r.owned; session.user.album = r.album;
    broadcast();
    say(r.bought.kind === "pet" ? `哇！買了一顆${r.bought.name}的蛋！在寵物相簿裡喔！` : `買了新的練習背景「${r.bought.name}」！`, "happy");
    return r;
  },
  "pet-act": ({ a, arg }) => { if (petWin) petWin.webContents.send("pet:act", { a, arg }); },
  "pet-say": ({ text, mood }) => say(text, mood),
  "pet-live": (xp) => { if (petWin) petWin.webContents.send("pet:live", xp); },
  "pet-mood": (mood) => { if (petWin) petWin.webContents.send("pet:mood", mood); },
  "show-main": () => showMain(),
  // 左鍵點寵物：練習視窗開著（而且在最前面）就收起來，否則打開
  "toggle-main": () => {
    if (mainWin && mainWin.isVisible() && !mainWin.isMinimized() && mainWin.isFocused()) { mainWin.hide(); return false; }
    showMain();
    return true;
  },
  "pet-menu": ({ sleeping, hat, scarf }) => {
    if (!petWin) return;
    questEvent("menu");
    const act = (a, arg) => () => petWin.webContents.send("pet:act", { a, arg });
    const pet = session && session.user.pet;
    const food = pet && pet.hatched ? pet.food || 0 : 0;
    // 還沒解鎖的功能也列出來（灰色），讓學生知道升到幾級可以玩
    const lv = (id) => UNLOCKS.find((u) => u.id === id).level;
    const item = (id, label, click, extra = {}) => unlocked(pet, id)
      ? { label, click, ...extra }
      : { label: `🔒 ${label}（Lv.${lv(id)} 解鎖）`, enabled: false };
    Menu.buildFromTemplate([
      { label: food ? `🥣 餵飼料（還有 ${food} 顆）` : "🥣 餵飼料（沒有飼料，去打字賺飼料吧）", enabled: food > 0, click: act("eat", 10) },
      ...(food > 10 ? [{ label: `🥣 一次餵完 ${food} 顆`, click: act("eat", null) }] : []),
      { label: "摸摸牠", click: act("pet") },
      { label: "點心", submenu: [item("cookie", "🍪 小餅乾", act("cookie")), item("cake", "🍰 蛋糕", act("cake"))] },
      { label: "動作", submenu: [item("spin", "轉圈圈", act("spin")), item("dance", "跳舞", act("dance")), item("ball", "⚽ 玩球", act("ball"))] },
      ...(pet && !wearsAccessories(pet.species) ? [{ label: `配件（${pet.species_name}自己就有裝飾，不戴配件）`, enabled: false }] : [{ label: "配件", submenu: [
        item("hat", "帽子", act("wear", "hat"), { type: "checkbox", checked: !!hat }),
        item("scarf", "圍巾", act("wear", "scarf"), { type: "checkbox", checked: !!scarf }),
      ] }]),
      ...((PET_COLORS[pet && pet.species] || []).length ? [item("color", "🎨 換毛色", null, {
        click: undefined,
        submenu: [{ id: "", name: "原色" }, ...PET_COLORS[pet.species]].map((c) => ({
          label: c.name, type: "radio", checked: (pet.color || "") === c.id,
          click: () => setColor(c.id).catch(() => {}),
        })),
      })] : []),
      sleeping ? { label: "叫醒牠", click: act("wake") } : { label: "讓牠睡一下", click: act("sleep") },
      { type: "separator" },
      ...trayItems(),
    ]).popup({ window: petWin });
  },
  "pet-mouse": (inside) => { if (petWin) petWin.setIgnoreMouseEvents(!inside, { forward: true }); },
  "pet-pos": () => {
    if (!petWin) return null;
    const [x, y] = petWin.getPosition();
    return placePet(x, y);
  },
  "pet-move-to": ({ x, y }) => (petWin ? placePet(x, y) : null),
  "pet-move-by": ({ dx, dy }) => {
    if (!petWin) return;
    const [x, y] = petWin.getPosition();
    return placePet(x + dx, y + dy);
  },
};
for (const [name, fn] of Object.entries(handlers)) {
  ipcMain.handle(name, async (_e, arg) => {
    try { return { ok: true, data: await fn(arg) }; }
    catch (err) { return { ok: false, error: err.message, status: err.status }; }
  });
}

app.on("second-instance", showMain);
app.whenReady().then(() => {
  createMainWindow();
  createTray();
  flushQueue();
});
app.on("before-quit", () => { quitting = true; });
app.on("window-all-closed", () => { if (!session) app.quit(); });
