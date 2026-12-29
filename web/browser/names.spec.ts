// C31: the names of a show. The server has tests of its own in web/tests.

import type { Page } from '@playwright/test';
import { namesIn } from '../src/lib/names';
import { fits, open, readable } from './helpers';
import { expect, test } from './library';

const SHOW = /The Lanterns of Sable Harbor/;
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const row = (page: Page, name: string) => page.getByRole('listitem').filter({ has: page.locator('strong', { hasText: name }) });
const choose = async (page: Page) => {
	await open(page, '/names');
	const select = page.getByRole('combobox', { name: 'Show' });
	await select.selectOption((await select.locator('option', { hasText: SHOW }).textContent())!);
	await expect(page.getByRole('heading', { name: SHOW })).toBeVisible();
};

test('a list that was copied from a wiki becomes names', () => {
	expect(namesIn('• Orrin Vale (オリン)\n2. Mira Voss – the keeper\r\n* Sable Quay, Vess; Vess\n\n[3]\n12\nTamsin\tReed')).toEqual([
		'Orrin Vale', 'Mira Voss', 'Sable Quay', 'Vess', 'Tamsin', 'Reed'
	]);
	expect(namesIn('Orrin "Oz" Vale\nJean-Luc\nO’Brien\nCharacters:\n' + 'x'.repeat(121))).toEqual(['Orrin "Oz" Vale', 'Jean-Luc', 'O’Brien', 'Characters']);
});

test('names are pasted, seen before they are sent, and there after a reload', async ({ page }) => {
	await open(page, '/library');
	await page.getByRole('link', { name: 'See and add the names of a show' }).click();
	await choose(page);
	await page.getByLabel('Add names').fill('Vess\nSable Quay (a place)\nQuillon');
	await expect(page.getByText('2 names: Vess · Sable Quay.')).toContainText('1 name already in the list.');
	await button(page, 'Add 2 names').click();
	await expect(row(page, 'Sable Quay')).toContainText('Added by you');
	await expect(page.getByRole('heading', { name: SHOW })).toBeFocused();
	await expect(page.getByLabel('Add names')).toHaveValue('');
	await page.reload();
	await choose(page);
	await button(page, 'Remove: Vess').click();
	await expect(row(page, 'Vess')).toHaveCount(0);
	await expect(row(page, 'Sable Quay')).toBeVisible();
});

test('a found name is corrected, left out and taken back, with the keyboard alone', async ({ page }) => {
	await choose(page);
	await button(page, 'Correct: Orin Vale').focus();
	await page.keyboard.press('Enter');
	await expect(page.getByLabel('Write Orin Vale as')).toBeFocused();
	await page.keyboard.press('ControlOrMeta+a');
	await page.keyboard.type('Orrin Vale');
	await page.keyboard.press('Enter');
	await expect(row(page, 'Orrin Vale')).toContainText('Corrected by you. Wikidata: Orin Vale');
	await button(page, 'Take back: Orrin Vale').click();
	await button(page, 'Leave out: Orin Vale').click();
	await expect(row(page, 'Orin Vale')).toContainText('Left out by you');
	await button(page, 'Take back: Orin Vale').click();
	await expect(row(page, 'Orin Vale')).toContainText('Wikidata');
});

test('an old page changes nothing and shows what holds now', async ({ page, context }) => {
	await choose(page);
	const other = await context.newPage();
	await choose(other);
	await button(other, 'Leave out: Quillon').click();
	await expect(row(other, 'Quillon')).toContainText('Left out by you');
	await button(page, 'Leave out: Quillon').click();
	await expect(page.getByRole('alert')).toContainText('nothing was kept');
	await expect(row(page, 'Quillon')).toContainText('Left out by you');
});

test('every source is named with its link, and a name is only text', async ({ page }) => {
	await choose(page);
	await expect(page.getByRole('link', { name: 'Anime News Network' })).toHaveAttribute('href', /animenewsnetwork\.com\/encyclopedia/);
	await expect(row(page, 'The <b>Lamplighter</b>')).toContainText('Wikidata and Anime News Network');
	await expect(page.getByText('The online lookup is not allowed')).toBeVisible();
	await page.getByLabel('Find a name').fill('tamsin');
	await expect(page.getByRole('main').locator('.rows li')).toHaveCount(1);
});

test('a long list fits on a phone and can be read in every theme', async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 740 });
	await choose(page);
	await page.getByLabel('Add names').fill(`${'long '.repeat(20)}\n${'x'.repeat(120)}`);
	await button(page, 'Add 2 names').click();
	await expect(row(page, 'xxx')).toBeVisible();
	await button(page, 'Correct: Quillon').click();
	await fits(page);
	const looks = await (await page.request.get('/api/v1/themes')).json();
	await readable(page, looks.map((look: { id: string }) => look.id));
});
