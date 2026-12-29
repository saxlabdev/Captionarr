// The episodes of the library, put together by show.

import type { Item } from './api';
import { show, standing, type Mark } from './words';

export interface Group {
	/** The lowest number of its episodes. It is in the address of its page. */
	id: number;
	show: number | null;
	name: string;
	items: Item[];
}

const natural = new Intl.Collator('en', { numeric: true });
const film = (item: Item) => item.season === null && item.episode === 'Film';
const key = (item: Item) => (item.show === null ? `title ${item.work ?? ''}` : item.show);
const made = (item: Item) => item.state === 'idle' && item.subtitle;

/** By name. Videos that nobody named yet come last. */
export function groups(items: Iterable<Item>): Group[] {
	return [...Map.groupBy(items, key).values()]
		.map((all) => ({
			id: Math.min(...all.map((i) => i.id)),
			show: all[0]!.show,
			name: show(all[0]),
			items: all.sort((a, b) => (a.season ?? 0) - (b.season ?? 0) || natural.compare(a.episode ?? '', b.episode ?? '') || a.id - b.id)
		}))
		.sort((a, b) => Number(a.items[0]!.work === null) - Number(b.items[0]!.work === null) || natural.compare(a.name, b.name) || a.id - b.id);
}

export function sum(group: Group): string {
	const [first] = group.items;
	if (group.items.length === 1 && film(first!)) return `Film · ${standing(first!).text}`;
	if (first!.work === null) return `${group.items.length} ${group.items.length === 1 ? 'video' : 'videos'}`;
	return `${group.items.filter(made).length} of ${group.items.length} done`;
}

/** What a person should see from afar, if there is anything. */
export function news(group: Group): { mark: Mark; text: string } | null {
	if (group.items.some((i) => i.state === 'attention')) return { mark: 'attention', text: 'Needs you' };
	const open = group.items.reduce((n, i) => n + i.open, 0);
	if (open) return { mark: 'doubt', text: `${open} to check` };
	return group.items.some((i) => i.state === 'working') ? { mark: 'working', text: 'Working' } : null;
}
