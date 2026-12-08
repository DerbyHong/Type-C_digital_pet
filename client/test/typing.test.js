const test = require("node:test");
const assert = require("node:assert");
const T = require("../src/shared/typing.js");

test("注音拆鍵：一聲補空白、輕聲", () => {
  assert.deepStrictEqual(T.zhuyinToKeys("ㄍㄨㄤ").map((k) => k.code), ["KeyE", "KeyJ", "Semicolon", "Space"]);
  assert.deepStrictEqual(T.zhuyinToKeys("ㄔㄨㄤˊ").map((k) => k.code), ["KeyT", "KeyJ", "Semicolon", "Digit6"]);
  assert.deepStrictEqual(T.zhuyinToKeys("˙ㄗ").map((k) => k.code), ["KeyY", "Digit7"]);
});

test("注音輸入模式：按錯過的字算錯字，標點用微軟新注音打法（Ctrl）", () => {
  const d = new T.ZhuyinDrill("床，光「」", ["ㄔㄨㄤˊ", "", "ㄍㄨㄤ", "", ""]);
  assert.equal(d.units, 3); // 床、，、光（「」不練）
  for (const c of ["KeyT", "KeyJ", "Semicolon", "Digit6"]) d.press(c);
  assert.equal(d.correct, 1);
  assert.equal(d.press("Comma").ok, false); // 沒按 Ctrl
  assert.equal(d.press("Comma", { shift: true }).ok, false); // 舊的 Shift 打法不算
  assert.equal(d.press("Comma", { ctrl: true }).ok, true); // 微軟新注音：Ctrl+,
  assert.equal(d.press("KeyQ").ok, false);
  for (const c of ["KeyE", "KeyJ", "Semicolon", "Space"]) d.press(c);
  assert.equal(d.done, true);
  assert.deepStrictEqual([d.correct, d.wrong, d.mistakes], [1, 2, ["，", "ㄍ"]]);
  const q = new T.ZhuyinDrill("？！：。", ["", "", "", ""]);
  assert.equal(q.press("Slash", { ctrl: true }).ok, false); // 問號要 Ctrl+Shift+/
  assert.equal(q.press("Slash", { ctrl: true, shift: true }).ok, true);
  assert.equal(q.press("Digit1", { ctrl: true, shift: true }).ok, true);
  assert.equal(q.press("Semicolon", { ctrl: true, shift: true }).ok, true);
  assert.equal(q.press("Period", { ctrl: true }).ok, true);
  assert.equal(q.done, true);
  assert.equal(T.completionBonus("zhuyin", 3), 2);
  assert.equal(T.completionBonus("text", 3), 0);
});

test("字母輸入模式", () => {
  const d = new T.LetterDrill("Hi, you.");
  for (const k of "hi, ") d.press(k);
  assert.equal(d.correct, 1);
  d.press("x");
  for (const k of "you.") d.press(k);
  assert.deepStrictEqual([d.done, d.correct, d.wrong, d.units], [true, 1, 1, 2]);
});

test("中文文字輸入：半形標點算錯", () => {
  const r = T.compareChinese("床前明月光，疑", "床前名月光,疑");
  assert.deepStrictEqual([r.correct, r.wrong, r.complete], [5, 2, true]);
  assert.deepStrictEqual(r.mistakes, ["明", "，"]);
});

test("英文文字輸入：打到一半的字不判錯", () => {
  let r = T.compareEnglish("Twinkle, twinkle, little star", "Twinkle, twin");
  assert.deepStrictEqual([r.correct, r.wrong, r.complete], [1, 0, false]);
  r = T.compareEnglish("Twinkle, twinkle, little star", "Twinkle, twinkle, litle star");
  assert.deepStrictEqual([r.correct, r.wrong, r.complete], [3, 1, true]);
});

test("每分鐘反作弊", () => {
  const m = new T.MinuteTracker("zh", "text", 0);
  assert.equal(m.add({ correct: 90 }, 1000), null);
  assert.ok(m.add({ correct: 20 }, 2000));
  assert.equal(m.add({ correct: 5 }, 61000), null);
  assert.deepStrictEqual(m.minutes.map((x) => x.correct), [110, 5]);
});
