package com.koras.healthconnect.testapp

import android.os.Bundle
import android.widget.TextView
import androidx.activity.ComponentActivity

/** Health Connect opens this when the user asks why the app wants access. */
class RationaleActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(TextView(this).apply {
            setText(R.string.rationale)
            fitsSystemWindows = true
        })
    }
}
