package com.krbavcic.logosphere.ui.documents

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.krbavcic.logosphere.core.model.DocumentSummary
import com.krbavcic.logosphere.ui.common.CheckRow

/** The documents an opening attaches: read them first. */
@Composable
fun AttachedDocuments(documents: List<DocumentSummary>, modifier: Modifier = Modifier, onOpen: (String) -> Unit) {
    if (documents.isEmpty()) return
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text("Read first", style = MaterialTheme.typography.titleSmall)
        documents.forEach { doc ->
            Text(
                "📄  ${doc.title}",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.primary,
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { onOpen(doc.id) }
                    .padding(vertical = 6.dp),
            )
        }
    }
}

/** Which of its group's documents an opening attaches. Nothing shows when the group has none. */
@Composable
fun DocumentPicker(choices: List<DocumentSummary>, chosen: List<String>, onChange: (List<String>) -> Unit, modifier: Modifier = Modifier) {
    if (choices.isEmpty()) return
    Column(modifier) {
        Text("Attach documents (optional)", style = MaterialTheme.typography.titleSmall)
        choices.forEach { doc ->
            val label = doc.title + doc.groupName?.let { " · $it" }.orEmpty()
            CheckRow(label, doc.id in chosen, { on -> onChange(if (on) chosen + doc.id else chosen - doc.id) })
        }
    }
}
