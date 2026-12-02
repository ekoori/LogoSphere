package com.krbavcic.logosphere.ui.documents

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.krbavcic.logosphere.AppContainer
import com.krbavcic.logosphere.core.logic.Dates
import com.krbavcic.logosphere.core.logic.Requirements
import com.krbavcic.logosphere.core.model.Checklist
import com.krbavcic.logosphere.core.model.ChecklistItem
import com.krbavcic.logosphere.core.model.ChecklistList
import com.krbavcic.logosphere.core.model.DocumentSummary
import com.krbavcic.logosphere.core.model.GroupTick
import com.krbavcic.logosphere.data.Change
import com.krbavcic.logosphere.ui.LoadViewModel
import com.krbavcic.logosphere.ui.LocalAppContainer
import com.krbavcic.logosphere.ui.LocalNavigator
import com.krbavcic.logosphere.ui.common.BackTopBar
import com.krbavcic.logosphere.ui.common.BrandCard
import com.krbavcic.logosphere.ui.common.ChecklistItems
import com.krbavcic.logosphere.ui.common.EmptyNote
import com.krbavcic.logosphere.ui.common.LoadContent
import com.krbavcic.logosphere.ui.common.MetaText
import com.krbavcic.logosphere.ui.common.PrimaryAction
import com.krbavcic.logosphere.ui.common.ReallyDialog
import com.krbavcic.logosphere.ui.common.Refreshable
import com.krbavcic.logosphere.ui.common.ScreenPadding
import com.krbavcic.logosphere.ui.common.SnackbarMessages
import com.krbavcic.logosphere.ui.common.TicksShown
import com.krbavcic.logosphere.ui.common.readable
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope

// An alliance's or project's checklists (backend/app/utils/checklists.py): its managers make, change and remove
// them here; and who ticked them, for its managers. The site has these as tabs of the management page.

private const val TITLE_MAX = 120
private const val NEW = "new"

data class ChecklistsData(val list: ChecklistList, val documents: List<DocumentSummary>)

class ChecklistsViewModel(private val app: AppContainer, private val groupId: String) : LoadViewModel<ChecklistsData>() {
    init {
        load()
    }

    override suspend fun fetch(force: Boolean): ChecklistsData = coroutineScope {
        val docs = async { runCatching { app.api.groupDocuments(groupId).documents }.getOrDefault(emptyList()) }
        ChecklistsData(app.api.groupChecklists(groupId), docs.await())
    }

    fun save(id: String?, title: String, rows: List<ChecklistItem>, onDone: () -> Unit) {
        val items = Requirements.checklistItems(rows)
        if (title.isBlank()) return say("Give it a title.")
        if (items.isEmpty()) return say("Put at least one item on it.")
        Requirements.problem(items.map { it.words })?.let { return say(it) }
        act(onSuccess = {
            app.changes.emit(Change.Communities)
            onDone()
            reload()
            say("Saved.")
        }) {
            if (id == null) app.api.createChecklist(groupId, title.trim(), items) else app.api.editChecklist(id, title.trim(), items)
        }
    }

    fun remove(id: String) = act(onSuccess = {
        app.changes.emit(Change.Communities)
        reload()
        say("Removed. Openings no longer ask for it.")
    }) { app.api.removeChecklist(id) }
}

@Composable
fun ChecklistsScreen(groupId: String) {
    val app = LocalAppContainer.current
    val vm: ChecklistsViewModel = viewModel(key = "checklists-$groupId") { ChecklistsViewModel(app, groupId) }
    val navigator = LocalNavigator.current
    val state by vm.state.collectAsStateWithLifecycle()
    val busy by vm.busy.collectAsStateWithLifecycle()
    val refreshing by vm.refreshing.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    SnackbarMessages(vm.messages, snackbar)
    var editing by rememberSaveable { mutableStateOf<String?>(null) }
    var removing by rememberSaveable { mutableStateOf<String?>(null) }

    Scaffold(
        topBar = { BackTopBar("Checklists", navigator::back) },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        LoadContent(state, onRetry = vm::load, modifier = Modifier.padding(padding)) { data ->
            Refreshable(refreshing, vm::refresh, Modifier.padding(padding).imePadding()) {
                LazyColumn(
                    contentPadding = PaddingValues(start = ScreenPadding, end = ScreenPadding, top = 8.dp, bottom = 40.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    item(key = "intro") {
                        MetaText(
                            "What everyone ticks before they help, put on the group's openings. " +
                                "A tick is their own word: LogoSphere doesn't check it.",
                            maxLines = 3,
                        )
                    }
                    if (data.list.checklists.isEmpty() && editing != NEW) item(key = "none") { EmptyNote("No checklists yet.") }
                    items(data.list.checklists, key = { it.id }) { checklist ->
                        if (editing == checklist.id) {
                            ChecklistForm(checklist, data.documents, busy, onSave = { t, rows -> vm.save(checklist.id, t, rows) { editing = null } }, onCancel = { editing = null })
                        } else {
                            BrandCard(Modifier.fillMaxWidth().readable()) {
                                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                    Text(checklist.title, style = MaterialTheme.typography.titleMedium)
                                    ChecklistItems(checklist, { navigator.document(it) })
                                    if (data.list.canManage) {
                                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                            OutlinedButton(onClick = { editing = checklist.id }, enabled = !busy) { Text("Change it") }
                                            TextButton(onClick = { removing = checklist.id }, enabled = !busy) {
                                                Text("Remove", color = MaterialTheme.colorScheme.error)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    if (data.list.canManage) {
                        item(key = "new") {
                            if (editing == NEW) {
                                ChecklistForm(null, data.documents, busy, onSave = { t, rows -> vm.save(null, t, rows) { editing = null } }, onCancel = { editing = null })
                            } else {
                                PrimaryAction("+ Make a checklist", onClick = { editing = NEW }, enabled = !busy)
                            }
                        }
                    }
                }
            }
        }
    }
    removing?.let { id ->
        ReallyDialog(
            title = "Remove this checklist?",
            text = "Openings stop asking for it. Ticks already made keep their words.",
            confirm = "Remove",
            onConfirm = { removing = null; vm.remove(id) },
            onClose = { removing = null },
        )
    }
}

@Composable
private fun ChecklistForm(
    checklist: Checklist?,
    documents: List<DocumentSummary>,
    busy: Boolean,
    onSave: (String, List<ChecklistItem>) -> Unit,
    onCancel: () -> Unit,
) {
    var title by rememberSaveable(checklist?.id) { mutableStateOf(checklist?.title.orEmpty()) }
    var rows by remember(checklist?.id) { mutableStateOf(checklist?.items ?: listOf(ChecklistItem(""))) }
    Column(Modifier.fillMaxWidth().readable(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(
            value = title,
            onValueChange = { title = it.take(TITLE_MAX) },
            label = { Text("Title") },
            placeholder = { Text("Before a working bee") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
            modifier = Modifier.fillMaxWidth(),
        )
        Text("What to tick", style = MaterialTheme.typography.titleSmall)
        rows.forEachIndexed { n, row ->
            ItemRow(
                n, row, documents,
                onChange = { changed -> rows = rows.toMutableList().also { it[n] = changed } },
                onRemove = if (rows.size > 1) ({ rows = rows.filterIndexed { i, _ -> i != n } }) else null,
            )
        }
        if (rows.size < Requirements.MAX) TextButton(onClick = { rows = rows + ChecklistItem("") }) { Text("+ Another item") }
        MetaText("An item may link one of the group's documents (“I've read the safety note”).", maxLines = 2)
        PrimaryAction("Save", onClick = { onSave(title, rows) }, enabled = title.isNotBlank() && rows.any { it.words.isNotBlank() }, busy = busy)
        TextButton(onClick = onCancel, enabled = !busy) { Text("Cancel") }
    }
}

@Composable
private fun ItemRow(n: Int, row: ChecklistItem, documents: List<DocumentSummary>, onChange: (ChecklistItem) -> Unit, onRemove: (() -> Unit)?) {
    var picking by remember { mutableStateOf(false) }
    Column {
        Row {
            OutlinedTextField(
                value = row.words,
                onValueChange = { onChange(row.copy(words = it.take(Requirements.WORDS))) },
                label = { Text("Item ${n + 1}") },
                placeholder = { Text(if (n == 0) "18 or older" else "Another thing to tick") },
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
                modifier = Modifier.weight(1f),
            )
            onRemove?.let { TextButton(onClick = it) { Text("✕") } }
        }
        if (documents.isNotEmpty()) {
            Box {
                val linked = documents.firstOrNull { it.id == row.documentId }
                TextButton(onClick = { picking = true }) { Text(linked?.let { "📄 ${it.title}" } ?: "📄 Link a document") }
                DropdownMenu(expanded = picking, onDismissRequest = { picking = false }) {
                    DropdownMenuItem(text = { Text("No document") }, onClick = { onChange(row.copy(documentId = null, documentTitle = null)); picking = false })
                    documents.forEach { doc ->
                        DropdownMenuItem(text = { Text(doc.title) }, onClick = { onChange(row.copy(documentId = doc.id, documentTitle = doc.title)); picking = false })
                    }
                }
            }
        }
    }
}

/** Who ticked the group's checklists, newest first. */
data class TicksData(val rows: List<GroupTick>, val next: String?)

class GroupTicksViewModel(private val app: AppContainer, private val groupId: String) : LoadViewModel<TicksData>() {
    init {
        load()
    }

    override suspend fun fetch(force: Boolean): TicksData = app.api.groupTicks(groupId).let { TicksData(it.ticks, it.next) }

    fun more() {
        val next = current?.next ?: return
        act {
            val page = app.api.groupTicks(groupId, next)
            update { it.copy(rows = it.rows + page.ticks, next = page.next) }
        }
    }
}

@Composable
fun GroupTicksScreen(groupId: String) {
    val app = LocalAppContainer.current
    val vm: GroupTicksViewModel = viewModel(key = "ticks-$groupId") { GroupTicksViewModel(app, groupId) }
    val navigator = LocalNavigator.current
    val state by vm.state.collectAsStateWithLifecycle()
    val busy by vm.busy.collectAsStateWithLifecycle()
    val refreshing by vm.refreshing.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    SnackbarMessages(vm.messages, snackbar)
    Scaffold(
        topBar = { BackTopBar("Ticks", navigator::back) },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        LoadContent(state, onRetry = vm::load, modifier = Modifier.padding(padding)) { data ->
            Refreshable(refreshing, vm::refresh, Modifier.padding(padding)) {
                LazyColumn(
                    contentPadding = PaddingValues(start = ScreenPadding, end = ScreenPadding, top = 8.dp, bottom = 40.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    item(key = "intro") {
                        MetaText(
                            "Each time someone took up an opening that carries one of the group's checklists: what they " +
                                "ticked, and when. A tick is their own word; LogoSphere doesn't check it.",
                            maxLines = 4,
                        )
                    }
                    if (data.rows.isEmpty()) item(key = "none") { EmptyNote("Nobody has ticked one yet.") }
                    items(data.rows, key = { it.takePartId }) { row ->
                        Column(Modifier.fillMaxWidth().readable(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                TextButton(onClick = { navigator.person(row.person.id) }, contentPadding = PaddingValues(0.dp)) {
                                    Text(row.person.name ?: "A former member")
                                }
                            }
                            TextButton(
                                onClick = { navigator.opening(row.opening.id) },
                                enabled = row.opening.title != null,
                                contentPadding = PaddingValues(0.dp),
                            ) { Text(row.opening.title ?: "An opening no longer there") }
                            MetaText(Dates.day(row.madeAt))
                            TicksShown(row.ticks)
                        }
                    }
                    if (data.next != null) {
                        item(key = "more") { OutlinedButton(onClick = vm::more, enabled = !busy) { Text(if (busy) "Loading…" else "More") } }
                    }
                }
            }
        }
    }
}
