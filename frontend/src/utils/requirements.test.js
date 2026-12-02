import { expect, test } from 'vitest';
import { parseLines, requirementsProblem, sameItems, ticksToSend } from './requirements';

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
