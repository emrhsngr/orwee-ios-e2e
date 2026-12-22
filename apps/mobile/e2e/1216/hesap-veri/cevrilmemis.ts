/**
 * QA 1216 hesap-veri HV11 (static half): strings of the main dictionary (src/i18n strings(lang)) that a language
 * shows exactly as English or Turkish — a candidate "not translated" text. Words that are the same in every language
 * (Orwee, kcal, OK, numbers, e-mail placeholders) are left out. Only the account, settings, home and payment parts.
 *   npx tsx apps/mobile/e2e/1216/hesap-veri/cevrilmemis.ts > docs/qa/1216/hesap-veri/cevrilmemis.txt
 */
import { LANGS } from '../../../src/i18n/languages';
// the locale files themselves (src/i18n/index pulls in Expo's runtime, which needs a phone)
const strings = (lang: string): unknown => {
  const m = require(`../../../src/i18n/locales/${lang}.ts`) as Record<string, unknown>;
  return m[lang.replace('-', '')] ?? m[lang] ?? Object.values(m)[0];
};

const PARTS = ['account', 'settings', 'home', 'offer', 'paywall', 'transfer', 'backup', 'privacySettings', 'water', 'weight', 'fasting', 'tabs'];
type Flat = Record<string, string>;
function flat(o: unknown, p = '', out: Flat = {}): Flat {
  if (typeof o === 'string') out[p] = o;
  else if (typeof o === 'function') {
    try {
      const v = (o as (...a: unknown[]) => unknown)('X', 'Y', 'Z');
      if (typeof v === 'string') out[p + '()'] = v;
    } catch { /* not a plain template */ }
  } else if (Array.isArray(o)) o.forEach((v, i) => flat(v, `${p}[${i}]`, out));
  else if (o && typeof o === 'object') for (const [k, v] of Object.entries(o)) flat(v, p ? `${p}.${k}` : k, out);
  return out;
}
const pick = (f: Flat) => Object.fromEntries(Object.entries(f).filter(([k]) => PARTS.includes(k.split(/[.[(]/)[0]!)));
const en = pick(flat(strings('en')));
const tr = pick(flat(strings('tr')));
const SAME_EVERYWHERE = /^(Orwee|kcal|kg|lb|ml|g|OK|E-?mail|Google|Apple|App Store|Google Play|X|Y|Z|[\d\s.,:%/$₺+\-–—()]*)$/i;
let total = 0;
for (const lang of LANGS) {
  if (lang === 'en' || lang === 'tr') continue;
  const f = pick(flat(strings(lang)));
  const hits: string[] = [];
  for (const [k, v] of Object.entries(f)) {
    if (v.length < 4 || SAME_EVERYWHERE.test(v.trim()) || !/[A-Za-zÇĞİÖŞÜçğıöşü]{3}/.test(v)) continue;
    if (v === en[k]) hits.push(`  ${k} = EN "${v.slice(0, 90)}"`);
    else if (v === tr[k]) hits.push(`  ${k} = TR "${v.slice(0, 90)}"`);
  }
  total += hits.length;
  console.log(`${lang}: ${hits.length}`);
  for (const h of hits) console.log(h);
}
console.log(`TOPLAM ${total}`);
