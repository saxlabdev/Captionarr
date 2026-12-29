// The answers of /api/v1. captionarr/views.py says what each field means, and web/tests compares the names.

export interface Job {
	id: number;
	item: number;
	recording: number;
	action: string;
	state: 'queued' | 'claimed' | 'paused' | 'done' | 'cancelled' | 'superseded' | 'failed';
	attempt: number;
	created: number;
	updated: number;
	reason: string | null;
}

export interface Jobs {
	last_event: number;
	more: boolean;
	jobs: Job[];
}

export interface Item {
	id: number;
	work: string | null;
	season: number | null;
	episode: string | null;
	state: 'working' | 'attention' | 'waiting' | 'idle';
	subtitle: boolean;
	open: number;
	show: number | null;
}

/** The version of each picture of a show. */
export interface Pictures {
	show: number;
	poster: string | null;
	backdrop: string | null;
}

export interface Source {
	name: string;
	state: 'new' | 'good' | 'off' | 'address' | 'key' | 'away' | 'answer' | 'full';
}

export interface Artwork {
	looking: boolean;
	shows: Pictures[];
	sources: Source[];
}

export interface Library {
	last_event: number;
	more: boolean;
	items: Item[];
}

export interface Place {
	item: number;
	recording: number;
	kind: 'doubt' | 'long_word';
	first: number;
	last: number;
	start: number | null;
	end: number | null;
	before: string;
	heard: string;
	after: string;
	candidates: string[];
}

export interface Review {
	last_event: number;
	more: boolean;
	held: Job[];
	places: Place[];
}

export interface Change {
	id: number;
	at: number;
	kind: string;
	job: Job;
}

export interface Look {
	id: string;
	name: string;
	mode: 'dark' | 'light';
	creator: string;
	project: string;
	licence: string;
}

export interface Door {
	state: 'setup' | 'sign_in' | 'in';
	made_up: boolean;
	key: string | null;
}

export interface Known {
	show: number;
	title: string;
	year: number | null;
}

export interface Show {
	show: number;
	title: string;
	year: number | null;
	open: Record<string, number>;
	official: number;
	yes: 'belongs' | 'on' | null;
	answer: 'belongs' | 'on' | 'off' | null;
	own: number;
}

export interface Video {
	number: number;
	name: string;
	state: string;
	reason: string;
	answer: 'is' | 'off' | null;
	title: string | null;
	year: number | null;
	season: number | null;
	episode: string | null;
}

export interface Questions {
	open: number;
	more: boolean;
	shows: Show[];
	videos: Video[];
	known: Known[];
	sounds: Sounds[];
}

export interface Sound {
	position: number;
	language: string | null;
	channels: number;
	title: string;
	kind: 'commentary' | 'descriptive' | null;
}

export interface Sounds {
	number: number;
	title: string;
	year: number | null;
	reasons: string[];
	streams: Sound[];
	chosen: number[];
	videos: number;
	example: string;
}

export interface Episode {
	item: number | null;
	season: number | null;
	episode: string;
	reasons: string[];
	ready: boolean;
	official: boolean;
	yes: 'belongs' | 'on' | null;
	answer: 'belongs' | 'on' | 'off' | null;
}

export interface Episodes {
	show: number;
	episodes: Episode[];
}

export interface Sample {
	title: string;
	season: number | null;
	episode: string | null;
}

export interface Work {
	worker: 'idle' | 'working' | 'nothing' | 'videos_away' | 'closed' | 'not_allowed' | 'service_away' | 'names_away' | 'key' | 'clock' | 'model' | 'repair_key' | 'repair_off' | 'repair_credit' | 'repair_limit' | 'repair_away' | 'another_run' | 'trouble' | null;
	order: number;
	answer: 'sample' | 'all' | 'stop' | null;
	end: 'done' | 'nothing_ready' | 'failed' | null;
	sample: Sample | null;
	folders: number;
	videos: number;
	unread: number;
	ready: number;
	/** At most, for all that is left. Null while it is not known how long one takes. */
	hours: number | null;
	made: number;
}

/** Videos that stand alike. "done" is "ready" with a subtitle. */
export interface Reason {
	state: 'done' | 'ready' | 'waiting' | 'skipped' | 'asks' | 'held';
	reason: string;
	videos: number;
}

export interface Reasons {
	videos: number;
	groups: Reason[];
}

export interface Seen {
	title: string | null;
	year: number | null;
	season: number | null;
	episode: string | null;
	name: string | null;
}

export interface Listed {
	videos: number;
	rows: Seen[];
}

/** A library folder. The name is its whole path, as Captionarr sees it. */
export interface Named {
	name: string;
	kind: 'anime' | 'mixed';
	videos: number;
}

export interface Offered {
	number: number;
	name: string;
}

export interface Folders {
	named: Named[];
	offered: Offered[];
	more: boolean;
}

export interface Counted {
	show: number;
	title: string;
	year: number | null;
	found: number;
	own: number;
}

export interface ShowNames {
	lookup: boolean;
	shows: Counted[];
}

export interface NameSource {
	service: string;
	page: string;
}

/** The text is null for a name that is left out. "seen" is the choice of a person, or 0. */
export interface Name {
	name: string;
	text: string | null;
	services: string[];
	seen: number;
}

export interface Names {
	show: number;
	title: string;
	answer: string;
	names: Name[];
	sources: NameSource[];
}

export interface Choice {
	id: string;
	recipient: string;
	purpose: string;
	address: string;
	sends: string;
	allowed: boolean;
}

export interface Shares {
	shares: Choice[];
}

export interface Line {
	id: number;
	at: number;
	what: string;
	who: string | null;
	about: string | null;
	result: 'done' | 'refused' | 'failed' | null;
}

export interface Lines {
	more: boolean;
	lines: Line[];
}

let signedOut = () => {};
/** What to do when the server says that the session has ended. */
export const onSignedOut = (then: () => void) => (signedOut = then);
export const sayOut = () => signedOut();

export async function get<T>(path: string): Promise<T> {
	const answer = await fetch(`/api/v1/${path}`);
	if (answer.status === 401) sayOut();
	if (!answer.ok) throw new Error(`${path} answered ${answer.status}`);
	return answer.json();
}
