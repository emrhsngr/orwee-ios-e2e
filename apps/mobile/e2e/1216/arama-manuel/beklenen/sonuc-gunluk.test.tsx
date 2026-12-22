/**
 * QA 1216 arama-manuel: BEKLENEN DEĞER ÜRETECİ 2 (ölçüm). Arama → satıra dokun → sonuç ekranı (Result) → Günlüğe kaydet →
 * günlük kaydı. Ekranın gösterdiği kutu metinleri ve günlüğe yazılan toplamlar; QA1216_OUT2 yoluna JSON.
 */
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { useLocalSearchParams } from 'expo-router';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import FoodSearch from '../../../../src/app/food-search';
import Result from '../../../../src/app/result';
import * as repo from '../../../../src/db/repo';
import { dayKey } from '../../../../src/lib/format';
import { bootApp } from '../../../../__tests__/helpers';

const CASES: [string, string][] = [
  ['yumurta', 'food-orwee:yumurta-tavuk-tam'],
  ['yumurta', 'food-orwee:yumurta-tavuk-sari'],
  ['yumurta', 'food-orwee:yumurta-tavuk-beyaz-ak'],
  ['chicken breast', 'food-usda:2727569'],
  ['ekmek', 'food-orwee:ekmek-beyaz'],
  ['ayran', 'search-dish-ayran'],
  ['mercimek çorbası', 'search-dish-mercimek-corbasi'],
  ['simit', 'search-dish-simit'],
  ['muz', 'food-orwee:muz-ithal-cesit'],
];

const textOf = (id: string) => {
  const n = screen.queryByTestId(id);
  if (!n) return null;
  const out: string[] = [];
  const walk = (x: unknown) => {
    if (typeof x === 'string' || typeof x === 'number') out.push(String(x));
    else if (Array.isArray(x)) x.forEach(walk);
    else if (x && typeof x === 'object') { const o = x as { props?: { children?: unknown } }; walk(o.props?.children); }
  };
  walk(n.props.children);
  return out.join(' ').replace(/ /g, ' ');
};

const res: unknown[] = [];
const OUT = process.env.QA1216_OUT2 ?? 'qa1216-out2.json';
afterAll(() => writeFileSync(OUT, JSON.stringify([...(existsSync(OUT) ? JSON.parse(readFileSync(OUT, 'utf8')) as unknown[] : []), ...res], null, 1)));

it.each(CASES)('%s → %s', async (q, id) => {
  const { db } = await bootApp('personal');
  jest.mocked(useLocalSearchParams).mockReturnValue({ mode: 'log' });
  const a = await render(<FoodSearch />);
  await fireEvent.changeText(screen.getByTestId('food-search-input'), q);
  await act(async () => { await new Promise((x) => setTimeout(x, 500)); });
  await fireEvent.press(screen.getByTestId(id));
  a.unmount();
  jest.mocked(useLocalSearchParams).mockReturnValue({ from: 'search' });
  const b = await render(<Result />);
  await act(async () => { await new Promise((x) => setTimeout(x, 300)); });
  const shown = Object.fromEntries(['portion', 'tile-kcal', 'tile-protein', 'tile-carbs', 'tile-fat', 'meal-tag'].map((k) => [k, textOf(k)]));
  const comps = screen.queryAllByTestId(/^(macros-|dish-figures-|component-)/).map((n) => textOf(n.props.testID as string));
  await fireEvent.press(screen.getByTestId('save-to-log'));
  await act(async () => { await new Promise((x) => setTimeout(x, 300)); });
  b.unmount();
  const logged = await repo.logForDay(db, dayKey(new Date()));
  res.push({ q, id, shown, comps, logged: logged.map((e) => ({ name: e.name, meal: (e as unknown as { meal?: string }).meal, totals: e.totals })) });
}, 60000);

