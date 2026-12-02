package com.krbavcic.logosphere.core.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// An alliance's or project's checklists (backend/app/utils/checklists.py): what everyone ticks before taking up
// one of its openings, and, for its managers, who ticked what.

/** One line to tick; it may link one of the group's documents (null once that is removed). */
@Serializable
data class ChecklistItem(
    val words: String,
    @SerialName("document_id") val documentId: String? = null,
    @SerialName("document_title") val documentTitle: String? = null,
)

/** A checklist; on an opening it says whose ([groupName]). An opening's attachable ones carry no items. */
@Serializable
data class Checklist(
    val id: String,
    val title: String = "",
    @SerialName("group_id") val groupId: String? = null,
    @SerialName("group_name") val groupName: String? = null,
    val items: List<ChecklistItem> = emptyList(),
    @SerialName("updated_at") val updatedAt: String? = null,
)

@Serializable
data class ChecklistList(
    val checklists: List<Checklist> = emptyList(),
    @SerialName("can_manage") val canManage: Boolean = false,
)

@Serializable
data class ChecklistMade(val checklist: Checklist)

/** One taking-up of an opening that carried one of the group's checklists: who, which opening, what they ticked. */
@Serializable
data class GroupTick(
    @SerialName("take_part_id") val takePartId: String,
    @SerialName("made_at") val madeAt: String? = null,
    val opening: TickedOpening,
    val person: PersonRef,
    val ticks: List<Tick> = emptyList(),
)

/** Which opening it was; no [title] once the opening is gone. */
@Serializable
data class TickedOpening(val id: String, val title: String? = null)

/** A page of them, newest first; [next] asks for the page after. */
@Serializable
data class GroupTicks(val ticks: List<GroupTick> = emptyList(), val next: String? = null)

/** An edit of which checklist an opening carries; a null [id] takes it off. */
data class ChecklistChange(val id: String?)
