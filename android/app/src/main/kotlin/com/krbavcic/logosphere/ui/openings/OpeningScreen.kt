package com.krbavcic.logosphere.ui.openings

import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.OutlinedTextField
import androidx.compose.ui.text.input.KeyboardCapitalization
import com.krbavcic.logosphere.ui.common.rememberPhotoTaker
import com.krbavcic.logosphere.ui.common.rememberPicturePicker
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.krbavcic.logosphere.AppContainer
import com.krbavcic.logosphere.core.logic.Dates
import com.krbavcic.logosphere.core.logic.Membership
import com.krbavcic.logosphere.core.logic.OpeningRules
import com.krbavcic.logosphere.core.model.ChecklistChange
import com.krbavcic.logosphere.core.model.EventLinkChange
import com.krbavcic.logosphere.core.model.Acceptance
import com.krbavcic.logosphere.core.model.Community
import com.krbavcic.logosphere.core.model.CommunityKind
import com.krbavcic.logosphere.core.model.Opening
import com.krbavcic.logosphere.data.Change
import com.krbavcic.logosphere.ui.LoadViewModel
import com.krbavcic.logosphere.ui.LocalAppContainer
import com.krbavcic.logosphere.ui.LocalNavigator
import com.krbavcic.logosphere.ui.common.Avatar
import com.krbavcic.logosphere.ui.common.BackTopBar
import com.krbavcic.logosphere.ui.common.ShareAction
import com.krbavcic.logosphere.core.logic.Links
import com.krbavcic.logosphere.ui.common.Banner
import com.krbavcic.logosphere.ui.common.BrandCard
import com.krbavcic.logosphere.ui.common.Choice
import com.krbavcic.logosphere.ui.common.DemoTag
import com.krbavcic.logosphere.ui.common.LikeButton
import com.krbavcic.logosphere.ui.common.LikeCount
import com.krbavcic.logosphere.ui.common.LoadContent
import com.krbavcic.logosphere.ui.common.MetaText
import com.krbavcic.logosphere.ui.common.OpeningTypePill
import com.krbavcic.logosphere.ui.common.PersonaTag
import com.krbavcic.logosphere.ui.common.Picker
import com.krbavcic.logosphere.ui.common.PrimaryAction
import com.krbavcic.logosphere.ui.common.ProgressTimeline
import com.krbavcic.logosphere.ui.common.QuietPill
import com.krbavcic.logosphere.ui.common.Refreshable
import com.krbavcic.logosphere.ui.common.ScreenPadding
import com.krbavcic.logosphere.ui.common.SectionHeading
import com.krbavcic.logosphere.ui.common.SnackbarMessages
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.receiveAsFlow
import com.krbavcic.logosphere.ui.common.LocalSimple
import com.krbavcic.logosphere.ui.common.AiPictureButton
import com.krbavcic.logosphere.core.logic.PlaceDraft
import com.krbavcic.logosphere.core.logic.Places
import com.krbavcic.logosphere.ui.common.ExactSpot
import com.krbavcic.logosphere.ui.common.PlaceDraftSaver
import com.krbavcic.logosphere.ui.common.PlaceFields
import com.krbavcic.logosphere.ui.common.WhereLine
import kotlin.coroutines.cancellation.CancellationException
import com.krbavcic.logosphere.core.logic.Messaging
import com.krbavcic.logosphere.core.model.ReportOf
import com.krbavcic.logosphere.ui.common.ReportLink
import com.krbavcic.logosphere.core.logic.Sharing
import com.krbavcic.logosphere.core.model.GroupSummary
import com.krbavcic.logosphere.ui.common.TimeLine
import com.krbavcic.logosphere.ui.common.RequirementsField
import com.krbavcic.logosphere.ui.documents.AttachedDocuments
import com.krbavcic.logosphere.ui.documents.DocumentPicker
import com.krbavcic.logosphere.ui.common.RequirementsList
import com.krbavcic.logosphere.ui.common.TickBoxes
import com.krbavcic.logosphere.ui.common.ChecklistShown
import com.krbavcic.logosphere.ui.documents.ChecklistPicker
import com.krbavcic.logosphere.ui.events.EventPicker
import com.krbavcic.logosphere.ui.events.LinkedEvent
import com.krbavcic.logosphere.ui.common.TicksShown
import com.krbavcic.logosphere.core.logic.Requirements
import com.krbavcic.logosphere.core.model.AcceptanceTicks
import com.krbavcic.logosphere.core.logic.Kinds
import com.krbavcic.logosphere.core.model.KindChange
import com.krbavcic.logosphere.ui.common.ShareDialog

data class OpeningData(
    val opening: Opening,
    /** Alliances and projects the viewer may accept this on behalf of. */
    val acceptAs: List<Community>,
    /** The opening names its project only by name; this is its id when known. */
    val projectId: String?,
    /** The spheres the viewer could share it with, or take it out of. */
    val shareChoices: List<GroupSummary> = emptyList(),
)

class OpeningViewModel(private val app: AppContainer, private val id: String) : LoadViewModel<OpeningData>() {
    val viewerId: String? get() = app.session.user?.id

    private val _openExchange = Channel<String>(Channel.BUFFERED)
    val openExchange = _openExchange.receiveAsFlow()

    init {
        load()
    }

    override suspend fun fetch(force: Boolean): OpeningData {
        val opening = app.api.opening(id)
        val all = runCatching { app.communities.all(force) }.getOrDefault(emptyList())
        // As on the web: the groups you hold a managing role in (not everything a platform admin could manage).
        val managed = Membership.managed(all, viewerId, isPlatformAdmin = false)
        val projectId = opening.projectId ?: opening.projectName?.let { name ->
            all.firstOrNull { it.kind == CommunityKind.Project && it.name == name }?.id
        }
        val mayShare = OpeningRules.mayManage(opening, viewerId) && opening.isCurrent && opening.status != "Cancelled"
        val shareChoices = if (!mayShare) emptyList() else Sharing.choices(
            spheres = all.filter { it.kind == CommunityKind.Sphere },
            homeId = opening.sphereId,
            isDemo = opening.isDemo,
            viewerId = viewerId,
            already = opening.sharedWith,
            // An administrator only takes out: where someone's opening appears is theirs to choose.
            mayAdd = OpeningRules.isOwn(opening, viewerId),
        )
        return OpeningData(opening, OpeningRules.acceptAsOptions(opening, managed), projectId, shareChoices)
    }

    private suspend fun changed(vararg what: Change) {
        app.openings.invalidate()
        what.forEach { app.changes.emit(it) }
        reload()
    }

    fun accept(actingAsId: String?, ticks: List<String>) = act(onSuccess = {
        changed(Change.Openings)
        say("Accepted. ${current?.opening?.provider ?: "The provider"} will confirm.")
    }) { app.api.acceptOpening(id, actingAsId, ticks) }

    /** It asked for more after you accepted: tick that too, so it can be confirmed. */
    fun tickMore(ticks: List<String>) = act(onSuccess = {
        changed(Change.Openings)
        say("Your ticks were sent.")
    }) { app.api.acceptOpening(id, ticks = ticks) }

    fun confirm(acceptance: Acceptance) = act {
        val result = app.api.confirmAcceptance(id, acceptance.accepterId)
        changed(Change.Openings, Change.Exchanges)
        result.exchangeId?.let { _openExchange.send(it) }
    }

    fun decline(acceptance: Acceptance) = act(onSuccess = { changed(Change.Openings) }) {
        app.api.declineAcceptance(id, acceptance.accepterId)
    }

    /** The viewer's own pending acceptance, taken back before the provider confirms it. */
    fun takeBack() {
        val mine = current?.opening?.myAcceptance ?: return
        act(onSuccess = {
            changed(Change.Openings)
            say("Your acceptance was taken back.")
        }) { app.api.declineAcceptance(id, mine.accepterId) }
    }

    fun withdraw() = act(onSuccess = {
        changed(Change.Openings)
        say("The opening was withdrawn.")
    }) { app.api.withdrawOpening(id) }

    fun messageRespondents(text: String, onDone: () -> Unit) = act {
        val result = app.api.messageRespondents(id, text)
        onDone()
        val left = if (result.skipped > 0) " ${result.skipped} couldn't be written to (AI personas don't read messages)." else ""
        say("Sent to ${result.sent}, each privately: their answers come to you alone.$left")
    }

    fun like() {
        val opening = current?.opening ?: return
        toggleOpeningLike(app.api, opening) { data, f -> data.copy(opening = f(data.opening)) }
    }

    private val _replaced = Channel<String>(Channel.BUFFERED)

    /** A new version replaced this one: the screen moves to it. */
    val replaced = _replaced.receiveAsFlow()

    /**
     * Once an exchange links to the opening, the server keeps it as it was and saves the edit as a
     * new version, whether the words changed or only the place: follow to whichever is current.
     */
    fun edit(
        title: String,
        description: String,
        kind: String?,
        time: String,
        asks: String,
        docs: List<String>,
        checklistId: String?,
        eventId: String?,
        place: PlaceDraft?,
        onDone: () -> Unit,
    ) {
        if (title.isBlank()) {
            say("The title can't be empty.")
            return
        }
        place?.problem?.let { return say(it) }
        val requirements = Requirements.parseLines(asks)
        Requirements.problem(requirements)?.let { return say(it) }
        val was = current?.opening ?: return
        val requirementsChange = requirements.takeIf { it != was.requirements }
        // Against those still there: a removed one drops out once the documents are changed.
        val docsChange = docs.takeIf { it.toSet() != was.documents.map { d -> d.id }.toSet() }
        val checklistChange = ChecklistChange(checklistId).takeIf { checklistId != was.checklist?.id }
        // Only Help links an event; changing the kind away drops the link on the server.
        val eventChange = EventLinkChange(eventId).takeIf { kind == Kinds.HELP && eventId != was.eventId }
        val sendTime = Kinds.timeToSend(kind, time)
        // Only what changed: an old opening that never said its kind keeps not saying it.
        val kindChange = if (kind != null && (kind != was.kind || sendTime != was.timeCommitment)) KindChange(kind, sendTime) else null
        act {
            var latest = id
            try {
                if (title.trim() != was.title || description != was.description.orEmpty() || kindChange != null ||
                    requirementsChange != null || docsChange != null || checklistChange != null || eventChange != null
                ) {
                    val result = app.api.editOpening(
                        id, title, description, kindChange, requirementsChange, docsChange, checklistChange, eventChange,
                    )
                    if (result.versioned) result.service?.id?.let { latest = it }
                }
                if (place?.changed == true) app.api.savePlace(Places.OPENINGS, latest, place).id?.let { latest = it }
                onDone()
                if (latest == id) {
                    reload()
                    say("Opening updated.")
                }
            } finally {
                app.openings.invalidate()
                app.changes.emit(Change.Openings)
                if (latest != id) _replaced.trySend(latest)
            }
        }
    }

    fun share(sphereIds: List<String>, onDone: () -> Unit) = act(onSuccess = {
        onDone()
        changed(Change.Openings)
    }) { app.api.shareOpening(id, sphereIds) }

    fun setPicture(uri: Uri) = act(onSuccess = {
        app.openings.invalidate()
        app.changes.emit(Change.Openings)
        reload()
        say("The picture was updated.")
    }) {
        app.api.setOpeningImage(id, app.pictures.read(uri))
        app.pictures.replaced(app.api.openingImageUrl(id))
    }
}

@Composable
fun OpeningScreen(id: String) {
    val app = LocalAppContainer.current
    val vm: OpeningViewModel = viewModel(key = "opening-$id") { OpeningViewModel(app, id) }
    val navigator = LocalNavigator.current
    val state by vm.state.collectAsStateWithLifecycle()
    val refreshing by vm.refreshing.collectAsStateWithLifecycle()
    val busy by vm.busy.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    SnackbarMessages(vm.messages, snackbar)
    LaunchedEffect(vm) { vm.openExchange.collect { navigator.exchange(it) } }
    LaunchedEffect(vm) { vm.replaced.collect { newId -> navigator.replace { opening(newId) } } }

    Scaffold(
        // The title is the banner's; the bar names what this is.
        topBar = {
            val opening = (state as? com.krbavcic.logosphere.ui.Load.Ready)?.value?.opening
            BackTopBar(opening?.let { if (it.isOffer) "Offer" else "Need" } ?: "Opening", navigator::back) {
                opening?.takeIf { it.status != "Cancelled" }?.let { ShareAction(Links.openingPath(it.id), it.title) }
            }
        },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        LoadContent(state, onRetry = vm::load, modifier = Modifier.padding(padding)) { data ->
            Refreshable(refreshing, vm::refresh, Modifier.padding(padding)) {
                OpeningContent(data, vm, busy)
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun OpeningContent(data: OpeningData, vm: OpeningViewModel, busy: Boolean) {
    val app = LocalAppContainer.current
    val navigator = LocalNavigator.current
    val opening = data.opening
    val me = vm.viewerId
    var confirmWithdraw by rememberSaveable { mutableStateOf(false) }
    var editing by rememberSaveable { mutableStateOf(false) }
    var sharing by rememberSaveable { mutableStateOf(false) }
    val canManage = OpeningRules.mayManage(opening, me)
    val isOwn = OpeningRules.isOwn(opening, me)
    val cancelled = opening.status == "Cancelled"
    val pickPicture = rememberPicturePicker { vm.setPicture(it) }
    val takePicture = rememberPhotoTaker { vm.setPicture(it) }

    LazyColumn(contentPadding = PaddingValues(bottom = 32.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        item(key = "banner") {
            Banner(
                imageUrl = if (opening.hasImage) app.api.openingImageUrl(opening.id) else null,
                kind = null,
                height = 180.dp,
                isAi = opening.imageIsAi,
            ) {
                Column(
                    Modifier
                        .align(Alignment.BottomStart)
                        .padding(ScreenPadding),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        OpeningTypePill(opening.isOffer)
                        Kinds.badge(opening.kind, opening.isOffer)?.let { QuietPill(it) }
                        if (opening.isPerpetual) QuietPill("↻ Ongoing")
                        if (opening.version > 1) QuietPill("Version ${opening.version}")
                        if (opening.isDemo) DemoTag()
                    }
                    Text(opening.title, style = MaterialTheme.typography.headlineSmall, color = Color(0xFFFDFAF2))
                }
            }
        }
        item(key = "who") {
            Column(Modifier.padding(horizontal = ScreenPadding), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                val personId = opening.actingUserId ?: opening.providerId
                // Opened from outside its sphere (a link): what it is, not who posted it.
                if (opening.outside && personId == null) {
                    MetaText(
                        "This opening is in ${opening.sphereName ?: "another sphere"}. Join that sphere to see who posted it and to respond.",
                        maxLines = 3,
                    )
                } else Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.clickable(enabled = personId != null) { personId?.let(navigator::person) },
                ) {
                    Avatar(personId, opening.actingUser ?: opening.provider, size = 36.dp)
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(
                                when {
                                    opening.actingUser != null -> "${opening.actingUser} for ${opening.provider}"
                                    OpeningRules.isOwn(opening, me) -> "You"
                                    else -> opening.provider ?: "A member"
                                },
                                style = MaterialTheme.typography.titleSmall,
                                modifier = Modifier.weight(1f, fill = false),
                            )
                            if (opening.providerIsAgent && !OpeningRules.isOwn(opening, me)) PersonaTag()
                        }
                        MetaText("Posted ${Dates.day(opening.createdAt)}")
                        WhereLine(opening.location, opening.distance, maxLines = 2)
                    }
                    // Your own opening isn't yours to appreciate (an old self-like can come off).
                    if (!OpeningRules.isOwn(opening, me) || opening.likedByMe) {
                        LikeButton(opening.likedByMe, opening.likes, vm::like)
                    } else {
                        LikeCount(opening.likes)
                    }
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (opening.sphereId != null) {
                        AssistChip(
                            onClick = { navigator.community(CommunityKind.Sphere, opening.sphereId!!) },
                            label = { Text("✦ ${opening.sphereName ?: "Sphere"}") },
                        )
                    }
                    opening.sharedWith.forEach { sphere ->
                        AssistChip(
                            onClick = { navigator.community(CommunityKind.Sphere, sphere.id) },
                            label = { Text("Also in ${sphere.name}") },
                        )
                    }
                    if (opening.projectName != null) {
                        AssistChip(
                            onClick = { data.projectId?.let { navigator.community(CommunityKind.Project, it) } },
                            enabled = data.projectId != null,
                            label = { Text("${CommunityKind.Project.glyph} ${opening.projectName}") },
                        )
                    }
                }
                if (data.shareChoices.isNotEmpty() && !editing) {
                    TextButton(onClick = { sharing = true }, contentPadding = PaddingValues(0.dp)) {
                        Text(if (opening.sharedWith.isEmpty()) "Share with more spheres" else "Change sharing")
                    }
                }
                if (editing) {
                    EditOpeningForm(
                        opening,
                        busy,
                        onSave = { title, description, kind, time, asks, docs, checklistId, eventId, place ->
                            vm.edit(title, description, kind, time, asks, docs, checklistId, eventId, place) { editing = false }
                        },
                        onCancel = { editing = false },
                    )
                } else {
                    TimeLine(opening.timeCommitment)
                    opening.description?.takeIf { it.isNotBlank() }?.let {
                        Text(it, style = MaterialTheme.typography.bodyLarge)
                    }
                    // Whoever may take it up ticks them by the Accept button instead.
                    if (!OpeningRules.canAccept(opening, me)) {
                        RequirementsList(opening.requirements)
                        ChecklistShown(opening.checklist, { navigator.document(it) })
                    }
                    AttachedDocuments(opening.documents) { navigator.document(it) }
                    LinkedEvent(opening.event, { navigator.event(it) })
                    ExactSpot(opening.point)
                    if (canManage && !cancelled) {
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            // A platform admin may change anyone's opening: say so.
                            val asAdmin = if (isOwn || opening.isProvider) "" else " (admin)"
                            if (opening.isCurrent) TextButton(onClick = { editing = true }) { Text("✎ Edit$asAdmin") }
                            TextButton(onClick = pickPicture, enabled = !busy) {
                                Text((if (opening.hasImage) "Change picture" else "Add a picture") + asAdmin)
                            }
                            if (takePicture != null) {
                                TextButton(onClick = takePicture, enabled = !busy) { Text("Take a photo$asAdmin") }
                            }
                        }
                        // For their own; not for an admin to draw on someone else's.
                        if (isOwn || opening.isProvider) {
                            AiPictureButton("opening", opening.title, opening.description.orEmpty(), onUse = { if (!busy) vm.setPicture(it) })
                        }
                    }
                }
                if (opening.values.isNotEmpty()) {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        opening.values.forEach { QuietPill(it) }
                    }
                }
            }
        }
        item(key = "actions") {
            ActionsCard(data, vm, busy, onWithdraw = { confirmWithdraw = true })
        }
        item(key = "contact") {
            Column(Modifier.padding(horizontal = ScreenPadding)) {
                Messaging.openingContact(opening, me)?.let { who ->
                    OutlinedButton(onClick = { navigator.conversation(who, opening.id) }, modifier = Modifier.fillMaxWidth()) {
                        Text(if (opening.isOffer) "Message who offers it" else "Message who needs it")
                    }
                }
                val mine = isOwn || opening.isProvider
                if (mine && (opening.pendingAcceptances.isNotEmpty() || opening.exchanges.isNotEmpty())) RespondentsButton(vm, busy)
                if (!mine) ReportLink(ReportOf.opening(opening.id), label = "Report this opening")
            }
        }
        if (OpeningRules.mayManage(opening, me) && opening.pendingAcceptances.isNotEmpty() && opening.status != "Cancelled") {
            item(key = "pending") {
                BrandCard(Modifier.padding(horizontal = ScreenPadding).fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        SectionHeading("Awaiting your confirmation")
                        opening.pendingAcceptances.forEachIndexed { index, acceptance ->
                            if (index > 0) HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                            PendingRow(
                                acceptance,
                                opening.acceptanceTicks[acceptance.accepterId],
                                busy,
                                onConfirm = { vm.confirm(acceptance) },
                                onDecline = { vm.decline(acceptance) },
                                onMessage = if (isOwn || opening.isProvider) {
                                    { navigator.conversation(acceptance.actingUserId ?: acceptance.accepterId, opening.id) }
                                } else {
                                    null
                                },
                            )
                        }
                    }
                }
            }
        }
        item(key = "progress") {
            BrandCard(Modifier.padding(horizontal = ScreenPadding).fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    SectionHeading("Where it stands")
                    ProgressTimeline(OpeningRules.progress(opening))
                }
            }
        }
        if (opening.exchanges.isNotEmpty()) {
            item(key = "exchanges") {
                BrandCard(Modifier.padding(horizontal = ScreenPadding).fillMaxWidth()) {
                    Column(Modifier.padding(vertical = 8.dp)) {
                        SectionHeading("Exchanges from this opening", Modifier.padding(horizontal = 16.dp, vertical = 8.dp))
                        opening.exchanges.forEach { x ->
                            Row(
                                Modifier
                                    .fillMaxWidth()
                                    .clickable(enabled = x.exchangeId != null) { x.exchangeId?.let(navigator::exchange) }
                                    .padding(horizontal = 16.dp, vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Avatar(x.actingUserId ?: x.accepterId, x.actingUserName ?: x.accepterName, size = 28.dp)
                                Spacer(Modifier.width(10.dp))
                                Column(Modifier.weight(1f)) {
                                    Text("With ${x.accepterName ?: "a member"}", style = MaterialTheme.typography.bodyMedium)
                                    MetaText(Dates.day(x.createdAt))
                                }
                                Text("View →", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.tertiary)
                            }
                        }
                    }
                }
            }
        }
    }

    if (sharing) {
        ShareDialog(
            choices = data.shareChoices,
            already = opening.sharedWith,
            busy = busy,
            onSave = { ids -> vm.share(ids) { sharing = false } },
            onClose = { sharing = false },
        )
    }
    if (confirmWithdraw) {
        AlertDialog(
            onDismissRequest = { confirmWithdraw = false },
            title = { Text("Withdraw this opening?") },
            text = { Text("It leaves Openings, and anyone waiting on a confirmation is told it was withdrawn.") },
            confirmButton = {
                TextButton(onClick = { confirmWithdraw = false; vm.withdraw() }) { Text("Withdraw") }
            },
            dismissButton = { TextButton(onClick = { confirmWithdraw = false }) { Text("Keep it") } },
        )
    }
}

@Composable
private fun ActionsCard(data: OpeningData, vm: OpeningViewModel, busy: Boolean, onWithdraw: () -> Unit) {
    val navigator = LocalNavigator.current
    val opening = data.opening
    val me = vm.viewerId
    val mine = opening.myAcceptance
    val canAccept = OpeningRules.canAccept(opening, me)
    val canWithdraw = OpeningRules.canWithdraw(opening, me)
    var acceptAs by rememberSaveable { mutableStateOf<String?>(null) }
    var ticked by rememberSaveable(opening.id) { mutableStateOf(listOf<String>()) }
    val simple = LocalSimple.current
    // What it asks that you haven't ticked, once you accepted (it may have asked for more since).
    val myMissing = mine?.let { opening.acceptanceTicks[it.accepterId]?.missing }.orEmpty()
    // Its own items and its group checklist's.
    val toTick = Requirements.allToTick(opening.requirements, opening.checklist)
    val linked = Requirements.linkedDocuments(opening.checklist)

    val hasSomething = canAccept || canWithdraw || mine != null || opening.status == "Cancelled"
    if (!hasSomething) return
    BrandCard(Modifier.padding(horizontal = ScreenPadding).fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            when {
                opening.status == "Cancelled" -> Text("This opening was withdrawn.", style = MaterialTheme.typography.bodyLarge)
                mine?.status == "pending" -> Text(
                    (if (mine.actingUserId != null) "You accepted this for ${mine.accepterName ?: "your group"}." else "You accepted this.") +
                        " Waiting for ${opening.provider ?: "the provider"} to confirm.",
                    style = MaterialTheme.typography.bodyLarge,
                )
                mine?.status == "confirmed" && mine.exchangeId != null -> Button(
                    onClick = { navigator.exchange(mine.exchangeId!!) },
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("View your exchange") }
            }
            if (mine?.status == "pending" && myMissing.isNotEmpty()) {
                TickBoxes(
                    myMissing, ticked, { ticked = it }, lead = "It asks for more since you accepted. Tick these so it can be confirmed",
                    documents = linked, onOpenDocument = { navigator.document(it) },
                )
                PrimaryAction(
                    "Send my ticks",
                    onClick = { vm.tickMore(Requirements.ticksToSend(toTick, myMissing, ticked.toSet())) },
                    enabled = myMissing.all { it in ticked },
                    busy = busy,
                )
            }
            // Changed your mind? Until the provider confirms, it's yours to take back.
            if (OpeningRules.canTakeBack(opening)) {
                OutlinedButton(
                    onClick = vm::takeBack,
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text("Take back my acceptance") }
            }
            if (canAccept) {
                if (!simple && data.acceptAs.isNotEmpty()) {
                    Picker(
                        label = "Accept as",
                        choices = listOf(Choice(null, "Myself")) + data.acceptAs.map { Choice(it.id, "${it.name} (${it.kind.noun.lowercase()})") },
                        selected = acceptAs,
                        onSelect = { acceptAs = it },
                    )
                }
                if (toTick.isNotEmpty()) TickBoxes(toTick, ticked, { ticked = it }, documents = linked, onOpenDocument = { navigator.document(it) })
                PrimaryAction(
                    if (opening.isOffer) "Accept this offer" else "Fulfil this need",
                    onClick = { vm.accept(acceptAs.takeUnless { simple }, ticked.filter { it in toTick }) },
                    enabled = toTick.all { it in ticked },
                    busy = busy,
                )
                MetaText(
                    "${opening.provider ?: "The provider"} confirms before the exchange begins.",
                    maxLines = 2,
                )
            }
            if (canWithdraw) {
                OutlinedButton(
                    onClick = onWithdraw,
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
                ) {
                    // Someone else's opening is only withdrawable through the admin override: say so.
                    Text(if (OpeningRules.isOwn(opening, me)) "Withdraw opening" else "Withdraw (platform admin)")
                }
            }
        }
    }
}

/** Title, description and where, edited in place (the web's inline form). */
@Composable
private fun EditOpeningForm(
    opening: Opening,
    busy: Boolean,
    onSave: (String, String, String?, String, String, List<String>, String?, String?, PlaceDraft?) -> Unit,
    onCancel: () -> Unit,
) {
    val api = LocalAppContainer.current.api
    var place by rememberSaveable(opening.id, stateSaver = PlaceDraftSaver) { mutableStateOf(PlaceDraft()) }
    var placeLoaded by rememberSaveable(opening.id) { mutableStateOf(false) }
    var placeFailed by rememberSaveable(opening.id) { mutableStateOf(false) }
    LaunchedEffect(opening.id) {
        if (placeLoaded) return@LaunchedEffect
        try {
            place = PlaceDraft.of(api.place(Places.OPENINGS, opening.id))
            placeLoaded = true
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            placeFailed = true
        }
    }
    var title by rememberSaveable(opening.id) { mutableStateOf(opening.title) }
    var description by rememberSaveable(opening.id) { mutableStateOf(opening.description.orEmpty()) }
    var kind by rememberSaveable(opening.id) { mutableStateOf(opening.kind) }
    var time by rememberSaveable(opening.id) { mutableStateOf(opening.timeCommitment.orEmpty()) }
    var asks by rememberSaveable(opening.id) { mutableStateOf(opening.requirements.joinToString("\n")) }
    var docs by rememberSaveable(opening.id) { mutableStateOf(opening.documents.map { it.id }) }
    var checklistId by rememberSaveable(opening.id) { mutableStateOf(opening.checklist?.id) }
    var eventId by rememberSaveable(opening.id) { mutableStateOf(opening.eventId) }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedTextField(
            value = title,
            onValueChange = { title = it },
            label = { Text("Title") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = description,
            onValueChange = { description = it },
            label = { Text("Description") },
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
            modifier = Modifier.fillMaxWidth().heightIn(min = 120.dp),
        )
        KindChooser(opening.isOffer, kind, { kind = it })
        if (kind == Kinds.HELP) TimeField(time, { time = it })
        RequirementsField(asks, { asks = it })
        DocumentPicker(opening.attachableDocuments, docs, { docs = it })
        ChecklistPicker(opening.attachableChecklists, checklistId, { checklistId = it })
        if (kind == Kinds.HELP) EventPicker(eventId, { eventId = it }, opening.event)
        if (placeLoaded || placeFailed) PlaceFields(place.takeIf { placeLoaded }, { place = it }, "Where")
        MetaText(
            "Once an exchange has come from this opening, saving keeps this version as it was and makes a new one.",
            maxLines = 3,
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { onSave(title, description, kind, time, asks, docs, checklistId, eventId, place.takeIf { placeLoaded }) }, enabled = title.isNotBlank() && !busy) { Text("Save changes") }
            TextButton(onClick = onCancel, enabled = !busy) { Text("Cancel") }
        }
    }
}

/** Writes to everyone who responded, privately to each. */
@Composable
private fun RespondentsButton(vm: OpeningViewModel, busy: Boolean) {
    var open by rememberSaveable { mutableStateOf(false) }
    var text by rememberSaveable { mutableStateOf("") }
    OutlinedButton(onClick = { open = true }, modifier = Modifier.fillMaxWidth()) { Text("Message everyone who responded") }
    if (open) {
        AlertDialog(
            onDismissRequest = { open = false },
            title = { Text("Message everyone who responded") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = text,
                        onValueChange = { text = it.take(Messaging.TEXT_MAX) },
                        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
                        modifier = Modifier.fillMaxWidth().heightIn(min = 100.dp),
                    )
                    MetaText("Each gets it privately. They don't see who else responded.", maxLines = 2)
                }
            },
            confirmButton = {
                TextButton(
                    onClick = { vm.messageRespondents(text) { text = ""; open = false } },
                    enabled = !busy && text.isNotBlank(),
                ) { Text("Send to each") }
            },
            dismissButton = { TextButton(onClick = { open = false }) { Text("Cancel") } },
        )
    }
}

@Composable
private fun PendingRow(
    acceptance: Acceptance,
    ticks: AcceptanceTicks?,
    busy: Boolean,
    onConfirm: () -> Unit,
    onDecline: () -> Unit,
    onMessage: (() -> Unit)? = null,
) {
    val navigator = LocalNavigator.current
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        val personId = acceptance.actingUserId ?: acceptance.accepterId
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.clickable { navigator.person(personId) },
        ) {
            Avatar(personId, acceptance.actingUserName ?: acceptance.accepterName, size = 32.dp)
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(acceptance.accepterName ?: "A member", style = MaterialTheme.typography.titleSmall)
                val via = acceptance.actingUserName?.let { "via $it · " }.orEmpty()
                MetaText(via + Dates.ago(acceptance.createdAt))
            }
        }
        ticks?.let { TicksShown(it.ticks, it.missing) }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            // Confirm waits until everything it asks is ticked.
            Button(onClick = onConfirm, enabled = !busy && ticks?.missing.isNullOrEmpty(), modifier = Modifier.weight(1f)) { Text("Confirm") }
            OutlinedButton(onClick = onDecline, enabled = !busy, modifier = Modifier.weight(1f)) { Text("Decline") }
        }
        onMessage?.let { TextButton(onClick = it) { Text("Message") } }
    }
}
