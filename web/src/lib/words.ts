// How things are called on the pages.

import type { Episode, Item, Job, Reason, Seen, Sound, Source, Work } from './api';

export type Mark = 'working' | 'attention' | 'waiting' | 'done' | 'doubt' | 'new';

export const show = (item: Item | undefined) => item?.work ?? 'Not named yet';

export function episode(item: Item | undefined, id: number): string {
	if (!item || (item.season === null && item.episode === null)) return `Video ${id}`;
	if (item.season === null) return item.episode ?? `Video ${id}`;
	return `Season ${item.season}, episode ${item.episode ?? '?'}`;
}

export function standing(item: Item): { mark: Mark; text: string } {
	if (item.state === 'working') return { mark: 'working', text: 'Working' };
	if (item.state === 'attention') return { mark: 'attention', text: 'Needs you' };
	if (item.state === 'waiting') return { mark: 'waiting', text: 'Waiting' };
	if (item.open) return { mark: 'doubt', text: `Done, ${item.open} to check` };
	return item.subtitle ? { mark: 'done', text: 'Done' } : { mark: 'new', text: 'New' };
}

const NO_POSTERS: Record<string, (name: string) => string> = {
	off: (name) => `Posters from ${name} are off until you allow them.`,
	address: (name) => `Captionarr may not use the address for ${name}. Plain http works for the home network only.`,
	full: () => 'There are more posters than Captionarr keeps in memory, so some are missing.',
	key: (name) => `${name} did not accept its key, or there is none. Put it into ${name.toLowerCase()}.key in the config folder.`,
	away: (name) => `${name} does not answer, so its posters may be missing.`,
	answer: (name) => `${name} gave an answer that Captionarr does not understand, so its posters may be missing.`
};
export const noPosters = (source: Source) => NO_POSTERS[source.state]?.(source.name) ?? '';

const ACTIONS: Record<string, string> = {
	speech: 'Listening to the dub',
	subtitle: 'Writing the subtitle',
	video: 'Putting the subtitle into the video'
};
export const action = (job: Job) => ACTIONS[job.action] ?? job.action;
export const finished = (job: Job) => (job.action === 'video' ? 'Video with the subtitle' : 'Subtitle written');

const REASONS: Record<string, string> = {
	unverified_delivery: 'The subtitle at the destination is not the one Captionarr wrote last, so it was left alone.',
	not_playable: 'The finished video could not be played.',
	not_shown: 'The subtitle did not appear in the picture.',
	another_worker: 'Another process was already working on it.',
	coverage: 'Part of the speech has no words.',
	repetition: 'The same words were heard over and over.',
	hallucination: 'Words were heard where nobody speaks.',
	sync: 'The words do not fit the picture in time.'
};
export const FILES = 'Captionarr cannot use one of its files, so nothing was done. Its log says which one.';

export const reason = (job: Job) =>
	REASONS[job.reason ?? ''] ??
	(job.reason && job.reason !== 'other' ? `It stopped: ${job.reason.replaceAll('_', ' ')}.` : 'It stopped, and nobody noted why.');

const ASKS: Record<string, string> = {
	is_it_anime: 'Is it anime?',
	captions_doubtful: 'It may already have captions of its English dub.',
	captions_beside: 'A subtitle file beside it already matches the English dub.',
	performance_unknown: 'It is unclear which English sound to use.',
	audio_unclear: 'No sound says that it is English.',
	chosen_dub_missing: 'The sound that was chosen is not in this file.',
	other_episode: 'The same picture is known as another episode.',
	two_videos: 'Two different videos are said to be this episode.',
	which_episode: 'Its name does not say which episode it is.',
	which_show: 'Its name or numbers fit more than one show.'
};
const SOUND = ['performance_unknown', 'audio_unclear', 'chosen_dub_missing'];
export const asks = (reason: string) => ASKS[reason] ?? `It asks: ${reason.replaceAll('_', ' ')}.`;
/** What no answer for the show settles, and what helps then. */
export function otherwise(reasons: string[], yes: string | null): string[] {
	const settled = yes === 'on' ? ['is_it_anime', 'captions_beside', 'captions_doubtful'] : yes ? ['is_it_anime'] : [];
	const left = reasons.filter((reason) => !settled.includes(reason));
	const sound = left.some((reason) => SOUND.includes(reason));
	const twice = left.includes('two_videos');
	const rest = left.some((reason) => !SOUND.includes(reason) && reason !== 'two_videos');
	return [
		...(sound ? ['Choose its sound below, under "Which sound is the English dub?".'] : []),
		...(twice ? ['Correct the answer for the video that you named, under Answered.'] : []),
		...(rest ? ['For the rest, only leaving it out helps for now.'] : [])
	];
}
export const named = (one: { title: string | null; year: number | null }) =>
	(one.title ?? '') + (one.year ? ` (${one.year})` : '');
export const place = (season: number | null, episode: string) =>
	season === null ? (/^\d/.test(episode) ? `Episode ${episode}` : episode) : `Season ${season}, episode ${episode}`;
export const GIVEN = {
	on: 'Make subtitles, also with official captions',
	belongs: 'Make subtitles',
	off: 'Leave out'
};
const LANGUAGES = new Intl.DisplayNames('en', { type: 'language', fallback: 'none' });
function language(code: string): string {
	try {
		return LANGUAGES.of(code) ?? code;
	} catch {
		return code; // a file may say anything
	}
}
const CHANNELS: Record<number, string> = { 1: 'mono', 2: 'stereo', 6: '5.1', 8: '7.1' };
/** One sound of a video: "2: English, stereo, commentary". Its title comes from the file and is shown on its own. */
export const sound = (one: Sound) =>
	`${one.position + 1}: ` +
	[
		one.language ? language(one.language) : 'no language given',
		CHANNELS[one.channels] ?? `${one.channels} channels`,
		...(one.kind ? [one.kind === 'commentary' ? 'a commentary' : 'describes the picture'] : [])
	].join(', ');
const STANDS: Record<string, string> = {
	official_captions: 'Has official captions',
	not_anime: 'Is not anime',
	still_copying: 'Is still being copied',
	not_read: 'Was not read yet',
	incomplete_video: 'Is not complete',
	no_audio: 'Has no sound',
	no_english_audio: 'Has no English sound'
};
const WHY: Record<string, string> = {
	'done made': 'A subtitle was made',
	'ready no_captions': 'Gets a subtitle, not made yet',
	'ready chosen': 'Gets a subtitle because you said so, not made yet',
	'waiting still_copying': 'New or just changed, so Captionarr waits until the file stays the same',
	'waiting not_read': 'Not looked at yet',
	'waiting incomplete_video': 'The file is not complete, has no length, or changed while it was read',
	'skipped extra': 'An extra, such as a trailer',
	'skipped not_anime': 'Not anime',
	'skipped chosen': 'You left it out',
	'skipped official_captions': 'Already has official captions of its English dub',
	'skipped no_audio': 'Has no sound',
	'skipped no_english_audio': 'Has no English dub',
	'held unreadable': 'The file cannot be read',
	'held no_picture': 'The file has no picture',
	'held too_slow': 'Reading it took too long. It is tried again after a restart'
};
/** Why the videos of one group have a subtitle or none. */
export const why = (one: Reason) =>
	WHY[`${one.state} ${one.reason}`] ??
	(one.state === 'asks' ? asks(one.reason) : `It stopped: ${one.reason.replaceAll('_', ' ')}`).replace(/\.$/, '');
const GROUPS: Record<Reason['state'], Mark> = {
	done: 'done', ready: 'waiting', waiting: 'waiting', skipped: 'new', asks: 'doubt', held: 'attention'
};
export const groupMark = (one: Reason) => GROUPS[one.state];
export const seen = (one: Seen) =>
	one.title === null ? (one.name ?? '') : `${named(one)}${one.episode === null ? '' : ` · ${place(one.season, one.episode)}`}`;
export const stands = (one: Episode) =>
	one.reasons
		.map((r) => (r === 'chosen' ? (one.ready ? 'Gets subtitles' : 'Left out') : r === 'no_captions' ? 'Gets subtitles' : (ASKS[r] ?? STANDS[r] ?? 'Cannot be read')))
		.join(' ');
const NOT_KEPT: Record<string, string> = {
	changed: 'This has changed in the meantime, so nothing was kept. The list is up to date now.',
	title: 'This is no title. Nothing was kept.',
	episode: 'Write the episode like S01E05, S01E05-E06, E12, OVA 1 or film. Nothing was kept.',
	same_title: 'Two shows have this title. Choose one of them in the list.',
	name: 'This is no name. It needs a letter and at most 120 signs. Nothing was kept.',
	many: 'That would be more than 2000 names for this show. Nothing was kept.',
	size: 'That is too much at once, so nothing was kept. Add it in parts.',
	version: 'Another version of Captionarr wrote this library, so nothing was kept. Use the same version for both.',
	silent: 'Captionarr does not answer, so it is not known whether this was kept.',
	files: FILES
};
export const notKept = (why: string) => NOT_KEPT[why] ?? 'That did not work. Nothing was kept.';

const HOLDS: Record<string, string> = {
	videos_away: 'videos are away or still being copied.',
	closed: 'the folder for the subtitles cannot be written to.',
	not_allowed: 'the speech service has to be allowed first, on the page Access.',
	service_away: 'the speech service does not answer or is busy.',
	names_away: 'a service for character names does not answer. The videos that are left wait for it, for about an hour at most.',
	key: 'the key file for the speech service is missing or has another key. Copy speech.key from that computer into the config folder.',
	clock: 'the clock of this computer and the one of the speech service differ.',
	model: 'the speech model is missing or does not run here.',
	repair_key: 'the key for OpenRouter is missing or not valid. Put it into openrouter.key in the config folder.',
	repair_off: 'OpenRouter, which repairs misheard lines, has to be allowed first, on the page Access.',
	repair_credit: 'your account at OpenRouter has no credit left.',
	repair_limit: 'the spending limit for the repair of lines is reached. It goes on by itself once there is room again.',
	repair_away: 'OpenRouter does not answer.',
	another_run: 'another run is at work, or was stopped less than 15 minutes ago.',
	trouble: 'the log of the Captionarr container says why.'
};
const QUIET = ['idle', 'working', 'nothing'];
/** Why nothing goes on although it was asked for, or could not if it were. */
export function holds(work: Work, going: boolean): string {
	if (work.worker === null) return `The program that makes subtitles does not run. ${going ? 'It goes on' : 'Your answer counts'} once the Captionarr container runs, or run_library.py without one.`;
	if (QUIET.includes(work.worker)) return '';
	const why = HOLDS[work.worker] ?? HOLDS.trouble; // a newer version may have more words
	return `${going ? 'It waits' : 'Not ready yet'}: ${why}`;
}

/** Roughly how long all that is left takes. Longer times are said less exactly. */
export function lasts(hours: number): string {
	const some = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;
	if (hours < 1) return some(Math.max(1, Math.round(hours * 60)), 'minute');
	return hours < 48 ? some(Math.round(hours), 'hour') : some(Math.round(hours / 24), 'day');
}

const LINES: Record<string, string> = {
	set_up: 'Set up',
	sign_in: 'Sign-in',
	prove: 'Password typed again',
	sign_out: 'Sign-out',
	sign_out_everywhere: 'Sign-out everywhere',
	reset: 'Reset on the computer',
	allow: 'Sharing allowed',
	forbid: 'Sharing stopped',
	send: 'Something was sent',
	answer: 'Question answered'
};
export const KINDS = Object.entries(LINES);
export const line = (what: string) => LINES[what] ?? what;
export const outcome = (result: string | null) =>
	({ done: '', refused: 'Refused', failed: 'Failed' })[result ?? ''] ?? 'Not known whether it was finished';

export function clock(seconds: number): string {
	const whole = Math.max(0, Math.floor(seconds));
	const [h, m, s] = [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60];
	return (h ? `${h}:${String(m).padStart(2, '0')}` : `${m}`) + `:${String(s).padStart(2, '0')}`;
}

const relative = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });
export function ago(then: number, now: number): string {
	const seconds = Math.min(0, then - now);
	for (const [unit, size] of [['day', 86400], ['hour', 3600], ['minute', 60]] as const)
		if (-seconds >= size) return relative.format(Math.ceil(seconds / size), unit);
	return 'just now';
}
