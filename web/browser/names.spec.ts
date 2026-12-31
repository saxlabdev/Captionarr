// C31: the names on the page of a show. The server has tests of its own in web/tests.

import type { Page } from '@playwright/test';
import { fits, open, readable } from './helpers';
import { expect, test } from './library';

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const row = (page: Page, name: string) => page.getByRole('listitem').filter({ has: page.locator('strong', { hasText: name }) });
const names = async (page: Page) => {
	await open(page, '/library/1');
	await page.locator('summary', { hasText: 'Names' }).click();
	await expect(row(page, 'Quillon')).toBeVisible();
};

test('a found name is corrected, left out and taken back, with the keyboard alone', async ({ page, context }) => {
	await open(page, '/library/1');
	await page.locator('summary', { hasText: 'Names' }).focus();
	await page.keyboard.press('Enter');
	await button(page, 'Correct: Orin Vale').focus();
	await page.keyboard.press('Enter');
	await expect(page.getByLabel('Write Orin Vale as')).toBeFocused();
	await page.keyboard.type('Orrin Vale');
	await page.keyboard.press('Enter');
	await expect(row(page, 'Orrin Vale')).toContainText('Corrected by you. Wikidata: Orin Vale');
	await expect(button(page, 'Take back: Orrin Vale')).toBeFocused();
	const later = await context.newPage(); // it was kept. WebKit takes what a reload cuts off for an error
	await names(later);
	await expect(row(later, 'Orrin Vale')).toContainText('Corrected by you');
	await button(page, 'Take back: Orrin Vale').press('Enter');
	await expect(button(page, 'Correct: Orin Vale')).toBeFocused();
	await button(page, 'Leave out: Orin Vale').press('Enter');
	await expect(row(page, 'Orin Vale')).toContainText('Left out by you');
	await button(page, 'Take back: Orin Vale').press('Enter');
	await expect(button(page, 'Leave out: Orin Vale')).toBeVisible();
});

test('a suggestion can be chosen unchanged and taken back', async ({ page }) => {
	await names(page);
	await button(page, 'Use spelling: Quillon').press('Enter');
	await expect(row(page, 'Quillon')).toContainText('Chosen by you');
	await expect(button(page, 'Take back: Quillon')).toBeFocused();
	await button(page, 'Take back: Quillon').press('Enter');
	await expect(button(page, 'Use spelling: Quillon')).toBeVisible();
	await expect(row(page, 'Quillon')).not.toContainText('Chosen by you');
});

test('an old page changes nothing and shows what holds now', async ({ page, context }) => {
	await names(page);
	const other = await context.newPage();
	await names(other);
	await button(other, 'Leave out: Quillon').click();
	await expect(row(other, 'Quillon')).toContainText('Left out by you');
	await button(page, 'Leave out: Quillon').click();
	await expect(page.getByRole('alert').filter({ hasText: 'nothing was kept' })).toBeVisible();
	await expect(row(page, 'Quillon')).toContainText('Left out by you');
});

test('a text that is no name is refused, and the message goes with it', async ({ page }) => {
	await names(page);
	await button(page, 'Correct: Quillon').click();
	await page.getByLabel('Write Quillon as').fill('123');
	await button(page, 'Keep').click();
	const said = page.getByRole('alert').filter({ hasText: 'This is no name' });
	await expect(said).toBeVisible();
	await button(page, 'Cancel').click();
	await expect(said).toHaveCount(0);
	await expect(button(page, 'Correct: Quillon')).toBeFocused();
});

test('every source is named with its link, and a name is only text', async ({ page }) => {
	await names(page);
	await expect(page.getByRole('link', { name: 'Anime News Network' })).toHaveAttribute('href', /animenewsnetwork\.com\/encyclopedia/);
	await expect(row(page, 'The <b>Lamplighter</b>')).toContainText('Wikidata and Anime News Network');
	await page.getByLabel('Find a name').fill('tamsin');
	await expect(page.locator('li[data-name]')).toHaveCount(1);
});

test('a long name fits on a phone and can be read in every theme', async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 740 });
	await names(page);
	await button(page, 'Correct: Tamsin Reed').click();
	await page.getByLabel('Write Tamsin Reed as').fill('x'.repeat(120));
	await button(page, 'Keep').click();
	await expect(row(page, 'xxx')).toBeVisible();
	await button(page, 'Correct: Quillon').click();
	await fits(page);
	const looks = await (await page.request.get('/api/v1/themes')).json();
	await readable(page, looks.map((look: { id: string }) => look.id));
});
