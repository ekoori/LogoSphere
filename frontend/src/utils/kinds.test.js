import { describe, expect, it } from 'vitest';
import { kindBadge, kindChoice } from './kinds';
import { mapService } from './mappers';

describe('what an opening is about', () => {
    it('words the choices for an offer and a need', () => {
        expect(kindChoice('help', 'offer')).toBe('Time and help');
        expect(kindChoice('lend', 'need')).toBe('A thing to borrow');
        expect(kindChoice('give', 'need')).toBe('A thing');
    });

    it('badges help and loans, not plain things or unsaid ones', () => {
        expect(kindBadge('help', 'need')).toBe('Help wanted');
        expect(kindBadge('lend', 'offer')).toBe('To lend');
        expect(kindBadge('give', 'offer')).toBeNull();
        expect(kindBadge(null, 'offer')).toBeNull();
    });

    it('reads an older loan as lend, and help with its time', () => {
        expect(mapService({ service_id: 'a', borrow: true }).kind).toBe('lend');
        expect(mapService({ service_id: 'b' }).kind).toBeNull();
        const help = mapService({ service_id: 'c', kind: 'help', time_commitment: 'One-off' });
        expect([help.kind, help.timeCommitment]).toEqual(['help', 'One-off']);
    });
});
