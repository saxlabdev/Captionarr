// C45: what a person answers on the page Questions. The server has tests of its own in web/tests.

import type { Page } from '@playwright/test';
import { fits, open, readable } from './helpers';
import { expect, test } from './library';

const HARBOR = 'The Lanterns of Sable Harbor';
const BOATS = 'Paper Boats (2019)';
const DOOR = `${HARBOR}/A <b>Door</b>.mkv`;
const card = (page: Page, section: string, name: string) =>
	page.locator(`section[aria-labelledby=${section}] > ul > li`).filter({ has: page.getByText(name, { exact: true }) });
const count = (page: Page) => page.getByRole('navigation').locator('a[href="/questions"] .count');

test('a show is answered, and the answer is taken back', async ({ page }) => {
	await open(page, '/questions');
	await expect(count(page)).toHaveText('4');
	await page.getByRole('button', { name: `Make subtitles: ${BOATS}` }).click();
	await expect(card(page, 'answered', BOATS)).toContainText('Make subtitles');
	await expect(card(page, 'shows', BOATS)).toHaveCount(0);
	await expect(count(page)).toHaveText('3');
	await page.reload();
	await expect(card(page, 'answered', BOATS)).toContainText('Make subtitles');
	await page.getByRole('button', { name: `Take back: ${BOATS}` }).click();
	await expect(card(page, 'shows', BOATS)).toContainText('Is it anime?');
	await expect(count(page)).toHaveText('4');
});

test('the sound of a film is chosen and changed', async ({ page }) => {
	const TIDE = 'Glass Tide (2021)';
	await open(page, '/questions');
	const one = card(page, 'sounds', TIDE);
	await expect(one).toContainText('1: English, stereo');
	await expect(one).toContainText('Studio <b>A</b>'); // a title comes from a file and stays text
	await page.getByRole('button', { name: `Use sound 2: ${TIDE}` }).click();
	await expect(one).toHaveCount(0);
	await expect(card(page, 'answered', TIDE)).toContainText('Sound 2: English, stereo, Studio B.');
	await expect(count(page)).toHaveText('3');
	await page.getByRole('button', { name: `Change the sound: ${TIDE}` }).click();
	await expect(card(page, 'answered', TIDE)).toContainText('stays until you delete it');
	await fits(page);
	await page.getByRole('button', { name: `Use sound 1: ${TIDE}` }).click();
	await expect(card(page, 'answered', TIDE)).toContainText('Sound 1: English, stereo, Studio <b>A</b>.');
	await page.getByRole('button', { name: `Take back: ${TIDE}` }).click();
	await expect(card(page, 'answered', TIDE)).toHaveCount(0);
	await expect(page.locator('[aria-live=polite]')).toContainText('the choice was taken back. It asks again once the video was read again.');
});

test('one episode is answered alone', async ({ page }) => {
	await open(page, '/questions');
	const more = page.getByRole('button', { name: `Answer by episode: ${HARBOR}` });
	await more.click();
	await expect(more).toHaveAttribute('aria-expanded', 'true');
	await expect(page.locator('.episodes li')).toHaveCount(5);
	await expect(page.locator('.episodes').getByRole('button', { name: /^Make subtitles/ })).toHaveCount(1); // the others get them anyway
	await page.getByRole('button', { name: `Make subtitles: ${HARBOR}, Season 1, episode 5` }).click();
	await expect(card(page, 'shows', HARBOR)).toHaveCount(0);
	await expect(count(page)).toHaveText('3');
});

test('a video is given its episode, with the keyboard alone', async ({ page }) => {
	await open(page, '/questions');
	await page.getByRole('button', { name: `Say which episode: ${DOOR}` }).focus();
	await page.keyboard.press('Enter');
	const show = page.getByLabel('Show or film');
	await expect(show).toBeFocused();
	await expect(show.locator('option:checked')).toHaveText(HARBOR); // as its folder says
	await page.getByLabel(/^Episode/).fill('the ninth');
	await page.keyboard.press('Enter');
	await expect(page.getByRole('alert')).toContainText('Write the episode like S01E05');
	await expect(page.getByLabel(/^Episode/)).toHaveValue('the ninth'); // what was typed stays
	await page.getByLabel(/^Episode/).fill('S01E09');
	await page.keyboard.press('Enter');
	await expect(card(page, 'answered', DOOR)).toContainText(`${HARBOR}, Season 1, episode 9`);
	await expect(page.locator('[aria-live=polite]')).toBeFocused();
	await expect(page.getByRole('alert')).toBeEmpty();
});

test('a video can be of a show that is not known yet', async ({ page }) => {
	await open(page, '/questions');
	await page.getByRole('button', { name: `Say which episode: ${DOOR}` }).click();
	await page.getByLabel('Show or film').selectOption('Another one, not in this list');
	await page.getByLabel(/^Its title/).fill('The Tin Comet (2021)');
	await page.getByLabel(/^Episode/).fill('film');
	await page.getByRole('button', { name: 'Keep' }).click();
	await expect(card(page, 'answered', DOOR)).toContainText('The Tin Comet (2021), Film');
});

test('an answer to what somebody else answered is not kept', async ({ page, context }) => {
	await open(page, '/questions');
	const other = await context.newPage();
	await open(other, '/questions');
	const take = `Take back: ${BOATS}`;
	await page.getByRole('button', { name: `Leave out: ${BOATS}` }).click();
	await expect(card(page, 'answered', BOATS)).toContainText('Leave out');
	await other.getByRole('button', { name: `Leave out: ${BOATS}` }).click(); // it still shows the question
	await expect(other.getByRole('alert')).toContainText('nothing was kept');
	await other.getByRole('button', { name: take }).click();
	await expect(card(other, 'shows', BOATS)).toBeVisible();
	await page.getByRole('button', { name: take }).click();
	await expect(page.getByRole('alert')).toContainText('nothing was kept');
	await expect(card(page, 'shows', BOATS)).toBeVisible();
});

test('an episode with official captions says so before it is answered', async ({ page }) => {
	const one = { season: 1, reasons: ['is_it_anime'], ready: false, yes: 'on', answer: null };
	const episodes = [{ ...one, item: 1, episode: '1', official: true }, { ...one, item: 2, episode: '2', official: false }];
	await page.route(/\/api\/v1\/questions\/\d+$/, (route) => route.fulfill({ json: { show: 1, episodes } }));
	await open(page, '/questions');
	await page.getByRole('button', { name: `Answer by episode: ${HARBOR}` }).click();
	await expect(page.locator('.episodes li').first()).toContainText('It has official captions already');
	await expect(page.locator('.episodes li').last()).not.toContainText('official captions');
});

test('without an answer from the server nothing is claimed', async ({ page }) => {
	await open(page, '/questions');
	await page.route('**/api/v1/questions/show', (route) => route.abort());
	await page.getByRole('button', { name: `Leave out: ${BOATS}` }).click();
	await expect(page.getByRole('alert')).toContainText('not known whether');
	await expect(card(page, 'shows', BOATS)).toBeVisible();
});

test('questions that cannot be read take nothing else away', async ({ page }) => {
	await page.route('**/api/v1/questions', (route) => route.fulfill({ status: 503, json: { reason: 'version', wait: 0 } }));
	await open(page, '/questions');
	await expect(page.getByText('The questions could not be read.')).toBeVisible();
	await open(page, '/');
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('1 episode needs you');
});

test('the forms fit on a phone and can be read in every theme', async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 740 });
	await open(page, '/questions');
	await page.getByRole('button', { name: `Answer by episode: ${HARBOR}` }).click();
	await expect(page.locator('.episodes li')).toHaveCount(5);
	await page.getByRole('button', { name: `Say which episode: ${DOOR}` }).click();
	await page.getByLabel('Show or film').selectOption('Another one, not in this list');
	await fits(page);
	const themes: { id: string }[] = await (await page.request.get('/api/v1/themes')).json();
	await readable(page, themes.map((theme) => theme.id));
});
