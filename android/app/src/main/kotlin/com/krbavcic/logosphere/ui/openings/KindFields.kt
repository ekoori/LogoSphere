package com.krbavcic.logosphere.ui.openings

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import com.krbavcic.logosphere.core.logic.Kinds

/** "What is it?": time and help, a thing to give, a thing to lend (the site's KindPicker). */
@Composable
fun KindChooser(isOffer: Boolean, kind: String?, onKind: (String) -> Unit, modifier: Modifier = Modifier) {
    Column(modifier.selectableGroup()) {
        Text("What is it?", style = MaterialTheme.typography.titleSmall)
        Kinds.ALL.forEach { k ->
            Row(
                Modifier
                    .fillMaxWidth()
                    .heightIn(min = 48.dp)
                    .selectable(selected = kind == k, role = Role.RadioButton) { onKind(k) },
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                RadioButton(selected = kind == k, onClick = null)
                Text(Kinds.choice(k, isOffer), style = MaterialTheme.typography.bodyLarge)
            }
        }
    }
}

/** Help only: about how much time, in words, with a few quick picks. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TimeField(time: String, onTime: (String) -> Unit, modifier: Modifier = Modifier) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        OutlinedTextField(
            value = time,
            onValueChange = { onTime(it.take(Kinds.TIME_MAX)) },
            label = { Text("How much time? (optional)") },
            placeholder = { Text("About 2 h a week") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
            modifier = Modifier.fillMaxWidth(),
        )
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Kinds.TIME_PICKS.forEach { pick ->
                FilterChip(selected = time == pick, onClick = { onTime(pick) }, label = { Text(pick) })
            }
        }
    }
}
