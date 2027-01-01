import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

test('local replay verifies the subtitle bytes and removes stale cues', async ({ page }, info) => {
	const text = '1\n00:00:01,000 --> 00:00:03,000\nWait, please.\nCome back.\n';
	const source = info.outputPath('example.srt');
	const output = info.outputPath('report.html');
	writeFileSync(source, text);
	execFileSync(process.env.PYTHON ?? 'python3', ['-B', '-m', 'tools.review_queue', source, output], {
		cwd: fileURLToPath(new URL('../../', import.meta.url))
	});
	const html = readFileSync(output, 'utf8');
	expect(html).not.toContain('Wait, please.');
	await page.route('https://review.test/', (route) => route.fulfill({ contentType: 'text/html', body: html }));
	await page.goto('https://review.test/');
	const load = (s: string) =>
		page.locator('#subs').setInputFiles({ name: 'local.srt', mimeType: 'text/plain', buffer: Buffer.from(s) });
	const track = () => page.locator('video').evaluate((node: HTMLVideoElement) => {
		const track = node.textTracks[0]!;
		return [track.mode, track.cues?.length ?? 0];
	});
	await load(text);
	await expect(page.locator('#clear')).toBeEnabled();
	expect(await track()).toEqual(['showing', 1]);
	await load(text.replace('Wait', 'Stop'));
	await expect(page.locator('#feedback')).toContainText('File mismatch');
	expect(await track()).toEqual(['disabled', 0]);
	await load(text);
	await page.locator('#clear').click();
	expect(await track()).toEqual(['disabled', 0]);
});
