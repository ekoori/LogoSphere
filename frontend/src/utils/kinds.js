// What an opening is about (server: app/models/openings.py KINDS): time and help, a thing to give, a thing to lend.
// Older openings may not say (kind null): they show as before.

export const KINDS = ['help', 'give', 'lend'];

/** The words for each choice on the form, for an offer or a need. */
export const kindChoice = (kind, type) => ({
    help: 'Time and help',
    give: type === 'need' ? 'A thing' : 'A thing to give',
    lend: type === 'need' ? 'A thing to borrow' : 'A thing to lend',
}[kind]);

/** The small badge beside an opening's title; none for a thing to give, which is the plain case. */
export const kindBadge = (kind, type) => ({
    help: type === 'need' ? 'Help wanted' : 'Help offered',
    lend: type === 'need' ? 'To borrow' : 'To lend',
}[kind] || null);

export const TIME_PICKS = ['One-off', 'About 2 h a week', 'A few hours a month', 'Flexible'];
export const TIME_MAX = 60;
