package com.krbavcic.logosphere.core

import com.krbavcic.logosphere.core.api.BearerAuthInterceptor
import com.krbavcic.logosphere.core.api.LogoSphereApi
import com.krbavcic.logosphere.core.api.LogoSphereJson
import com.krbavcic.logosphere.core.logic.EventDraft
import com.krbavcic.logosphere.core.logic.Events
import com.krbavcic.logosphere.core.model.CommunityEvent
import com.krbavcic.logosphere.core.model.EventLinkChange
import com.krbavcic.logosphere.core.model.EventNext
import com.krbavcic.logosphere.core.model.EventTime
import com.krbavcic.logosphere.core.model.NewOpening
import com.krbavcic.logosphere.core.model.Opening
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.time.Instant
import java.time.ZoneId
import java.util.Locale

/** Spots, a date's roster, and a Help opening's event (docs/plans/2026-12-02-volunteering-design.md, section 6). */
class RostersTest {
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

    @Test
    fun spotsSayWhatIsLeft() {
        assertEquals("2 of 5 spots left", Events.spotsText(5, 2))
        assertEquals("Full", Events.spotsText(5, 0))
        assertNull(Events.spotsText(null, null))
        assertTrue(Events.isFull(5, EventTime("2026-12-12", spotsLeft = 0)))
        assertFalse(Events.isFull(5, EventTime("2026-12-12", spotsLeft = 0, myAnswer = "going")))
    }

    @Test
    fun anOpeningSaysItsEventsNextDate() {
        val utc = ZoneId.of("UTC")
        val now = Instant.parse("2026-12-03T10:00:00Z")
        val next = EventNext("2026-12-10", "2026-12-10T08:00:00", "2026-12-10T10:00:00", going = 2, spotsLeft = 3)
        val told = Events.nextText(next, utc, now, Locale.ENGLISH)
        assertTrue(told, told.startsWith("Next: Thu 10 Dec, "))
        assertTrue(told, told.endsWith(" · 3 spots left"))
        assertTrue(Events.nextText(next.copy(spotsLeft = 0), utc, now, Locale.ENGLISH).endsWith(" · full"))
        assertFalse(Events.nextText(next.copy(spotsLeft = null), utc, now, Locale.ENGLISH).contains("spots"))
    }

    @Test
    fun aDraftSaysItsSpots() {
        val draft = EventDraft(title = "Creek day", day = "2026-12-12", clock = "09:00", spots = " 6 ")
        assertNull(draft.problem)
        assertEquals(6, draft.body()["spots"]!!.jsonPrimitive.int)
        assertEquals(JsonNull, draft.copy(spots = "").body()["spots"])
        assertEquals("Spots are a number from 1 to 10,000, or leave it empty for no limit.", draft.copy(spots = "0").problem)
        val event = LogoSphereJson.decodeFromString(CommunityEvent.serializer(), """{"id":"e","spots":4,"starts":"2026-12-12T09:00"}""")
        assertEquals("4", EventDraft.of(event).spots)
    }

    @Test
    fun theRosterAndTakingOff() = runTest {
        server.enqueue(MockResponse().setBody(
            """{"day":"2026-12-12","spots":4,"spots_left":3,"can_manage":true,"people":[{"id":"b","name":"Ben","answer":"going"}]}""",
        ))
        val roster = api.roster("e", "2026-12-12")
        assertEquals("/api/events/e/roster?day=2026-12-12", server.takeRequest().path)
        assertEquals("Ben" to 3, roster.people.single().name to roster.spotsLeft)

        server.enqueue(MockResponse().setBody("""{"day":"2026-12-12","people":[]}"""))
        api.removeFromDate("e", "2026-12-12", "b")
        val sent = LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        assertEquals("b", sent["user"]!!.jsonPrimitive.content)
    }

    @Test
    fun checkingInBothWays() = runTest {
        server.enqueue(MockResponse().setBody(
            """{"day":"2026-12-12","checkin_open":true,"my_checkin":"self","people":[
               {"id":"b","name":"Ben","answer":"going","checkin":"both"},{"id":"w","name":"Wren","answer":null,"checkin":"organiser"}]}""",
        ))
        val roster = api.checkIn("e", "2026-12-12")
        val mine = LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        assertEquals("true", mine["here"]!!.jsonPrimitive.content)
        assertTrue(roster.checkinOpen)
        assertNull(roster.people.last().answer)
        assertEquals("here: both said", Events.checkinText(roster.people.first().checkin))
        assertEquals("You said you're here.", Events.myCheckinText(roster.myCheckin))

        server.enqueue(MockResponse().setBody("""{"day":"2026-12-12","people":[]}"""))
        api.markCame("e", "2026-12-12", "w", came = false)
        val marked = LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        assertEquals("w" to "false", marked["user"]!!.jsonPrimitive.content to marked["came"]!!.jsonPrimitive.content)
        assertTrue(Events.organiserMarked("both") && !Events.organiserMarked("self") && Events.selfMarked("self"))
    }

    @Test
    fun aHelpOpeningLinksAnEvent() = runTest {
        val opening = LogoSphereJson.decodeFromString(
            Opening.serializer(),
            """{"service_id":"o","event_id":"e","event":{"id":"e","title":"Creek day","spots":4,
               "next":{"day":"2026-12-12","starts_at":"2026-12-12T09:00:00","going":1,"spots_left":3}}}""",
        )
        assertEquals(3, opening.event?.next?.spotsLeft)

        server.enqueue(MockResponse().setBody("""{"service_id":"o"}"""))
        api.createOpening(NewOpening("need", "single", "Help", "", null, null, null, kind = "help", eventId = "e"))
        assertEquals("e", LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject["event_id"]!!.jsonPrimitive.content)

        server.enqueue(MockResponse().setBody("""{"versioned":false}"""))
        api.editOpening("o", "Help", "", event = EventLinkChange(null))
        assertEquals(JsonNull, LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject["event_id"])
    }
}
