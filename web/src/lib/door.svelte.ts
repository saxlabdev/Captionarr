// Whether a person is signed in, and the ways in and out. captionarr/web.py decides; this only shows it.

import { onSignedOut, type Door, type Folders, type Names, type Questions, type Shares, type Work } from './api';
import { live } from './live.svelte';

const DOOR = '/api/v1/access';
const AGAIN = 3000;

export interface No {
	reason: string;
	wait: number;
}

class Way {
	state: 'asking' | 'silent' | Door['state'] = $state('asking');
	madeUp = $state(false);
	/** The question which services may be used is open. It stays until somebody answers it. */
	asks = $state(false);
	#later = false; // it could not be answered or read. It comes back when the page is loaded again
	#key: string | null = null;
	#timer: ReturnType<typeof setTimeout> | undefined;

	constructor() {
		onSignedOut(() => this.ask());
		// Coming back to the page is a use of the session, and it shows whether that has ended in the meantime.
		addEventListener('visibilitychange', () => {
			if (document.visibilityState === 'visible') this.ask();
		});
	}

	async ask() {
		clearTimeout(this.#timer);
		try {
			const answer = await fetch(DOOR);
			if (!answer.ok) throw new Error();
			this.#show(await answer.json());
		} catch {
			if (this.state === 'in') return; // the page says already that the connection is lost
			this.state = 'silent';
			this.#timer = setTimeout(() => this.ask(), AGAIN);
		}
	}

	#show(door: Door) {
		this.#key = door.key;
		this.madeUp = door.made_up;
		if (door.state !== 'in') this.#later = false;
		this.asks = door.asks && !this.#later;
		if (door.state === this.state) return;
		this.state = door.state;
		if (door.state === 'in') live.start();
		else live.stop();
	}

	goOn = () => {
		this.#later = true;
		this.asks = false;
	};

	#move = (method: string, what: string, body?: object) =>
		this.#send<Door>(method, `${DOOR}/${what}`, (said) => this.#show(said), body);
	setUp = (code: string, password: string) => this.#move('POST', 'setup', { code, password });
	signIn = (password: string) => this.#move('POST', 'session', { password });
	signOut = () => this.#move('DELETE', 'session');
	signOutEverywhere = () => this.#move('DELETE', 'sessions');
	/** The password once more, before a sensitive change. */
	prove = (password: string) => this.#move('POST', 'proof', { password });
	share = (id: string, allow: boolean, then: (now: Shares) => void) =>
		this.#send('POST', '/api/v1/sharing', then, { id, allow });

	/** What a person says about a show, an episode, a video or its sound. */
	answer = (about: 'show' | 'episode' | 'video' | 'sound', body: object) =>
		this.#send<Questions>('POST', `/api/v1/questions/${about}`, (now) => live.take(now), body);

	/** Whether the work on the library goes on. ``order`` is the one that the page shows. */
	work = (answer: 'sample' | 'all' | 'stop', order: number) =>
		this.#send<Work>('POST', '/api/v1/work', (now) => live.see(now), { answer, seen: order });

	/** Makes an offered folder one of the library. */
	folder = (number: number, kind: 'anime' | 'mixed', then: (now: Folders) => void) =>
		this.#send('POST', '/api/v1/folders', then, { number, kind });

	/** What a person says about a name of a show. */
	name = (show: number, said: object, then: (now: Names) => void) => this.#send('POST', `/api/v1/names/${show}`, then, said);

	/** Null if it worked. */
	async #send<T>(method: string, path: string, then: (said: T) => void, body?: object): Promise<No | null> {
		const headers: Record<string, string> = { 'Content-Type': 'application/json' };
		if (this.#key) headers['X-Captionarr-Key'] = this.#key;
		try {
			const answer = await fetch(path, { method, headers, body: body && JSON.stringify(body) });
			const said = await answer.json();
			if (answer.ok) {
				then(said);
				return null;
			}
			// Somebody was faster, or the session or its key is an old one. Then another page is the right one.
			if (['done', 'setup', 'session', 'key'].includes(said.reason)) await this.ask();
			return said;
		} catch {
			return { reason: 'silent', wait: 0 };
		}
	}
}

export const door = new Way();
