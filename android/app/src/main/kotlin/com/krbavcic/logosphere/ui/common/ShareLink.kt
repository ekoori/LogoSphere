package com.krbavcic.logosphere.ui.common

import android.content.Intent
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.platform.LocalContext
import com.krbavcic.logosphere.ui.LocalAppContainer

/**
 * The top bar's Share, as the web's (frontend/src/components/ShareLink.js): the system share sheet
 * with the web address of what the screen shows ([com.krbavcic.logosphere.core.logic.Links]). The
 * server gives that address its own link preview, and whoever it reaches sees what a direct link
 * shows them (backend/app/utils/links.py).
 */
@Composable
fun ShareAction(path: String, title: String) {
    val context = LocalContext.current
    val api = LocalAppContainer.current.api
    IconButton(onClick = {
        val send = Intent(Intent.ACTION_SEND).setType("text/plain")
            .putExtra(Intent.EXTRA_TEXT, api.webUrl(path))
            .putExtra(Intent.EXTRA_SUBJECT, title)
            .putExtra(Intent.EXTRA_TITLE, title)
        context.startActivity(Intent.createChooser(send, null))
    }) {
        Icon(Icons.Filled.Share, contentDescription = "Share")
    }
}
