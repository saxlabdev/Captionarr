// C45: why a video has a subtitle or none. The server has tests of its own in tests and web/tests.

import type { Page } from '@playwright/test';
import { fits, open, readable } from './helpers';
import { expect, test } from './library';

const panel = (page: Page) => page.locator('details', { hasText: 'Why a video has a subtitle or none' });
const show = async (page: Page) => {
	await open(page, '/library');
	await panel(page).locator('summary').click();
};
const many = (page: Page, videos: number, title = 'Paper Moon') =>
	page.route('**/api/v1/videos**', (route) => route.fulfill({ json: { videos, groups: [{ state: 'held', reason: 'unreadable', videos }] } })).then(() =>
		page.route('**/api/v1/videos/held/unreadable**', (route) => {
			const limit = Number(new URL(route.request().url()).searchParams.get('limit'));
			const rows = Array.from({ length: Math.min(limit, videos) }, (_, n) => ({ title, year: null, season: 1, episode: `${n + 1}`, name: null }));
			return route.fulfill({ json: { videos, rows } });
		})
	);

test('a reason opens its videos and closes again, with the keyboard alone', async ({ page }) => {
	await open(page, '/library');
	await panel(page).locator('summary').focus();
	await page.keyboard.press('Enter');
	const reason = panel(page).getByRole('button', { name: 'Its name does not say which episode it is' });
	await reason.focus();
	await page.keyboard.press('Enter');
	await expect(reason).toHaveAttribute('aria-expanded', 'true');
	await expect(panel(page).getByText('A <b>Door</b>.mkv')).toBeVisible(); // as text
	await expect(panel(page).getByRole('link', { name: 'Answer it under Questions' })).toHaveAttribute('href', '/questions');
	await page.keyboard.press('Enter');
	await expect(panel(page).getByText('A <b>Door</b>.mkv')).toHaveCount(0);
});

test('nothing is asked for before it is opened', async ({ page }) => {
	const asked: string[] = [];
	page.on('request', (r) => r.url().includes('/api/v1/videos') && asked.push(r.url()));
	await open(page, '/library');
	expect(asked).toEqual([]);
	await panel(page).locator('summary').click();
	await expect(panel(page).getByRole('button').first()).toBeVisible();
	expect(asked.length).toBeGreaterThan(0);
});

test('a long list says how long it is and goes on', async ({ page }) => {
	await many(page, 250);
	await show(page);
	await panel(page).getByRole('button', { name: 'The file cannot be read' }).click();
	await expect(panel(page)).toContainText('200 of 250 are listed.');
	await panel(page).getByRole('button', { name: 'Show more' }).click();
	await expect(panel(page).getByText('Paper Moon · Season 1, episode 250', { exact: true })).toBeVisible();
	await expect(panel(page).getByRole('button', { name: 'Show more' })).toHaveCount(0);
});

test('it says when it cannot be read, and goes on by itself', async ({ page }) => {
	await page.route('**/api/v1/videos', (route) => route.fulfill({ status: 503, json: {} }));
	await show(page);
	await expect(panel(page).getByRole('alert')).toContainText('could not be read');
	await page.unroute('**/api/v1/videos');
	await expect(panel(page).getByRole('button').first()).toBeVisible({ timeout: 15_000 });
	await expect(panel(page).getByRole('alert')).toHaveCount(0);
});

test('the open list fits on a phone and can be read in every theme', async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 740 });
	await many(page, 3, 'a long name '.repeat(20) + 'x'.repeat(90));
	await show(page);
	await panel(page).getByRole('button', { name: 'The file cannot be read' }).click();
	await expect(panel(page).getByText('episode 3')).toBeVisible();
	await fits(page);
	const looks = await (await page.request.get('/api/v1/themes')).json();
	await readable(page, looks.map((look: { id: string }) => look.id));
});
