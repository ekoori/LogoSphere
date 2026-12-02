package com.krbavcic.logosphere.ui.documents

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AssistChip
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.krbavcic.logosphere.AppContainer
import com.krbavcic.logosphere.core.logic.Dates
import com.krbavcic.logosphere.core.model.DocumentBlock
import com.krbavcic.logosphere.core.model.DocumentRead
import com.krbavcic.logosphere.core.model.DocumentSpan
import com.krbavcic.logosphere.data.Change
import com.krbavcic.logosphere.ui.LoadViewModel
import com.krbavcic.logosphere.ui.LocalAppContainer
import com.krbavcic.logosphere.ui.LocalNavigator
import com.krbavcic.logosphere.ui.common.BackTopBar
import com.krbavcic.logosphere.ui.common.LoadContent
import com.krbavcic.logosphere.ui.common.MetaText
import com.krbavcic.logosphere.ui.common.PrimaryAction
import com.krbavcic.logosphere.ui.common.ReallyDialog
import com.krbavcic.logosphere.ui.common.ScreenPadding
import com.krbavcic.logosphere.ui.common.SnackbarMessages
import com.krbavcic.logosphere.ui.common.readable
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.receiveAsFlow

private const val TITLE_MAX = 120
private const val BODY_MAX = 20_000

class DocumentViewModel(private val app: AppContainer, private val id: String, private val version: Int?) :
    LoadViewModel<DocumentRead>() {
    private val _gone = Channel<Unit>(Channel.BUFFERED)

    /** Removed: the screen goes back. */
    val gone = _gone.receiveAsFlow()

    init {
        load()
    }

    override suspend fun fetch(force: Boolean): DocumentRead = app.api.document(id, version)

    fun save(title: String, body: String, onDone: () -> Unit) = act(onSuccess = {
        app.changes.emit(Change.Communities)
        say("Saved.")
    }) {
        val saved = app.api.editDocument(id, title.trim(), body.trim())
        update { saved }
        onDone()
    }

    fun remove() = act(onSuccess = {
        app.changes.emit(Change.Communities)
        _gone.send(Unit)
    }) { app.api.removeDocument(id) }
}

/** One of an alliance's or project's documents: read it, an older version of it, or change it. */
@Composable
fun DocumentScreen(id: String, version: Int? = null) {
    val app = LocalAppContainer.current
    val vm: DocumentViewModel = viewModel(key = "document-$id-$version") { DocumentViewModel(app, id, version) }
    val navigator = LocalNavigator.current
    val state by vm.state.collectAsStateWithLifecycle()
    val busy by vm.busy.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    SnackbarMessages(vm.messages, snackbar)
    LaunchedEffect(vm) { vm.gone.collect { navigator.back() } }
    var editing by rememberSaveable { mutableStateOf(false) }
    var removing by rememberSaveable { mutableStateOf(false) }

    Scaffold(
        topBar = { BackTopBar("Document", navigator::back) },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        LoadContent(state, onRetry = vm::load, modifier = Modifier.padding(padding)) { read ->
            val doc = read.document
            Column(
                Modifier
                    .padding(padding)
                    .imePadding()
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = ScreenPadding, vertical = 8.dp)
                    .readable(),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                read.group?.let { group ->
                    AssistChip(
                        onClick = { navigator.community(group.communityKind, group.id) },
                        label = { Text("${group.communityKind.glyph} ${group.name}") },
                    )
                }
                if (editing) {
                    DocumentForm(doc.title, doc.body, busy, onSave = { t, b -> vm.save(t, b) { editing = false } }, onCancel = { editing = false })
                    return@Column
                }
                Text(doc.title, style = MaterialTheme.typography.headlineSmall)
                MetaText(
                    "Version ${doc.version}, ${Dates.day(doc.madeAt)}" + doc.madeByName?.let { " · $it" }.orEmpty(),
                    maxLines = 2,
                )
                if (doc.isOld) {
                    Row {
                        Text("An older version. ", style = MaterialTheme.typography.bodyMedium)
                        TextButton(onClick = { navigator.replace { document(doc.id) } }) { Text("Read the latest") }
                    }
                }
                DocumentBlocks(doc.blocks)
                if (read.canManage && !doc.isOld) {
                    OutlinedButton(onClick = { editing = true }, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text("Change it") }
                    TextButton(onClick = { removing = true }, enabled = !busy) {
                        Text("Remove", color = MaterialTheme.colorScheme.error)
                    }
                }
                if (read.versions.size > 1) Versions(read, onOpen = { v -> navigator.replace { document(doc.id, v) } })
            }
        }
    }
    if (removing) {
        ReallyDialog(
            title = "Remove this document?",
            text = "It goes from the group and from openings that attach it. Ticks that named it keep their words.",
            confirm = "Remove",
            onConfirm = { removing = false; vm.remove() },
            onClose = { removing = false },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Versions(read: DocumentRead, onOpen: (Int?) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text("Versions", style = MaterialTheme.typography.titleSmall)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            read.versions.forEach { v ->
                FilterChip(
                    selected = v.version == read.document.version,
                    onClick = { if (v.version != read.document.version) onOpen(v.version.takeIf { it != read.document.latestVersion }) },
                    label = { Text("${v.version}, ${Dates.shortDay(v.madeAt)}") },
                )
            }
        }
    }
}

/** Write a new document for a group. */
class NewDocumentViewModel(private val app: AppContainer, private val groupId: String) : LoadViewModel<Unit>() {
    private val _made = Channel<String>(Channel.BUFFERED)
    val made = _made.receiveAsFlow()

    init {
        load()
    }

    override suspend fun fetch(force: Boolean) = Unit

    fun save(title: String, body: String) = act {
        val made = app.api.createDocument(groupId, title.trim(), body.trim())
        app.changes.emit(Change.Communities)
        _made.send(made.document.id)
    }
}

@Composable
fun NewDocumentScreen(groupId: String) {
    val app = LocalAppContainer.current
    val vm: NewDocumentViewModel = viewModel(key = "new-document-$groupId") { NewDocumentViewModel(app, groupId) }
    val navigator = LocalNavigator.current
    val busy by vm.busy.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    SnackbarMessages(vm.messages, snackbar)
    LaunchedEffect(vm) { vm.made.collect { id -> navigator.replace { document(id) } } }
    Scaffold(
        topBar = { BackTopBar("New document", navigator::back) },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        Column(
            Modifier
                .padding(padding)
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = ScreenPadding, vertical = 8.dp)
                .readable(),
        ) {
            DocumentForm("", "", busy, onSave = vm::save, onCancel = navigator::back)
        }
    }
}

@Composable
private fun DocumentForm(title0: String, body0: String, busy: Boolean, onSave: (String, String) -> Unit, onCancel: () -> Unit) {
    var title by rememberSaveable { mutableStateOf(title0) }
    var body by rememberSaveable { mutableStateOf(body0) }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedTextField(
            value = title,
            onValueChange = { title = it.take(TITLE_MAX) },
            label = { Text("Title") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = body,
            onValueChange = { body = it.take(BODY_MAX) },
            label = { Text("The words") },
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
            modifier = Modifier.fillMaxWidth().heightIn(min = 240.dp),
        )
        MetaText(
            "A little formatting: # Heading, - a list, 1. steps, **bold**, [words](https://…). " +
                "A blank line starts a new paragraph. Every save is kept as a version.",
            maxLines = 4,
        )
        PrimaryAction("Save", onClick = { onSave(title, body) }, enabled = title.isNotBlank() && body.isNotBlank(), busy = busy)
        TextButton(onClick = onCancel, enabled = !busy) { Text("Cancel") }
    }
}

/** A document's words as the server parsed them: headings, paragraphs, lists, bold and links. */
@Composable
fun DocumentBlocks(blocks: List<DocumentBlock>, modifier: Modifier = Modifier) {
    val links = TextLinkStyles(SpanStyle(color = MaterialTheme.colorScheme.primary, textDecoration = TextDecoration.Underline))
    Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        blocks.forEach { block ->
            when (block.type) {
                "heading" -> Text(
                    spansText(block.spans, links),
                    style = when (block.level) {
                        1 -> MaterialTheme.typography.titleLarge
                        2 -> MaterialTheme.typography.titleMedium
                        else -> MaterialTheme.typography.titleSmall
                    },
                    modifier = Modifier.padding(top = 6.dp),
                )
                "list" -> Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    block.items.forEachIndexed { index, item ->
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(if (block.ordered) "${index + 1}." else "•", style = MaterialTheme.typography.bodyLarge)
                            Text(spansText(item, links), style = MaterialTheme.typography.bodyLarge)
                        }
                    }
                }
                else -> Text(spansText(block.spans, links), style = MaterialTheme.typography.bodyLarge)
            }
        }
    }
}

private val SAFE_LINK = Regex("^(https?:|mailto:)", RegexOption.IGNORE_CASE)

private fun spansText(spans: List<DocumentSpan>, links: TextLinkStyles): AnnotatedString = buildAnnotatedString {
    spans.forEach { span ->
        val write = {
            if (span.bold) withStyle(SpanStyle(fontWeight = FontWeight.SemiBold)) { append(span.text) } else append(span.text)
        }
        // The server lets only http, https and mailto through; checked again here all the same.
        val link = span.link?.takeIf { SAFE_LINK.containsMatchIn(it) }
        if (link != null) withLink(LinkAnnotation.Url(link, links)) { write() } else write()
    }
}
