import { describe, expect, it } from 'vitest';
import { splitLead, splitLinks } from './textLinks';

describe('splitLinks', () => {
    it('leaves text without addresses alone', () => {
        expect(splitLinks('Bring gloves.\nSaturday 9am')).toEqual(['Bring gloves.\nSaturday 9am']);
        expect(splitLinks('')).toEqual([]);
        expect(splitLinks(null)).toEqual([]);
    });

    it('opens pages on this site here', () => {
        expect(splitLinks('See https://logosphere.earth/how-it-works.')).toEqual([
            'See ',
            { url: 'https://logosphere.earth/how-it-works', shown: 'logosphere.earth/how-it-works', path: '/how-it-works' },
            '.',
        ]);
        expect(splitLinks('https://www.logosphere.earth')[0].path).toBe('/');
        expect(splitLinks('https://logosphere.earth?x=1')[0].path).toBe('/?x=1');
        expect(splitLinks('https://logosphere.earth/opening?id=3b#top')[0].path).toBe('/opening?id=3b#top');
    });

    it('keeps other sites as plain addresses', () => {
        const [link] = splitLinks('https://github.com/ekoori/LogoSphere');
        expect(link).toEqual({ url: 'https://github.com/ekoori/LogoSphere', shown: 'github.com/ekoori/LogoSphere', path: null });
        // A look-alike host is not this site.
        expect(splitLinks('https://logosphere.earth.example.com/x')[0].path).toBeNull();
        expect(splitLinks('https://fakelogosphere.earth/x')[0].path).toBeNull();
    });

    it('stops at sentence punctuation and brackets', () => {
        const pieces = splitLinks('(app: https://play.google.com/store/apps/details?id=earth.logosphere.app), thanks!');
        expect(pieces[1].url).toBe('https://play.google.com/store/apps/details?id=earth.logosphere.app');
        expect(pieces[2]).toBe('), thanks!');
    });

    it('finds every address and keeps the text between them', () => {
        const pieces = splitLinks('a https://logosphere.earth/about b\nhttps://logosphere.earth/tos');
        expect(pieces.map((p) => (typeof p === 'string' ? p : p.path))).toEqual(['a ', '/about', ' b\n', '/tos']);
    });

    it('ignores what only looks like an address', () => {
        expect(splitLinks('https:// nothing')).toEqual(['https:// nothing']);
        expect(splitLinks('http://localhost')).toEqual(['http://localhost']);
        expect(splitLinks('javascript:alert(1)')).toEqual(['javascript:alert(1)']);
    });
});

describe('splitLead', () => {
    it('keeps a one-paragraph description whole', () => {
        expect(splitLead('Fixing bikes.\nEvery Saturday.')).toEqual({ lead: 'Fixing bikes.\nEvery Saturday.', rest: null });
        expect(splitLead('  This is it  ')).toEqual({ lead: 'This is it', rest: null });
        expect(splitLead(null)).toEqual({ lead: '', rest: null });
    });

    it('splits at the first blank line', () => {
        expect(splitLead('We grow food.\n\nHow to help:\n1. Come\n\nMore later.')).toEqual(
            { lead: 'We grow food.', rest: 'How to help:\n1. Come\n\nMore later.' });
        expect(splitLead('Lead.\r\n \t\r\nRest.')).toEqual({ lead: 'Lead.', rest: 'Rest.' });
    });
});
