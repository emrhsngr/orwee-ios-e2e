/**
 * QA 1216 arama-manuel: BEKLENEN DEĞER ÜRETECİ 3 (ölçüm). "Ara" → sonuç yok → Elle ekle → etiket değerleri → "Kaydet ve
 * ekle": yazılan değerler ile günlüğe giden değerler. QA1216_OUT3 yoluna JSON.
 */
import { fireEvent, render, screen } from '@testing-library/react-native';
import { router, useLocalSearchParams } from 'expo-router';
import { writeFileSync } from 'node:fs';
import ProductNew from '../../../../src/app/product-new';
import * as repo from '../../../../src/db/repo';
import { dayKey } from '../../../../src/lib/format';
import { bootApp, until } from '../../../../__tests__/helpers';

// a real granola label (per 100 g): 450 kcal, yağ 18 g (doymuş 3), karb 60 g (şeker 20), lif 8 g, protein 10 g, tuz 0,1 g
const LABEL: Record<string, string> = { energy_kcal: '450', fat_g: '18', saturated_fat_g: '3', carbohydrate_g: '60', sugars_g: '20', fiber_g: '8', protein_g: '10', salt_g: '0,1' };
const CASES: [string, Record<string, string>][] = [
  ['Ev granolası', LABEL],
  ['Yalnız enerji', { energy_kcal: '450' }],
  ['Etiket kj ile', { energy_kj: '1883', fat_g: '18', carbohydrate_g: '60', protein_g: '10' }],
];

const out: unknown[] = [];
afterAll(() => writeFileSync(process.env.QA1216_OUT3 ?? 'qa1216-out3.json', JSON.stringify(out, null, 1)));

it.each(CASES)('%s', async (name, vals) => {
  const { db } = await bootApp('personal');
  jest.mocked(useLocalSearchParams).mockReturnValue({ log: '1', name });
  await render(<ProductNew />);
  for (const [k, v] of Object.entries(vals)) await fireEvent.changeText(screen.getByTestId(`product-${k}`), v);
  await fireEvent.press(screen.getByTestId('product-save'));
  await until(() => jest.mocked(router.replace).mock.calls.length > 0, 'saved');
  const logged = await repo.logForDay(db, dayKey(new Date()));
  out.push({ name, vals, logged: logged.map((e) => ({ name: e.name, meal: e.meal, grams: e.grams, totals: e.totals })) });
});
