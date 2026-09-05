## 16. IDE implementation brief: apply the new upgrades

Copy the following instructions to the coding IDE agent. The agent must implement the changes directly in the existing repository.

### Role and restrictions

You are editing the existing Chat2Site Streamlit project. Inspect the current files before editing and preserve existing behavior unless this brief changes it.

You may only inspect and edit repository files. Do not run `pip install`, package managers, the Streamlit app, tests, linters, formatters, build commands, or any other terminal command. Do not create commits or branches. Do not ask the user to provide API keys in chat.

At the end, report the files changed and give the user the manual setup and run steps. Do not claim that tests or installation were completed.

### Upgrade A: make login optional

Implement these behaviors in `streamlit_app.py`:

1. A new visitor must enter the builder directly without logging in.
2. Change the initial route from the blocking login screen to a guest chat screen.
3. Create one session-only guest project in `st.session_state` with a generated project ID, a default name, and `user_id = None`.
4. Allow guest users to chat, extract website data, render, and publish as they do now.
5. Guard every MongoDB project read/write and deployment-record update so guests never access MongoDB project data.
6. Add a compact “Log in” control in the top-right area and retain a usable login/OTP flow.
7. Keep the dashboard available only after authentication.
8. After a guest logs in, provide an explicit way to save/migrate the current guest project to that account. Never silently discard guest work.
9. Preserve the existing user ownership rule: authenticated project queries must always filter by the current `user_id`.
10. Preserve same-project, same-Netlify-site updates for authenticated projects.

### Upgrade B: Jarvis-style voice mode

Implement a voice conversation mode, not a record-and-confirm form.

1. Add a small voice orb button in the left sidebar.
2. When clicked, switch to voice-call mode and show one large central orb in the main area.
3. In voice-call mode, do not show transcripts, editable text, confirmation forms, or ordinary chat text as the interaction surface.
4. Capture one utterance at a time, detect when the user stops speaking, and transcribe silently.
5. Send the hidden transcription through the existing `handle_user_input()` path so voice and typing share the same prompt, conversation, extraction, and publishing logic.
6. Generate the normal assistant response, synthesize it to speech, and play it automatically or through the central orb.
7. Return to listening after each assistant response so the user can continue speaking naturally.
8. Show clear visual orb states such as idle, listening, processing, and speaking. Keep the central orb dimension stable.
9. Add graceful text-only fallback when microphone permission, transcription, or speech synthesis fails.

### Voice publishing confirmation

Add a publish-confirmation state shared by voice and typed input where practical.

1. When the user says “publish”, “generate”, “launch”, or an equivalent command, do not call `run_publish()` immediately.
2. Have the orb ask aloud, “Are you sure you want to publish?”
3. Keep listening for a spoken “yes”, “confirm”, or equivalent.
4. On confirmation, exit voice-call mode, hide the large orb, call `run_publish()` exactly once, and show the existing normal published link/result.
5. On “no”, cancel the pending publish and remain in voice-call mode.
6. Prevent duplicate publishing caused by Streamlit reruns.

### Dependencies and voice module

Edit `requirements.txt` to add the dependencies required by the implementation, but do not install them:

- `groq` for Groq audio transcription
- `edge-tts` for keyless online speech synthesis, unless browser-native speech synthesis is implemented instead
- A Streamlit version supporting `st.audio_input`, if the existing version is too old

Create `voice.py` if that keeps provider logic separate. It should expose focused functions such as:

- `transcribe_audio(uploaded_audio) -> str`
- `synthesize_speech(text) -> bytes` or an audio-file path

Use the existing `GROQ_API_KEY2` for both the current LLM and Groq transcription. Read voice settings from environment variables with sensible defaults. Enforce reasonable audio size/duration limits and return useful non-secret errors.

Do not create a second conversation or prompt system. Do not log API keys or raw private audio.

### Environment documentation

Update documentation with this local `.env` example:

```dotenv
GROQ_API_KEY2=gsk_your_groq_key_here
MONGODB_URI=mongodb+srv://username:password@cluster.mongodb.net/?retryWrites=true&w=majority
MONGODB_DB=chat2site
NETLIFY_AUTH_TOKEN=your_netlify_personal_access_token
VOICE_STT_PROVIDER=groq
VOICE_STT_MODEL=whisper-large-v3-turbo
VOICE_TTS_PROVIDER=edge-tts
VOICE_TTS_VOICE=en-US-JennyNeural
```

Explain that Groq is the only additional voice API key required, `edge-tts` requires no key, and provider usage is subject to free-tier/service limits. Keep `.env` and Streamlit secrets excluded from version control. Use `GROQ_API_KEY2` consistently because that is what the current code reads.

### Manual checks for the user

After editing files, tell the user to:

1. Create `.env` and fill in the required keys.
2. Run `pip install -r requirements.txt` manually.
3. Start the app with `streamlit run streamlit_app.py`.
4. Open the app as a guest and verify normal typed chat and publishing.
5. Click the sidebar orb and verify the large central orb appears.
6. Speak several turns and verify no transcript or confirmation UI appears.
7. Say “publish”, then say “yes”, and verify the orb disappears and the normal link appears.
8. Say “no” after a publish request and verify publishing does not occur.
9. Log in and verify saved projects and same-link updates still work.
10. Test microphone denial and voice-provider failure to verify typed chat remains usable.
