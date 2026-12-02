package com.krbavcic.logosphere.core.logic

/**
 * What an opening asks of whoever takes it up (the server's app/utils/requirements.py; the
 * site's utils/requirements.js). A tick is the person's own word, not a check.
 */
object Requirements {
    const val MAX = 20
    const val WORDS = 200

    /** Lines as the server keeps them: spaces tidied, blank and repeated lines gone. */
    fun parseLines(text: String): List<String> =
        text.lines().map { it.trim().split(Regex("\\s+")).joinToString(" ") }.filter { it.isNotEmpty() }.distinct()

    fun problem(items: List<String>): String? = when {
        items.size > MAX -> "At most $MAX things to tick."
        items.any { it.length > WORDS } -> "Each one is at most $WORDS characters."
        else -> null
    }

    /** Ticking again after it asked for more: what was ticked before (not missing) and what is ticked now. */
    fun ticksToSend(requirements: List<String>, missing: List<String>, tickedNow: Set<String>): List<String> =
        requirements.filter { it !in missing || it in tickedNow }
}
