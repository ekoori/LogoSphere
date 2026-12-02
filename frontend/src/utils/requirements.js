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

/** Everything to tick for an opening: its own items, then its group checklist's, each once. */
export function allToTick(requirements, checklist) {
    const out = [...(requirements || [])];
    (checklist?.items || []).forEach((item) => {
        if (!out.includes(item.words)) out.push(item.words);
    });
    return out;
}

/** The documents a checklist's items link, by the item's words: {words: {id, title}}. */
export function linkedDocuments(checklist) {
    const out = {};
    (checklist?.items || []).forEach((item) => {
        if (item.document_id) out[item.words] = { id: item.document_id, title: item.document_title };
    });
    return out;
}

/** A checklist's items as the server takes them, from the editor's rows: blank rows go. */
export function checklistItems(rows) {
    return rows
        .map((row) => ({ words: row.words.replace(/\s+/g, ' ').trim(), document_id: row.documentId || null }))
        .filter((row) => row.words);
}
