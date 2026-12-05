// Web addresses in plain text that members wrote (an opening's description),
// so they can be shown as links. Only http(s) addresses count; punctuation
// that ends a sentence stays outside the link.
const ADDRESS = /\bhttps?:\/\/[^\s<>"]+/gi;
const TRAILING = /[.,;:!?)\]'"’”]+$/;
const OWN = /^https?:\/\/(www\.)?logosphere\.earth(?=[/?#]|$)/i;

// The text as pieces: strings, and { url, shown, path } for each address.
// `path` is set when the address is a page on this site, so it can open here.
export function splitLinks(text) {
    const pieces = [];
    const s = text || '';
    let at = 0;
    for (const m of s.matchAll(ADDRESS)) {
        const trail = m[0].match(TRAILING);
        const url = trail ? m[0].slice(0, -trail[0].length) : m[0];
        if (!/^https?:\/\/[^/?#]+\.[^/?#]+/i.test(url)) continue;   // no host to go to
        if (m.index > at) pieces.push(s.slice(at, m.index));
        const own = url.match(OWN);
        let path = null;
        if (own) {
            path = url.slice(own[0].length) || '/';
            if (!path.startsWith('/')) path = `/${path}`;
        }
        pieces.push({ url, shown: url.replace(/^https?:\/\/(www\.)?/i, ''), path });
        at = m.index + url.length;
    }
    if (at < s.length) pieces.push(s.slice(at));
    return pieces;
}
