import { defineConfig } from '@playwright/test';

export default defineConfig({
	testDir: 'browser',
	fullyParallel: true, // every test has a server and a library of its own
	forbidOnly: true,
	retries: 0, // a test that passes only sometimes is a finding
	timeout: 40_000,
	expect: { timeout: 20_000 }, // hosted machines have stood still for more than 10 s. A wait ends as soon as it is met
	reporter: 'list',
	projects: (['chromium', 'firefox', 'webkit'] as const).map((browserName) => ({ name: browserName, use: { browserName } }))
});
