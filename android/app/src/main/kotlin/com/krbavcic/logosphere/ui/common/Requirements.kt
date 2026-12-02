package com.krbavcic.logosphere.ui.common

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import com.krbavcic.logosphere.core.logic.Dates
import com.krbavcic.logosphere.core.model.Checklist
import com.krbavcic.logosphere.core.model.ChecklistItem
import com.krbavcic.logosphere.core.model.Tick

// What an opening asks of whoever takes it up, and the ticks (core's Requirements; the site's Requirements.js).

/** The poster's side: a few lines whoever takes it up ticks first. */
@Composable
fun RequirementsField(text: String, onText: (String) -> Unit, modifier: Modifier = Modifier) {
    OutlinedTextField(
        value = text,
        onValueChange = onText,
        label = { Text("Anything to tick first? (optional)") },
        placeholder = { Text("One per line, like:\n18 or older\nBring gloves") },
        supportingText = { Text("Whoever takes it up ticks each one. A tick is their own word: LogoSphere doesn't check it.") },
        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
        modifier = modifier.fillMaxWidth().heightIn(min = 96.dp),
    )
}

/** Tick boxes, one per item; [documents]: an item's linked document by its words, opened with [onOpenDocument]. */
@Composable
fun TickBoxes(
    items: List<String>,
    ticked: List<String>,
    onChange: (List<String>) -> Unit,
    modifier: Modifier = Modifier,
    lead: String = "Tick each one first",
    documents: Map<String, ChecklistItem> = emptyMap(),
    onOpenDocument: (String) -> Unit = {},
) {
    Column(modifier) {
        Text(lead, style = MaterialTheme.typography.titleSmall)
        items.forEach { item ->
            CheckRow(item, item in ticked, { on -> onChange(if (on) ticked + item else ticked - item) })
            documents[item]?.documentId?.let { id -> DocumentLink(documents[item]?.documentTitle, { onOpenDocument(id) }) }
        }
        MetaText("Your tick is your word. LogoSphere doesn't check it.", maxLines = 2)
    }
}

/** What an opening asks, for whoever reads it. */
@Composable
fun RequirementsList(items: List<String>, modifier: Modifier = Modifier) {
    if (items.isEmpty()) return
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text("Asked of whoever takes it up", style = MaterialTheme.typography.titleSmall)
        items.forEach { Text("•  $it", style = MaterialTheme.typography.bodyMedium) }
    }
}

/** What someone ticked (words as they were then, and when), and what is still to tick. */
@Composable
fun TicksShown(ticks: List<Tick>, missing: List<String> = emptyList(), modifier: Modifier = Modifier, lead: String? = null) {
    if (ticks.isEmpty() && missing.isEmpty()) return
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        lead?.let { Text(it, style = MaterialTheme.typography.titleSmall) }
        ticks.forEach { tick ->
            val on = tick.tickedAt?.let { " · ${Dates.shortDay(it)}" }.orEmpty()
            Text("✓  ${tick.words}$on", style = MaterialTheme.typography.bodyMedium)
        }
        if (missing.isNotEmpty()) {
            Text(
                "Not ticked yet: ${missing.joinToString("; ")}",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.error,
            )
        }
    }
}

/** "📄 Its title", under an item that links a document. */
@Composable
private fun DocumentLink(title: String?, onClick: () -> Unit) {
    Text(
        "📄  ${title ?: "Read it"}",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.primary,
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(start = 40.dp, top = 2.dp, bottom = 6.dp),
    )
}

/** A checklist's items, a linked document openable. */
@Composable
fun ChecklistItems(checklist: Checklist, onOpenDocument: (String) -> Unit, modifier: Modifier = Modifier) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        checklist.items.forEach { item ->
            Text("•  ${item.words}", style = MaterialTheme.typography.bodyMedium)
            item.documentId?.let { id -> DocumentLink(item.documentTitle, { onOpenDocument(id) }) }
        }
    }
}

/** On an opening, for whoever reads it: the group checklist it carries. */
@Composable
fun ChecklistShown(checklist: Checklist?, onOpenDocument: (String) -> Unit, modifier: Modifier = Modifier) {
    if (checklist == null) return
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        val whose = checklist.groupName?.let { "$it’s checklist" } ?: "Checklist"
        Text("$whose: ${checklist.title}", style = MaterialTheme.typography.titleSmall)
        ChecklistItems(checklist, onOpenDocument)
    }
}
