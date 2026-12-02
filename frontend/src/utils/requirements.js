// What an opening asks of whoever takes it up (the server's app/utils/requirements.py).
export const REQ_MAX = 20;
export const REQ_WORDS = 200;

/** Lines as the server keeps them: spaces tidied, blank and repeated lines gone. */
export function parseLines(text) {
    const out = [];
    (text || '').split('\n').forEach((line) => {
        const words = line.replace(/\s+/g, ' ').trim();
        if (words && !out.includes(words)) out.push(words);
    });
    return out;
}

export function requirementsProblem(items) {
    if (items.length > REQ_MAX) return `At most ${REQ_MAX} things to tick.`;
    if (items.some((i) => i.length > REQ_WORDS)) return `Each one is at most ${REQ_WORDS} characters.`;
    return null;
}

export const sameItems = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);

/**
 * What to send when ticking again after the opening asked for more: everything it asks now
 * that was ticked before (not missing) or is ticked now.
 */
export function ticksToSend(requirements, missing, tickedNow) {
    return requirements.filter((r) => !missing.includes(r) || tickedNow.includes(r));
}
