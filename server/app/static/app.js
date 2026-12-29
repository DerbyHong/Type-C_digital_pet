// Type-C 教師與管理後台（不需要額外安裝，直接由伺服器提供）
const $app = document.getElementById("app");
let me = null;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, opts = {}) {
  const init = { credentials: "same-origin", ...opts, headers: { ...(opts.headers || {}) } };
  if (opts.json !== undefined) {
    init.body = JSON.stringify(opts.json);
    init.headers["Content-Type"] = "application/json";
    init.method = init.method || "POST";
  }
  const r = await fetch(path, init);
  let data = null;
  try { data = await r.json(); } catch { /* 沒有內容 */ }
  if (!r.ok) {
    if (r.status === 401 && !path.startsWith("/api/auth/login")) { me = null; renderLogin(); }
    const d = data && data.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? "填寫的資料格式不對" : "發生錯誤，請再試一次");
  }
  return data;
}

function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), 3000);
}

function sortableTable(el, columns, rows, onRow) {
  let key = null, dir = 1;
  const draw = () => {
    const sorted = key ? [...rows].sort((a, b) => {
      const x = a[key] ?? -Infinity, y = b[key] ?? -Infinity;
      return (x > y ? 1 : x < y ? -1 : 0) * dir;
    }) : rows;
    el.innerHTML = `<table><thead><tr>${columns.map((c) => `<th data-k="${c.key || ""}" class="${c.key ? "" : "nosort"}">${c.label}${key === c.key ? (dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead>
      <tbody>${sorted.map((r, i) => `<tr data-i="${rows.indexOf(r)}">${columns.map((c) => `<td>${c.render ? c.render(r) : esc(r[c.key])}</td>`).join("")}</tr>`).join("") || `<tr><td colspan="${columns.length}" class="muted">沒有資料</td></tr>`}</tbody></table>`;
    el.querySelectorAll("th[data-k]").forEach((th) => th.addEventListener("click", () => {
      if (!th.dataset.k) return;
      if (key === th.dataset.k) dir = -dir; else { key = th.dataset.k; dir = -1; }
      draw();
    }));
    if (onRow) el.querySelectorAll("tbody tr[data-i]").forEach((tr) => tr.addEventListener("click", (e) => {
      if (e.target.closest("button, input, label, a")) return;
      onRow(rows[+tr.dataset.i]);
    }));
  };
  draw();
}

// ---------- 登入 ----------
function renderLogin() {
  document.getElementById("topbar").hidden = true;
  $app.innerHTML = `<div class="card login"><h1>🐣 Type-C 教師後台</h1>
    <form id="f"><label>帳號</label><input name="username" autofocus required>
    <label>密碼</label><input name="password" type="password" required>
    <div class="error" id="err"></div><button style="width:100%">登入</button></form></div>
    <div class="card login download" id="dl" hidden><b>💻 學生端程式</b><p class="muted">裝在電腦教室每台電腦上，學生用它登入和練習。</p>
      <a id="dl-link" href="#"><button type="button" class="green" style="width:100%">⬇ 下載學生端安裝檔</button></a>
      <p class="muted" style="margin-bottom:0">安裝方法請看 <a href="https://github.com/DerbyHong/Type-C_digital_pet/blob/main/docs/電腦教室安裝說明.md" target="_blank">電腦教室安裝說明</a>。</p></div>`;
  if (health) showDownload();
  document.getElementById("f").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const r = await api("/api/auth/login", { json: Object.fromEntries(fd) });
      if (r.user.role === "student") {
        await api("/api/auth/logout", { method: "POST" });
        throw new Error("這裡是老師用的後台，學生請用桌面上的 Type-C 程式");
      }
      me = r.user;
      me.must_change_password ? renderSetup() : start();
    } catch (err) { document.getElementById("err").textContent = err.message; }
  };
}

function renderSetup() {
  $app.innerHTML = `<div class="card login"><h1>請設定新密碼</h1><p class="muted">第一次登入或密碼被重設後，要先設定自己的密碼。</p>
    <form id="f"><label>新密碼（至少 4 個字）</label><input name="p1" type="password" required minlength="4">
    <label>再輸入一次</label><input name="p2" type="password" required>
    <div class="error" id="err"></div><button style="width:100%">儲存</button></form></div>`;
  document.getElementById("f").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    if (fd.get("p1") !== fd.get("p2")) return (document.getElementById("err").textContent = "兩次輸入的密碼不一樣");
    try { me = (await api("/api/auth/setup", { json: { new_password: fd.get("p1") } })).user; start(); }
    catch (err) { document.getElementById("err").textContent = err.message; }
  };
}

function start() {
  document.getElementById("topbar").hidden = false;
  document.getElementById("who").textContent = `${me.display_name || me.username}（${me.role === "admin" ? "管理者" : "老師"}）`;
  document.querySelectorAll("[data-admin]").forEach((a) => (a.hidden = me.role !== "admin"));
  if (!location.hash || location.hash === "#/") location.hash = "#/classes"; else route();
}

document.getElementById("logout").onclick = async () => { await api("/api/auth/logout", { method: "POST" }); me = null; location.hash = ""; renderLogin(); };

// ---------- 班級總覽 ----------
async function renderClasses(selected) {
  const classes = await api("/api/staff/classes");
  if (!classes.length) { $app.innerHTML = `<div class="card">目前沒有可以查看的班級。${me.role === "admin" ? "請先到「帳號管理」匯入學生。" : "請請管理者幫你設定負責的班級。"}</div>`; return; }
  const cls = selected && classes.includes(selected) ? selected : classes[0];
  $app.innerHTML = `<h1>班級練習狀況</h1><div class="row" style="max-width:300px"><select id="cls">${classes.map((c) => `<option ${c === cls ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></div>
    <p class="muted">預設依座號排列。點欄位名稱可以排序，點一位學生可以看詳細紀錄。</p><div id="tbl" style="overflow:auto"></div>`;
  document.getElementById("cls").onchange = (e) => (location.hash = `#/classes/${encodeURIComponent(e.target.value)}`);
  const rows = await api(`/api/staff/students?class_name=${encodeURIComponent(cls)}`);
  sortableTable(document.getElementById("tbl"), [
    { key: "seat_no", label: "座號", render: (r) => r.seat_no ?? "—" },
    { key: "username", label: "學號" },
    { key: "display_name", label: "姓名" },
    { key: "level", label: "等級", render: (r) => r.level ? `Lv.${r.level} ${esc(r.species_name)}（${esc(r.stage_name)}）` : `<span class="muted">尚未領養</span>` },
    { key: "coins", label: "🪙 金幣" },
    { key: "total_correct", label: "累積正確字數" },
    { key: "accuracy", label: "準確率", render: (r) => r.accuracy == null ? "—" : `${r.accuracy}%` },
    { key: "week_minutes", label: "本週練習（分）" },
    { key: "last_practice", label: "最後練習", render: (r) => esc(r.last_practice || "—") },
    { key: "flags", label: "警示", render: (r) => r.flags ? `<span class="tag warn">${r.flags} 次</span>` : "0" },
    { label: "狀態", render: (r) => r.locked ? `<span class="tag warn">鎖定</span>` : r.id_login ? `<span class="tag ok">密碼＝學號</span>` : r.custom_password ? `<span class="tag ok">已自訂密碼</span>` : r.must_change_password ? `<span class="tag">未設定密碼</span>` : `<span class="tag ok">正常</span>` },
  ], rows, (r) => (location.hash = `#/student/${r.id}`));
}

// ---------- 等級表（跟伺服器 game.py 一樣：升到第 N 級要累積 50×N×(N−1) 點，最高 15 級，每 5 級進化） ----------
const MAX_LEVEL = 15;
const xpForLevel = (n) => 50 * n * (n - 1);
const stageOf = (n) => (n >= 11 ? "成熟期" : n >= 6 ? "成長期" : "幼年期");
const LEVELS = Array.from({ length: MAX_LEVEL }, (_, i) => ({ level: i + 1, xp: xpForLevel(i + 1), stage: stageOf(i + 1) }));
// 精簡顯示：Lv.12 6910/7800（成熟期）；蛋：蛋 12/20；滿級：Lv.15 10500（滿級）
function describeXp(xp, hatchXp = 20) {
  if (xp < hatchXp) return `蛋 ${xp}/${hatchXp}（孵化）`;
  let lv = 1;
  while (lv < MAX_LEVEL && xp >= xpForLevel(lv + 1)) lv++;
  return lv >= MAX_LEVEL ? `Lv.${lv} ${xp}（滿級）` : `Lv.${lv} ${xp}/${xpForLevel(lv + 1)}（${stageOf(lv)}）`;
}

// ---------- 學生個人頁 ----------
async function renderStudent(id) {
  const d = await api(`/api/staff/students/${id}`);
  const p = d.pet;
  const max = Math.max(1, ...d.weekly.map((w) => w.correct));
  $app.innerHTML = `<p><a href="#/classes/${encodeURIComponent(d.class_name)}">← 回到 ${esc(d.class_name)} 班</a></p>
    <h1>${d.seat_no ? `${d.seat_no} 號 ` : ""}${esc(d.display_name)}（${esc(d.username)}）</h1>
    <div class="card"><div class="stats">
      <div>寵物<b>${p ? `${esc(p.name)}・${esc(p.species_name)}` : "尚未領養"}</b></div>
      <div>等級<b>${p ? `Lv.${p.level}（${esc(p.stage_name)}）` : "—"}</b></div>
      <div>經驗值<b>${p ? p.xp : 0}</b></div>
      <div>還沒餵的飼料<b>${p ? p.food || 0 : 0}</b></div>
      <div>🪙 金幣<b>${d.coins || 0}</b></div>
      <div>練習次數<b>${d.sessions.length}</b></div>
    </div>
    ${d.owned && d.owned.length ? `<p class="muted" style="margin:12px 0 0">🛒 在商店買過：${d.owned.map(esc).join("、")}</p>` : ""}
    <div class="row" style="margin-top:16px">
      <div class="muted">${d.locked ? "⚠️ 提示問題答錯太多次，帳號已鎖定。" : ""}${d.must_change_password ? "這位學生下次登入時要設定新密碼。" : ""}${d.needs_hint ? "這位學生下次登入時要補設提示問題（密碼不變）。" : ""}${d.id_login ? "這位學生還在用學號當密碼，不用重設。" : ""}${d.custom_password ? "這位學生自己改過密碼。忘記的話，按「重設密碼」就會改回學號。" : ""}</div>
      ${d.locked ? `<button class="green" id="unlock">解除鎖定</button>` : ""}
      ${d.id_login ? `<div style="flex:none"><span class="tag ok">密碼＝學號</span></div>` : `<button class="gray" id="reset">重設密碼</button>`}
    </div></div>
    <h2>最近 5 次登入</h2><div class="card">${d.logins.length ? `<table class="logins"><thead><tr><th class="nosort">時間</th><th class="nosort">電腦 IP</th><th class="nosort">電腦名稱</th></tr></thead><tbody>${d.logins.map((l) => `<tr><td>${esc(l.at)}</td><td>${esc(l.ip || "查不到")}</td><td>${esc(l.computer || "—")}</td></tr>`).join("")}</tbody></table>` : `<span class="muted">還沒有紀錄（從 v0.7.3 開始記錄）</span>`}</div>
    ${me.role === "admin" ? `<div class="card devtools"><h2 style="margin-top:0">🛠 測試工具（只有管理者看得到）</h2>
      <p class="muted">測試用：直接改這位學生的寵物。學生端打開練習視窗或重新登入就會看到變化。</p>
      ${p ? `<div class="row">
        <div><label>直接設定等級</label><select id="t-level">${Array.from({ length: 16 }, (_, i) => `<option value="${i}" ${p.hatched && p.level === i ? "selected" : ""}>${i === 0 ? "變回蛋" : `Lv.${i}`}</option>`).join("")}</select></div>
        <button id="t-setlv">設定等級</button>
        <div><label>直接設定經驗值</label><input id="t-xp" type="number" min="0" value="${p.xp}"><div class="muted small" id="t-xp-preview"></div></div>
        <button id="t-setxp">設定經驗值</button>
        <div><label>給飼料（顆，可填負數）</label><input id="t-food" type="number" value="100"></div>
        <button id="t-addfood">給飼料</button>
      </div>` : `<p>這位學生目前沒有寵物，學生端打開程式會重新選寵物。</p>`}
      ${p ? `<div class="xpinfo"><b>目前：</b>${p.hatched ? describeXp(p.xp, 0) : describeXp(p.xp, p.hatch_xp)}・飼料 ${p.food || 0} 顆</div>
        <details class="xptable"><summary>各等級需要的經驗值</summary><table><thead><tr><th>等級</th><th>累積經驗值</th><th>階段</th><th>約打幾個字（文字模式）</th></tr></thead><tbody>
        ${LEVELS.map((l) => `<tr class="${p.hatched && p.level === l.level ? "cur" : ""}"><td>Lv.${l.level}</td><td>${l.xp}</td><td>${l.stage}</td><td>${Math.ceil(l.xp / 2)}</td></tr>`).join("")}
        </tbody></table><p class="muted small">蛋：${p.hatch_xp} 點孵化。注音模式、字母模式每個字 1 點，整篇打完再加總字數的一半。</p></details>` : ""}
      <div class="row" style="margin-top:12px">
        <div><label>給金幣（枚，可填負數）</label><input id="t-coins" type="number" value="500"></div>
        <button id="t-addcoins">給金幣</button>
        <span class="muted">目前 ${d.coins || 0} 枚。寵物 2000 枚，背景 300 枚；節慶商品 12 月到 2 月特價。</span>
      </div>
      <div class="row" style="margin-top:12px">
        <button class="gray" id="t-addquest">新增一個限時任務（不用等一天）</button>
        <button class="gray" id="t-clearquest">清除所有限時任務紀錄</button>
        <button class="red" id="t-delpet">刪除寵物（連寵物相簿）</button>
      </div>
    </div>` : ""}
    <h2>最近 8 週正確字數</h2><div class="card"><div class="bars">${d.weekly.map((w) => `<div><small>${w.correct}</small><span style="height:${Math.round((w.correct / max) * 100)}px"></span>${w.week}</div>`).join("")}</div></div>
    <h2>常打錯的字或按鍵</h2><div class="card">${d.common_mistakes.length ? d.common_mistakes.map((m) => `<span class="tag" style="font-size:16px;margin:3px">${esc(m.item)} × ${m.count}</span>`).join("") : `<span class="muted">還沒有紀錄</span>`}</div>
    <h2>練習紀錄</h2><div id="tbl" style="overflow:auto"></div>`;
  sortableTable(document.getElementById("tbl"), [
    { key: "started_at", label: "日期" }, { key: "language", label: "語言" }, { key: "mode", label: "模式" },
    { key: "title", label: "文章" }, { key: "correct", label: "正確" }, { key: "wrong", label: "錯誤" },
    { key: "duration_sec", label: "用時", render: (r) => `${Math.floor(r.duration_sec / 60)} 分 ${r.duration_sec % 60} 秒` },
    { key: "xp", label: "獲得點數" },
    { label: "反作弊", render: (r) => r.flagged || r.flag_reasons.length ? `<span class="tag warn" title="${esc(r.flag_reasons.join("\n"))}">${esc(r.flag_reasons.join("；"))}</span>` : "" },
  ], d.sessions);
  const rs = document.getElementById("reset");
  if (rs) rs.onclick = async () => {
    if (!confirm(`要把 ${d.username} 的密碼重設成學號嗎？${d.custom_password ? "" : "學生登入後要重新設定密碼。"}`)) return;
    toast((await api(`/api/staff/students/${id}/reset-password`, { method: "POST" })).message); renderStudent(id);
  };
  const xpIn = document.getElementById("t-xp");
  if (xpIn && p) {
    const preview = () => { document.getElementById("t-xp-preview").textContent = "→ " + describeXp(+xpIn.value || 0, p.hatch_xp); };
    xpIn.oninput = preview; preview();
  }
  const petTest = async (json) => { await api(`/api/admin/users/${id}/pet-test`, { json }); toast("已更新寵物"); renderStudent(id); };
  const on = (elId, fn) => { const el = document.getElementById(elId); if (el) el.onclick = fn; };
  on("t-setlv", () => petTest({ level: +document.getElementById("t-level").value }));
  on("t-setxp", () => petTest({ xp: +document.getElementById("t-xp").value }));
  on("t-addfood", () => petTest({ add_food: +document.getElementById("t-food").value }));
  on("t-addcoins", async () => {
    try { const r = await api(`/api/admin/users/${id}/coins`, { json: { add: +document.getElementById("t-coins").value } }); toast(`金幣現在是 ${r.coins} 枚`); renderStudent(id); }
    catch (err) { toast(err.message); }
  });
  const questTest = async (action) => {
    try { const qs = await api(`/api/admin/users/${id}/quest-test`, { json: { action } }); toast(action === "clear" ? "已清除限時任務" : `目前有 ${qs.length} 個限時任務：${qs.map((q) => q.title).join("、")}`); }
    catch (err) { toast(err.message); }
  };
  on("t-addquest", () => questTest("add"));
  on("t-clearquest", () => questTest("clear"));
  on("t-delpet", async () => {
    if (!confirm(`確定要刪除 ${d.username} 的寵物嗎？（練習紀錄會保留）`)) return;
    await api(`/api/admin/users/${id}/pet`, { method: "DELETE" }); toast("已刪除寵物"); renderStudent(id);
  });
  const ul = document.getElementById("unlock");
  if (ul) ul.onclick = async () => { await api(`/api/staff/students/${id}/unlock`, { method: "POST" }); toast("已解除鎖定"); renderStudent(id); };
}

// ---------- 帳號管理（管理者） ----------
const ROLE = { student: "學生", teacher: "老師", admin: "管理者" };
async function renderAccounts() {
  $app.innerHTML = `<h1>帳號管理</h1>
    <div class="card"><h2 style="margin-top:0">批次匯入學生</h2>
      <p class="muted">用 Excel（.xlsx）或 CSV 檔，第一列是欄位名稱：<b>學號、姓名、班級、座號</b>（座號可以空白）。已經存在的學號會更新姓名、班級和座號（升年級時重新匯入即可）。新帳號的預設密碼就是學號。班級是 1～4 開頭（例如 301）的學生可以一直用學號當密碼，也可以自己在學生端變更；其他學生第一次登入時會設定自己的密碼。</p>
      <p class="muted">大量修改現有帳號：選要匯出的身分後按「匯出 Excel」（有勾選下方的班級，就只匯出那些班級），改好再匯入。只選「學生」就不會動到老師和管理者。</p>
      <div class="row"><a href="/api/admin/users/template" download><button type="button" class="gray">⬇ 下載 Excel 範本</button></a><select id="xrole" style="width:auto"><option value="student">學生</option><option value="teacher">老師</option><option value="admin">管理者</option><option value="all">全部身分</option></select><button type="button" class="gray" id="uexport">⬇ 匯出 Excel</button><input type="file" id="ufile" accept=".csv,.xlsx"><button id="uimport">匯入</button></div><div id="uresult" class="muted"></div></div>
    <div class="card"><h2 style="margin-top:0">新增一個帳號</h2>
      <form id="add" class="row">
        <div><label>帳號（學生用學號）</label><input name="username" required></div>
        <div><label>姓名</label><input name="display_name"></div>
        <div><label>身分</label><select name="role"><option value="student">學生</option><option value="teacher">老師</option><option value="admin">管理者</option></select></div>
        <div><label>班級（學生）</label><input name="class_name" placeholder="例如 301"></div>
        <div style="max-width:90px"><label>座號</label><input name="seat_no" type="number" min="1" max="999"></div>
        <div><label>負責班級（老師，用逗號分開）</label><input name="teacher_classes" placeholder="例如 301,302"></div>
        <button>新增</button></form><div class="error" id="adderr"></div></div>
    <h2>所有帳號</h2>
    <div class="row" style="max-width:620px"><select id="frole"><option value="">全部身分</option><option value="student">學生</option><option value="teacher">老師</option><option value="admin">管理者</option></select><input id="fq" placeholder="搜尋學號、姓名或班級"></div>
    <div class="classpick"><span class="muted">班級（可以選很多個）：</span><span id="fclasses"></span><button type="button" class="small ghost" id="fclear">全部班級</button></div>
    <div class="row bulkbar"><div id="picked" class="muted">勾選帳號後可以一次刪除</div>
      <button class="gray" id="pick-shown">勾選篩選出來的全部</button>
      <button class="red" id="bulk-del" disabled>刪除所選帳號</button></div>
    <div id="tbl" style="overflow:auto;margin-top:12px"></div>`;
  const users = await api("/api/admin/users");
  const classOf = (u) => [u.class_name, ...(u.teacher_classes || "").split(",")].map((c) => (c || "").trim()).filter(Boolean);
  const classes = [...new Set(users.flatMap(classOf))].sort((a, b) => a.localeCompare(b, "zh-Hant", { numeric: true }));
  const chosen = new Set(), picked = new Set();
  let shown = [];
  document.getElementById("fclasses").innerHTML = classes.map((c) => `<label class="chip"><input type="checkbox" data-class="${esc(c)}">${esc(c)}</label>`).join("") || `<span class="muted">（還沒有班級）</span>`;
  const syncPicked = () => {
    document.getElementById("picked").textContent = picked.size ? `已勾選 ${picked.size} 個帳號` : "勾選帳號後可以一次刪除";
    document.getElementById("bulk-del").disabled = !picked.size;
    const all = document.getElementById("pick-all");
    if (all) all.checked = shown.length > 0 && shown.every((u) => picked.has(u.id));
  };
  const draw = () => {
    const role = document.getElementById("frole").value, q = document.getElementById("fq").value.trim();
    shown = users.filter((u) => (!role || u.role === role)
      && (!chosen.size || classOf(u).some((c) => chosen.has(c)))
      && (!q || [u.username, u.display_name, u.class_name, u.teacher_classes].some((x) => (x || "").includes(q))));
    sortableTable(document.getElementById("tbl"), [
      { label: `<input type="checkbox" id="pick-all" title="全選（目前篩選出來的）">`, render: (u) => `<input type="checkbox" data-pick="${u.id}" ${picked.has(u.id) ? "checked" : ""}>` },
      { key: "username", label: "帳號" }, { key: "display_name", label: "姓名" },
      { key: "role", label: "身分", render: (u) => ROLE[u.role] },
      { key: "class_name", label: "班級" }, { key: "seat_no", label: "座號", render: (u) => u.seat_no ?? "" }, { key: "teacher_classes", label: "負責班級" },
      { label: "狀態", render: (u) => !u.active ? `<span class="tag">停用</span>` : u.locked ? `<span class="tag warn">鎖定</span>` : u.id_login ? `<span class="tag ok">密碼＝學號</span>` : u.custom_password ? `<span class="tag ok">已自訂密碼</span>` : u.must_change_password ? `<span class="tag">未設定密碼</span>` : `<span class="tag ok">正常</span>` },
      { label: "", render: (u) => `<button class="small gray" data-edit="${u.id}">編輯</button>${u.id_login ? "" : ` <button class="small" data-reset="${u.id}">重設密碼</button>`}` },
    ], shown);
    document.getElementById("tbl").querySelector("thead").insertAdjacentHTML("beforebegin", `<caption class="muted">共 ${shown.length} 個帳號</caption>`);
    syncPicked();
  };
  const tbl = document.getElementById("tbl");
  // 用事件委派：表格點欄位排序、重畫之後按鈕還是有效
  tbl.addEventListener("click", async (e) => {
    const r = e.target.closest("[data-reset]"), ed = e.target.closest("[data-edit]");
    if (r) {
      const u = users.find((x) => x.id === +r.dataset.reset);
      if (!confirm(`要把 ${u.username} 的密碼重設成帳號本身嗎？`)) return;
      await api(`/api/admin/users/${u.id}/reset-password`, { method: "POST" }); toast("已重設密碼"); renderAccounts();
    } else if (ed) editUser(users.find((x) => x.id === +ed.dataset.edit));
  });
  tbl.addEventListener("change", (e) => {
    if (e.target.id === "pick-all") shown.forEach((u) => (e.target.checked ? picked.add(u.id) : picked.delete(u.id)));
    else if (e.target.dataset.pick) { const id = +e.target.dataset.pick; if (e.target.checked) picked.add(id); else picked.delete(id); }
    tbl.querySelectorAll("[data-pick]").forEach((c) => (c.checked = picked.has(+c.dataset.pick)));
    syncPicked();
  });
  document.getElementById("fclasses").addEventListener("change", (e) => {
    const c = e.target.dataset.class; if (c == null) return;
    if (e.target.checked) chosen.add(c); else chosen.delete(c);
    draw();
  });
  document.getElementById("fclear").onclick = () => { chosen.clear(); document.querySelectorAll("[data-class]").forEach((c) => (c.checked = false)); draw(); };
  document.getElementById("pick-shown").onclick = () => { shown.forEach((u) => picked.add(u.id)); draw(); };
  document.getElementById("bulk-del").onclick = async () => {
    const list = users.filter((u) => picked.has(u.id));
    const names = list.slice(0, 10).map((u) => `${u.username} ${u.display_name || ""}`).join("\n") + (list.length > 10 ? `\n……等 ${list.length} 個` : "");
    if (!confirm(`確定要刪除這 ${list.length} 個帳號嗎？\n\n${names}\n\n他們的寵物、練習紀錄也會一起刪除，刪除後無法復原。\n（伺服器會先自動備份一份資料庫。只是畢業或轉學，也可以改用「編輯」→ 停用。）`)) return;
    try {
      const r = await api("/api/admin/users/delete-bulk", { json: { ids: [...picked] } });
      toast(`已刪除 ${r.deleted} 個帳號${r.skipped_self ? "（你自己的帳號不能刪除，已略過）" : ""}`);
      renderAccounts();
    } catch (err) { toast(err.message); }
  };
  document.getElementById("frole").onchange = draw; document.getElementById("fq").oninput = draw; draw();
  document.getElementById("uexport").onclick = () => {
    const role = document.getElementById("xrole").value;
    location.href = `/api/admin/users/export?role=${role}&classes=${encodeURIComponent([...chosen].join(","))}`;
  };
  document.getElementById("add").onsubmit = async (e) => {
    e.preventDefault();
    try { await api("/api/admin/users", { json: Object.fromEntries(new FormData(e.target)) }); toast("已新增，預設密碼是帳號本身"); renderAccounts(); }
    catch (err) { document.getElementById("adderr").textContent = err.message; }
  };
  document.getElementById("uimport").onclick = async () => {
    const f = document.getElementById("ufile").files[0];
    if (!f) return toast("請先選擇檔案");
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api("/api/admin/users/import", { method: "POST", body: fd });
      toast(`新增 ${r.created} 個、更新 ${r.updated} 個帳號`);
      await renderAccounts();
      document.getElementById("uresult").innerHTML = `新增 ${r.created} 個、更新 ${r.updated} 個。${r.errors.map(esc).join("<br>")}`;
    } catch (err) { toast(err.message); }
  };
}

function editUser(u) {
  $app.innerHTML = `<p><a href="#/accounts">← 回到帳號管理</a></p><div class="card" style="max-width:520px"><h1>編輯帳號</h1><form id="f">
    <label>帳號</label><input name="username" value="${esc(u.username)}" required>
    <label>姓名</label><input name="display_name" value="${esc(u.display_name)}">
    <label>身分</label><select name="role">${Object.entries(ROLE).map(([k, v]) => `<option value="${k}" ${k === u.role ? "selected" : ""}>${v}</option>`).join("")}</select>
    <label>班級（學生）</label><input name="class_name" value="${esc(u.class_name)}">
    <label>座號</label><input name="seat_no" type="number" min="1" max="999" value="${u.seat_no ?? ""}">
    <label>負責班級（老師，用逗號分開）</label><input name="teacher_classes" value="${esc(u.teacher_classes)}">
    <label><input type="checkbox" name="active" ${u.active ? "checked" : ""} style="width:auto"> 帳號啟用中（取消勾選＝停用，例如畢業或轉學）</label>
    <div class="error" id="err"></div><button>儲存</button></form></div>`;
  document.getElementById("f").onsubmit = async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target)); body.active = e.target.active.checked;
    try { await api(`/api/admin/users/${u.id}`, { method: "PUT", json: body }); toast("已儲存"); go("#/accounts"); }
    catch (err) { document.getElementById("err").textContent = err.message; }
  };
}

// ---------- 題庫管理（管理者） ----------
async function renderTexts() {
  const texts = await api("/api/admin/texts");
  $app.innerHTML = `<h1>題庫管理</h1>
    <div class="row" style="margin-bottom:12px"><div class="muted">只有「已上架」的文章學生才看得到。新增或匯入的文章都是「未上架」，請先預覽、確認注音後再上架。</div><button id="new">＋ 新增文章</button></div>
    <div class="card"><h2 style="margin-top:0">批次匯入文章</h2><p class="muted">Excel 或 CSV，欄位：<b>編號、順序、標題、作者、來源、授權說明、語言（中文／英文）、年級（例如 3-4）、內容</b>。新文章的編號留空白。</p>
      <p class="muted">新增文章：先下載範本，照著範例填好再上傳。<br>大量修改現有文章：按「下載所有題庫」，在 Excel 裡改好（編號不要動），再匯入就會更新原本的文章，上架狀態不變。</p>
      <div class="row"><a href="/api/admin/texts/template" download><button type="button" class="gray">⬇ 下載 Excel 範本</button></a><a href="/api/admin/texts/export" download><button type="button" class="gray">⬇ 下載所有題庫</button></a><input type="file" id="tfile" accept=".csv,.xlsx"><button id="timport">匯入</button></div><div id="tresult" class="muted"></div></div>
    <div class="row bulkbar"><div id="picked" class="muted">勾選文章後可以一次上架或下架</div>
      <button class="gray" id="pick-drafts">勾選所有未上架</button>
      <button class="green" id="bulk-pub" disabled>一鍵上架所選</button>
      <button class="gray" id="bulk-draft" disabled>一鍵下架所選</button></div>
    <div id="tbl" style="overflow:auto"></div>`;
  const picked = new Set();
  const tbl = document.getElementById("tbl");
  const syncPicked = () => {
    document.getElementById("picked").textContent = picked.size ? `已勾選 ${picked.size} 篇` : "勾選文章後可以一次上架或下架";
    document.getElementById("bulk-pub").disabled = document.getElementById("bulk-draft").disabled = !picked.size;
    tbl.querySelectorAll("[data-pick]").forEach((c) => (c.checked = picked.has(+c.dataset.pick)));
    const all = document.getElementById("pick-all");
    if (all) all.checked = picked.size > 0 && picked.size === texts.length;
  };
  sortableTable(tbl, [
    { label: `<input type="checkbox" id="pick-all" title="全選">`, render: (t) => `<input type="checkbox" data-pick="${t.id}" ${picked.has(t.id) ? "checked" : ""}>` },
    { key: "sort_order", label: "順序" }, { key: "title", label: "標題" }, { key: "author", label: "作者" },
    { key: "language", label: "語言", render: (t) => (t.language === "en" ? "英文" : "中文") },
    { key: "grade_min", label: "年級", render: (t) => `${t.grade_min}–${t.grade_max}` },
    { key: "units", label: "字數", render: (t) => `${t.units} ${t.language === "en" ? "字" : "字"}` },
    { key: "status", label: "狀態", render: (t) => (t.status === "published" ? `<span class="tag ok">已上架</span>` : `<span class="tag draft">未上架</span>`) },
    { label: "", render: (t) => t.status === "published" ? `<button class="small gray" data-st="${t.id}" data-to="draft">下架</button>` : `<button class="small green" data-st="${t.id}" data-to="published">上架</button>` },
  ], texts, (t) => (location.hash = `#/text/${t.id}`));
  // 用事件委派：表格排序重畫後按鈕和勾選框還是有作用
  tbl.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-st]");
    if (!b) return;
    await api(`/api/admin/texts/${b.dataset.st}/status`, { json: { status: b.dataset.to } });
    toast(b.dataset.to === "published" ? "已上架" : "已下架"); renderTexts();
  });
  tbl.addEventListener("change", (e) => {
    if (e.target.id === "pick-all") { picked.clear(); if (e.target.checked) texts.forEach((t) => picked.add(t.id)); }
    else if (e.target.dataset.pick) { const id = +e.target.dataset.pick; if (e.target.checked) picked.add(id); else picked.delete(id); }
    syncPicked();
  });
  document.getElementById("pick-drafts").onclick = () => { picked.clear(); texts.filter((t) => t.status !== "published").forEach((t) => picked.add(t.id)); syncPicked(); };
  const bulk = async (status) => {
    const r = await api("/api/admin/texts/status-bulk", { json: { ids: [...picked], status } });
    toast(`已${status === "published" ? "上架" : "下架"} ${r.changed} 篇`); renderTexts();
  };
  document.getElementById("bulk-pub").onclick = () => bulk("published");
  document.getElementById("bulk-draft").onclick = () => bulk("draft");
  document.getElementById("new").onclick = () => (location.hash = "#/text/new");
  document.getElementById("timport").onclick = async () => {
    const f = document.getElementById("tfile").files[0];
    if (!f) return toast("請先選擇檔案");
    const fd = new FormData(); fd.append("file", f);
    try {
      const r = await api("/api/admin/texts/import", { method: "POST", body: fd });
      toast(`新增 ${r.created} 篇（未上架）、更新 ${r.updated} 篇${r.errors.length ? "，有 " + r.errors.length + " 列有問題" : ""}`);
      await renderTexts();
      const msg = [`新增 ${r.created} 篇（未上架）、更新 ${r.updated} 篇。`];
      if (r.rezhuyin.length) msg.push(`這些文章內容有改，注音已重新標注，請打開檢查破音字：${r.rezhuyin.map(esc).join("、")}`);
      msg.push(...r.errors.map(esc));
      document.getElementById("tresult").innerHTML = msg.join("<br>");
    }
    catch (err) { toast(err.message); }
  };
}

async function renderTextEdit(id) {
  const t = id === "new" ? { title: "", author: "", source: "", license_note: "", language: "zh", grade_min: 3, grade_max: 6, content: "", zhuyin: [], status: "draft", sort_order: 0 }
    : (await api("/api/admin/texts")).find((x) => x.id === +id);
  if (!t) { $app.innerHTML = "找不到這篇文章"; return; }
  let zhuyin = t.zhuyin ? [...t.zhuyin] : [];
  let auto = [...zhuyin];
  $app.innerHTML = `<p><a href="#/texts">← 回到題庫</a></p><h1>${id === "new" ? "新增文章" : "編輯文章"} ${t.status === "published" ? `<span class="tag ok">已上架</span>` : `<span class="tag draft">未上架</span>`}</h1>
    <form id="f" class="card">
      <div class="row"><div><label>標題</label><input name="title" value="${esc(t.title)}" required></div><div><label>作者</label><input name="author" value="${esc(t.author)}"></div>
        <div><label>語言</label><select name="language"><option value="zh" ${t.language === "zh" ? "selected" : ""}>中文</option><option value="en" ${t.language === "en" ? "selected" : ""}>英文</option></select></div></div>
      <div class="row"><div><label>來源</label><input name="source" value="${esc(t.source)}"></div><div><label>授權說明</label><input name="license_note" value="${esc(t.license_note)}"></div></div>
      <div class="row"><div><label>適用年級（從）</label><input name="grade_min" type="number" min="1" max="6" value="${t.grade_min}"></div><div><label>適用年級（到）</label><input name="grade_max" type="number" min="1" max="6" value="${t.grade_max}"></div><div><label>排列順序（小的在前面）</label><input name="sort_order" type="number" value="${t.sort_order}"></div></div>
      <label>內容（中文請用全形標點，英文用半形標點）</label><textarea name="content" required>${esc(t.content)}</textarea>
      <div id="zy"></div>
      <div class="row" style="margin-top:16px"><div class="error" id="err"></div><button type="button" class="gray" id="del" ${id === "new" || t.status === "published" ? "hidden" : ""}>刪除</button><button>儲存</button>${id !== "new" ? `<button type="button" class="${t.status === "published" ? "gray" : "green"}" id="pub">${t.status === "published" ? "下架" : "儲存並上架"}</button>` : ""}</div>
    </form>`;
  const f = document.getElementById("f");
  const drawZy = () => {
    const box = document.getElementById("zy");
    if (f.language.value !== "zh") { box.innerHTML = ""; return; }
    const chars = [...f.content.value.trim().replace(/\r\n/g, "\n")];
    box.innerHTML = `<h2>注音（自動產生，破音字請直接修改；修改過的格子會變橘色）</h2><div class="zy-grid">${chars.map((c, i) => /[㐀-鿿豈-﫿]/.test(c) ? `<div class="zy-cell ${zhuyin[i] !== auto[i] ? "changed" : ""}"><div class="ch">${esc(c)}</div><input data-i="${i}" value="${esc(zhuyin[i] || "")}"></div>` : "").join("")}</div>
      <p class="muted">一聲不用標，其他聲調用 ˊ ˇ ˋ ˙。</p>`;
    box.querySelectorAll("input").forEach((inp) => (inp.oninput = () => { zhuyin[+inp.dataset.i] = inp.value.trim(); inp.parentElement.classList.toggle("changed", zhuyin[+inp.dataset.i] !== auto[+inp.dataset.i]); }));
  };
  const refreshZy = async () => {
    if (f.language.value !== "zh") return drawZy();
    const content = f.content.value.trim().replace(/\r\n/g, "\n");
    const fresh = (await api("/api/admin/zhuyin", { json: { content } })).zhuyin;
    // 內容沒變的部分保留管理者改過的注音
    const oldChars = [...(t.content || "")];
    const newChars = [...content];
    zhuyin = newChars.map((c, i) => (oldChars[i] === c && t.zhuyin && t.zhuyin[i] !== undefined ? zhuyin[i] ?? fresh[i] : fresh[i]));
    auto = fresh; drawZy();
  };
  if (id === "new" || !t.zhuyin) await refreshZy(); else {
    auto = (await api("/api/admin/zhuyin", { json: { content: t.content } })).zhuyin; drawZy();
  }
  let debounce;
  f.content.oninput = () => { clearTimeout(debounce); debounce = setTimeout(refreshZy, 500); };
  f.language.onchange = refreshZy;
  const save = async () => {
    const body = Object.fromEntries(new FormData(f));
    ["grade_min", "grade_max", "sort_order"].forEach((k) => (body[k] = +body[k]));
    body.zhuyin = body.language === "zh" ? [...body.content.trim().replace(/\r\n/g, "\n")].map((_, i) => zhuyin[i] || "") : null;
    return id === "new" ? api("/api/admin/texts", { json: body }) : api(`/api/admin/texts/${id}`, { method: "PUT", json: body });
  };
  f.onsubmit = async (e) => {
    e.preventDefault();
    try { const r = await save(); toast("已儲存"); location.hash = `#/text/${r.id}`; if (id !== "new") renderTextEdit(r.id); }
    catch (err) { document.getElementById("err").textContent = err.message; }
  };
  const pub = document.getElementById("pub");
  if (pub) pub.onclick = async () => {
    try {
      if (t.status !== "published") await save();
      await api(`/api/admin/texts/${id}/status`, { json: { status: t.status === "published" ? "draft" : "published" } });
      toast(t.status === "published" ? "已下架" : "已上架"); renderTextEdit(id);
    } catch (err) { document.getElementById("err").textContent = err.message; }
  };
  const del = document.getElementById("del");
  if (del) del.onclick = async () => { if (confirm("確定要刪除這篇文章嗎？")) { await api(`/api/admin/texts/${id}`, { method: "DELETE" }); toast("已刪除"); location.hash = "#/texts"; } };
}

// ---------- 路由 ----------
// ---------- 更新日誌 ----------
async function renderChangelog() {
  const log = await api("/api/changelog");
  if (health) localStorage.setItem("seenVersion", health.version);
  document.getElementById("newver")?.remove();
  $app.innerHTML = `<h1>更新日誌</h1><p class="muted">每一版改了什麼（新的在最上面）。標「學生端要重裝」的版本，請到各台電腦重新安裝學生端。</p>
    ${log.map((v) => `<div class="card changelog"><h2>v${esc(v.version)} <small class="muted">${esc(v.date)}</small>
      ${health && v.version === health.version ? `<span class="tag ok">目前版本</span>` : ""}
      ${v.client ? `<span class="tag warn">學生端要重裝</span>` : `<span class="tag">學生端沒有變動</span>`}</h2>
      <ul>${v.items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul></div>`).join("")}`;
}
// 伺服器換新版後，第一次打開後台時提醒看更新日誌
function newVersionNotice() {
  if (!health || document.getElementById("newver")) return;
  const seen = localStorage.getItem("seenVersion");
  if (!seen) { localStorage.setItem("seenVersion", health.version); return; } // 第一次用這台電腦就不提醒
  if (seen === health.version) return;
  const bar = document.createElement("div");
  bar.id = "newver"; bar.className = "newver";
  bar.innerHTML = `🎉 伺服器已經更新到 v${esc(health.version)}！<a href="#/changelog">看看更新了什麼</a><button class="small ghost" type="button">知道了</button>`;
  bar.querySelector("button").onclick = () => { localStorage.setItem("seenVersion", health.version); bar.remove(); };
  bar.querySelector("a").onclick = () => bar.remove();
  document.getElementById("app").before(bar);
}

async function route() {
  if (!me) return;
  newVersionNotice();
  const [, page, arg] = location.hash.split("/");
  document.querySelectorAll("header nav a").forEach((a) => a.classList.toggle("active", location.hash.startsWith(a.getAttribute("href")) || (page === "student" && a.getAttribute("href") === "#/classes") || (page === "text" && a.getAttribute("href") === "#/texts")));
  try {
    if (page === "student") await renderStudent(arg);
    else if (page === "accounts" && me.role === "admin") await renderAccounts();
    else if (page === "texts" && me.role === "admin") await renderTexts();
    else if (page === "text" && me.role === "admin") await renderTextEdit(arg);
    else if (page === "changelog") await renderChangelog();
    else await renderClasses(arg && decodeURIComponent(arg));
  } catch (err) { $app.innerHTML = `<div class="card error">${esc(err.message)}</div>`; }
}
window.addEventListener("hashchange", route);
// 換頁：網址沒變（例如在「編輯帳號」畫面時網址還是 #/accounts）也要重新畫
function go(hash) { if (location.hash === hash) route(); else location.hash = hash; }
document.addEventListener("click", (e) => {
  const a = e.target.closest && e.target.closest('a[href^="#/"]');
  if (a && a.getAttribute("href") === location.hash) { e.preventDefault(); route(); }
});

let health = null;
function showDownload() {
  const box = document.getElementById("dl");
  if (!box || !health) return;
  box.hidden = false;
  document.getElementById("dl-link").href = health.client_download_url;
  box.querySelector("button").textContent = `⬇ 下載學生端安裝檔 v${health.version}`;
}
fetch("/api/health").then((r) => r.json()).then((h) => {
  health = h;
  document.getElementById("version").innerHTML = `Type-C 伺服器 v${esc(h.version)}・<a href="${esc(h.client_download_url)}">下載學生端 v${esc(h.version)}</a>・<a href="#/changelog">更新日誌</a>`;
  showDownload();
  if (me) newVersionNotice();
}).catch(() => {});

(async () => {
  try {
    me = await api("/api/auth/me");
    if (me.role === "student") { me = null; return renderLogin(); }
    me.must_change_password ? renderSetup() : start();
  } catch { renderLogin(); }
})();
