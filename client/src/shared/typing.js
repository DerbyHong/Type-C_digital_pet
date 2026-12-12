// 練習判讀的核心邏輯（不依賴畫面，學生端畫面和自動測試共用）
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.TypeC = Object.assign(root.TypeC || {}, factory());
})(typeof self !== "undefined" ? self : this, function () {
  // 大千注音鍵盤：注音符號 → 實體按鍵（KeyboardEvent.code）
  const ZHUYIN_KEYS = {
    "ㄅ": "Digit1", "ㄆ": "KeyQ", "ㄇ": "KeyA", "ㄈ": "KeyZ",
    "ㄉ": "Digit2", "ㄊ": "KeyW", "ㄋ": "KeyS", "ㄌ": "KeyX",
    "ㄍ": "KeyE", "ㄎ": "KeyD", "ㄏ": "KeyC",
    "ㄐ": "KeyR", "ㄑ": "KeyF", "ㄒ": "KeyV",
    "ㄓ": "Digit5", "ㄔ": "KeyT", "ㄕ": "KeyG", "ㄖ": "KeyB",
    "ㄗ": "KeyY", "ㄘ": "KeyH", "ㄙ": "KeyN",
    "ㄧ": "KeyU", "ㄨ": "KeyJ", "ㄩ": "KeyM",
    "ㄚ": "Digit8", "ㄛ": "KeyI", "ㄜ": "KeyK", "ㄝ": "Comma",
    "ㄞ": "Digit9", "ㄟ": "KeyO", "ㄠ": "KeyL", "ㄡ": "Period",
    "ㄢ": "Digit0", "ㄣ": "KeyP", "ㄤ": "Semicolon", "ㄥ": "Slash", "ㄦ": "Minus",
    "ˊ": "Digit6", "ˇ": "Digit3", "ˋ": "Digit4", "˙": "Digit7", " ": "Space",
  };
  const TONE_MARKS = "ˊˇˋ˙";
  // 注音輸入模式也要練標點：照學校教的「微軟新注音」打法，按住 Ctrl 再按符號鍵（要和伺服器 ZHUYIN_PUNCT 一致）
  // ，＝Ctrl+,　。＝Ctrl+.　？＝Ctrl+Shift+/　！＝Ctrl+Shift+1　：＝Ctrl+Shift+;
  const PUNCT_KEYS = { "，": "Comma", "。": "Period", "？": "Slash", "！": "Digit1", "：": "Semicolon" };
  const PUNCT_SHIFT = { "？": true, "！": true, "：": true };
  const KEY_TO_SYMBOL = Object.fromEntries(Object.entries(ZHUYIN_KEYS).map(([s, c]) => [c, s]));

  // 畫面上的大千鍵盤（每列：按鍵代碼）
  const KEYBOARD_ROWS = [
    ["Digit1", "Digit2", "Digit3", "Digit4", "Digit5", "Digit6", "Digit7", "Digit8", "Digit9", "Digit0", "Minus"],
    ["KeyQ", "KeyW", "KeyE", "KeyR", "KeyT", "KeyY", "KeyU", "KeyI", "KeyO", "KeyP"],
    ["KeyA", "KeyS", "KeyD", "KeyF", "KeyG", "KeyH", "KeyJ", "KeyK", "KeyL", "Semicolon"],
    ["KeyZ", "KeyX", "KeyC", "KeyV", "KeyB", "KeyN", "KeyM", "Comma", "Period", "Slash"],
    ["Space"],
  ];
  // 每個鍵該用哪一根手指（左小、左無、左中、左食、右食、右中、右無、右小）
  const FINGER = {};
  [["Digit1", "KeyQ", "KeyA", "KeyZ"], ["Digit2", "KeyW", "KeyS", "KeyX"], ["Digit3", "KeyE", "KeyD", "KeyC"],
    ["Digit4", "Digit5", "KeyR", "KeyT", "KeyF", "KeyG", "KeyV", "KeyB"],
    ["Digit6", "Digit7", "KeyY", "KeyU", "KeyH", "KeyJ", "KeyN", "KeyM"],
    ["Digit8", "KeyI", "KeyK", "Comma"], ["Digit9", "KeyO", "KeyL", "Period"],
    ["Digit0", "Minus", "KeyP", "Semicolon", "Slash"]].forEach((keys, i) => keys.forEach((k) => (FINGER[k] = i)));
  FINGER.Space = 8;
  const FINGER_NAMES = ["左手小指", "左手無名指", "左手中指", "左手食指", "右手食指", "右手中指", "右手無名指", "右手小指", "大拇指"];

  /** 把一個字的注音拆成要按的鍵。一聲要按空白鍵；輕聲寫在前面（˙ㄗ）也能處理。 */
  function zhuyinToKeys(zy) {
    let s = (zy || "").trim();
    if (!s) return [];
    if (s[0] === "˙") s = s.slice(1) + "˙";
    const symbols = [...s];
    if (!TONE_MARKS.includes(symbols[symbols.length - 1])) symbols.push(" ");
    return symbols.map((sym) => ({ symbol: sym, code: ZHUYIN_KEYS[sym] })).filter((k) => k.code);
  }

  function isCJK(ch) {
    const cp = ch.codePointAt(0);
    return (cp >= 0x3400 && cp <= 0x9fff) || (cp >= 0xf900 && cp <= 0xfaff) || (cp >= 0x20000 && cp <= 0x2ffff);
  }

  /**
   * 注音輸入模式：每個字逐一按出注音和聲調。
   * 按對才會前進；一個字只要按錯過一次，就算錯字（不給經驗值）。
   */
  class ZhuyinDrill {
    constructor(content, zhuyin) {
      this.chars = [...content];
      this.items = [];
      this.chars.forEach((ch, idx) => {
        if (PUNCT_KEYS[ch]) { this.items.push({ idx, char: ch, punct: true, keys: [{ symbol: ch, code: PUNCT_KEYS[ch], ctrl: true, shift: !!PUNCT_SHIFT[ch] }] }); return; }
        const keys = zhuyinToKeys(zhuyin && zhuyin[idx]);
        if (isCJK(ch) && keys.length) this.items.push({ idx, char: ch, keys });
      });
      this.pos = 0; this.keyPos = 0; this.hadError = false;
      this.correct = 0; this.wrong = 0; this.totalKeys = 0;
      this.mistakes = []; this.results = {}; // idx → true/false
    }
    get done() { return this.pos >= this.items.length; }
    get current() { return this.items[this.pos]; }
    get expected() { return this.done ? null : this.current.keys[this.keyPos]; }
    get units() { return this.items.length; }
    /** 回傳 {ok, finishedChar, charCorrect}。mods：{ctrl, shift} 有沒有按住 Ctrl／Shift（標點要按、注音不要） */
    press(code, mods = {}) {
      if (this.done || !KEY_TO_SYMBOL[code]) return { ignored: true };
      this.totalKeys++;
      const exp = this.expected;
      if (code !== exp.code || !!mods.shift !== !!exp.shift || !!mods.ctrl !== !!exp.ctrl) {
        if (!this.hadError) this.mistakes.push(exp.symbol === " " ? "一聲（空白鍵）" : exp.symbol);
        this.hadError = true;
        return { ok: false, expected: exp, got: KEY_TO_SYMBOL[code] };
      }
      this.keyPos++;
      if (this.keyPos < this.current.keys.length) return { ok: true };
      const charCorrect = !this.hadError;
      this.results[this.current.idx] = charCorrect;
      if (charCorrect) this.correct++; else this.wrong++;
      this.pos++; this.keyPos = 0; this.hadError = false;
      return { ok: true, finishedChar: true, charCorrect };
    }
  }

  /**
   * 字母輸入模式（英文）：逐一按出每個字母、空白和標點。字母不分大小寫。
   * 一個單字裡（含後面的空白）只要按錯過，就算錯字。
   */
  class LetterDrill {
    constructor(content) {
      this.chars = [...content.replace(/\s+/g, " ").trim()];
      // 每個字元屬於第幾個單字（空白算在前一個單字）
      this.wordOf = []; let w = 0;
      for (let i = 0; i < this.chars.length; i++) { this.wordOf.push(w); if (this.chars[i] === " ") w++; }
      this.wordCount = w + 1;
      this.words = content.replace(/\s+/g, " ").trim().split(" ");
      this.pos = 0; this.wordErr = new Array(this.wordCount).fill(false);
      this.correct = 0; this.wrong = 0; this.totalKeys = 0; this.mistakes = []; this.letters = 0;
    }
    get done() { return this.pos >= this.chars.length; }
    get expected() { return this.done ? null : this.chars[this.pos]; }
    get units() { return this.wordCount; }
    press(key) {
      if (this.done || key.length !== 1) return { ignored: true };
      this.totalKeys++;
      const exp = this.expected;
      const ok = /[a-z]/i.test(exp) ? key.toLowerCase() === exp.toLowerCase() : key === exp;
      const w = this.wordOf[this.pos];
      if (!ok) {
        if (!this.wordErr[w]) this.mistakes.push(this.words[w]);
        this.wordErr[w] = true;
        return { ok: false, expected: exp };
      }
      if (exp !== " ") this.letters++;
      this.pos++;
      const finishedWord = this.done || this.wordOf[this.pos] !== w;
      if (finishedWord) { if (this.wordErr[w]) this.wrong++; else this.correct++; }
      return { ok: true, finishedWord, wordCorrect: finishedWord ? !this.wordErr[w] : undefined };
    }
  }

  /** 文字輸入模式（中文）：逐字比對，標點也要一樣（全形）。只有中文字算經驗值。 */
  function compareChinese(target, typed) {
    const t = [...target], y = [...typed];
    const marks = [];
    let correct = 0, wrong = 0; const mistakes = [];
    for (let i = 0; i < t.length; i++) {
      if (i >= y.length) { marks.push(null); continue; }
      const ok = y[i] === t[i];
      marks.push(ok);
      if (isCJK(t[i])) { if (ok) correct++; else { wrong++; mistakes.push(t[i]); } }
      else if (!ok) { wrong++; mistakes.push(t[i]); }
    }
    const extra = Math.max(0, y.length - t.length);
    return { marks, correct, wrong: wrong + extra, mistakes, complete: y.length >= t.length, typedChars: y.length };
  }

  /** 文字輸入模式（英文）：以單字比對，大小寫與標點都要一樣（半形）。 */
  function compareEnglish(target, typed) {
    const t = target.replace(/\s+/g, " ").trim().split(" ");
    const endsWithSpace = /\s$/.test(typed);
    const y = typed.replace(/\s+/g, " ").trim().split(" ").filter(Boolean);
    const marks = []; let correct = 0, wrong = 0; const mistakes = [];
    for (let i = 0; i < t.length; i++) {
      if (i >= y.length) { marks.push(null); continue; }
      // 正在打的最後一個字還沒打完，先不判錯
      const inProgress = i === y.length - 1 && !endsWithSpace && i < t.length - 1 && t[i].startsWith(y[i]) && y[i] !== t[i];
      if (inProgress) { marks.push(null); continue; }
      const ok = y[i] === t[i];
      marks.push(ok);
      if (ok) correct++; else { wrong++; mistakes.push(t[i]); }
    }
    const extra = Math.max(0, y.length - t.length);
    const complete = y.length > t.length || (y.length === t.length && (endsWithSpace || y[t.length - 1] === t[t.length - 1] || y[t.length - 1].length >= t[t.length - 1].length));
    return { marks, words: t, correct, wrong: wrong + extra, mistakes, complete, letters: typed.replace(/\s/g, "").length };
  }

  // 反作弊門檻（要和伺服器一致）
  const LIMITS = {
    "zh:text": { field: "correct", limit: 100, msg: "打太快了！一分鐘超過 100 個字" },
    "en:text": { field: "letters", limit: 400, msg: "打太快了！一分鐘超過 400 個字母" },
    "zh:zhuyin": { field: "keys", limit: 300, msg: "按太快了！一分鐘超過 300 個鍵" },
    "en:letter": { field: "keys", limit: 300, msg: "按太快了！一分鐘超過 300 個鍵" },
  };

  /** 以 1 分鐘為一段記錄：正確字數、字母數、按鍵數。 */
  class MinuteTracker {
    constructor(language, mode, now = Date.now()) {
      this.start = now; this.minutes = []; this.rule = LIMITS[`${language}:${mode}`];
    }
    bucket(now) {
      const i = Math.max(0, Math.floor((now - this.start) / 60000));
      while (this.minutes.length <= i) this.minutes.push({ correct: 0, letters: 0, keys: 0 });
      return this.minutes[i];
    }
    add({ correct = 0, letters = 0, keys = 0 }, now = Date.now()) {
      const b = this.bucket(now);
      b.correct += correct; b.letters += letters; b.keys += keys;
      return this.rule && b[this.rule.field] > this.rule.limit ? this.rule.msg : null;
    }
  }

  function xpFor(mode, units) { return units * (mode === "text" ? 2 : 1); }
  /** 注音／字母輸入模式整篇打完的額外獎勵（要和伺服器 completion_bonus 一致） */
  function completionBonus(mode, totalUnits) { return mode === "zhuyin" || mode === "letter" ? Math.ceil(totalUnits / 2) : 0; }

  return { PUNCT_KEYS, PUNCT_SHIFT, ZHUYIN_KEYS, KEY_TO_SYMBOL, KEYBOARD_ROWS, FINGER, FINGER_NAMES, zhuyinToKeys, isCJK, ZhuyinDrill, LetterDrill, compareChinese, compareEnglish, MinuteTracker, LIMITS, xpFor, completionBonus };
});
