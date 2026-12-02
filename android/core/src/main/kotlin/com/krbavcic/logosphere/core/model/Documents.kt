package com.krbavcic.logosphere.core.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// An alliance's or project's documents (backend/app/utils/documents.py), their words parsed by the server
// into blocks so the app draws them without a markdown library.

@Serializable
data class DocumentSummary(
    val id: String,
    val title: String = "",
    val version: Int = 1,
    @SerialName("updated_at") val updatedAt: String? = null,
    @SerialName("group_id") val groupId: String? = null,
    /** On an opening's attachable ones: whose it is. */
    @SerialName("group_name") val groupName: String? = null,
)

@Serializable
data class DocumentList(
    val documents: List<DocumentSummary> = emptyList(),
    @SerialName("can_manage") val canManage: Boolean = false,
)

/** A run of words: plain, bold, or a link (http, https or mailto). */
@Serializable
data class DocumentSpan(val text: String = "", val bold: Boolean = false, val link: String? = null)

/** A heading (level 1 to 3), a paragraph, or a list whose [items] are each a line's spans. */
@Serializable
data class DocumentBlock(
    val type: String = "paragraph",
    val level: Int = 1,
    val spans: List<DocumentSpan> = emptyList(),
    val ordered: Boolean = false,
    val items: List<List<DocumentSpan>> = emptyList(),
)

@Serializable
data class DocumentVersion(
    val version: Int,
    @SerialName("made_at") val madeAt: String? = null,
)

@Serializable
data class GroupDocument(
    val id: String,
    @SerialName("group_id") val groupId: String = "",
    val title: String = "",
    /** The words as written, for changing them. */
    val body: String = "",
    val blocks: List<DocumentBlock> = emptyList(),
    val version: Int = 1,
    @SerialName("latest_version") val latestVersion: Int = 1,
    @SerialName("made_at") val madeAt: String? = null,
    @SerialName("made_by_name") val madeByName: String? = null,
) {
    val isOld: Boolean get() = version != latestVersion
}

@Serializable
data class DocumentRead(
    val document: GroupDocument,
    val group: GroupSummary? = null,
    val versions: List<DocumentVersion> = emptyList(),
    @SerialName("can_manage") val canManage: Boolean = false,
)
