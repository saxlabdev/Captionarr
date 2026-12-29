// What the pages show, kept up to date by the changes that the server sends.

import { SvelteMap } from 'svelte/reactivity';
import { get, sayOut, type Artwork, type Change, type Item, type Job, type Jobs, type Library, type Pictures, type Place, type Questions, type Review, type Source, type Work } from './api';

const SOON = 250; // milliseconds. Several changes at once are one reason to read the lists again
const AGAIN = 3000;
const MORE = 1500; // while posters are on their way

class Live {
	link: 'starting' | 'live' | 'lost' = $state('starting');
	loaded = $state(false);
	jobs = new SvelteMap<number, Job>(); // by number, so a job that changes twice is still one
	items = new SvelteMap<number, Item>();
	held: Job[] = $state([]);
	places: Place[] = $state([]);
	moreToReview = $state(false);
	/** Null if they cannot be read. The other lists do not depend on them. */
	questions: Questions | null = $state(null);
	/** What the work on the library does. Null if it cannot be read. */
	work: Work | null = $state(null);

	/** Which shows have pictures, by the number of the show. The other lists do not depend on them. */
	art = new SvelteMap<number, Pictures>();
	sources: Source[] = $state([]);

	#seen = 0; // the last change that is in these lists
	#asked = 0;
	#told = 0; // rises when the questions are newer than an answer that is still on its way
	#looked = 0; // the same for the work
	#pictured = 0; // the same for the pictures
	#timer: ReturnType<typeof setTimeout> | undefined;
	#wait: ReturnType<typeof setTimeout> | undefined;
	#feed: EventSource | undefined;
	#life = 0; // rises when a person signs out, and whatever began before then is dropped

	async start() {
		const life = this.#life;
		try {
			await this.#read(true);
			if (life === this.#life) this.#listen();
		} catch {
			if (life === this.#life) this.#later(() => this.start());
		}
	}

	/** Forgets everything. Nothing of the library may stay on the page of a person who signed out. */
	stop() {
		this.#life++;
		this.#asked++;
		clearTimeout(this.#timer);
		this.#feed?.close();
		this.#feed = undefined;
		clearTimeout(this.#wait);
		this.#pictured++;
		this.art.clear();
		this.sources = [];
		this.items.clear();
		this.jobs.clear();
		this.held = [];
		this.places = [];
		this.questions = null;
		this.#told++;
		this.work = null;
		this.#looked++;
		this.moreToReview = this.loaded = false;
		this.link = 'starting';
		this.#seen = 0;
	}

	/** The questions as they are after an answer. */
	take(questions: Questions) {
		this.#told++;
		this.questions = questions;
	}

	/** Reading a library changes them without a piece of work, so the page asks when it opens. */
	async ask() {
		const told = ++this.#told;
		const found = await get<Questions>('questions').catch(() => null);
		if (told === this.#told) this.questions = found;
	}

	/** The work as it is after an answer. */
	see(work: Work) {
		this.#looked++;
		this.work = work;
	}

	/** Whether it runs is no change in the library, so the dashboard asks again and again. */
	async look() {
		const looked = ++this.#looked;
		const found = await get<Work>('work').catch(() => null);
		if (looked === this.#looked) this.work = found;
	}

	/** The server fetches the pictures by itself. While it does, the page asks again. */
	async pictures() {
		const turn = ++this.#pictured;
		clearTimeout(this.#wait);
		const found = await get<Artwork>('artwork').catch(() => null);
		if (turn !== this.#pictured) return;
		if (!found) {
			this.#wait = setTimeout(() => this.pictures(), AGAIN);
			return;
		}
		const there = new Set(found.shows.map((s) => s.show));
		for (const show of this.art.keys()) if (!there.has(show)) this.art.delete(show);
		for (const one of found.shows) this.art.set(one.show, one);
		this.sources = found.sources;
		if (found.looking) this.#wait = setTimeout(() => this.pictures(), MORE);
	}

	#later(then: () => void) {
		const life = this.#life;
		this.link = 'lost';
		setTimeout(() => {
			if (life === this.#life) then();
		}, AGAIN);
	}

	/** Reads the lists. An answer that a later question has overtaken is dropped. */
	async #read(everything: boolean) {
		const turn = ++this.#asked;
		const items: Item[] = [];
		let oldest = Infinity;
		for (let more = true; more; ) {
			const page: Library = await get(`library?after=${items.at(-1)?.id ?? 0}`);
			items.push(...page.items);
			oldest = Math.min(oldest, page.last_event);
			more = page.more;
		}
		const [review, jobs] = await Promise.all([
			get<Review>('review'),
			everything ? get<Jobs>('jobs') : undefined,
			this.ask(),
			this.look()
		]);
		if (turn !== this.#asked) return;
		this.items.clear();
		for (const item of items) this.items.set(item.id, item);
		this.held = review.held;
		this.places = review.places;
		this.moreToReview = review.more;
		if (jobs) {
			this.jobs.clear();
			for (const job of jobs.jobs) this.jobs.set(job.id, job);
			this.#seen = Math.min(oldest, review.last_event, jobs.last_event);
		}
		this.loaded = true;
		void this.pictures();
	}

	#soon() {
		const life = this.#life;
		clearTimeout(this.#timer);
		this.#timer = setTimeout(() => {
			this.#read(false).catch(() => {
				if (life === this.#life) this.#soon();
			});
		}, SOON);
	}

	#listen() {
		this.#feed?.close();
		const feed = new EventSource(`/api/v1/events?after=${this.#seen}`);
		this.#feed = feed;
		feed.addEventListener('open', () => (this.link = 'live'));
		feed.addEventListener('change', (event) => {
			const change: Change = JSON.parse(event.data);
			if (change.id <= this.#seen) return;
			this.#seen = change.id;
			this.jobs.set(change.job.id, change.job);
			this.#soon();
		});
		feed.addEventListener('reset', () => {
			// A change that came while the lists are read would be lost with the old ones. So listen again afterwards.
			feed.close();
			clearTimeout(this.#timer);
			this.start();
		});
		feed.addEventListener('signed_out', () => {
			feed.close();
			sayOut();
		});
		feed.addEventListener('error', () => {
			if (feed !== this.#feed) return;
			this.link = 'lost';
			// The browser tries again by itself, unless the server answered with something else. Then the session may
			// have ended.
			if (feed.readyState !== EventSource.CLOSED) return;
			sayOut();
			this.#later(() => this.#listen());
		});
	}
}

export const live = new Live();
