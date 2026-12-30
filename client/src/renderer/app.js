// Type-C 學生端：登入、首頁、練習、結果
const api = window.typec;
const T = window.TypeC;
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
// 金幣小圖示（用 CSS 畫的；學校電腦的字型沒有 🪙 這個表情符號，會變成方框）
const COIN = `<i class="coin"></i>`;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let state = { user: null };
let current = null; // 正在練習的狀態
const choice = { lang: "zh", mode: null, text: null };

function show(name) {
  $$(".screen").forEach((s) => s.classList.toggle("active", s.id === `s-${name}`));
  const first = $(`#s-${name} input:not([type=hidden])`);
  if (first) setTimeout(() => first.focus(), 50);
}
function formError(form, msg) { $(".error", form).textContent = msg || ""; }

// ---------- 寵物圖 ----------
const players = new Map();
function drawPet(canvas, species, stage, action = "idle") {
  if (!players.has(canvas)) players.set(canvas, new SpritePlayer(canvas));
  players.get(canvas).set(species, stage, action);
}
$$("canvas[data-sprite]").forEach((c) => {
  const s = c.dataset.sprite;
  drawPet(c, s === "egg" ? "chick" : s, s === "egg" ? "egg" : "baby", s === "egg" ? "idle" : "idle");
});

// ---------- 狀態 ----------
api.on("state", (s) => {
  const wasLoggedIn = !!(state.user);
  state = s; updatePending();
  // 登出（從寵物選單、工作列或首頁按鈕）時，練習視窗也要回到登入畫面
  if (wasLoggedIn && !s.user) { leavePractice(); textsCache = {}; route(); return; }
  // 寵物被管理者刪除了：回到選寵物畫面
  if (s.user && !s.user.pet && !current && !adopting) { route(); return; }
  // 不在練習中：文章清單下次重新向伺服器拿（老師在後台改了注音、上架新文章，打開練習視窗就看得到）
  if (!current) textsStale = true;
  if ($("#s-home").classList.contains("active")) renderHome();
});
function leavePractice() {
  if (current) { clearInterval(current.clock); current.finished = true; current = null; }
  $("#rest").hidden = true;
  textsStale = true;
}
function updatePending() {
  const el = $("#pending");
  el.hidden = !state.pending;
  el.textContent = `有 ${state.pending} 筆紀錄等網路恢復後上傳`;
}

function route() {
  const u = state.user;
  if (!u) return show("login");
  if (u.role !== "student") { formError($("#login-form"), "老師請用瀏覽器打開教師後台"); api.invoke("logout"); return; }
  if (u.must_change_password) return showSetup();
  if (!u.pet) return show("choose");
  renderHome(); show("home");
}

// ---------- 登入 ----------
$("#login-form").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target; formError(f);
  const btn = $("button", f); btn.disabled = true;
  try {
    state.user = await api.invoke("login", { username: f.username.value.trim(), password: f.password.value });
    f.reset(); route();
  } catch (err) { formError(f, err.message); }
  btn.disabled = false;
};
$("#to-forgot").onclick = (e) => { e.preventDefault(); $("#forgot-1").hidden = false; $("#forgot-2").hidden = true; show("forgot"); };
$("#to-settings").onclick = async (e) => {
  e.preventDefault();
  const s = await api.invoke("get-state");
  $("#settings-form").server.value = s.server; formError($("#settings-form")); show("settings");
};
$$("[data-back]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); show(a.dataset.back); }));

$("#settings-form").onsubmit = async (e) => {
  e.preventDefault();
  const r = await api.invoke("set-server", e.target.server.value);
  showVersion();
  show("login");
  alertBox(r.scope === "machine" ? "已儲存伺服器網址，這台電腦的所有使用者都會用這個網址。" : "已儲存伺服器網址（只對目前這個 Windows 帳號有效）。");
};
$("#test-server").onclick = async () => {
  const f = $("#settings-form");
  await api.invoke("set-server", f.server.value);
  try { await api.invoke("test-server"); formError(f, ""); $(".error", f).innerHTML = `<span style="color:#2f8a4a">✔ 連線成功！</span>`; }
  catch (err) { formError(f, err.message); }
};

// ---------- 忘記密碼 ----------
let forgotUser = "";
$("#forgot-1").onsubmit = async (e) => {
  e.preventDefault(); formError(e.target);
  try {
    forgotUser = e.target.username.value.trim();
    const r = await api.invoke("get-hint", forgotUser);
    $("#forgot-2 .question").textContent = r.question;
    e.target.hidden = true; $("#forgot-2").hidden = false; $("#forgot-2").reset(); $("#forgot-2").answer.focus();
  } catch (err) { formError(e.target, err.message); }
};
$("#forgot-2").onsubmit = async (e) => {
  e.preventDefault(); const f = e.target; formError(f);
  if (f.p1.value !== f.p2.value) return formError(f, "兩次輸入的密碼不一樣");
  try {
    await api.invoke("reset-by-hint", { username: forgotUser, answer: f.answer.value, new_password: f.p1.value });
    alertBox("密碼改好了！請用新密碼登入。"); show("login");
  } catch (err) { formError(f, err.message); }
};
function alertBox(msg) { formError($("#login-form"), ""); $(".error", $("#login-form")).innerHTML = `<span style="color:#2f8a4a">${esc(msg)}</span>`; }

// ---------- 設定密碼（寵物一步一步帶著做） ----------
const HINT_EXAMPLES = { 1: "例如：小白", 2: "例如：書的名字", 3: "例如：王", 4: "例如：積木", 5: "例如：地名", 6: "例如：城市的名字" };
let setup = null; // { steps, i, questions, qid }

async function showSetup() {
  const u = state.user, f = $("#setup-form");
  f.reset(); formError(f);
  let questions = [];
  if (!u.has_hint) {
    try { questions = await api.invoke("hint-questions"); }
    catch (err) { api.invoke("logout"); show("login"); return formError($("#login-form"), err.message); }
  }
  setup = { steps: ["intro", ...(u.needs_hint_only ? [] : ["password"]), ...(u.has_hint ? [] : ["hint"]), "confirm"], i: 0, questions, qid: null };

  // 已經自己改過密碼、剛升上五年級：密碼不變，只補設提示問題（見下面 needs_hint_only）
  // 其他三種情況：有提示問題＝老師重設過密碼；有寵物但沒有提示問題＝一直用學號登入、剛升年級；都沒有＝第一次登入
  const reason = u.has_hint ? "reset" : u.pet ? "promoted" : "first";
  const count = u.has_hint ? "只要 2 個小步驟：想密碼、檢查一次。" : "只要 3 個小步驟：想密碼、選提示問題、檢查一次。";
  $("#setup-title").textContent = reason === "reset" ? "老師幫你重設密碼了"
    : reason === "first" ? "歡迎！先設定你的密碼"
      : /^[5５]/.test(u.class_name || "") ? "恭喜你升上五年級了！" : "來設定你自己的密碼";
  $("#setup-why").textContent = reason === "reset" ? "現在你的密碼暫時是學號，要換成只有你知道的密碼，才能保護寵物。"
    : reason === "promoted" ? "以前你用學號當密碼。現在你長大了，可以有自己的密碼，別人就不能用你的帳號、花掉你的金幣。"
      : "有了自己的密碼，別人就不能用你的帳號、花掉你的金幣。";
  $("#setup-what").textContent = `${count}你的寵物、等級和金幣都不會變。`;
  if (reason === "first") $("#setup-what").textContent = `${count}設定好就可以選寵物了！`;
  setup.hello = reason === "promoted" ? "好久不見！在開始練習之前，我陪你做一件重要的事。"
    : reason === "reset" ? "別擔心，我陪你重新設定密碼！" : "你好！我陪你設定密碼，很快就好。";

  $("#setup-what-pw").hidden = !!u.needs_hint_only;
  $("#setup-last-tip").innerHTML = u.needs_hint_only
    ? `<b>密碼沒有變喔！</b>下次登入還是用你原本的密碼。`
    : `<b>下次登入要用新密碼喔！</b>可以把密碼寫在聯絡簿裡，不要告訴同學。真的忘記了，請找老師幫忙。`;
  if (u.needs_hint_only) {
    $("#setup-title").textContent = /^[5５]/.test(u.class_name || "") ? "恭喜你升上五年級了！" : "來選一個提示問題";
    $("#setup-why").textContent = "五、六年級的同學忘記密碼時，可以靠「提示問題」自己換新密碼，不用等老師幫忙。";
    $("#setup-what").textContent = "只要 2 個小步驟：選提示問題、檢查一次。你的密碼、寵物、等級和金幣都不會變。";
    setup.hello = "好久不見！在開始練習之前，我陪你多做一個小設定。";
  }

  const p = u.pet;
  drawPet($("#setup-pet"), p ? petSkin(p) : "chick", p ? petVisualStage(p) : "baby", "idle");
  $("#setup-questions").innerHTML = questions.map((q) => `<button type="button" data-q="${q.id}">${esc(q.text)}</button>`).join("");
  $$("#setup-questions button").forEach((b) => (b.onclick = () => {
    setup.qid = +b.dataset.q; formError(f);
    $$("#setup-questions button").forEach((x) => x.classList.toggle("selected", x === b));
    f.hint_answer.disabled = false; f.hint_answer.value = "";
    f.hint_answer.placeholder = HINT_EXAMPLES[setup.qid] || "";
    f.hint_answer.focus();
  }));
  f.hint_answer.disabled = true; f.hint_answer.placeholder = "先選上面一個問題";
  setupPeek(false); updateSetupChecks();
  show("setup"); renderSetupStep();
}

const EASY_PASSWORDS = ["apple58", "1234", "12345", "123456", "12345678", "0000", "1111", "abcd", "abc123", "password"];
const SETUP_NAMES = { password: "想密碼", hint: "選提示問題", confirm: "檢查一次" };
function renderSetupStep() {
  const f = $("#setup-form"), step = setup.steps[setup.i];
  formError(f);
  $$("[data-step]", f).forEach((d) => (d.hidden = d.dataset.step !== step));
  $("#s-setup .setup").classList.toggle("compact", step !== "intro");
  $("#setup-steps").hidden = step === "intro";
  $("#setup-steps").innerHTML = setup.steps.slice(1).map((s, n) => `<li class="${n + 1 === setup.i ? "now" : n + 1 < setup.i ? "done" : ""}"><i>${n + 1 < setup.i ? "✓" : n + 1}</i>${SETUP_NAMES[s]}</li>`).join("");
  $("#setup-say").textContent = { intro: setup.hello, password: "想一個你記得住、別人猜不到的密碼。打兩次，確定沒有打錯！",
    hint: "忘記密碼的時候，這個問題可以救你喔！", confirm: "看看有沒有寫錯。沒問題就按「完成」！" }[step];
  $("#setup-back").hidden = step === "intro";
  $("#setup-next").textContent = step === "intro" ? "好，開始吧！" : step === "confirm" ? "完成！" : "下一步 →";
  if (step === "confirm") {
    $("#sum-user").textContent = state.user.username;
    setupSumPeek(false);
    $$(".sum-pw-row").forEach((x) => (x.hidden = !!state.user.needs_hint_only));
    $$(".sum-hint").forEach((x) => (x.hidden = !setup.qid));
    if (setup.qid) {
      $("#sum-q").textContent = setup.questions.find((q) => q.id === setup.qid).text;
      $("#sum-a").textContent = f.hint_answer.value.trim();
    }
  }
  const focus = step === "password" ? f.p1 : step === "hint" && setup.qid ? f.hint_answer : $("#setup-next");
  setTimeout(() => focus.focus(), 60);
}

function setupChecks() {
  const f = $("#setup-form"), a = f.p1.value;
  return { len: a.length >= 4, id: !!a && a !== state.user.username, same: !!a && a === f.p2.value };
}
function updateSetupChecks() {
  const ok = setupChecks();
  formError($("#setup-form"));
  $$("#setup-checks li").forEach((li) => li.classList.toggle("ok", ok[li.dataset.check]));
  if (setup.peek) $("#setup-peek-text").textContent = $("#setup-form").p1.value || "（還沒打）";
}
// 用文字顯示密碼，不把輸入框變成一般文字框：一般文字框會啟動注音輸入法，打出來的字就不一樣了
function setupPeek(on) {
  setup.peek = on;
  $("#setup-peek").textContent = on ? "🙈 藏起來" : "👁 看看我打了什麼";
  $("#setup-peek-text").textContent = on ? $("#setup-form").p1.value || "（還沒打）" : "";
}
function setupSumPeek(on) {
  setup.sumPeek = on;
  $("#sum-pw").textContent = on ? $("#setup-form").p1.value : "●".repeat($("#setup-form").p1.value.length);
  $("#sum-peek").textContent = on ? "🙈 藏起來" : "👁 看一下";
}
$("#setup-form").p1.oninput = $("#setup-form").p2.oninput = updateSetupChecks;
$("#setup-peek").onclick = () => setupPeek(!setup.peek);
$("#sum-peek").onclick = () => setupSumPeek(!setup.sumPeek);
$("#setup-back").onclick = () => { setup.i--; renderSetupStep(); };
$("#setup-form").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target, step = setup.steps[setup.i];
  formError(f);
  if (step === "password") {
    const ok = setupChecks();
    if (!ok.len) return formError(f, "密碼太短了，至少要 4 個字");
    if (!ok.id) return formError(f, "密碼不能跟學號一樣，換一個吧");
    if (EASY_PASSWORDS.includes(f.p1.value.toLowerCase())) return formError(f, "這個密碼太好猜了，換一個吧");
    if (!ok.same) return formError(f, f.p2.value ? "兩次打的不一樣，再檢查一下" : "下面那一格也要再打一次密碼");
    setupPeek(false);
  }
  if (step === "hint") {
    if (!setup.qid) return formError(f, "先選一個問題");
    if (!f.hint_answer.value.trim()) return formError(f, "把答案寫在下面的格子裡");
  }
  if (step !== "confirm") { setup.i++; return renderSetupStep(); }
  const body = state.user.needs_hint_only ? {} : { new_password: f.p1.value };
  if (setup.qid) { body.hint_question_id = setup.qid; body.hint_answer = f.hint_answer.value; }
  const btn = $("#setup-next"); btn.disabled = true;
  try { state.user = await api.invoke("setup", body); f.reset(); route(); } catch (err) { formError(f, err.message); }
  btn.disabled = false;
};

// ---------- 選寵物 ----------
let pickedSpecies = null;
$$(".pet-card").forEach((b) => (b.onclick = () => {
  pickedSpecies = b.dataset.species;
  $$(".pet-card").forEach((x) => x.classList.toggle("selected", x === b));
  $("#choose-form button").disabled = false;
  drawPet($("canvas", b), pickedSpecies, "baby", "happy");
}));
let adopting = false; // Lv15 領養第二隻寵物時，也用這個畫面選
$("#choose-form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    if (adopting) {
      const res = await api.invoke("adopt-pet", { species: pickedSpecies });
      state.user.pet = res.pet; state.user.album = res.album; adopting = false;
    } else {
      state.user.pet = await api.invoke("choose-pet", { species: pickedSpecies });
    }
    route();
  } catch (err) { formError(e.target, err.message); }
};
function showAdopt() {
  adopting = true; pickedSpecies = null;
  $$(".pet-card").forEach((x) => x.classList.remove("selected"));
  $("#choose-form button").disabled = true;
  $("#choose-title").textContent = `${state.user.pet.name}已經長大了！再領養一隻新寵物吧`;
  show("choose");
}

// ---------- 限時任務 ----------
const questWrong = {};
function renderQuests() {
  const qs = state.quests || [];
  $("#quest-badge").hidden = !qs.length;
  $("#quest-badge").textContent = qs.length;
  if (!qs.length) $("#quest-list").innerHTML = `<p class="muted">現在沒有任務，過幾天再來看看！</p>`;
  if (!qs.length) return renderHideBtn();
  $("#quest-list").innerHTML = qs.map((q) => `<div class="quest">
      <div class="qt">${esc(q.title)}</div>
      ${q.desc ? `<div>${esc(q.desc)}</div>` : ""}
      ${q.question ? `<div>${esc(q.question)}</div><div class="qopts">${q.options.map((o, i) => `<button class="gray" data-q="${q.id}" data-c="${i}">${esc(o)}</button>`).join("")}</div>${questWrong[q.id] ? `<div class="qwrong">不對喔，再想想看！</div>` : ""}` : ""}
      ${q.target > 1 ? `<div class="qbar"><span style="width:${Math.round((q.progress / q.target) * 100)}%"></span></div><div class="qm">${q.progress} / ${q.target}</div>` : ""}
      <div class="qm">完成可得 🥣${q.reward} 顆${q.coins ? `、${COIN}${q.coins} 枚` : ""}・還有 ${q.days_left} 天</div>
    </div>`).join("");
  $$("#quest-list [data-q]").forEach((b) => (b.onclick = async () => {
    const id = +b.dataset.q;
    try {
      const r = await api.invoke("quest-answer", { id, choice: +b.dataset.c });
      questWrong[id] = !r.correct;
      renderQuests();
    } catch (err) { info(err.message); }
  }));
  renderHideBtn();
}
function renderHideBtn() {
  $("#hide-pet").textContent = state.petHidden ? "🐾 叫出來" : "🙈 隱藏";
  $("#hide-pet").title = state.petHidden ? "讓寵物回到桌面上" : "先把桌面上的寵物藏起來（程式還開著）";
}
$("#hide-pet").onclick = () => api.invoke("set-pet-hidden", !state.petHidden);

// ---------- 等級解鎖 ----------
$("#rename-btn").onclick = () => {
  $("#rename-form").hidden = false; $("#rename-btn").hidden = true;
  $("#rename-form").name.value = state.user.pet.name; $("#rename-form").name.focus();
};
$("#rename-cancel").onclick = () => { $("#rename-form").hidden = true; renderHome(); };
$("#rename-form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    state.user.pet = await api.invoke("rename-pet", e.target.name.value.trim());
    e.target.hidden = true; renderHome();
    api.invoke("pet-say", { text: `我叫${state.user.pet.name}！謝謝你幫我取名字！`, mood: "happy" });
  } catch (err) { formError(e.target, err.message); }
};
$("#adopt-btn").onclick = () => { closeModal(); showAdopt(); };

// ---------- 首頁小視窗（任務、相簿、解鎖、外觀） ----------
const MODAL_TITLES = { quests: "📜 限時任務", album: "📖 寵物相簿", unlocks: "🎁 等級解鎖", dress: "✨ 外觀", password: "🔑 變更密碼" };
function openModal(name) {
  $("#modal-title").textContent = MODAL_TITLES[name];
  $$("#home-modal [data-panel]").forEach((d) => (d.hidden = d.dataset.panel !== name));
  $("#home-modal").hidden = false;
}
function closeModal() { $("#home-modal").hidden = true; $("#pw-form").reset(); pwPeek(false); }
$$("#s-home [data-open]").forEach((b) => (b.onclick = () => openModal(b.dataset.open)));
$("#modal-close").onclick = closeModal;
$("#home-modal").onclick = (e) => { if (e.target.id === "home-modal") closeModal(); }; // 點外面灰色的地方也會關
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#home-modal").hidden) closeModal(); });

// ---------- 變更密碼（自己想改的時候才用，每個年級都可以） ----------
let pwPeekOn = false;
function pwChecks() {
  const f = $("#pw-form"), a = f.p1.value;
  return { len: a.length >= 4, id: !!a && a !== state.user.username, old: !!a && !!f.old.value && a !== f.old.value, same: !!a && a === f.p2.value };
}
function pwPeek(on) {
  pwPeekOn = on;
  $("#pw-peek").textContent = on ? "🙈 藏起來" : "👁 看看我打了什麼";
  $("#pw-peek-text").textContent = on ? $("#pw-form").p1.value || "（還沒打）" : "";
}
function updatePw() {
  const ok = pwChecks();
  formError($("#pw-form"));
  $$("#pw-checks li").forEach((li) => li.classList.toggle("ok", ok[li.dataset.check]));
  if (pwPeekOn) pwPeek(true);
}
$("#change-pw").onclick = () => {
  const u = state.user, f = $("#pw-form");
  f.reset(); f.hidden = false; $("#pw-done").hidden = true;
  $("#pw-intro").textContent = u.uses_default_password
    ? "你現在用學號當密碼。想讓別人不能用你的帳號，可以換一個只有你知道的密碼；不換也沒關係。"
    : "想一個你記得住、別人猜不到的新密碼，例如英文單字加上數字。";
  $("#pw-old-tip").textContent = u.uses_default_password ? "（就是你的學號）" : "";
  $("#pw-forgot").textContent = u.has_hint ? "忘記的時候，可以在登入畫面按「忘記密碼？」。" : "忘記的時候，請找老師幫你改回學號。";
  pwPeek(false); updatePw();
  openModal("password");
  setTimeout(() => f.old.focus(), 60);
};
$("#pw-form").oninput = updatePw;
$("#pw-peek").onclick = () => pwPeek(!pwPeekOn);
$("#pw-close").onclick = closeModal;
$("#pw-form").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target, ok = pwChecks();
  formError(f);
  if (!f.old.value) return formError(f, "先輸入現在的密碼");
  if (!ok.len) return formError(f, "新密碼太短了，至少要 4 個字");
  if (!ok.old) return formError(f, "新密碼不能跟舊密碼一樣");
  if (!ok.id) return formError(f, "密碼不能跟學號一樣，換一個吧");
  if (EASY_PASSWORDS.includes(f.p1.value.toLowerCase())) return formError(f, "這個密碼太好猜了，換一個吧");
  if (!ok.same) return formError(f, f.p2.value ? "兩次打的不一樣，再檢查一下" : "右邊那一格也要再打一次新密碼");
  const btn = $("button.big", f); btn.disabled = true;
  try {
    state.user = await api.invoke("change-password", { old_password: f.old.value, new_password: f.p1.value });
    f.reset(); pwPeek(false); f.hidden = true; $("#pw-done").hidden = false;
  } catch (err) { formError(f, err.message); }
  btn.disabled = false;
};
// unlock：升級解鎖；shop：在金幣商店買（買到就能用，不用等級）
const BACKGROUNDS = [{ id: "none", name: "預設" }, { id: "grass", name: "🌿 草原", unlock: "bg-grass" }, { id: "stars", name: "🌙 星空", unlock: "bg-stars" },
  { id: "nightmarket", name: "🏮 夜市", shop: "bg-nightmarket" }, { id: "hotspring", name: "♨️ 北投溫泉", shop: "bg-hotspring" },
  { id: "snow", name: "⛄ 雪地", shop: "bg-snow" }, { id: "beach", name: "🏖 海邊", shop: "bg-beach" },
  { id: "christmas", name: "🎄 聖誕節", shop: "bg-christmas" }, { id: "newyear", name: "🧨 農曆新年", shop: "bg-newyear" },
  { id: "lantern", name: "🏮 元宵節", shop: "bg-lantern" }, { id: "dragonboat", name: "🐲 端午節", shop: "bg-dragonboat" }];
const owns = (itemId) => ((state.user && state.user.owned) || []).includes(itemId);
// 這個帳號養過的寵物裡最高的等級（桌面上的＋相簿裡的）。
// 練習背景是「帳號」的獎勵：解鎖過一次，換成等級比較低的寵物也還能用。
function bestLevel() {
  const u = state.user || {};
  const pets = [u.pet, ...(u.album || [])].filter((x) => x && x.hatched);
  return Math.max(0, ...pets.map((x) => x.level || 0));
}
function bgAvailable(b) {
  if (b.shop) return owns(b.shop);
  return !b.unlock || T.unlocked({ hatched: true, level: bestLevel() }, b.unlock);
}
const bgKey = () => `practiceBg:${state.user.username}`;
function practiceBg() {
  const id = localStorage.getItem(bgKey()) || "none";
  const b = BACKGROUNDS.find((x) => x.id === id);
  return b && bgAvailable(b) ? id : "none";
}
function renderUnlocks(p) {
  const next = T.nextUnlock(p);
  const got = p.hatched ? T.UNLOCKS.filter((u) => u.level <= p.level).length : 0;
  $("#unlock-next").innerHTML = next
    ? `🔓 已解鎖 ${got}/${T.UNLOCKS.length}・下一個：<b>Lv.${next.level} ${esc(next.name)}</b>`
    : `🏆 全部 ${T.UNLOCKS.length} 個都解鎖了！`;
  $("#unlock-list").innerHTML = T.UNLOCKS.map((u) => {
    const ok = p.hatched && p.level >= u.level;
    return `<li class="${ok ? "" : "locked"}">${ok ? "✅" : "🔒"} Lv.${u.level} ${esc(u.name)}${ok ? `<br><small class="muted">${esc(u.desc)}</small>` : ""}</li>`;
  }).join("");
  $("#rename-btn").hidden = !T.unlocked(p, "rename") || !$("#rename-form").hidden;
  // 有任何一張背景可以用（升級解鎖或商店買的）才顯示；商店還沒買的不列出來，避免太擠
  const bgOk = BACKGROUNDS.some((b) => b.id !== "none" && bgAvailable(b));
  $("#bg-box").hidden = !bgOk;
  if (bgOk) {
    const cur = practiceBg();
    $("#bg-choices").innerHTML = BACKGROUNDS.filter((b) => !b.shop || owns(b.shop)).map((b) => !bgAvailable(b)
      ? `<button disabled>🔒 ${esc(b.name)}</button>`
      : `<button data-bg="${b.id}" class="${cur === b.id ? "selected" : ""}">${esc(b.name)}</button>`).join("");
    $$("#bg-choices button[data-bg]").forEach((b) => (b.onclick = () => { localStorage.setItem(bgKey(), b.dataset.bg); renderUnlocks(p); }));
  }
  $("#adopt-btn").hidden = !T.unlocked(p, "adopt");
  const album = state.user.album || [];
  $("#album-badge").hidden = !album.length;
  $("#album-badge").textContent = album.length;
  if (!album.length) $("#album").innerHTML = `<p class="muted">相簿裡還沒有寵物。寵物養到 Lv.15 可以領養新寵物，或在商店用金幣買新的寵物蛋。</p>`;
  // 相簿裡的寵物可以「叫出來」跟桌面上的交換（桌面上一次一隻，飼料只會餵給桌面上那隻）
  if (album.length) $("#album").innerHTML = `${album.map((a, i) => `<div class="album-row"><canvas width="48" height="48" data-i="${i}"></canvas><span>${esc(a.name)}<small>${esc(a.species_name)}・${a.hatched ? `Lv.${a.level}` : "蛋"}</small></span><button class="small" data-swap="${a.id}">叫出來</button></div>`).join("")}`;
  $$("#album canvas").forEach((c) => { const a = album[+c.dataset.i]; drawPet(c, petSkin(a), a.stage || "adult", "idle"); });
  $$("#album [data-swap]").forEach((b) => (b.onclick = async () => {
    b.disabled = true;
    try {
      const res = await api.invoke("swap-pet", +b.dataset.swap);
      state.user.pet = res.pet; state.user.album = res.album;
      api.invoke("pet-say", { text: `我是${res.pet.name}，我回來了！`, mood: "happy" });
      closeModal(); renderHome();
    } catch (err) { b.disabled = false; alert(err.message); }
  }));
  $("#dress-empty").hidden = !($("#bg-box").hidden && $("#color-box").hidden);
}

// 換毛色：孵化後隨時可以換（原色＋ assets/pets/colors.js 裡這種寵物的顏色）
function renderColors(p) {
  const colors = (window.PET_COLORS || {})[p.species] || [];
  const box = $("#color-box");
  box.hidden = !T.unlocked(p, "color") || !colors.length;
  if (box.hidden) return;
  const all = [{ id: "", name: "原色", swatch: "" }, ...colors];
  $("#color-choices").innerHTML = all.map((c) => `<button data-color="${c.id}" class="${(p.color || "") === c.id ? "selected" : ""}" title="${esc(c.name)}"><canvas width="40" height="40"></canvas><small>${esc(c.name)}</small></button>`).join("");
  $$("#color-choices button").forEach((b) => {
    drawPet($("canvas", b), b.dataset.color ? `${p.species}@${b.dataset.color}` : p.species, p.stage, "idle");
    b.onclick = async () => {
      if ((p.color || "") === b.dataset.color) return;
      try {
        const pet = await api.invoke("set-color", b.dataset.color);
        state.user.pet = pet;
        renderHome();
      } catch (err) { alert(err.message); }
    };
  });
}

// ---------- 金幣商店 ----------
let shopData = null;
$("#shop-btn").onclick = () => { closeModal(); openShop(); };
$("#shop-back").onclick = () => { renderHome(); show("home"); };
async function openShop() {
  $("#shop-msg").hidden = true;
  show("shop");
  if (shopData) renderShop(); // 先用上次的資料畫，再向伺服器拿最新的
  try { shopData = await api.invoke("shop"); renderShop(); }
  catch (err) { if (!shopData) { $("#shop-pets").innerHTML = `<p class="error">${esc(err.message)}</p>`; $("#shop-bgs").innerHTML = ""; } }
}
function shopCard(it, coins, preview) {
  const lack = it.price - coins;
  const btn = it.owned ? `<button disabled>✅ 已經有了</button>`
    : lack > 0 ? `<button disabled>${COIN} ${it.price}</button><span class="need">還差 ${lack} 枚（大約再打對 ${lack} 個字）</span>`
      : `<button data-buy="${it.id}">${COIN} ${it.price} 買下來</button>`;
  // 節慶商品：特價時顯示原價和特價最後一天；平常說明什麼時候會特價
  const [, m, day] = (it.sale_until || "").split("-").map(Number);
  const sale = it.owned || !it.seasonal ? ""
    : it.on_sale ? `<span class="sale">🎊 限時特價到 ${m} 月 ${day} 日<br>原價 <s>${it.regular_price}</s></span>`
      : `<span class="sale off">每年 ${esc(it.sale_label)}特價</span>`;
  return `<div class="shop-item${it.owned ? " owned" : ""}${it.on_sale && !it.owned ? " on-sale" : ""}">${preview}<b>${esc(it.name)}</b><small>${esc(it.desc)}</small>${sale}${btn}</div>`;
}
function renderShop() {
  const d = shopData; if (!d) return;
  $("#shop-coins").textContent = d.coins;
  const items = [...d.items].sort((a, b) => !!b.on_sale - !!a.on_sale); // 特價中的排前面
  const pets = items.filter((i) => i.kind === "pet"), bgs = items.filter((i) => i.kind === "bg");
  $("#shop-pets").innerHTML = pets.map((it) => shopCard(it, d.coins, `<canvas width="112" height="112" data-species="${it.species}"></canvas>`)).join("");
  $("#shop-bgs").innerHTML = bgs.map((it) => shopCard(it, d.coins, `<img class="bg-thumb" src="../../assets/backgrounds/${it.bg}.png" alt="">`)).join("");
  // 寵物預覽：成熟期開心的樣子（看看養大會變什麼樣）
  $$("#shop-pets canvas").forEach((c) => drawPet(c, c.dataset.species, "adult", "happy"));
  $$("#s-shop [data-buy]").forEach((b) => (b.onclick = () => buyItem(d.items.find((i) => i.id === b.dataset.buy), b)));
}
async function buyItem(it, btn) {
  if (!confirm(`要用 ${it.price} 枚金幣買「${it.name}」嗎？買了就不能退喔！`)) return;
  btn.disabled = true;
  try {
    const r = await api.invoke("shop-buy", { id: it.id, price: it.price });
    shopData = r.shop;
    state.user.coins = r.coins; state.user.owned = r.owned; state.user.album = r.album;
    renderShop();
    const msg = $("#shop-msg");
    if (it.kind === "pet") {
      const egg = r.album.find((a) => a.species === it.species && !a.hatched) || r.album[r.album.length - 1];
      msg.innerHTML = `🎉 買到了！${esc(it.name)}的蛋已經放進寵物相簿。<button id="shop-swap">現在就叫出來養</button><button class="gray" id="shop-later">等一下再說</button>`;
      $("#shop-swap").onclick = async () => {
        try {
          const res = await api.invoke("swap-pet", egg.id);
          state.user.pet = res.pet; state.user.album = res.album;
          api.invoke("pet-say", { text: `我是${it.name}的蛋！打字讓我孵出來吧！`, mood: "happy" });
          renderHome(); show("home");
        } catch (err) { alert(err.message); }
      };
      $("#shop-later").onclick = () => { msg.hidden = true; };
    } else {
      localStorage.setItem(bgKey(), it.bg); // 買了就直接換上
      msg.innerHTML = `🎉 買到了！練習背景已經換成「${esc(it.name)}」，在首頁按「✨ 外觀」可以再換。`;
    }
    msg.hidden = false;
  } catch (err) { btn.disabled = false; alert(err.message); }
}

// ---------- 首頁 ----------
$("#logout").onclick = () => api.invoke("logout");
const MODES = {
  zh: [{ id: "zhuyin", name: "注音輸入模式", desc: "一個一個按注音、聲調和標點，打完整篇有獎勵！" },
    { id: "text", name: "文字輸入模式", desc: "用微軟注音打出整篇文章，經驗值比較多！" }],
  en: [{ id: "letter", name: "字母輸入模式", desc: "一個字母一個字母照著按，打完整篇有獎勵！" },
    { id: "text", name: "文字輸入模式", desc: "照著打出英文句子，經驗值比較多！" }],
};
// 文章清單：先用手上的舊清單馬上畫出來，同時在背景向伺服器拿新的，有變才重畫（不會閃一下「載入中…」）
let textsCache = {}, textsStale = false, textsFetching = {};

function renderHome() {
  const u = state.user; if (!u || !u.pet) return;
  const p = u.pet;
  $("#who").textContent = `${u.display_name || ""}（${u.username}）${u.class_name ? "・" + u.class_name + " 班" : ""}`;
  drawPet($("#home-pet"), petSkin(p), petVisualStage(p), "idle");
  renderColors(p);
  $("#pet-name").textContent = p.name;
  $("#pet-stage").textContent = p.stage === "egg" ? `${p.species_name}的蛋` : `${p.species_name}・${p.stage_name}・Lv.${p.level}`;
  if (p.level_xp_next == null) { // 滿級
    $("#xp-fill").style.width = "100%";
    $("#xp-text").textContent = `經驗值 ${p.xp}，已經是最高等級 Lv.${p.level}！`;
  } else {
    const span = p.level_xp_next - p.level_xp_start;
    $("#xp-fill").style.width = `${Math.min(100, ((p.xp - p.level_xp_start) / span) * 100)}%`;
    $("#xp-text").textContent = `經驗值 ${p.xp}，再 ${p.level_xp_next - p.xp} 點升到 Lv.${p.level + 1}`;
  }
  $("#coin-n").textContent = u.coins || 0;
  renderUnlocks(p);
  renderQuests();
  const food = p.hatched ? p.food || 0 : 0;
  $("#feed-box").hidden = !food;
  $("#food-n").textContent = p.food || 0;
  $("#feed-all").hidden = food <= 10;
  const guide = $("#guide");
  guide.hidden = p.stage !== "egg";
  const left = Math.max(0, (p.hatch_xp || 20) - p.xp);
  guide.innerHTML = p.xp === 0
    ? `🥚 <b>${esc(p.name)}</b>：「嗨！我還在蛋裡面。選好語言、模式和文章，再按「開始練習」，打完一篇文章我就會孵出來喔！」`
    : `🥚 <b>${esc(p.name)}</b>：「再 ${left} 點經驗值我就要孵出來了！再練一篇吧！」`;
  renderChoices();
}

function renderChoices() {
  $$("#lang-choices button").forEach((b) => {
    b.classList.toggle("selected", b.dataset.lang === choice.lang);
    b.onclick = () => { choice.lang = b.dataset.lang; choice.mode = null; choice.text = null; renderChoices(); };
  });
  $("#mode-choices").innerHTML = MODES[choice.lang].map((m) => `<button data-mode="${m.id}" title="${m.desc}" class="${choice.mode === m.id ? "selected" : ""}"><b>${m.name}</b><small>${m.desc}</small></button>`).join("");
  $$("#mode-choices button").forEach((b) => (b.onclick = () => { choice.mode = b.dataset.mode; renderChoices(); }));
  renderTexts();
}

async function renderTexts() {
  const list = $("#text-list");
  const lang = choice.lang;
  if (textsStale) { textsStale = false; for (const k of Object.keys(textsCache)) textsCache[k].stale = true; }
  let entry = textsCache[lang];
  if (!entry) {
    list.innerHTML = `<p class="muted">載入中…</p>`; list._html = null;
    let texts; // 先放到區域變數：等待伺服器回應時，textsCache 可能被換掉
    try { texts = await api.invoke("texts", lang); }
    catch (err) { list.innerHTML = `<p class="error">${esc(err.message)}</p>`; list._html = null; return; }
    entry = textsCache[lang] = { texts, json: JSON.stringify(texts) };
  } else if (entry.stale && !textsFetching[lang]) {
    entry.stale = false; textsFetching[lang] = true;
    api.invoke("texts", lang).then((texts) => {
      const json = JSON.stringify(texts);
      if (json !== entry.json) { textsCache[lang] = { texts, json }; if (choice.lang === lang) renderTexts(); }
    }).catch(() => {}).finally(() => { textsFetching[lang] = false; });
  }
  const texts = entry.texts;
  if (lang !== choice.lang) return;
  // 已經選好的文章換成剛拿到的最新版本（後台可能改過注音）；被下架了就取消選擇
  if (choice.text) choice.text = texts.find((t) => t.id === choice.text.id) || null;
  // 已經完整打完過的文章標「已完成」（看目前選的模式；還沒選模式就看任何模式）
  const doneIn = (t) => (t.completed_modes || []).some((m) => !choice.mode || m === choice.mode);
  const html = texts.length ? texts.map((t) => `<button data-id="${t.id}" class="${choice.text && choice.text.id === t.id ? "selected" : ""}${doneIn(t) ? " done" : ""}"><b>${esc(t.title)}${doneIn(t) ? ` <span class="done-tag">✅ 已完成</span>` : ""}</b><small>${esc(t.author)}・${t.grade_min}～${t.grade_max} 年級・${t.units} ${lang === "en" ? "個單字" : "字"}</small></button>`).join("")
    : `<p class="muted">老師還沒有放文章喔</p>`;
  if (list._html !== html) { list.innerHTML = html; list._html = html; } // 內容一樣就不重畫
  $$("#text-list button").forEach((b) => (b.onclick = () => { choice.text = texts.find((t) => t.id === +b.dataset.id); renderTexts(); }));
  $("#start").disabled = !(choice.mode && choice.text);
}
$("#start").onclick = () => startPractice(choice.text, choice.mode);

// ---------- 休息提醒（連續練習 40 分鐘） ----------
const rest = { start: 0, last: 0, shown: false };
function noteActivity() {
  const now = Date.now();
  if (!rest.last || now - rest.last > 5 * 60 * 1000) { rest.start = now; rest.shown = false; }
  rest.last = now;
  if (!rest.shown && now - rest.start > 40 * 60 * 1000) {
    rest.shown = true;
    $("#rest").hidden = false;
    const p = state.user.pet;
    drawPet($("#rest-pet"), p.species, petVisualStage(p), "sleep");
    api.invoke("pet-mood", "sleep");
    api.invoke("pet-say", { text: "好累喔……我們休息一下好不好？" });
  }
}
$("#rest-ok").onclick = () => { $("#rest").hidden = true; rest.start = Date.now(); api.invoke("pet-mood", "idle"); };

// ---------- 練習 ----------
const KEY_LABEL = (code) => code === "Space" ? "空白鍵" : code.startsWith("Key") ? code.slice(3) : code.startsWith("Digit") ? code.slice(5) : ({ Comma: ",", Period: ".", Slash: "/", Semicolon: ";", Minus: "-" })[code] || code;
const HOME_KEYS = ["KeyF", "KeyJ"];
const LETTER_CODE = (ch) => /[a-z]/i.test(ch) ? `Key${ch.toUpperCase()}` : ch === " " ? "Space" : ({ ",": "Comma", ".": "Period", "?": "Slash", "!": "Digit1", ";": "Semicolon", "-": "Minus", "/": "Slash" })[ch] || /\d/.test(ch) && `Digit${ch}`;

function keyboardHTML(zhuyin) {
  return `<div class="keyboard">${T.KEYBOARD_ROWS.map((row) => `<div class="krow">${row.map((code) => {
    const sym = zhuyin ? T.KEY_TO_SYMBOL[code] : null;
    const cls = ["key", code === "Space" ? "space" : "", HOME_KEYS.includes(code) ? "home" : ""].join(" ");
    return `<div class="${cls}" data-code="${code}">${code === "Space" ? (zhuyin ? "空白鍵（一聲）" : "空白鍵") : zhuyin ? `<small>${KEY_LABEL(code)}</small>${sym || ""}` : KEY_LABEL(code)}</div>`;
  }).join("")}</div>`).join("")}</div>`;
}
function comboText(k) { return ["Ctrl", k.shift ? "Shift" : null, KEY_LABEL(k.code)].filter(Boolean).join(" ＋ "); }
function highlightKey(code, wrongCode, combo = null) {
  $$(".key").forEach((k) => { k.classList.toggle("next", k.dataset.code === code); k.classList.remove("wrong"); });
  if (wrongCode) { const k = $(`.key[data-code="${wrongCode}"]`); if (k) { k.classList.add("wrong"); setTimeout(() => k.classList.remove("wrong"), 300); } }
  const f = T.FINGER[code];
  if (combo) { $("#finger").textContent = `微軟新注音打法：按住 ${combo.shift ? "Ctrl 和 Shift" : "Ctrl"}，再用${T.FINGER_NAMES[f] ?? ""}按「${KEY_LABEL(code)}」鍵`; return; }
  const sym = current && current.mode === "zhuyin" && code !== "Space" ? `${T.KEY_TO_SYMBOL[code]}（${KEY_LABEL(code)} 鍵）` : code === "Space" ? "空白鍵" : `「${KEY_LABEL(code)}」鍵`;
  $("#finger").textContent = code ? `用${T.FINGER_NAMES[f] ?? ""}按 ${sym}` : "";
}

function startPractice(text, mode) {
  const lang = text.language;
  current = {
    text, mode, lang, started: new Date(), startMs: Date.now(), tracker: new T.MinuteTracker(lang, mode),
    correct: 0, wrong: 0, keys: 0, mistakes: [], pasteBlocked: 0, lastCorrect: 0, lastLetters: 0, finished: false,
  };
  $("#p-title").textContent = `${text.title}（${MODES[lang].find((m) => m.id === mode).name}）`;
  $("#p-warn").hidden = true;
  const p = state.user && state.user.pet;
  $("#p-xp-label").textContent = p && p.stage === "egg" ? "🥚 孵蛋" : "🥣 飼料";
  $("#s-practice").classList.remove(...BACKGROUNDS.map((b) => `bg-${b.id}`));
  if (practiceBg() !== "none") $("#s-practice").classList.add(`bg-${practiceBg()}`);
  const body = $("#p-body");
  if (mode === "zhuyin") setupZhuyin(body);
  else if (mode === "letter") setupLetter(body);
  else setupText(body);
  updateCounters();
  clearInterval(current.clock);
  current.clock = setInterval(() => {
    const s = Math.floor((Date.now() - current.startMs) / 1000);
    $("#p-time").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }, 500);
  show("practice");
  fitPractice();
  api.invoke("pet-say", { text: "加油！我在旁邊幫你打氣！", mood: "happy" });
}

// 文章太長時，文章框只顯示幾行、可以捲動：打到哪裡就自動捲到哪裡
function keepCurVisible() {
  const t = $("#target"), c = t && t.querySelector(".cur");
  if (!c || t.scrollHeight <= t.clientHeight) return;
  const top = c.offsetTop, pad = 40; // .target 是 position: relative，offsetTop 就是在框裡的位置
  if (top - pad < t.scrollTop) t.scrollTop = Math.max(0, top - pad);
  else if (top + c.offsetHeight + pad > t.scrollTop + t.clientHeight) t.scrollTop = top + c.offsetHeight + pad - t.clientHeight;
}
// 練習畫面比視窗高（螢幕比較小、有工作列、Windows 顯示比例 125%）時，整個縮小到放得下，鍵盤才不會被切掉
function fitPractice() {
  const body = $("#p-body");
  if (!body || !$("#s-practice").classList.contains("active")) return;
  body.style.zoom = 1;
  window.scrollTo(0, 0); // 從首頁捲下來進入練習時，先捲回最上面再量
  const avail = window.innerHeight - body.getBoundingClientRect().top;
  const need = body.scrollHeight;
  body.style.zoom = need > avail ? Math.max(0.5, (avail - 4) / need).toFixed(3) : 1;
  keepCurVisible();
}
window.addEventListener("resize", fitPractice);

function updateCounters() {
  const p = state.user && state.user.pet;
  if (p && p.stage === "egg" && current.lastLive !== current.correct) {
    current.lastLive = current.correct;
    api.invoke("pet-live", T.xpFor(current.mode, current.correct));
  }
  $("#p-correct").textContent = current.correct;
  $("#p-wrong").textContent = current.wrong;
  $("#p-left").textContent = Math.max(0, current.units - current.correct - current.wrong);
  // 每打對一個字，經驗值就馬上增加（整篇打完還有額外獎勵）
  const xp = T.xpFor(current.mode, current.correct);
  const el = $("#p-xp");
  if (el.textContent !== `+${xp}`) {
    el.textContent = `+${xp}`;
    el.parentElement.classList.remove("bump"); void el.offsetWidth; el.parentElement.classList.add("bump");
  }
}
function warn(msg) {
  if (!msg) return;
  const w = $("#p-warn"); w.textContent = `⚠️ ${msg}這一分鐘不會算經驗值，要自己認真打喔！`; w.hidden = false;
  clearTimeout(warn._t); warn._t = setTimeout(() => (w.hidden = true), 6000);
}
function info(msg) {
  const w = $("#p-warn"); w.textContent = msg; w.hidden = false;
  clearTimeout(warn._t); warn._t = setTimeout(() => (w.hidden = true), 4000);
}

// 注音輸入模式
function setupZhuyin(body) {
  const d = new T.ZhuyinDrill(current.text.content, current.text.zhuyin);
  current.drill = d; current.units = d.units;
  body.innerHTML = `<div class="target zy-mode" id="target">${[...current.text.content].map((ch, i) => `<span class="ch" data-i="${i}">${esc(ch)}${T.isCJK(ch) && current.text.zhuyin[i] ? `<span class="zy">${esc(current.text.zhuyin[i])}</span>` : ""}</span>`).join("")}</div>
    <div class="drill"><div class="big-char" id="big-char"></div><div class="keys-need" id="keys-need"></div></div>
    <div class="finger" id="finger"></div>${keyboardHTML(true)}`;
  drawZhuyin();
}
function drawZhuyin(wrongCode) {
  const d = current.drill;
  $$("#target .ch").forEach((el) => {
    const i = +el.dataset.i; const r = d.results[i];
    el.className = "ch" + (r === true ? " ok" : r === false ? " bad" : "") + (!d.done && d.current.idx === i ? " cur" : "");
  });
  keepCurVisible();
  if (d.done) return;
  const it = d.current;
  $("#big-char").textContent = it.char;
  $("#keys-need").innerHTML = it.punct
    ? `<span class="next" style="width:auto;padding:0 12px;font-size:22px">${esc(comboText(it.keys[0]))}</span>`
    : it.keys.map((k, i) => `<span class="${i < d.keyPos ? "done" : i === d.keyPos ? "next" : ""}">${k.symbol === " " ? "␣" : esc(k.symbol)}</span>`).join("");
  highlightKey(d.expected.code, wrongCode, d.expected.ctrl ? d.expected : null);
}

// 字母輸入模式
function setupLetter(body) {
  const d = new T.LetterDrill(current.text.content);
  current.drill = d; current.units = d.units;
  // 每個單字（連同後面的空白）包成一組，換行只會發生在單字之間，不會把 music 切成 mus／ic
  const groups = [];
  d.chars.forEach((ch, i) => {
    if (!groups.length || d.wordOf[i] !== d.wordOf[i - 1]) groups.push([]);
    groups[groups.length - 1].push(`<span class="ch" data-i="${i}">${ch === " " ? "&nbsp;" : esc(ch)}</span>`);
  });
  body.innerHTML = `<div class="target en letters" id="target">${groups.map((g) => `<span class="w">${g.join("")}</span>`).join("")}</div>
    <div class="finger" id="finger"></div>${keyboardHTML(false)}`;
  current.letterBad = new Set();
  drawLetter();
}
function drawLetter(wrongCode) {
  const d = current.drill;
  $$("#target .ch").forEach((el) => {
    const i = +el.dataset.i;
    el.className = "ch" + (i < d.pos ? (current.letterBad.has(i) ? " bad" : " ok") : "") + (i === d.pos ? " cur" : "");
  });
  keepCurVisible();
  if (!d.done) highlightKey(LETTER_CODE(d.expected), wrongCode);
}

document.addEventListener("keydown", (e) => {
  if (!current || current.finished || !$("#s-practice").classList.contains("active")) return;
  if (current.mode === "text") return; // 文字模式交給輸入框
  if (e.altKey || e.metaKey) return;
  if (e.ctrlKey && current.mode !== "zhuyin") return; // 注音模式的標點要按 Ctrl（微軟新注音打法）
  if (e.key === "Process") { info("目前是中文輸入法，請按 Shift 切換成英文（或關掉輸入法）再按"); e.preventDefault(); return; }
  const d = current.drill;
  let r;
  if (current.mode === "zhuyin") {
    if (e.code === "Space" || T.KEY_TO_SYMBOL[e.code]) e.preventDefault();
    r = d.press(e.code, { shift: e.shiftKey, ctrl: e.ctrlKey });
  } else {
    if (e.key.length !== 1) return;
    e.preventDefault();
    const pos = d.pos;
    r = d.press(e.key);
    if (!r.ignored && !r.ok) current.letterBad.add(pos);
  }
  if (r.ignored) return;
  noteActivity();
  const before = current.correct;
  current.correct = d.correct; current.wrong = d.wrong; current.keys = d.totalKeys; current.mistakes = d.mistakes;
  warn(current.tracker.add({ keys: 1, correct: current.correct - before, letters: r.ok && current.mode === "letter" && e.key !== " " ? 1 : 0 }));
  const wrongCode = r.ok ? null : e.code;
  current.mode === "zhuyin" ? drawZhuyin(wrongCode) : drawLetter(wrongCode);
  updateCounters();
  if (d.done) { current.completed = true; finishPractice(); }
});

// 文字輸入模式（中文用微軟注音、英文直接打）
function setupText(body) {
  const zh = current.lang === "zh";
  const t = current.text;
  current.units = t.units;
  body.innerHTML = `<div class="target ${zh ? "" : "en"}" id="target">${zh
    ? [...t.content].map((ch, i) => `<span class="ch" data-i="${i}">${esc(ch)}</span>`).join("")
    : t.content.replace(/\s+/g, " ").trim().split(" ").map((w, i) => `<span class="word" data-i="${i}">${esc(w)}</span>`).join("")}</div>
    <textarea class="typing-box" id="typing" spellcheck="false" autocomplete="off" placeholder="${zh ? "請切換到「微軟注音」中文輸入，在這裡打字。標點符號要用全形（，。）" : "Type here. 請切換成英文輸入，在這裡打字。"}"></textarea>
    <p class="muted">打完最後一個字會自動結束，也可以按上面的「結束練習」。</p>`;
  const box = $("#typing");
  let composing = false;
  // 防止貼上、拖曳、右鍵
  const block = (e) => { e.preventDefault(); current.pasteBlocked++; info("✋ 不可以貼上喔，要自己打字！"); };
  box.addEventListener("paste", block);
  box.addEventListener("drop", block);
  box.addEventListener("contextmenu", (e) => e.preventDefault());
  box.addEventListener("beforeinput", (e) => {
    if (["insertFromPaste", "insertFromDrop", "insertFromYank", "insertReplacementText"].includes(e.inputType)) block(e);
    else if (e.inputType === "insertText" && e.data && e.data.length > 8) block(e); // 一次冒出一大串字
  });
  box.addEventListener("keydown", () => { current.keys++; noteActivity(); });
  box.addEventListener("compositionstart", () => (composing = true));
  box.addEventListener("compositionend", () => { composing = false; evaluate(); });
  box.addEventListener("input", (e) => { if (!composing && !e.isComposing) evaluate(); });
  setTimeout(() => box.focus(), 100);

  function evaluate() {
    if (current.finished) return;
    const r = zh ? T.compareChinese(t.content, box.value) : T.compareEnglish(t.content, box.value);
    current.correct = r.correct; current.wrong = r.wrong; current.mistakes = r.mistakes;
    const dc = Math.max(0, r.correct - current.lastCorrect);
    const letters = zh ? 0 : Math.max(0, r.letters - current.lastLetters);
    current.lastCorrect = r.correct; current.lastLetters = zh ? 0 : r.letters;
    warn(current.tracker.add({ correct: dc, letters }));
    const els = $$("#target > span");
    r.marks.forEach((m, i) => { if (els[i]) els[i].className = (zh ? "ch" : "word") + (m === true ? " ok" : m === false ? " bad" : ""); });
    const next = r.marks.indexOf(null);
    if (next >= 0 && els[next]) els[next].classList.add("cur");
    keepCurVisible();
    updateCounters();
    if (r.complete) { current.completed = true; finishPractice(); }
  }
}

$("#p-finish").onclick = () => {
  if (!current) return;
  if (current.correct + current.wrong === 0) { clearInterval(current.clock); current = null; show("home"); return; }
  finishPractice();
};

async function finishPractice() {
  if (current.finished) return;
  current.finished = true;
  clearInterval(current.clock);
  const c = current;
  const duration = (Date.now() - c.startMs) / 1000;
  const payload = {
    text_id: c.text.id, mode: c.mode, started_at: c.started.toISOString(), duration_sec: Math.round(duration),
    correct_units: c.correct, wrong_units: c.wrong, total_keys: c.keys, minutes: c.tracker.minutes,
    mistakes: c.mistakes.slice(0, 200), paste_blocked: c.pasteBlocked, completed: !!c.completed,
  };
  const before = state.user.pet;
  let res;
  try { res = await api.invoke("submit-practice", payload); }
  catch (err) { res = { error: err.message }; }
  textsStale = true; // 重新拿文章列表，才會標出剛打完的「已完成」
  showResult(c, duration, res, before);
}

function petLine(acc, res) {
  if (res.hatched_now) return "哇！我孵出來了！謝謝你！以後也要一起練習喔！";
  if (res.pet && res.pet.stage === "egg") return "蛋殼裂開了一點……再多打一些字，我就快出來了！";
  if (res.stage_up) return "你看你看！我長大了！";
  if (res.food_awarded) return `你幫我賺到 ${res.food_awarded} 顆飼料！快餵我吃吧！`;
  if (res.flagged) return "剛剛好像打得太快了……我們慢慢來，打對比較重要喔。";
  if (acc >= 95) return "好厲害！幾乎全部都打對了！";
  if (acc >= 80) return "打得很好！再練幾次會更厲害喔！";
  return "沒關係，慢慢打、看清楚，下次一定會更好！";
}

function showResult(c, duration, res, before) {
  const acc = c.correct + c.wrong ? Math.round((c.correct * 100) / (c.correct + c.wrong)) : 0;
  const pet = res.pet || before;
  drawPet($("#result-pet"), pet.species, petVisualStage(pet), "happy");
  $("#r-title").textContent = res.hatched_now ? "🐣 孵化了！" : res.stage_up ? "🎉 長大了！" : res.level_up ? "⭐ 升級了！" : "練習完成！";
  $("#r-correct").textContent = c.correct;
  $("#r-wrong").textContent = c.wrong;
  $("#r-time").textContent = `${Math.floor(duration / 60)} 分 ${Math.round(duration % 60)} 秒`;
  let xp, note = "";
  $("#r-xp-label").textContent = before.stage === "egg" ? "孵蛋＋飼料" : "得到飼料";
  $("#r-feed").hidden = !(res.pet && res.pet.hatched && res.pet.food > 0);
  $("#r-feed").textContent = `🥣 餵${pet.name}吃飼料（${(res.pet && res.pet.food) || 0} 顆）`;
  if (res.offline) { xp = `🥣+${T.xpFor(c.mode, c.correct) + (c.completed ? T.completionBonus(c.mode, c.units) : 0)}?`; note = "現在連不上學校伺服器，紀錄已經先存在這台電腦，網路恢復後會自動上傳。"; }
  else if (res.error) { xp = "—"; note = `紀錄上傳失敗：${esc(res.error)}`; }
  else {
    xp = res.egg_xp ? `🥚+${res.egg_xp}${res.food_awarded ? ` 🥣+${res.food_awarded}` : ""}` : `🥣+${res.food_awarded ?? res.xp_awarded}`;
    if (res.coins_awarded) note += `${COIN} 得到 ${res.coins_awarded} 枚金幣（現在有 ${res.coins} 枚，可以去商店買東西）。 `;
    if (res.quests_done && res.quests_done.length) note += `📜 完成限時任務：${res.quests_done.map((d) => `${esc(d.title)}（🥣+${d.reward}${d.coins ? ` ${COIN}+${d.coins}` : ""}）`).join("、")}！ `;
    if (res.bonus_xp) note += `🎁 整篇打完了！額外獎勵 +${res.bonus_xp}（已經算在裡面）。`;
    else if (c.mode === "zhuyin") note += "每打對一個字或標點就有 1 顆飼料，整篇打完還有額外獎勵喔！";
    else if (c.mode === "letter") note += "每打對一個單字就有 1 顆飼料，整篇打完還有額外獎勵喔！";
    if (res.food_awarded) note += " 飼料要餵給寵物吃，才會變成經驗值喔！（按下面的按鈕，或在桌面寵物上按右鍵）";
    const speed = (res.flag_reasons || []).filter((r) => r.includes("分鐘"));
    if (speed.length) note += ` ⚠️ ${esc(speed.join("；"))}，那幾分鐘不算經驗值。`;
    if (c.pasteBlocked) note += ` ✋ 有 ${c.pasteBlocked} 次貼上被擋下來了，要自己打字喔。`;
  }
  $("#r-xp").textContent = xp;
  $("#r-coins").textContent = res.offline ? `+${c.correct}?` : res.error ? "—" : `+${res.coins_awarded || 0}`;
  $("#r-note").innerHTML = note; // note 裡有金幣小圖示；伺服器來的文字都 esc 過
  const line = res.offline || res.error ? "我先幫你記下來了！" : petLine(acc, res);
  $("#r-line").textContent = `${pet.name}：「${line}」`;
  api.invoke("pet-say", { text: line, mood: "happy" });
  show("result");
}
// 餵飼料：交給桌面上的寵物去吃（會有吃東西的動畫，吃完才加經驗值）
const feedPet = (amount) => api.invoke("pet-act", { a: "eat", arg: amount });
$("#feed-10").onclick = () => feedPet(10);
$("#feed-all").onclick = () => feedPet(null);
$("#r-feed").onclick = () => { feedPet(null); $("#r-feed").hidden = true; };
$("#r-home").onclick = () => { current = null; renderHome(); show("home"); };
$("#r-again").onclick = () => startPractice(current.text, current.mode);

// 練習視窗停用右鍵選單
document.addEventListener("contextmenu", (e) => e.preventDefault());

// 版本號：右下角顯示學生端和伺服器的版本，兩邊不一樣時用紅字提醒
async function showVersion() {
  const el = $("#version");
  const mine = await api.invoke("app-version");
  let server = "?";
  try { server = (await api.invoke("test-server")).version; } catch { /* 連不上 */ }
  el.textContent = `學生端 v${mine}｜伺服器 v${server}`;
  // 只比前兩碼（例如 0.2）：最後一碼不同只是小修正，兩邊可以一起用
  const minor = (v) => v.split(".").slice(0, 2).join(".");
  const differ = server !== "?" && minor(server) !== minor(mine);
  el.classList.toggle("warn", differ);
  el.title = differ ? "學生端和伺服器版本不一樣，請老師更新" : "";
}

(async () => { state = await api.invoke("get-state"); updatePending(); route(); showVersion(); })();
