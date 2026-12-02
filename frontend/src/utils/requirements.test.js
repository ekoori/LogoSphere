import { expect, test } from 'vitest';
import {
    allToTick, checklistItems, linkedDocuments, parseLines, requirementsProblem, sameItems, ticksToSend,
} from './requirements';

test('lines are tidied like the server keeps them', () => {
    expect(parseLines('18 or older\n\n  Bring   gloves \n18 or older')).toEqual(['18 or older', 'Bring gloves']);
    expect(parseLines('')).toEqual([]);
});

test('too many or too long is said before sending', () => {
    expect(requirementsProblem(Array.from({ length: 21 }, (_, i) => `n${i}`))).toMatch(/At most 20/);
    expect(requirementsProblem(['x'.repeat(201)])).toMatch(/200/);
    expect(requirementsProblem(['Bring gloves'])).toBeNull();
});

test('ticking again sends what was ticked before and what is ticked now', () => {
    expect(ticksToSend(['A', 'B', 'C'], ['C'], ['C'])).toEqual(['A', 'B', 'C']);
    expect(ticksToSend(['A', 'B', 'C'], ['B', 'C'], ['C'])).toEqual(['A', 'C']);
    expect(sameItems(['A'], ['A'])).toBe(true);
    expect(sameItems(['A'], ['A', 'B'])).toBe(false);
});

test("a checklist's items join the opening's own, each once", () => {
    const checklist = { items: [
        { words: '18 or older', document_id: null },
        { words: "I've read the safety note", document_id: 'd1', document_title: 'Site safety' },
    ] };
    expect(allToTick(['Bring gloves', '18 or older'], checklist))
        .toEqual(['Bring gloves', '18 or older', "I've read the safety note"]);
    expect(allToTick(['Bring gloves'], null)).toEqual(['Bring gloves']);
    expect(linkedDocuments(checklist)).toEqual({ "I've read the safety note": { id: 'd1', title: 'Site safety' } });
});

test("the checklist editor's rows become items, blank ones dropped", () => {
    expect(checklistItems([
        { words: '  Read   it ', documentId: 'd1' }, { words: '   ', documentId: '' }, { words: 'Gloves', documentId: '' },
    ])).toEqual([{ words: 'Read it', document_id: 'd1' }, { words: 'Gloves', document_id: null }]);
});
