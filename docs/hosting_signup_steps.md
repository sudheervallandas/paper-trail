# Sign-up and publishing steps (for the browser; nothing here has been done)

Use vallandassudheer@gmail.com for both accounts. No paid plans.

## A. Meko Cloud (free tier)
1. Open https://cloud.mekodata.ai and sign up with vallandassudheer@gmail.com (or Google sign-in). Free tier, no card.
2. Create a datapack named `paper-trail` (or let the app create it on first run).
3. Settings > API Keys: create a user API key. Store it outside the repo (never commit it). Free-tier limits are one-time allowances (for example 1,000 context searches, 1,000 memory searches, 10,000 memory adds), so use a fresh datapack per demo and avoid repeated full runs.
4. Run locally against it:
   `MEKO_URL=https://mcp.mekodata.ai/mcp MEKO_TOKEN=<key> python -m paper_trail demo INV-1011 --datapack paper-trail-demo --llm none`
   (The Meko Cloud tool names and responses should match local Meko, but this has not been tested against the cloud yet.)
5. In the portal, open the datapack: Conversations (trace per turn), Memory (the shared blocked-action facts), Knowledge, Artifacts (the audit report). Take screenshots of the trace view and the memory list.

## B. Hugging Face Space (free CPU, static or Gradio)
The Space folder is prepared at `hf-space/` (Gradio app, offline demo by default, optional visitor-supplied Gemini key).
1. Sign up at https://huggingface.co/join with vallandassudheer@gmail.com and verify the email.
2. Create a token at https://huggingface.co/settings/tokens with **write** permission (needed to push). Keep it out of the repo.
3. Create the Space: https://huggingface.co/new-space. Owner: your username. Name: `paper-trail`. SDK: **Gradio**. Hardware: **CPU basic (free)**. Visibility: Public.
4. Upload the contents of `hf-space/` (app.py, requirements.txt, README.md, LICENSE, paper_trail/, data/, policies/), either through the web UI ("Files and versions" > "Add file" > "Upload files") or by pushing with git. Do not upload `hf-space/.venv`.
   Git option (token passed only for this command, not saved):
   ```bash
   git clone https://huggingface.co/spaces/<username>/paper-trail /tmp/pt-space
   cp -r hf-space/app.py hf-space/requirements.txt hf-space/README.md hf-space/LICENSE hf-space/paper_trail hf-space/data hf-space/policies /tmp/pt-space/
   cd /tmp/pt-space && git add -A && git commit -m "Paper Trail demo" 
   git -c http.extraHeader="Authorization: Bearer $(cat ~/private/hf-token)" push
   ```
   (An HF token already exists at ~/private/hf-token on the box; whether it has write scope and belongs to the new account is unverified.)
5. Wait for the build, open the Space URL, press "Run the demo". Confirm the offline mode works.
6. Put the Space URL into the HackerEarth draft.

## C. After both are live
- Update `docs/submission_draft.md` placeholders, record the video, and have Sudheer review the draft. Do not submit without his approval.
