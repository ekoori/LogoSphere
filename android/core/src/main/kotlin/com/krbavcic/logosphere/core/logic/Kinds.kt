package com.krbavcic.logosphere.core.logic

/**
 * What an opening is about: time and help, a thing to give, a thing to lend (the server's
 * app/models/openings.py KINDS; the site's utils/kinds.js). Older openings may not say.
 */
object Kinds {
    const val HELP = "help"
    const val GIVE = "give"
    const val LEND = "lend"
    val ALL = listOf(HELP, GIVE, LEND)

    const val TIME_MAX = 60
    val TIME_PICKS = listOf("One-off", "About 2 h a week", "A few hours a month", "Flexible")

    /** The words for each choice on the form. */
    fun choice(kind: String, isOffer: Boolean): String = when (kind) {
        HELP -> "Time and help"
        GIVE -> if (isOffer) "A thing to give" else "A thing"
        LEND -> if (isOffer) "A thing to lend" else "A thing to borrow"
        else -> kind
    }

    /** The small badge beside an opening's title; none for a thing to give, which is the plain case. */
    fun badge(kind: String?, isOffer: Boolean): String? = when (kind) {
        HELP -> if (isOffer) "Help offered" else "Help wanted"
        LEND -> if (isOffer) "To lend" else "To borrow"
        else -> null
    }

    /** What to send for the time a help opening takes: words, trimmed, or nothing. */
    fun timeToSend(kind: String?, time: String): String? =
        if (kind == HELP) time.trim().split(Regex("\\s+")).joinToString(" ").takeIf { it.isNotEmpty() }?.take(TIME_MAX) else null
}
