---
title: Paper Trail
emoji: 🧾
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 6.33.0
app_file: app.py
pinned: false
license: mit
short_description: Accounts-payable agents that show their work and share what they learn
---

# Paper Trail (demo)

Accounts-payable agents that can show their work, and that learn from each other's near misses.

The demo runs offline by default: a built-in in-memory context store and no language model. A visitor can paste their own free Gemini API key to turn on the optional model layer, which reads the invoice emails and writes plain-language summaries. The policy guard decides every action either way. The key is used only for that request and is not stored.

The full project stores the shared context in Meko. Source code and README: [github.com/sudheervallandas/paper-trail](https://github.com/sudheervallandas/paper-trail)

By Sudheer Kumar Vallandas. All data is synthetic.
