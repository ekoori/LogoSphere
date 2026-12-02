package com.krbavcic.logosphere.core.logic

import com.krbavcic.logosphere.core.model.Checklist
import com.krbavcic.logosphere.core.model.ChecklistItem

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

    /** Everything to tick for an opening: its own items, then its group checklist's, each once. */
    fun allToTick(requirements: List<String>, checklist: Checklist?): List<String> =
        (requirements + checklist?.items.orEmpty().map { it.words }).distinct()

    /** The documents a checklist's items link, by the item's words. */
    fun linkedDocuments(checklist: Checklist?): Map<String, ChecklistItem> =
        checklist?.items.orEmpty().filter { it.documentId != null }.associateBy { it.words }

    /** A checklist's items as the editor's rows give them: words tidied, blank rows gone. */
    fun checklistItems(rows: List<ChecklistItem>): List<ChecklistItem> =
        rows.map { it.copy(words = it.words.trim().split(Regex("\\s+")).joinToString(" ")) }.filter { it.words.isNotEmpty() }

    /** Ticking again after it asked for more: what was ticked before (not missing) and what is ticked now. */
    fun ticksToSend(requirements: List<String>, missing: List<String>, tickedNow: Set<String>): List<String> =
        requirements.filter { it !in missing || it in tickedNow }
}
