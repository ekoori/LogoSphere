package com.krbavcic.logosphere.core

import com.krbavcic.logosphere.core.api.BearerAuthInterceptor
import com.krbavcic.logosphere.core.api.LogoSphereApi
import com.krbavcic.logosphere.core.api.LogoSphereJson
import com.krbavcic.logosphere.core.logic.Requirements
import com.krbavcic.logosphere.core.model.ExchangeDetail
import com.krbavcic.logosphere.core.model.NewOpening
import com.krbavcic.logosphere.core.model.Opening
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.jsonArray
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

/** What an opening asks first, and the ticks (docs/plans/2026-12-02-volunteering-design.md, section 3). */
class RequirementsTest {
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

    private fun sentList(name: String) =
        LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject[name]?.jsonArray?.map { it.jsonPrimitive.content }

    @Test
    fun linesAreKeptAsTheServerKeepsThem() {
        assertEquals(listOf("18 or older", "Bring gloves"), Requirements.parseLines("18 or older\n\n  Bring   gloves \n18 or older"))
        assertEquals(emptyList<String>(), Requirements.parseLines(""))
        assertEquals("At most 20 things to tick.", Requirements.problem((0..20).map { "n$it" }))
        assertEquals("Each one is at most 200 characters.", Requirements.problem(listOf("x".repeat(201))))
        assertNull(Requirements.problem(listOf("Bring gloves")))
    }

    @Test
    fun tickingAgainSendsTheEarlierTicksToo() {
        assertEquals(listOf("A", "B", "C"), Requirements.ticksToSend(listOf("A", "B", "C"), listOf("C"), setOf("C")))
        assertEquals(listOf("A", "C"), Requirements.ticksToSend(listOf("A", "B", "C"), listOf("B", "C"), setOf("C")))
    }

    @Test
    fun ticksDecode() {
        val opening = LogoSphereJson.decodeFromString(
            Opening.serializer(),
            """{"service_id":"o","requirements":["18 or older","Bring gloves"],
               "acceptance_ticks":{"b":{"ticks":[{"words":"18 or older","ticked_at":"2026-12-03T09:00:00"}],"missing":["Bring gloves"]}}}""",
        )
        assertEquals(listOf("18 or older", "Bring gloves"), opening.requirements)
        assertEquals(listOf("Bring gloves"), opening.acceptanceTicks["b"]!!.missing)
        assertEquals("18 or older", opening.acceptanceTicks["b"]!!.ticks.single().words)
        val exchange = LogoSphereJson.decodeFromString(
            ExchangeDetail.serializer(),
            """{"exchange":{"exchange_id":"x","ticks":[{"words":"Bring gloves"}]}}""",
        )
        assertEquals("Bring gloves", exchange.exchange.ticks.single().words)
    }

    @Test
    fun requestsCarryRequirementsAndTicks() = runTest {
        server.enqueue(MockResponse().setBody("""{"service_id":"o"}"""))
        api.createOpening(NewOpening("need", "single", "Bee", "", null, null, null, kind = "help", requirements = listOf("Bring gloves")))
        assertEquals(listOf("Bring gloves"), sentList("requirements"))

        server.enqueue(MockResponse().setBody("""{"versioned":false}"""))
        api.editOpening("o", "Bee", "", requirements = listOf("Bring gloves", "Closed shoes"))
        assertEquals(listOf("Bring gloves", "Closed shoes"), sentList("requirements"))

        server.enqueue(MockResponse().setBody("""{"versioned":false}"""))
        api.editOpening("o", "Bee", "")
        assertFalse("requirements" in LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject)

        server.enqueue(MockResponse().setBody("""{"status":"pending"}"""))
        api.acceptOpening("o", ticks = listOf("Bring gloves"))
        assertEquals(listOf("Bring gloves"), sentList("ticks"))
    }
}
