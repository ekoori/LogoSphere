package com.krbavcic.logosphere.ui.openings

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.produceState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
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
import com.krbavcic.logosphere.core.logic.Membership
import com.krbavcic.logosphere.core.model.Checklist
import com.krbavcic.logosphere.core.model.DocumentSummary
import com.krbavcic.logosphere.core.model.Community
import com.krbavcic.logosphere.core.model.CommunityKind
import com.krbavcic.logosphere.core.model.NewOpening
import com.krbavcic.logosphere.data.Change
import com.krbavcic.logosphere.ui.LoadViewModel
import com.krbavcic.logosphere.ui.LocalAppContainer
import com.krbavcic.logosphere.ui.LocalNavigator
import com.krbavcic.logosphere.ui.common.BackTopBar
import com.krbavcic.logosphere.ui.common.Choice
import com.krbavcic.logosphere.ui.common.LoadContent
import com.krbavcic.logosphere.ui.common.MetaText
import com.krbavcic.logosphere.ui.common.Picker
import com.krbavcic.logosphere.ui.common.PrimaryAction
import com.krbavcic.logosphere.ui.common.ScreenPadding
import com.krbavcic.logosphere.ui.common.SegmentedTabs
import com.krbavcic.logosphere.ui.common.SnackbarMessages
import com.krbavcic.logosphere.ui.common.readable
import kotlinx.coroutines.async
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.receiveAsFlow
import com.krbavcic.logosphere.ui.common.LocalSimple
import android.net.Uri
import android.widget.Toast
import androidx.compose.ui.platform.LocalContext
import kotlin.coroutines.cancellation.CancellationException
import com.krbavcic.logosphere.ui.common.AiPictureButton
import com.krbavcic.logosphere.ui.common.BannerField
import com.krbavcic.logosphere.ui.common.rememberPhotoTaker
import com.krbavcic.logosphere.ui.common.rememberPicturePicker
import com.krbavcic.logosphere.core.logic.PlaceDraft
import com.krbavcic.logosphere.core.logic.Places
import com.krbavcic.logosphere.core.logic.Sharing
import com.krbavcic.logosphere.core.logic.Kinds
import com.krbavcic.logosphere.core.logic.Requirements
import com.krbavcic.logosphere.ui.documents.ChecklistPicker
import com.krbavcic.logosphere.ui.events.EventPicker
import com.krbavcic.logosphere.ui.documents.DocumentPicker
import com.krbavcic.logosphere.ui.common.RequirementsField
import com.krbavcic.logosphere.ui.common.SharePicker
import com.krbavcic.logosphere.ui.common.PlaceDraftSaver
import com.krbavcic.logosphere.ui.common.PlacePicker

/** Where an opening may go; [actingAs] is the group it's posted for, when it isn't the member's own. */
data class PostingPlaces(val spheres: List<Community>, val projects: List<Community>, val actingAs: Community? = null) {
    /** A group's opening lives in its sphere (a sphere's, in itself) and a project's in that project. */
    val fixedSphereId: String? get() = actingAs?.let { if (it.kind == CommunityKind.Sphere) it.id else it.parentSphereId }
    val fixedProjectName: String? get() = actingAs?.takeIf { it.kind == CommunityKind.Project }?.name
}

class NewOpeningViewModel(
    private val app: AppContainer,
    private val actingAsKind: CommunityKind?,
    private val actingAsId: String?,
) : LoadViewModel<PostingPlaces>() {
    /** Posted, with what of it didn't save (its place, its picture). */
    private val _posted = Channel<List<String>>(Channel.BUFFERED)
    val posted = _posted.receiveAsFlow()

    init {
        load()
    }

    override suspend fun fetch(force: Boolean): PostingPlaces = coroutineScope {
        val user = app.session.user
        val spheres = async { app.communities.list(CommunityKind.Sphere, force) }
        val projects = async { app.communities.list(CommunityKind.Project, force) }
        val actingAs = async { if (actingAsKind != null && actingAsId != null) app.api.community(actingAsKind, actingAsId) else null }
        val group = actingAs.await()
        PostingPlaces(
            // Post where you belong (a platform admin may post anywhere); a group posts in its own sphere.
            spheres = spheres.await().filter {
                user?.isPlatformAdmin == true || Membership.isMember(it, user?.id) || it.id == group?.let { g ->
                    if (g.kind == CommunityKind.Sphere) g.id else g.parentSphereId
                }
            },
            // Closed projects take no new openings.
            projects = projects.await().filter { !it.isClosed },
            actingAs = group,
        )
    }

    fun post(opening: NewOpening, picture: Uri?, place: PlaceDraft) {
        if (opening.kind == null) {
            say("Say what it is: time and help, or a thing.")
            return
        }
        if (opening.title.isBlank()) {
            say("Give it a title.")
            return
        }
        Requirements.problem(opening.requirements)?.let { return say(it) }
        place.problem?.let { return say(it) }
        val lost = mutableListOf<String>()
        act(onSuccess = {
            app.openings.invalidate()
            app.changes.emit(Change.Openings)
            _posted.send(lost)
        }) {
            // Read first, so a bad file stops it before anything is posted.
            val upload = picture?.let { app.pictures.read(it) }
            val id = app.api.createOpening(opening)
            if (place.changed) {
                try {
                    app.api.savePlace(Places.OPENINGS, id, place)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    logFailure("opening place", e)
                    lost += "where it is"
                }
            }
            if (upload != null) {
                try {
                    app.api.setOpeningImage(id, upload)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    logFailure("opening picture", e)
                    lost += "the picture"
                }
            }
        }
    }
}

@Composable
fun NewOpeningScreen(actingAsKind: CommunityKind? = null, actingAsId: String? = null) {
    val app = LocalAppContainer.current
    val vm: NewOpeningViewModel = viewModel(key = "new-opening-$actingAsId") { NewOpeningViewModel(app, actingAsKind, actingAsId) }
    val navigator = LocalNavigator.current
    val state by vm.state.collectAsStateWithLifecycle()
    val busy by vm.busy.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    SnackbarMessages(vm.messages, snackbar)
    val context = LocalContext.current
    LaunchedEffect(vm) {
        vm.posted.collect { lost ->
            if (lost.isNotEmpty()) {
                val what = lost.joinToString(" and ")
                Toast.makeText(context, "Posted, but $what didn't save. You can add that from its page.", Toast.LENGTH_LONG).show()
            }
            navigator.back()
        }
    }
    var picture by rememberSaveable { mutableStateOf<Uri?>(null) }
    var pictureIsAi by rememberSaveable { mutableStateOf(false) }
    val pickPicture = rememberPicturePicker { picture = it; pictureIsAi = false }
    val takePicture = rememberPhotoTaker { picture = it; pictureIsAi = false }

    var type by rememberSaveable { mutableIntStateOf(0) }
    var cadence by rememberSaveable { mutableIntStateOf(0) }
    var title by rememberSaveable { mutableStateOf("") }
    var description by rememberSaveable { mutableStateOf("") }
    var sphereId by rememberSaveable { mutableStateOf<String?>(null) }
    var projectName by rememberSaveable { mutableStateOf<String?>(null) }
    var where by rememberSaveable(stateSaver = PlaceDraftSaver) { mutableStateOf(PlaceDraft()) }
    var kind by rememberSaveable { mutableStateOf<String?>(null) }
    var time by rememberSaveable { mutableStateOf("") }
    var asks by rememberSaveable { mutableStateOf("") }
    var alsoIn by rememberSaveable { mutableStateOf(listOf<String>()) }
    var docs by rememberSaveable { mutableStateOf(listOf<String>()) }
    var checklistId by rememberSaveable { mutableStateOf<String?>(null) }
    var eventId by rememberSaveable { mutableStateOf<String?>(null) }
    val simple = LocalSimple.current

    Scaffold(
        topBar = { BackTopBar("New opening", navigator::back) },
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        LoadContent(state, onRetry = vm::load, modifier = Modifier.padding(padding)) { places ->
            LaunchedEffect(places.actingAs) {
                places.fixedSphereId?.let { sphereId = it }
                places.fixedProjectName?.let { projectName = it }
            }
            val sphere = places.spheres.firstOrNull { it.id == sphereId }
            // Projects of the chosen sphere; all open projects when none is chosen.
            val projects = places.projects.filter { sphereId == null || it.parentSphereId == sphereId }
            // Documents it may attach: those of the group it's posted as (not a sphere: it has none) and of its project.
            val docGroups = listOfNotNull(
                places.actingAs?.takeIf { it.kind != CommunityKind.Sphere },
                places.projects.firstOrNull { it.name == projectName },
            ).distinctBy { it.id }
            val docChoices by produceState(emptyList<DocumentSummary>(), docGroups.map { it.id }) {
                value = docGroups.flatMap { group ->
                    try {
                        app.api.groupDocuments(group.id).documents.map { it.copy(groupName = group.name) }
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        emptyList()
                    }
                }
            }
            // And a checklist of theirs to tick too.
            val checklistChoices by produceState(emptyList<Checklist>(), docGroups.map { it.id }) {
                value = docGroups.flatMap { group ->
                    try {
                        app.api.groupChecklists(group.id).checklists.map { it.copy(groupName = group.name) }
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        emptyList()
                    }
                }
            }
            val shareable = if (simple || sphere == null) emptyList()
                else Sharing.choices(places.spheres, sphere.id, sphere.isDemo, app.session.user?.id)
            Column(
                Modifier
                    .padding(padding)
                    .imePadding()
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = ScreenPadding, vertical = 8.dp)
                    .readable(),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                places.actingAs?.let { group ->
                    Text(
                        "Posting as ${group.kind.glyph} ${group.name}",
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.primary,
                    )
                }
                SegmentedTabs(listOf("Offer", "Need"), type, { type = it })
                Text(
                    if (type == 0) "Something you can give — goods, skills or time." else "Something you or your community is asking for.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                KindChooser(type == 0, kind, { kind = it })
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it },
                    label = { Text("Title") },
                    placeholder = { Text(if (type == 0) "What are you offering?" else "What are you asking for?") },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("Description") },
                    placeholder = { Text("More details…") },
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences),
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 120.dp),
                )
                SegmentedTabs(listOf("One-time", "Ongoing"), cadence, { cadence = it })
                MetaText(
                    if (cadence == 0) "Closes once you confirm someone." else "Stays open and can be accepted again and again — like lessons.",
                    maxLines = 2,
                )
                if (kind == Kinds.HELP) TimeField(time, { time = it })
                if (!simple) RequirementsField(asks, { asks = it })
                Picker(
                    label = "Sphere",
                    choices = listOf(Choice(null, "None — visible to everyone")) + places.spheres.map { Choice(it.id, it.name) },
                    selected = sphereId,
                    enabled = places.fixedSphereId == null,
                    onSelect = {
                        sphereId = it
                        alsoIn = emptyList() // what it could be shared with follows from its own sphere
                        // A project from another sphere no longer fits.
                        if (projectName != null && places.projects.none { p -> p.name == projectName && (it == null || p.parentSphereId == it) }) {
                            projectName = null
                        }
                    },
                )
                if (shareable.isNotEmpty()) SharePicker(shareable, alsoIn, { alsoIn = it })
                PlacePicker(where.place, { where = where.copy(place = it) }, "Where (optional)")
                if (!simple || places.fixedProjectName != null) Picker(
                    label = "Project (optional)",
                    choices = listOf(Choice(null, "None")) + projects.map { Choice(it.name, it.name) },
                    selected = projectName,
                    enabled = places.fixedProjectName == null,
                    onSelect = { projectName = it },
                )
                if (!simple) DocumentPicker(docChoices, docs, { docs = it })
                if (!simple) ChecklistPicker(checklistChoices, checklistId, { checklistId = it })
                if (!simple && kind == Kinds.HELP) EventPicker(eventId, { eventId = it })
                BannerField(picture, null, null, onPick = pickPicture, onTake = takePicture, label = "picture", isAi = pictureIsAi)
                AiPictureButton("opening", title, description, onUse = { picture = it; pictureIsAi = true })
                PrimaryAction(
                    "Post to Openings",
                    busy = busy,
                    enabled = title.isNotBlank(),
                    onClick = {
                        vm.post(
                            NewOpening(
                                type = if (type == 0) "offer" else "need",
                                cadence = if (cadence == 0) "single" else "perpetual",
                                title = title,
                                description = description,
                                sphereId = sphere?.id,
                                sphereName = sphere?.name,
                                projectName = projectName,
                                actingAsId = places.actingAs?.id,
                                kind = kind,
                                timeCommitment = Kinds.timeToSend(kind, time),
                                requirements = Requirements.parseLines(asks),
                                documentIds = docs.filter { id -> docChoices.any { it.id == id } },
                                checklistId = checklistId?.takeIf { id -> checklistChoices.any { it.id == id } },
                                eventId = eventId.takeIf { kind == Kinds.HELP && !simple },
                                alsoSphereIds = alsoIn.filter { id -> shareable.any { it.id == id } },
                            ),
                            picture,
                            where,
                        )
                    },
                )
            }
        }
    }
}
