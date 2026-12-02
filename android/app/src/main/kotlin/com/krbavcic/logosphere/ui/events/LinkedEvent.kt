package com.krbavcic.logosphere.ui.events

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.krbavcic.logosphere.core.logic.Events
import com.krbavcic.logosphere.core.model.EventBrief
import com.krbavcic.logosphere.ui.LocalAppContainer
import com.krbavcic.logosphere.ui.common.LinkText
import com.krbavcic.logosphere.ui.common.MetaText
import kotlin.coroutines.cancellation.CancellationException

// A Help opening's link to an event (docs/plans/2026-12-02-volunteering-design.md, section 6): only a link,
// shown on both. Saying going stays on the event; taking up the opening stays an acceptance.

/** On the opening: the event it is for, its next date and spots left. */
@Composable
fun LinkedEvent(event: EventBrief?, onOpen: (String) -> Unit, modifier: Modifier = Modifier) {
    if (event == null) return
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text("For the event", style = MaterialTheme.typography.titleSmall)
        LinkText("📅  ${event.title}", { onOpen(event.id) }, Modifier.padding(vertical = 4.dp))
        when {
            event.cancelled -> MetaText("Cancelled")
            event.next != null -> MetaText(Events.nextText(event.next!!), maxLines = 2)
            else -> MetaText("It's over")
        }
    }
}

/** An event the poster could link: theirs to organise, or the one linked now. */
data class EventChoice(val id: String, val title: String)

/**
 * Which event a Help opening is for: one its poster organises, or none. [current] stays a choice even
 * when it no longer would be (over, say). Nothing shows when there is nothing to choose.
 */
@Composable
fun EventPicker(chosen: String?, onChange: (String?) -> Unit, current: EventBrief? = null, modifier: Modifier = Modifier) {
    val api = LocalAppContainer.current.api
    val mine by produceState(emptyList<EventChoice>()) {
        value = try {
            api.events().filter { it.canManage && !it.cancelled }.map { EventChoice(it.id, it.title) }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            emptyList()
        }
    }
    val choices = current?.takeIf { now -> mine.none { it.id == now.id } }
        ?.let { listOf(EventChoice(it.id, it.title)) + mine } ?: mine
    if (choices.isEmpty()) return
    Column(modifier.selectableGroup()) {
        Text("An event it is for (optional)", style = MaterialTheme.typography.titleSmall)
        (listOf<EventChoice?>(null) + choices).forEach { choice ->
            Row(
                Modifier
                    .fillMaxWidth()
                    .selectable(selected = chosen == choice?.id, onClick = { onChange(choice?.id) }, role = Role.RadioButton)
                    .padding(vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                RadioButton(selected = chosen == choice?.id, onClick = null)
                Text(choice?.title ?: "None", style = MaterialTheme.typography.bodyLarge, modifier = Modifier.padding(start = 8.dp))
            }
        }
        MetaText("Only a link: people still say going on the event, and take up the opening here.", maxLines = 3)
    }
}
