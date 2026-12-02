package com.krbavcic.logosphere.core

import com.krbavcic.logosphere.core.api.BearerAuthInterceptor
import com.krbavcic.logosphere.core.api.LogoSphereApi
import com.krbavcic.logosphere.core.api.LogoSphereJson
import com.krbavcic.logosphere.core.logic.Requirements
import com.krbavcic.logosphere.core.model.ChecklistChange
import com.krbavcic.logosphere.core.model.ChecklistItem
import com.krbavcic.logosphere.core.model.GroupTicks
import com.krbavcic.logosphere.core.model.NewOpening
import com.krbavcic.logosphere.core.model.Opening
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Before
import org.junit.Test

/** A group's checklists on openings, and who ticked them (docs/plans/2026-12-02-volunteering-design.md, section 5). */
class ChecklistsTest {
    private lateinit var server: MockWebServer
    private lateinit var api: LogoSphereApi

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        val base = server.url("/")
        val client = OkHttpClient.Builder().addInterceptor(BearerAuthInterceptor({ base }, { "tok" })).build()
        api = LogoSphereApi(client, server = { base })
    }

    @After
    fun tearDown() = server.shutdown()

    private val opening = LogoSphereJson.decodeFromString(
        Opening.serializer(),
        """{"service_id":"o","title":"Bee","requirements":["Bring gloves","18 or older"],"checklist_id":"c",
           "checklist":{"id":"c","title":"Before a bee","group_name":"Creek project","items":[
             {"words":"18 or older"},{"words":"I've read the safety note","document_id":"d","document_title":"Site safety"}]},
           "attachable_checklists":[{"id":"c","title":"Before a bee","group_id":"p","group_name":"Creek project"}]}""",
    )

    @Test
    fun aChecklistJoinsTheOpeningsOwnItems() {
        assertEquals(listOf("Bring gloves", "18 or older", "I've read the safety note"), Requirements.allToTick(opening.requirements, opening.checklist))
        assertEquals(listOf("Bring gloves"), Requirements.allToTick(listOf("Bring gloves"), null))
        assertEquals("d", Requirements.linkedDocuments(opening.checklist)["I've read the safety note"]?.documentId)
        assertEquals("Creek project", opening.attachableChecklists.single().groupName)
    }

    @Test
    fun theEditorsRowsBecomeItems() {
        val rows = listOf(ChecklistItem("  Read   it ", "d"), ChecklistItem("   "), ChecklistItem("Gloves"))
        assertEquals(listOf(ChecklistItem("Read it", "d"), ChecklistItem("Gloves")), Requirements.checklistItems(rows))
    }

    @Test
    fun makingCarryingAndTakingOff() = runTest {
        server.enqueue(MockResponse().setBody("""{"checklist":{"id":"c","title":"Before a bee"}}"""))
        api.createChecklist("p", "Before a bee", listOf(ChecklistItem("18 or older"), ChecklistItem("Read it", "d")))
        val made = server.takeRequest()
        assertEquals("/api/groups/p/checklists", made.path)
        val items = LogoSphereJson.parseToJsonElement(made.body.readUtf8()).jsonObject["items"]!!.jsonArray
        assertEquals(JsonNull, items[0].jsonObject["document_id"])
        assertEquals("d", items[1].jsonObject["document_id"]!!.jsonPrimitive.content)

        server.enqueue(MockResponse().setBody("""{"service_id":"o"}"""))
        api.createOpening(NewOpening("need", "single", "Bee", "", null, null, "Bee", checklistId = "c"))
        assertEquals("c", LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject["checklist_id"]!!.jsonPrimitive.content)

        server.enqueue(MockResponse().setBody("""{"versioned":false}"""))
        api.editOpening("o", "Bee", "", checklist = ChecklistChange(null))
        assertEquals(JsonNull, LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject["checklist_id"])

        server.enqueue(MockResponse().setBody("""{"versioned":false}"""))
        api.editOpening("o", "Bee", "")
        assertFalse("checklist_id" in LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject)
    }

    @Test
    fun ticksPageOn() = runTest {
        server.enqueue(MockResponse().setBody(
            """{"ticks":[{"take_part_id":"t","made_at":"2026-12-03T10:00:00","opening":{"id":"o","title":"Bee"},
               "person":{"id":"b","name":"Ben"},"ticks":[{"words":"18 or older"}]}],"next":"2026-12-03T10:00:00"}""",
        ))
        val page: GroupTicks = api.groupTicks("p", before = "2026-12-04T00:00:00")
        assertEquals("/api/groups/p/ticks?before=2026-12-04T00%3A00%3A00", server.takeRequest().path)
        assertEquals("Ben" to "Bee", page.ticks.single().person.name to page.ticks.single().opening.title)
        assertEquals("2026-12-03T10:00:00", page.next)
    }
}
