package com.krbavcic.logosphere.core

import com.krbavcic.logosphere.core.api.BearerAuthInterceptor
import com.krbavcic.logosphere.core.api.LogoSphereApi
import com.krbavcic.logosphere.core.api.LogoSphereJson
import com.krbavcic.logosphere.core.logic.Kinds
import com.krbavcic.logosphere.core.model.KindChange
import com.krbavcic.logosphere.core.model.NewOpening
import com.krbavcic.logosphere.core.model.Opening
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Test

/** What an opening is about: help, a thing to give, a thing to lend (docs/plans/2026-12-02-volunteering-design.md). */
class KindsTest {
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
    fun wordsMatchTheSite() {
        assertEquals("Time and help", Kinds.choice(Kinds.HELP, isOffer = true))
        assertEquals("A thing to borrow", Kinds.choice(Kinds.LEND, isOffer = false))
        assertEquals("A thing", Kinds.choice(Kinds.GIVE, isOffer = false))
        assertEquals("Help wanted", Kinds.badge(Kinds.HELP, isOffer = false))
        assertEquals("To lend", Kinds.badge(Kinds.LEND, isOffer = true))
        assertNull(Kinds.badge(Kinds.GIVE, isOffer = true))
        assertNull(Kinds.badge(null, isOffer = true))
    }

    @Test
    fun timeIsForHelpOnly() {
        assertEquals("about 2 h a week", Kinds.timeToSend(Kinds.HELP, "  about   2 h a week "))
        assertNull(Kinds.timeToSend(Kinds.HELP, "   "))
        assertNull(Kinds.timeToSend(Kinds.GIVE, "an hour"))
        assertEquals(Kinds.TIME_MAX, Kinds.timeToSend(Kinds.HELP, "x".repeat(80))!!.length)
    }

    @Test
    fun anOlderLoanReadsAsLend() {
        val old = LogoSphereJson.decodeFromString(Opening.serializer(), """{"service_id":"a","title":"Drill","borrow":true}""")
        assertEquals(Kinds.LEND, old.kind)
        val help = LogoSphereJson.decodeFromString(Opening.serializer(),
            """{"service_id":"b","title":"Bee","kind":"help","time_commitment":"One-off"}""")
        assertEquals(Kinds.HELP to "One-off", help.kind to help.timeCommitment)
        assertNull(LogoSphereJson.decodeFromString(Opening.serializer(), """{"service_id":"c","title":"Old"}""").kind)
    }

    @Test
    fun postingAndEditingSendTheKind() = runTest {
        server.enqueue(MockResponse().setBody("""{"service_id":"o"}"""))
        api.createOpening(NewOpening("need", "perpetual", "Working bee", "", null, null, null, kind = "help", timeCommitment = "One-off"))
        val posted = LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        assertEquals("help", posted["kind"]!!.jsonPrimitive.content)
        assertEquals("One-off", posted["time_commitment"]!!.jsonPrimitive.content)
        assertFalse("borrow" in posted)

        server.enqueue(MockResponse().setBody("""{"versioned":false}"""))
        api.editOpening("o", "Working bee", "", KindChange("give", null))
        val edited = LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        assertEquals("give", edited["kind"]!!.jsonPrimitive.content)
        assertEquals(JsonNull, edited["time_commitment"])

        server.enqueue(MockResponse().setBody("""{"versioned":false}"""))
        api.editOpening("o", "Working bee", "")
        assertFalse("kind" in LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject)
    }
}
