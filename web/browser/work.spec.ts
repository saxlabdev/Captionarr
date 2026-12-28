// C44: the answers on the dashboard that start and end the work. The server has tests of its own in web/tests.

import type { Page } from '@playwright/test';
import { fits, open, readable } from './helpers';
import { expect, test } from './library';

const panel = (page: Page) => page.locator('section[aria-labelledby=work]');
const button = (page: Page, name: string) => panel(page).getByRole('button', { name, exact: true });
/** The server answers as it is, with some of it changed. */
const pretend = (page: Page, change: object) =>
	page.route('**/api/v1/work', async (route) => {
		if (route.request().method() !== 'GET') return route.continue();
		const answer = await route.fetch();
		await route.fulfill({ json: { ...(await answer.json()), ...change } });
	});

test('a sample is asked for and stopped, with the keyboard alone', async ({ page }) => {
	await open(page, '/');
	await expect(panel(page)).toContainText('Nothing is made until you say so');
	await button(page, 'Make one sample').focus();
	await page.keyboard.press('Enter');
	await expect(panel(page)).toContainText('Making one sample');
	await expect(panel(page).locator('.stand')).toBeFocused();
	await page.reload();
	await button(page, 'Stop').click();
	await expect(panel(page)).toContainText('You stopped the work');
	await button(page, 'Go on with all').click();
	await button(page, 'Yes, go on').click();
	await expect(panel(page)).toContainText('for everything that is ready');
});

test('going on with all is asked about once more', async ({ page }) => {
	await open(page, '/');
	const sent: string[] = [];
	page.on('request', (one) => one.method() === 'POST' && one.url().endsWith('/work') && sent.push(one.postData() ?? ''));
	await button(page, 'Go on with all').focus();
	await page.keyboard.press('Enter');
	await expect(panel(page)).toContainText('Make subtitles for 2 videos and for new ones later?');
	await expect(button(page, 'Yes, go on')).toBeFocused();
	await button(page, 'Cancel').click();
	await expect(button(page, 'Go on with all')).toBeVisible();
	await expect(panel(page).locator('.stand')).toBeFocused();
	expect(sent).toEqual([]);
});

test('a sample that is there is named, and what comes next is offered', async ({ page }) => {
	const sample = { title: 'Paper <b>Boats</b>', season: 1, episode: '2' };
	await pretend(page, { answer: 'sample', end: 'done', sample });
	await open(page, '/');
	await expect(panel(page)).toContainText('The sample is there: Paper <b>Boats</b>, Season 1, episode 2.');
	await expect(panel(page)).toContainText('The file has the name of the video');
	await expect(button(page, 'Go on with all')).toBeVisible();
	await expect(button(page, 'Make another sample')).toBeVisible();
});

test('it says when nothing runs, and when something holds it up', async ({ page }) => {
	await pretend(page, { worker: null });
	await open(page, '/');
	await expect(panel(page)).toContainText('does not run. Your answer counts once the Captionarr container runs');
	await page.unroute('**/api/v1/work');
	await pretend(page, { worker: 'closed', answer: 'all' });
	await expect(panel(page)).toContainText('cannot be written to', { timeout: 15_000 }); // it asks again by itself
	await page.unroute('**/api/v1/work');
	await pretend(page, { worker: 'a word of a newer version', answer: 'all' });
	await expect(panel(page)).toContainText('It waits: the log of the Captionarr container says why', { timeout: 15_000 });
});

test('before a sample it says what is missing, and after one how long the rest takes', async ({ page }) => {
	await pretend(page, { worker: 'not_allowed' });
	await open(page, '/');
	await expect(panel(page)).toContainText('Not ready yet: the speech service has to be allowed first');
	await expect(panel(page)).not.toContainText('All that is left');
	await page.unroute('**/api/v1/work');
	await pretend(page, { worker: 'key' });
	await expect(panel(page)).toContainText('Not ready yet: the key file for the speech service is missing', { timeout: 15_000 });
	await page.unroute('**/api/v1/work');
	await pretend(page, { hours: 61.4, unread: 900 });
	await expect(panel(page)).toContainText('All that is left takes up to about 3 days here.', { timeout: 15_000 });
});

test('an old page does not start what somebody else stopped', async ({ page, context }) => {
	await open(page, '/');
	const other = await context.newPage();
	await open(other, '/');
	await button(other, 'Make one sample').click();
	await button(other, 'Stop').click();
	await expect(panel(other)).toContainText('You stopped the work');
	await page.route('**/api/v1/work', async (route) => {
		const sent = route.request();
		if (sent.method() === 'GET') return route.continue();
		await route.continue({ postData: JSON.stringify({ ...sent.postDataJSON(), seen: 0 }) }); // as if it had not asked since
	});
	await button(page, 'Go on with all').click();
	await button(page, 'Yes, go on').click();
	await expect(panel(page).getByRole('alert')).toContainText('nothing was kept');
	await expect(panel(page)).toContainText('You stopped the work');
});

test('it fits on a phone and can be read in every theme', async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 740 });
	await pretend(page, { worker: 'model', answer: 'all' });
	await open(page, '/');
	await expect(panel(page).locator('.holds')).toBeVisible();
	await fits(page);
	const themes: { id: string }[] = await (await page.request.get('/api/v1/themes')).json();
	await readable(page, themes.map((theme) => theme.id));
});
