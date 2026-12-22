/**
 * QA 1216 arama-manuel: BEKLENEN DEĞER ÜRETECİ (test değil, ölçüm). Uygulamanın kendi arama ekranını (FoodSearch) jest'te
 * açar, gerçek kelimeleri yazar, ekranın sıraladığı satırları ve her besinin 100 g / doğal porsiyon değerlerini
 * packages/core verisinden çıkarır. Çıktı: QA1216_OUT yoluna JSON.
 */
import { act, render, screen, fireEvent } from '@testing-library/react-native';
import { useLocalSearchParams } from 'expo-router';
import { compute, getFood, getDish, dishToRecipe, type Food } from '@nutri/core';
import { writeFileSync } from 'node:fs';
import FoodSearch from '../../../../src/app/food-search';
import { naturalPortion, unitOptions, householdLabel } from '../../../../src/domain/units';
import { kcalPer100 } from '../../../../src/domain/foodKcal';
import { bootApp } from '../../../../__tests__/helpers';

const QUERIES = ['mercimek çorbası', 'ayran', 'simit', 'chicken breast', 'mercimk', 'yumurta', 'ekmek', 'muz', 'qqzzxx', 'a'];

function macros(f: Food, grams: number) {
  const c = compute({ id: 'p', name: '', servings: 1, yieldGrams: null, items: [{ uid: 'f', label: f.name_tr, foodId: f.id, grams, enabled: true, origin: 'user' }] });
  const t = c.total as unknown as Record<string, number>;
  return { grams, kcal: t.energy_kcal, protein: t.protein_g, carbs: t.carbohydrate_g, fat: t.fat_g, fiber: t.fiber_g, sugars: t.sugars_g, salt: t.salt_g };
}

function idsInOrder(node: unknown, out: string[] = []): string[] {
  if (!node) return out;
  if (Array.isArray(node)) { node.forEach((n) => idsInOrder(n, out)); return out; }
  const n = node as { props?: Record<string, unknown>; children?: unknown[] };
  const id = n.props?.testID;
  if (typeof id === 'string' && /^(food-|search-dish-|search-recipe-|search-empty$|search-dishes-after$)/.test(id) && !id.startsWith('food-search') && !out.includes(id)) out.push(id);
  if (n.children) idsInOrder(n.children, out);
  return out;
}

it('arama beklenenleri', async () => {
  await bootApp('personal');
  jest.mocked(useLocalSearchParams).mockReturnValue({ mode: 'log' });
  const res: Record<string, unknown> = {};
  await render(<FoodSearch />);
  for (const q of QUERIES) {
    await fireEvent.changeText(screen.getByTestId('food-search-input'), q);
    await act(async () => { await new Promise((x) => setTimeout(x, 500)); });
    const ids = idsInOrder(screen.toJSON()).slice(0, 12);
    const rows = ids.map((id) => {
      if (id.startsWith('search-dish-')) { const d = getDish(id.slice(12)); if (!d) return { id }; const r = dishToRecipe(d, undefined, { region: 'TR', legal: false }); const k = 1 / Math.max(1, r.servings); const items = r.items.map((it) => ({ ...it, grams: Math.round(it.grams * k * 10) / 10 })); const c = compute({ ...r, servings: 1, yieldGrams: r.yieldGrams ? r.yieldGrams * k : null, items }); const t = c.total as unknown as Record<string, number>; return { id, name: d.name_tr, servings: r.servings, grams: items.reduce((a, b) => a + b.grams, 0), kcal: t.energy_kcal, protein: t.protein_g, carbs: t.carbohydrate_g, fat: t.fat_g, items: items.map((i) => [i.label, i.foodId, i.grams]) }; }
      if (!id.startsWith('food-')) return { id };
      const f = getFood(id.slice(5)); if (!f) return { id, missing: true };
      const p = naturalPortion(f.name_tr);
      return {
        id, name_tr: f.name_tr, name_en: f.name_en, source: (f as unknown as { source?: string }).source,
        per100kcal: kcalPer100(f), per100: macros(f, 100),
        portion: p ? { unit: p.unit, g: p.gramsPerUnit, m: macros(f, p.gramsPerUnit) } : null,
        units: unitOptions(householdLabel(f.name_tr)).map((o) => [o.unit, o.gramsPerUnit, o.generic]),
      };
    });
    const texts = screen.queryAllByText(/./).slice(0, 40).map((t) => (t.props as { children?: unknown }).children).filter((c) => typeof c === 'string');
    res[q] = { rows, texts };

  }
  writeFileSync(process.env.QA1216_OUT ?? 'qa1216-out.json', JSON.stringify(res, null, 1));
}, 120000);




