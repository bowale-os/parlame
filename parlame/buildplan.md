# Parlame — build plan
### Spanish ↔ English real-time chat with translation

---

## Stack

| Layer | Tool | Why |
|---|---|---|
| Backend | FastAPI + Python | You know a little FastAPI already |
| Real-time | WebSockets (built into FastAPI) | Live chat between two phones |
| Database | PostgreSQL via Neon | Free, persistent, no ephemeral file issues |
| ORM | SQLModel + asyncpg | Pydantic + SQLAlchemy, async throughout |
| Translation | Google AI Studio API (dev + production) | Free tier, no local GPU needed |
| Frontend | HTML + vanilla JavaScript PWA | No framework, works on any phone browser |

---

## Models (decided and written)

**UserInDB** ✓
- `id` — TEXT, primary key, uuid
- `username` — TEXT, unique, not null
- `main_lang` — TEXT, not null
- `is_online` — BOOLEAN, default false
- `created_at` — TIMESTAMP

**ContactInDB** ✓ — composite primary key
- `sender_id` — FK → User.id, primary key
- `contact_id` — FK → User.id, primary key
- `status` — "pending" | "accepted"
- `added_at` — TIMESTAMP

**MessageInDB** ✓
- `id` — TEXT, primary key, uuid
- `sender_id` — FK → User.id
- `contact_sender` — FK → Contact (composite)
- `contact_receiver` — FK → Contact (composite)
- `original_text` — TEXT, not null
- `translated_text` — TEXT, not null
- `from_lang` — TEXT, not null
- `to_lang` — TEXT, not null
- `sent_at` — TIMESTAMP

---

## Key decisions made

- Contacts use a **single row** per relationship — queried with `or_` on both `sender_id` and `contact_id`
- No reverse row created on accept — `or_` query handles both sides
- Auth uses **JWT tokens** — stored in browser localStorage
- QR code flow — A shares QR containing their `user_id` → B scans → B signs up/logs in → B sees accept screen → one POST creates the connection
- `/add/{recipient_id}` — creates a pending contact row
- `/accept/{invite_id}` — flips status to accepted, no reverse row needed
- Token verification via `GET /auth/me` — frontend calls this on every page load

---

## Build order

### Step 1 — config.py ← YOU ARE HERE
Pydantic `BaseSettings` class. Four fields:
- `database_url` — required, no default
- `translation_backend` — default `"gemini"`
- `gemini_api_key` — required for translation
- `gemini_model` — default `"gemma-4-31b-it"`

Test: import `settings` in a Python shell, confirm values load from `.env`.

### Step 2 — db.py
- Create async engine from `settings.database_url`
- Write `init_db()` — `SQLModel.metadata.create_all(engine)`
- Write `get_session()` — async generator with `yield`

Test: run `init_db()` directly, check Neon dashboard for three tables.

### Step 3 — core/security.py
- `hash_password(password)` — bcrypt
- `verify_password(plain, hashed)` — bcrypt check
- `create_access_token(subject, expires_delta)` — JWT
- `decode_access_token(token)` — returns user_id or raises

Test: hash a password, verify it, create a token, decode it.

### Step 4 — deps.py
- `get_current_user(token, db)` — reads JWT, fetches user from DB, returns `UserInDB`
- Raises 401 if token invalid or user not found

Test: call with a valid token, confirm user comes back.

### Step 5 — routers/auth.py ← PARTIALLY WRITTEN
Three routes:
- `POST /auth/signup` — create user, return token + profile
- `POST /auth/login` — verify password, return token + profile
- `GET /auth/me` — verify token, return current user profile

Test: sign up via `/docs`, get token back, call `/auth/me` with that token.

### Step 6 — routers/contacts.py ← PARTIALLY WRITTEN
Three routes:
- `POST /contacts/add/{recipient_id}` — create pending contact row
- `PATCH /contacts/accept/{invite_id}` — flip to accepted
- `GET /contacts` — list all contacts for current user using `or_` query

Fixes still needed:
- `sender_id` vs `owner_id` — pick one and use consistently
- recipient existence check — use `.scalar_one_or_none()`
- accept route — `contact.status = "accepted"`, then commit
- accept route — function rename from `add_contact` to `accept_contact`
- contacts list — use `or_` query across both columns
- return meaningful responses from both routes

Test: two users, one adds the other, other accepts, both see each other in contacts list.

### Step 7 — services/translation.py
- `translate(text, from_lang, to_lang) → str`
- Calls Google AI Studio API with Gemma 4
- Reads config from `settings`

Test: call with a Spanish sentence, confirm English comes back.

### Step 8 — routers/chat.py
One WebSocket route — `WS /chat/{user_id}`

When a message arrives:
1. Verify sender and recipient are accepted contacts
2. Look up both users to get their languages
3. Call `translation.translate()`
4. Save message to database
5. Send translated text to recipient's WebSocket
6. Send confirmation to sender

This is the hardest step. Build it last.

### Step 9 — frontend/index.html
- Signup/login screen
- Home screen with contact list
- QR code display (user's own QR)
- QR scan handler → `/add/{recipient_id}` flow
- Accept contact screen
- Chat screen with WebSocket connection

### Step 10 — frontend/manifest.json
Makes it installable as a PWA on any phone.

### Step 11 — deploy
- Push to GitHub
- Deploy FastAPI to Railway free tier
- Point frontend at deployed URL
- Test on two real phones

---

## What you test at each step

| Step | How you know it works |
|---|---|
| config.py | `settings.database_url` prints correct value in Python shell |
| db.py | Three tables appear in Neon dashboard |
| security.py | Hash, verify, create token, decode token all work in isolation |
| deps.py | Valid token returns correct user |
| auth.py | Signup returns token, `/auth/me` returns profile |
| contacts.py | Two users can add and accept each other, both appear in contact lists |
| translation.py | Spanish sentence returns correct English |
| chat.py | Two browser tabs send messages and see translations |
| index.html | Two phones on same WiFi can chat |
| deploy | Two phones anywhere can chat |

---

## What is deliberately NOT in this build

- Voice input — add after text works
- Twi / other languages — add after Spanish/English is solid
- Vocab learning / quiz — add after core chat works
- QR code generation — username search first, QR later
- Push notifications — future feature 