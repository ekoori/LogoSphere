package com.krbavcic.logosphere.core

import com.krbavcic.logosphere.core.api.BearerAuthInterceptor
import com.krbavcic.logosphere.core.api.LogoSphereApi
import com.krbavcic.logosphere.core.api.LogoSphereJson
import com.krbavcic.logosphere.core.model.NewOpening
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

/** A group's documents (docs/plans/2026-12-02-volunteering-design.md, section 4). */
class DocumentsTest {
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
    fun aDocumentReadsAsBlocks() = runTest {
        server.enqueue(
            MockResponse().setBody(
                """{"document":{"id":"d","group_id":"p","title":"Site safety","body":"# Hi","version":1,"latest_version":2,
                   "blocks":[{"type":"heading","level":1,"spans":[{"text":"Hi"}]},
                             {"type":"paragraph","spans":[{"text":"Wear "},{"text":"gloves","bold":true},{"text":"map","link":"https://example.org"}]},
                             {"type":"list","ordered":true,"items":[[{"text":"Sign in"}],[{"text":"Sign out"}]]}]},
                   "group":{"id":"p","kind":"project","name":"Bee"},"versions":[{"version":2},{"version":1}],"can_manage":false}""",
            ),
        )
        val read = api.document("d", version = 1)
        assertEquals("/api/documents/d?version=1", server.takeRequest().path)
        val (heading, words, steps) = read.document.blocks
        assertEquals("heading" to 1, heading.type to heading.level)
        assertTrue(words.spans[1].bold)
        assertEquals("https://example.org", words.spans[2].link)
        assertEquals(listOf("Sign in", "Sign out"), steps.items.map { it.single().text })
        assertTrue(read.document.isOld)
        assertEquals("Bee", read.group!!.name)
    }

    @Test
    fun writingAndAttaching() = runTest {
        server.enqueue(MockResponse().setBody("""{"document":{"id":"d"}}"""))
        api.createDocument("p", "Site safety", "Wear gloves")
        val made = server.takeRequest()
        assertEquals("/api/groups/p/documents", made.path)
        assertEquals("Wear gloves", LogoSphereJson.parseToJsonElement(made.body.readUtf8()).jsonObject["body"]!!.jsonPrimitive.content)

        server.enqueue(MockResponse().setBody("""{"service_id":"o"}"""))
        api.createOpening(NewOpening("need", "single", "Bee", "", null, null, "Bee", documentIds = listOf("d")))
        val posted = LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        assertEquals(listOf("d"), posted["document_ids"]!!.jsonArray.map { it.jsonPrimitive.content })

        server.enqueue(MockResponse().setBody("""{"versioned":false}"""))
        api.editOpening("o", "Bee", "", documentIds = emptyList())
        val edited = LogoSphereJson.parseToJsonElement(server.takeRequest().body.readUtf8()).jsonObject
        assertEquals(0, edited["document_ids"]!!.jsonArray.size)
    }
}
