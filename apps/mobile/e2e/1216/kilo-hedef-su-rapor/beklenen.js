// QA 1216 kilo-hedef-su-rapor: the expected targets of RAPOR.md, computed by hand from the formula (the app's code is
// NOT imported, so a bug there cannot agree with itself). node beklenen.js
const PAL = { low: 1.4, light: 1.55, moderate: 1.75, high: 1.9 };
const K = { male: 5, female: -161, other: -78 };
const r10 = (x) => Math.round(x / 10) * 10;
// name, sex, age, cm, kg, activity, goal, deficit (lose) or kg/week (gain), floor
const ps = [
  ['P1', 'female', 30, 165, 70, 'low', 'lose', 750, 1250],
  ['P2', 'male', 35, 180, 90, 'light', 'lose', 750, 1500],
  ['P2-hizli', 'male', 35, 180, 90, 'light', 'lose', 1000, 1550],
  ['P3', 'female', 50, 160, 60, 'moderate', 'maintain', 0, 0],
  ['P4', 'male', 23, 175, 60, 'high', 'gain', 0.5, 0],
  ['P5 (65+, yavas)', 'female', 67, 158, 72, 'low', 'lose', 500, 1250],
  ['P6 (hamile -> koru)', 'female', 32, 168, 68, 'light', 'maintain', 0, 0],
  ['P7', 'other', 40, 170, 80, 'light', 'lose', 750, 1500],
];
for (const [n, sex, age, h, w, act, goal, x, floor] of ps) {
  const bmr = 10 * w + 6.25 * h - 5 * age + K[sex];
  const m = r10(bmr * PAL[act]);
  let kcal = m, wk = 0;
  if (goal === 'lose') { kcal = Math.max(floor, r10(m - x)); wk = -((m - kcal) * 7) / 7700; }
  if (goal === 'gain') { const g = Math.min(x, w * 0.01); kcal = r10(m + (g * 7700) / 7); wk = g; }
  const p = (kcal * 0.25) / 4, rest = kcal - p * 4;
  console.log(n, '| BMR', bmr, '| koruma', m, '| hedef', kcal, '| kg/hafta', wk.toFixed(2), '| P/K/Y', Math.round(p), Math.round((rest * 0.6) / 4), Math.round((rest * 0.4) / 9));
}
console.log('su P1', Math.round((70 * 33) / 50) * 50, '| kilo 69 ->', Math.round((69 * 33) / 50) * 50);
console.log('lb', (69 / 0.45359237).toFixed(1), (-1 / 0.45359237).toFixed(1), (65 / 0.45359237).toFixed(1), (4 / 0.45359237).toFixed(1));
