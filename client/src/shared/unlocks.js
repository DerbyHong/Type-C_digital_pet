// 等級解鎖清單（學生端畫面、寵物選單共用）。伺服器另外把關「取名」(Lv2) 和「領養第二隻寵物」(Lv15)。
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.TypeC = Object.assign(root.TypeC || {}, factory());
})(typeof self !== "undefined" ? self : this, function () {
  const UNLOCKS = [
    { level: 1, id: "basic", name: "摸摸、餵飼料、哄睡", desc: "孵化後就可以跟寵物互動囉！" },
    { level: 2, id: "rename", name: "幫寵物取名字", desc: "在首頁按寵物名字旁邊的 ✏️。" },
    { level: 3, id: "talk", name: "新台詞", desc: "寵物會叫你的名字、幫你加油。" },
    { level: 4, id: "spin", name: "動作：轉圈圈", desc: "在寵物身上按右鍵選「轉圈圈」。" },
    { level: 5, id: "cookie", name: "點心：小餅乾", desc: "右鍵「點心」→ 小餅乾。" },
    { level: 5, id: "color", name: "換毛色", desc: "在首頁按「✨ 外觀」挑顏色，或右鍵「換毛色」。" },
    { level: 6, id: "teen", name: "進化：成長期", desc: "寵物長大了！" },
    { level: 7, id: "hat", name: "配件：帽子", desc: "右鍵「配件」→ 帽子。" },
    { level: 8, id: "bg-grass", name: "練習背景：草原", desc: "在首頁按「✨ 外觀」選擇（解鎖後換別隻寵物也能用）。" },
    { level: 9, id: "dance", name: "動作：跳舞", desc: "右鍵選「跳舞」。" },
    { level: 10, id: "cake", name: "點心：蛋糕", desc: "右鍵「點心」→ 蛋糕。" },
    { level: 11, id: "adult", name: "進化：成熟期", desc: "寵物長成大人了！" },
    { level: 12, id: "scarf", name: "配件：圍巾", desc: "右鍵「配件」→ 圍巾。" },
    { level: 13, id: "bg-stars", name: "練習背景：星空", desc: "在首頁按「✨ 外觀」選擇（解鎖後換別隻寵物也能用）。" },
    { level: 14, id: "ball", name: "互動：玩球", desc: "右鍵選「玩球」。" },
    { level: 15, id: "adopt", name: "領養第二隻寵物", desc: "在首頁的「📖 相簿」按「領養新寵物」。" },
  ];
  const LEVEL_OF = Object.fromEntries(UNLOCKS.map((u) => [u.id, u.level]));

  /** 寵物有沒有解鎖某個功能（蛋還沒孵化什麼都沒有）。 */
  function unlocked(pet, id) {
    return !!(pet && pet.hatched && pet.level >= (LEVEL_OF[id] || 99));
  }
  /** 升級時新解鎖了哪些（from 級升到 to 級）。 */
  function newUnlocks(from, to) {
    return UNLOCKS.filter((u) => u.level > from && u.level <= to);
  }
  function nextUnlock(pet) {
    if (!pet || !pet.hatched) return UNLOCKS[0];
    return UNLOCKS.find((u) => u.level > pet.level) || null;
  }
  // 節慶寵物身上本來就畫了裝飾（鈴鐺、項圈、角），不戴帽子和圍巾
  const NO_ACCESSORIES = ["nian", "reindeer"];
  const wearsAccessories = (species) => !NO_ACCESSORIES.includes(species);
  return { UNLOCKS, wearsAccessories, unlocked, newUnlocks, nextUnlock };
});
