import { expect, test } from '@playwright/test';

test('filters losses and previews prices for selected products', async ({page, request}) => {
  test.skip(process.env.TRENDSCOUT_E2E_DISPOSABLE_DB !== '1', 'Requires a disposable test database.');
  const seed = await request.post('http://127.0.0.1:8001/api/v1/samples/load', {data: {confirm_mix: true}});
  expect(seed.ok()).toBeTruthy();
  await request.patch('http://127.0.0.1:8001/api/v1/settings', {data: {language: 'tr'}});
  const base = process.env.TRENDSCOUT_E2E_URL || 'http://127.0.0.1:5174';
  await page.goto(`${base}/profitability`);
  await expect(page.getByRole('heading', {name: 'Zarardaki ürünler'})).toBeVisible();
  await expect(page.getByRole('heading', {name: 'Kârlılık Analizi'})).toBeVisible();
  await page.goto(`${base}/products`);
  await page.getByLabel('Ara', {exact: true}).fill('SYN00005');
  await page.getByRole('combobox', {name: 'Kârlılık'}).selectOption('LOSS');
  await expect(page.getByRole('cell', {name: 'SYN00005', exact: true})).toBeVisible();
  await page.getByLabel('Görünür ürünleri seç').check();
  await page.getByRole('button', {name: 'Toplu fiyat önizlemesi'}).click();
  await page.getByLabel('Hedef marj (%)').fill('30');
  await page.getByRole('button', {name: 'Önerileri hesapla'}).click();
  await expect(page.getByRole('columnheader', {name: 'Önerilen fiyat'})).toBeVisible();
  await page.getByRole('button', {name: 'Seçimi temizle'}).click();
  await expect(page.getByRole('button', {name: 'Toplu fiyat önizlemesi'})).toBeDisabled();
});
