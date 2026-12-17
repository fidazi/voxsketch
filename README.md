# VoxSketch

Voice-Driven Forensic Facial Composite Generation — **initial 30% implementation**.

The existing React/TypeScript/Vite dashboard, FastAPI APIs, SQLAlchemy/PostgreSQL models, UUID sessions, version-zero attribute state, storage initialization, and audit records are preserved. The flow is recording → transcription → explicit transcript review → attribute extraction → explicit attribute review → initial image generation → stored result.

This is an academic composite demonstration, not an identification system. Generated faces are not guaranteed to match a real person. Iterative editing, identity preservation, sketch conversion, and administration are not implemented.

## Prerequisites

- Python 3.12 (tested with 3.12.10).
- Node.js 22.12+ or 24 and npm (tested with Node 24).
- PostgreSQL 16+ locally, or Docker Desktop running Linux containers.
- A browser supporting MediaRecorder, microphone access, and localhost or HTTPS.
- No GPU or model downloads for mock mode.

## Database and credentials

**Do not overwrite an existing `.env` or reset your database volume.** The existing `backend/.env` is untouched. Docker Compose now reads `POSTGRES_PASSWORD` instead of embedding a password in source code.

For Docker, copy the root `.env.example` only if no root `.env` exists. Set `POSTGRES_PASSWORD` to your **existing database password**, or choose one for a fresh database. Changing this variable does not change the password in an initialized PostgreSQL volume.

From the repository root:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Edit root .env before starting Docker.
docker compose up -d postgres
```

Alternatively, use installed PostgreSQL, create a `voxsketch` database and a login with access, and configure `backend/.env`.

`DATABASE_URL` has the format `postgresql+psycopg://USER:PASSWORD@localhost:5432/voxsketch`. **Percent-encode username/password components**, not the entire URL. For example, `@` becomes `%40`, `#` becomes `%23`, and `%` becomes `%25`. Encoding changes URL representation only, not the actual password. Never paste real credentials into source or shared terminal commands.

## Backend setup and migration

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Set the correct DATABASE_URL; keep MOCK_MODE=true.
$env:DEBUG = "false"
```

Explicit `DEBUG` avoids an ambient environment variable such as `DEBUG=release`. If PowerShell blocks activation, use `.\.venv\Scripts\python.exe -m pip`, `-m alembic`, and `-m uvicorn` directly.

**Fresh, empty database:**

```powershell
alembic upgrade head
```

**Existing Phase-A database created by the old application:** back it up with your PostgreSQL administration tool or `pg_dump`. Confirm it has the original eight application tables and no Alembic revision, then:

```powershell
alembic stamp 0001
alembic upgrade head
```

Stamp `0001` **only for the original Phase-A schema**. It records the existing baseline without creating/deleting tables. If migrations already exist, use `alembic current` and `alembic upgrade head`; do not stamp again. Revision `0002` adds confirmation/provenance columns with safe defaults. Startup no longer calls `create_all`. Destructive downgrades are unsupported; restore a backup if necessary.

The supplied `python scripts/upgrade_phase_a.py` helper validates original table/column names, creates a private `.backups/` PostgreSQL dump, stamps/upgrades, and verifies row counts. It requires `pg_dump` on PATH or PostgreSQL 18 in its standard Windows location. **The current local database was already upgraded to `0002` during implementation**, with all original row counts preserved. Do not run the adoption helper again on that database; ordinary `alembic upgrade head` is sufficient.

Start the backend:

```powershell
uvicorn app.main:app --reload
```

API docs: `http://localhost:8000/docs`. Health: `http://localhost:8000/health`.

## Frontend

In another PowerShell terminal:

```powershell
cd frontend
npm.cmd install
if (!(Test-Path .env)) { Copy-Item .env.example .env }
npm.cmd run dev
```

Open `http://localhost:5173`. `npm.cmd` avoids PowerShell restrictions on `npm.ps1`; on macOS/Linux use `npm`. `VITE_API_URL` defaults to `http://localhost:8000/api`.

## Exact 30% demonstration

1. Open the dashboard and click **Create new session**. The voice workspace opens for its UUID.
2. Click **Start Recording** and allow microphone access.
3. Say: “The person was a young man with an oval face, short black hair, brown eyes, thick eyebrows, a broad nose and a short beard.”
4. **Stop Recording**, play the audio, and **Re-record** if needed.
5. **Submit Recording** stores/transcribes the audio. If transcription fails, retry **Transcribe saved recording** without uploading again.
6. Edit the transcript and optionally **Save changes**. **Confirm transcript** saves remaining edits, explicitly confirms, and extracts attributes.
7. Compare the structured fields with the confirmed transcript. Unknown details remain empty. Correct fields; resolve any conflicts and acknowledge the review. **Save attributes** persists the draft.
8. **Confirm attributes**, then **Generate Initial Face**.
9. Review the **Initial Facial Composite**, session UUID, version 1, seed, transcript, and confirmed attributes. Prompt/model details are collapsible.
10. Reload or return from the dashboard to see the stored result. Create another session for another initial image.

`MOCK_MODE=true` returns a fixed sample transcript regardless of the recorded words and a clearly labeled PNG placeholder. It verifies the application flow; **it does not run Whisper or diffusion**. Edit the sample transcript to exercise other descriptions.

## Real Whisper, attribute analysis and diffusion mode

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements-ml.txt
```

Set these values in `backend/.env`, then restart the backend:

```dotenv
MOCK_MODE=false
WHISPER_MODEL=base
WHISPER_DEVICE=cpu
WHISPER_COMPUTE_TYPE=float32
ATTRIBUTE_EXTRACTOR=auto
ATTRIBUTE_AI_MODEL_ID=Qwen/Qwen2.5-0.5B-Instruct
ATTRIBUTE_AI_DEVICE=cpu
ATTRIBUTE_AI_MAX_INPUT_TOKENS=4096
ATTRIBUTE_AI_MAX_NEW_TOKENS=700
ATTRIBUTE_AI_FALLBACK_TO_RULES=true
DIFFUSION_MODEL_ID=stable-diffusion-v1-5/stable-diffusion-v1-5
DIFFUSION_DEVICE=cpu
DIFFUSION_DTYPE=float32
DIFFUSION_HEIGHT=512
DIFFUSION_WIDTH=512
DIFFUSION_STEPS=25
DIFFUSION_GUIDANCE_SCALE=8.5
```

### NVIDIA GPU acceleration

For a CUDA-capable NVIDIA GPU, first replace the CPU-only PyTorch package in the backend virtual environment with the CUDA wheel selected on the [official PyTorch install page](https://pytorch.org/get-started/locally/). Then configure:

```dotenv
ATTRIBUTE_AI_DEVICE=cuda
DIFFUSION_DEVICE=cuda
DIFFUSION_DTYPE=float16
```

Keep `WHISPER_DEVICE=cpu` for local speech transcription. Restart the backend and verify `torch.cuda.is_available()` is `True` before generating an image.

Services/models load lazily and are cached. Real mode runs local Transformers Whisper, the local Hugging Face attribute analyzer, and Hugging Face StableDiffusionPipeline. Whisper remains responsible for transcription; the attribute model only converts the confirmed transcript into validated `FacialAttributes` JSON. The UI always requires human review and confirmation before generation.

`ATTRIBUTE_EXTRACTOR=auto` uses the local Qwen instruction model in real mode and falls back to the conservative rule extractor if inference or JSON validation fails. Set `ATTRIBUTE_EXTRACTOR=ai` to fail visibly instead of falling back (even with `MOCK_MODE=true`), or `ATTRIBUTE_EXTRACTOR=rules` to use only the existing deterministic extractor. `MOCK_MODE=true` with `auto` keeps tests and the demonstration deterministic by using the rule extractor. The first real attribute extraction downloads `Qwen/Qwen2.5-0.5B-Instruct` from Hugging Face into the local Hugging Face cache; later requests reuse the process-level model and cache.

The analyzer reuses the existing `torch>=2.6,<3` and `transformers>=4.46,<5` dependencies in `requirements-ml.txt`; no packages or database migrations were added for extraction. The [Qwen model card](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) documents Transformers support and chat-template usage. `ATTRIBUTE_AI_DEVICE` accepts `cpu`, `cuda`, a PyTorch device such as `cuda:0`, or `auto` (CUDA when available, otherwise CPU). Restart the backend after changing model/device settings. Each worker process holds its own model; use one worker on memory-limited machines.

Inference is local: witness transcripts are not sent to a hosted inference API. Initial model acquisition needs network access; after caching, use `HF_HUB_OFFLINE=1` or point `ATTRIBUTE_AI_MODEL_ID` at a downloaded local model directory for offline operation. Exceptions are logged by type only, and fallback is shown in the review page's warnings. `ATTRIBUTE_AI_FALLBACK_TO_RULES=false` makes `auto` return a retryable 503 on failure. Inputs over the configured token budget (including instructions) are rejected rather than silently truncated. Invalid, truncated, duplicate-key, extra-key, and unsupported-value JSON is rejected before persistence.

Repository flow: `useAudioRecorder.ts` and `VoiceRecorder.tsx` capture audio; `ml/speech.py` runs Transformers Whisper; `Transcript.raw_text/corrected_text/confirmed` stores review state. The existing `POST /sessions/{id}/extract-attributes` calls `Workflow.extract`, then `services/attributes.py` selects `ml/attribute_analysis.py` or rules. Both return the existing strict `schemas/workflow.py:FacialAttributes`. Versioned `FacialAttribute.attributes_json` stores unconfirmed suggestions with warnings/conflicts. `SessionWorkspace` fetches workflow state into its editable draft; `AttributeForm` maps nested fields to controls and null to blank. Attribute confirmation remains required before `PromptBuilder` and image generation.

- **Whisper:** uses the existing PyTorch/Transformers stack locally with CPU/float32 defaults; no API key or CUDA is required. FFmpeg must be on PATH, or set `FFMPEG_BINARY` to its executable path. The adapter normalizes once to mono 16 kHz PCM WAV and reads samples directly without PyAV. First transcription downloads the configured model; subsequent runs use the Hugging Face cache. Once cached, `HF_HUB_OFFLINE=1` enables offline loading. `WHISPER_MODEL` accepts a model name such as `base`/`tiny`, a Hugging Face model repository, or a local Transformers model directory, not a CTranslate2 model directory. Set `WHISPER_LANGUAGE=en` for English-only recordings, or leave it unset for language detection. Legacy `WHISPER_COMPUTE_TYPE=int8` is accepted but ignored with a warning. See [Transformers Whisper](https://huggingface.co/docs/transformers/en/model_doc/whisper). The standalone `openai-whisper` package also hit Application Control on Numba during verification, so it is not used. On Windows, Application Control blocking PyAV cannot reliably be fixed by version pins or `Unblock-File`; this backend removes that dependency. CPU float32 inference may be slower than faster-whisper/int8.
- **Speech verification (PowerShell, from project root):** install with `.\.venv\Scripts\python.exe -m pip install -r backend\requirements-ml.txt`, then `cd backend` and run `..\.venv\Scripts\python.exe -m scripts.verify_speech "C:\path\to\recording.webm"`. This always exercises the real adapter, even in mock mode. For UI testing use `MOCK_MODE=false`, restart Uvicorn, and submit a clear spoken recording. `/health/audio?load_model=true` tests the shared model loader; errors include their original exception and traceback in server logs. Keep the existing virtual environment; recreating it does not fix Windows policy. Obsolete speech packages can be removed with `python -m pip uninstall faster-whisper av ctranslate2` if no other tools in that environment need them.
- **Diffusion:** choose a Stable Diffusion-compatible Diffusers repository or local pipeline directory. Arbitrary Flux/SD3 pipelines are not supported by this adapter. Downloads require several GB of disk space and sufficient RAM. CPU generation can take many minutes. For a supported NVIDIA GPU, install CUDA-compatible PyTorch and use `DIFFUSION_DEVICE=cuda` with an appropriate dtype such as `float16`. CPU should use `float32`.
- **Hugging Face:** review both model licenses. Gated/private models require accepting access terms and authentication via `hf auth login` or a privately supplied `HF_TOKEN`. Models remain in the Hugging Face cache, outside the repository. See [Transformers model loading](https://huggingface.co/docs/transformers/en/models) and [Diffusers model loading](https://huggingface.co/docs/diffusers/v0.35.0/en/using-diffusers/loading).
- Dimensions must be multiples of 8 between 128 and 1024; steps must be 1–150. Start with the defaults.
- Each initial image stores an independently generated seed. Reproduction through the service requires identical prompts, seed, model, scheduler/library versions, and settings. Identical pixels across different devices/versions are not guaranteed. The current UI creates one initial image per session and never overwrites it.

## Architecture and file inventory

| Area | Added or modified files |
| --- | --- |
| API | Added `backend/app/api/routes/workflow.py`; modified `api/router.py`; retained existing session routes |
| Database | Modified `models/entities.py`; added `alembic.ini`, `migrations/env.py`, `migrations/versions/0001_foundation.py`, `0002_initial_workflow.py` |
| Validation | Added `schemas/workflow.py`: nested attributes, controlled values, strict request validation, safe responses |
| Business services | Added `services/workflow.py`, `attributes.py`, `prompts.py`; extended existing `services/storage.py` |
| ML | Added `ml/speech.py`, `ml/image_generation.py`: protocols, mock/real adapters, configured factories |
| Configuration | Modified `core/config.py`, `main.py`, `backend/.env.example`, `requirements.txt`, root `.gitignore`, `docker-compose.yml`; added root `.env.example`, `requirements-ml.txt` |
| Frontend additions | `pages/SessionWorkspace.tsx`, `components/VoiceRecorder.tsx`, `components/AttributeForm.tsx`, `hooks/useAudioRecorder.ts`, `types/workflow.ts` |
| Frontend modifications | `main.tsx`, `pages/Dashboard.tsx`, `components/SessionCard.tsx`, `services/api.ts`, `styles.css`, `package.json`, lockfile |
| Tests | Added `backend/tests/test_workflow.py`, `test_attributes_prompts.py`, `test_migrations.py`, `test_ml_adapters.py`, `browser_server.py`, `frontend/playwright.config.ts`, `frontend/tests/workflow.spec.ts`; modified `tests/conftest.py`; preserved `test_sessions.py` |
| Database helpers | Added `backend/scripts/upgrade_phase_a.py` and `scripts/verify_postgres.py` |

Database additions: `Transcript.confirmed`; `FacialAttribute.transcript_id`, `confirmed`, `conflicts`, `warnings`; `ImageVersion.attribute_id`, `generation_metadata` containing immutable transcript/attribute snapshots. UUIDs and version-zero JSON are preserved. Transcript/attribute changes invalidate downstream confirmation. Review states are appended internally for provenance, without comparison/rollback UI.

Existing status enum: `created → transcribing → attributes_review → generating → refining`. Here, `refining` means **initial image generated**, with no refinement tools. Failed generation returns to `attributes_review` for retry.

Storage uses controlled relative paths under `backend/storage/sessions/<UUID>/audio/` and `images/`, UUID filenames, exclusive writes, bounded uploads, MIME/extension/container-header validation, and session-scoped file endpoints. The original additional subdirectories remain for compatibility. Container headers cannot guarantee valid speech; Whisper performs actual decoding. Mock speech intentionally skips decoding.

## API endpoints

All paths are relative to `/api`. Existing `POST /sessions`, `GET /sessions`, `GET /sessions/{id}` remain.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/sessions/{id}/workflow` | Resume persisted workflow |
| POST | `/sessions/{id}/recordings` | Multipart audio upload, field `file` |
| GET | `/sessions/{id}/recordings/{recording_id}/file` | Audio playback |
| POST | `/sessions/{id}/recordings/{recording_id}/transcribe` | Transcription, no extraction |
| PUT | `/sessions/{id}/transcripts/{transcript_id}` | Save `corrected_text`; changes revoke confirmation |
| POST | `/sessions/{id}/transcripts/{transcript_id}/confirm` | Explicit transcript confirmation |
| POST | `/sessions/{id}/extract-attributes` | Confirmed transcript → attributes/conflicts/warnings |
| GET / PUT | `/sessions/{id}/attributes` | Retrieve/save structured attributes |
| POST | `/sessions/{id}/attributes/confirm` | Confirm nonempty attributes without unresolved conflicts |
| POST | `/sessions/{id}/generate` | Generate/store version 1 after both confirmations |
| GET | `/sessions/{id}/images/{image_id}/file` | Session-scoped PNG access |

Attribute PUT: `{"attributes": {...}, "resolve_conflicts": false}`. Set `resolve_conflicts` only after witness correction/review. Structural contradictions (for example bald plus scalp-hair details) still block confirmation. Missing IDs return 404, invalid JSON 422, unsupported files 415, oversized files 413, unmet gates 409, unavailable services/storage/database 503. Responses never expose unrestricted local paths.

Frontend routes: `/`, `/sessions/{id}/voice`, `/sessions/{id}/transcript`, `/sessions/{id}/attributes`, `/sessions/{id}/result`.

## Verification

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
cd ../frontend
npm.cmd install
npm.cmd run build
npm.cmd run test:e2e
```

Backend tests use isolated SQLite databases and temporary storage, with no heavy models or live data. Coverage includes complete mock flow, invalid inputs, confirmation gates, conflicts, deterministic prompts, image files/version/seed, session isolation, failure recovery, and migrations from fresh/existing schemas.

Browser tests launch a temporary migrated SQLite mock backend on port 8001 and Vite on port 5174. They use synthetic microphone input, exercise playback through persisted result and mobile width, and check microphone denial. Installed Microsoft Edge is used on Windows when present; otherwise install Chromium with `npx.cmd playwright install chromium`. They never use your normal database or backend `.env` values.

Attribute integration verification: **51 backend tests passed**, both browser scenarios passed, frontend TypeScript checking and the production build passed, and `pip check` found no broken requirements. No lint command is configured. AI tests use stand-ins and cover model reuse, input limits, malformed/unknown/duplicate JSON, uncertainty, missing values, accessories/marks, absence of facial hair, fallback policy, private logging, and persistence/confirmation gates. Actual Qwen, Whisper/diffusion inference and a physical microphone were **not** tested. The backend suite reports one upstream Starlette/AnyIO deprecation warning.

## Known limits and next phase

- The AI prompt requests conservative extraction and the strict schema rejects unexpected fields. Schema validation cannot prove that a model's claims are supported by the transcript; the small model can still hallucinate or mishandle uncertainty. Unusual wording, complex negation, unsupported controlled values, and multilingual descriptions may need manual correction or rule fallback. Witness review is mandatory. Free-text notes cannot be semantically checked against memory.
- Model inference runs synchronously in worker threads and is serialized per model service. PostgreSQL row locks and a persisted generating status prevent competing changes. This is a local demo, not a distributed job queue. Process termination during generation can leave a session in `generating`; inspect it and reset to `attributes_review` only after confirming no job remains active. Automatic job recovery is future work.
- Authentication, authorization, retention policies, and production deployment hardening are not included. Session checks prevent cross-session references; UUIDs are not access-control credentials. Use local demonstration data.
- Real models and physical microphone quality must be verified on the deployment laptop. Mock tests do not establish transcription accuracy, image quality, or GPU compatibility.
- Next phase: iterative facial feature editing, landmark/region editing, inpainting, face-embedding identity preservation, version comparison/rollback, final forensic sketch conversion, and administrator dashboard. None is implemented here.
