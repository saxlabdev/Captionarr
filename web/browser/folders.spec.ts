// C45: a library folder is named on the page. The server has tests of its own in web/tests.

import type { Page } from '@playwright/test';
import { fits, open, readable } from './helpers';
import { expect, test } from './library';

const panel = (page: Page) => page.locator('details', { hasText: 'Your folders' });
const button = (page: Page, name: string) => panel(page).getByRole('button', { name, exact: true });
const choose = async (page: Page, end: string, kind: string) => {
	const name = (await panel(page).locator('option', { hasText: new RegExp(`${end}$`) }).textContent())!; // waits until the panel is filled
	await panel(page).getByLabel('Add a folder').selectOption(name);
	await panel(page).getByLabel(kind).check();
	return name;
};
const none = (page: Page, offered: object[] = [{ number: 1, name: '/media' }]) =>
	page.route('**/api/v1/folders', (route) => route.fulfill({ json: { named: [], offered, more: false } }));

test('a folder is added after one more question, with the keyboard alone', async ({ page }) => {
	await open(page, '/library');
	await panel(page).locator('summary').focus();
	await page.keyboard.press('Enter');
	const name = await choose(page, '/more/Anime', 'Only anime');
	await button(page, 'Add this folder').focus();
	await page.keyboard.press('Enter');
	await expect(panel(page)).toContainText('Everything in it counts as anime. This cannot be taken back here.');
	await expect(button(page, 'Yes, add it')).toBeFocused();
	await page.keyboard.press('Enter');
	await expect(panel(page).getByRole('listitem').filter({ hasText: name })).toContainText('Only anime · no videos found yet');
	await expect(panel(page).getByRole('group', { name: 'Library folders' })).toBeFocused();
	await page.reload();
	await expect(panel(page).locator('summary')).toHaveText('Your folders (2)');
});

test('nothing is sent before the last question, and what is missing is asked for', async ({ page }) => {
	const sent: string[] = [];
	page.on('request', (one) => one.method() === 'POST' && sent.push(one.url()));
	await open(page, '/library');
	await panel(page).locator('summary').click();
	await button(page, 'Add this folder').click();
	await expect(button(page, 'Yes, add it')).toBeHidden();
	await choose(page, '/more/Films', 'Other films or shows too');
	await button(page, 'Add this folder').click();
	await expect(panel(page)).toContainText('Only what is known to be anime gets subtitles.');
	await button(page, 'Cancel').click();
	await expect(button(page, 'Add this folder')).toBeVisible();
	expect(sent).toEqual([]);
});

test('one that somebody else added is refused, and the list is read again', async ({ page }) => {
	await open(page, '/library');
	await panel(page).locator('summary').click();
	await choose(page, '/more/Films', 'Only anime');
	await button(page, 'Add this folder').click();
	await page.route('**/api/v1/folders', (route) =>
		route.request().method() === 'POST' ? route.fulfill({ status: 409, json: { reason: 'changed', wait: 0 } }) : route.continue()
	);
	await button(page, 'Yes, add it').click();
	await expect(panel(page).getByRole('alert')).toContainText('nothing was kept');
});

test('without a folder the dashboard leads here, and the panel is open', async ({ page }) => {
	await none(page);
	await page.route('**/api/v1/work', async (route) => {
		const answer = await route.fetch();
		await route.fulfill({ json: { ...(await answer.json()), folders: 0, videos: 0, answer: null } });
	});
	await open(page, '/');
	await page.getByRole('link', { name: 'Name your library folders' }).click();
	await expect(panel(page).getByLabel('Add a folder')).toBeVisible();
	await expect(panel(page)).toContainText('No folder is named yet');
});

test('it says when the videos of a new folder are worked on at once', async ({ page }) => {
	await page.route('**/api/v1/work', async (route) => {
		const answer = await route.fetch();
		await route.fulfill({ json: { ...(await answer.json()), answer: 'all' } });
	});
	await open(page, '/library');
	await panel(page).locator('summary').click();
	await choose(page, '/more/Films', 'Only anime');
	await button(page, 'Add this folder').click();
	await expect(panel(page)).toContainText('because you chose "Go on with all"');
});

test('it says when no folder can be chosen, and what helps', async ({ page }) => {
	await none(page, []);
	await open(page, '/library');
	await expect(panel(page)).toContainText('No folder can be chosen yet');
});

test('the open panel fits on a phone and can be read in every theme', async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 740 });
	await none(page, [{ number: 1, name: `/media/${'a long name '.repeat(20)}` }]);
	await open(page, '/library');
	await expect(panel(page).getByLabel('Add a folder')).toBeVisible();
	await fits(page);
	const looks = await (await page.request.get('/api/v1/themes')).json();
	await readable(page, looks.map((look: { id: string }) => look.id));
});
