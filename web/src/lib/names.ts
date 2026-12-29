// Names out of a text that somebody copied, for example from a list on a wiki. The page shows what it found before
// anything is sent, and captionarr/shownames.py checks it again.

const LONGEST = 120; // as in captionarr/glossary.py
const BRACKETS = /\s*[([（【][^)\]）】]*[)\]）】]/g; // another spelling, a voice, a footnote
const FRONT = /^(?:[\s•●◦▪‣·*+–—-]+|\d+[.)]\s+)+/u;

export function namesIn(text: string): string[] {
	const found = text.split(/[\r\n]+/).flatMap((line) =>
		line
			.replace(BRACKETS, '')
			.split(/[\t,;、]+/)
			.map((part) => part.replace(FRONT, '').split(/\s[-–—]\s/)[0]!.replace(/\s+/g, ' ').replace(/\s*:$/, '').trim())
	);
	return [...new Set(found)].filter((name) => /\p{L}/u.test(name) && [...name].length <= LONGEST);
}
