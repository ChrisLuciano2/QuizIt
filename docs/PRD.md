# QuizIt: Product Requirements Document

| | |
|---|---|
| **Product** | QuizIt (repo: TestIt) |
| **Author** | Chris Luciano |
| **Version** | 0.2 (draft) |
| **Date** | 2026-09-25 |
| **Status** | Draft. Scope changes below need instructor approval before more is built. |
| **Repo** | github.com/ChrisLuciano2/TestIt (work is on local branch `feature/points-login-web`, not pushed) |
| **Related** | `docs/QuizIt-Wireframe.png` (flow), `docs/QuizIt-All-Screens.png` (every screen), `docs/wireframe.html` (clickable) |

---

## 1. Summary

QuizIt is a live classroom quiz game that runs on a Raspberry Pi. A host supplies questions and correct answers, and a small local language model (Ollama, `qwen2.5:1.5b`) writes believable wrong answers. Players answer in a browser. Faster correct answers score more, players can spend points on power-ups mid-game, and points they bank unlock avatar outfits. Teachers can create classes with a join code, see per-student progress, and switch power-ups off for their class.

The original project brief was "a Kahoot-style quiz on a Pi" (Python, Pi 3 or 4, GCU purple/black/white palette). This document covers that brief plus the additions requested on 2026-09-24: a How to Play screen, spendable points with a controlled power-up algorithm, a global leaderboard, user accounts with unlockable outfits, and a teacher/student split.

## 2. Background and problem

- **Class prompt.** Lab notes (Day 1) list "Kahoot on a Pi", "QuizIt" and "PiQuiz" as project directions. Requirements noted: Python, Pi 3 or 4, GCU palette (purple, black, white), and data collected and analyzed (Likert, assistant data, notes; four complete data records per week).
- **What makes a good quiz game.** From the same notes: it must be interactive, easy to set up, and offer something more than the existing tools. The idea noted was AI-generated wrong answers that are close but not quite right, plus a difficulty rating based on general knowledge.
- **Problem.** Quiz tools need internet, accounts on someone else's servers, and give teachers little control over game mechanics. A Pi-hosted game works on a classroom network, keeps data local, and lets the teacher decide the rules.

## 3. Goals, non-goals and success measures

### Goals
1. A working, demoable quiz game on a Pi 3/4 using only Python (standard library for the server) and a local model.
2. Wrong answers that are believable enough that players have to think, not just pick the odd one out.
3. A points economy that is fun but cannot snowball: leaders pay more for advantages.
4. Accounts, a global leaderboard, and unlockable outfits that give a reason to come back.
5. Teachers can see who played and how they did, and control whether power-ups are allowed.
6. Accessible by default: large touch targets, text size control, high-contrast mode.

### Non-goals (for the class demo)
- Real-money anything. Outfit rolls use play points only.
- Public internet hosting, HTTPS, or multi-school deployment.
- LMS integration (Canvas, Google Classroom), single sign-on, or email.
- Native mobile apps. The web page is used on phones and laptops.
- Teacher verification and admin approval workflows.
- A hosted, truly global leaderboard (see Phase 3).

### Success measures (class demo)
| Measure | Target |
|---|---|
| A full game (lobby, 5 questions, results) completes with 3+ players on a Pi | Yes, on a Pi 3 or 4 |
| Wrong answers judged "plausible" by testers | At least 3 of 4 questions per game |
| Teacher can create a class, students join, report shows their scores | Yes, no manual database edits |
| Power-ups off means no purchases possible | Enforced by the engine (verified by test) |
| Front page passes contrast check | WCAG AA: text 4.5:1, control outlines 3:1, in normal and high-contrast modes (measured, see ACC-5) |
| Automated tests | All pass; currently 23 |

## 4. Users

| Role | Who | Needs | Can do |
|---|---|---|---|
| **Guest** | Anyone with a game code | Join fast, no sign-up | Join a live game, see How to Play and the global leaderboard. Points are **not** banked. |
| **Student** | Player with an account | Earn and keep points, unlock outfits, belong to classes | Everything a guest can, plus bank points, roll outfits, join classes with a code |
| **Teacher** | Runs classes | Know who played and how they did; control the rules | Create classes, see the report for their own classes only, export CSV, switch power-ups on/off, create quizzes, launch games |
| **Admin (Pi owner)** | First account created on a Pi | Manage the device | Everything a teacher can, and manage any class |

Role is chosen at sign-up (student or teacher). The first account on a fresh Pi becomes admin regardless of the choice.

## 5. Scope

### 5.1 Status legend
**Built** = works and is tested. **Backend** = API and logic exist and are tested, no screen yet. **Planned** = design only.

### 5.2 In scope: MVP for the class demo

| # | Capability | Status |
|---|---|---|
| 1 | Front page: join box, How to Play, live leaderboard, login/sign-up, display settings | **Built** (single generic page; role split pending) |
| 2 | Accounts: register, login, logout, sessions | **Built** (web) |
| 3 | Role at sign-up (student/teacher) | **Backend** (the sign-up form has no role picker yet) |
| 4 | Question generation with LLM wrong answers | **Built** (console game) |
| 5 | Scoring by speed | **Built** (console game) |
| 6 | Power-ups with rank-based pricing | **Built** (console game), **Backend** for web |
| 7 | Score banking to accounts | **Built** (engine and database) |
| 8 | Global leaderboard | **Built** (live on front page) |
| 9 | Outfit roll and equip | **Backend** (API and avatar art; no shop screen) |
| 10 | Classes: create, join by code, privacy preview | **Backend** |
| 11 | Teacher report + CSV export | **Backend** |
| 12 | Per-class power-up switch, engine-enforced | **Backend** |
| 13 | Student Home, Teacher Home, generic landing page | Planned (Phase 2) |
| 14 | Join/Lobby, Play, Results screens over the web | Planned (Phase 2) |
| 15 | Create Quiz screen | Planned (Phase 2) |
| 16 | Class Dashboard and Class Settings screens | Planned (Phase 2) |
| 17 | Profile and Outfit Shop screens | Planned (Phase 2) |
| 18 | Print scores / PDF from Results | Planned (Phase 2) |

### 5.3 Later (after the demo)
- Hosted API for a truly global leaderboard (Pi syncs when online).
- Teacher verification (admin approval), password reset, account deletion.
- Question banks shared between teachers; difficulty rating from general knowledge.
- Per-topic analytics: which questions a class misses, which wrong answers students choose.
- Sound and vibration feedback tied to the Volume and Vibrations settings.
- HTTPS, rate limiting, and hardening for use outside a trusted classroom LAN.

### 5.4 Out of scope
Payments or anything with cash value, chat between players, user-uploaded avatars or images, and any advertising or third-party trackers.

## 6. Functional requirements

Requirement IDs are stable so tests and screens can reference them.

### 6.1 Accounts and roles (AUTH)
- **AUTH-1** A user registers with a name (3-16 letters, numbers or underscores, unique ignoring case) and a password of at least 6 characters.
- **AUTH-2** At sign-up the user chooses `student` or `teacher`. Any other value is rejected. The first account on a Pi is `admin`.
- **AUTH-3** Passwords are stored only as salted scrypt hashes.
- **AUTH-4** Login failure gives the same message for unknown names and wrong passwords, and does the same amount of hashing work either way.
- **AUTH-5** Sessions use a random token in an HttpOnly, SameSite=Strict cookie and expire after 14 days. Logout deletes the session.
- **AUTH-6** Display name is the login name. Public boards show display names only.

### 6.2 Game flow (GAME)
- **GAME-1** A host creates a game with a list of questions, each with question text and one correct answer.
- **GAME-2** For each question the LLM returns 3 wrong answers. The four choices are shuffled.
- **GAME-3** Each question has a time limit (default 15 s). An answer after the limit scores zero.
- **GAME-4** Wrong answers must differ from the correct answer (compared ignoring case) and from each other. If the LLM returns too few usable answers the question fails to build (see open question Q6).
- **GAME-5** Results rank players by final score, and the final score is banked (see 6.5).

### 6.3 Scoring (SCORE)
- **SCORE-1** A correct answer within the time limit scores `500 + 500 × (1 − elapsed / allowed)`, truncated to an integer, so between 500 and 1,000. Instant answers score 1,000.
- **SCORE-2** A wrong or late answer scores 0 for that question.
- **SCORE-3** `allowed` is the question time plus 5 s if the player bought Time freeze for that question.

### 6.4 Power-ups (POW)
Power-ups are bought with the player's **in-game score** before a question. They apply to that one question and are cleared afterward.

| Power-up | Effect | Base price |
|---|---|---|
| 50/50 | Removes two wrong answers, leaving the correct one and one wrong one | 150 |
| Time freeze | +5 seconds on the timer | 100 |
| Double points | 2× score if the answer is correct | 250 |

- **POW-1 Rank-based price.** `price = base × multiplier`, rounded half-up to the nearest 10. The multiplier is linear in rank: the leader (rank 0) pays 1.5×, last place pays 0.6×, others are interpolated. A solo player pays 1.0×. Ties share the better rank.
- **POW-2** Example prices in a 4-player game (leader / last): 50/50 230 / 90; Time freeze 150 / 60; Double points 380 / 150.
- **POW-3** A purchase fails if the player's score is below the price. The price is deducted from in-game score, so buying costs ranking position.
- **POW-4 Teacher switch.** If the class has power-ups turned off, no purchase can succeed. This is enforced in the game engine (the purchase function raises), not only by hiding the buttons. Guest games and games with no class have power-ups on.
- **POW-5 Design intent.** Pricing by rank is the only balancing algorithm in the MVP. Cooldowns, per-game caps and difficulty scaling were considered and deferred.

### 6.5 Points, banking and leaderboard (PTS)
- **PTS-1 Two balances.** *Banked points* (spendable on outfit rolls) and *lifetime points* (total ever earned, never decreases).
- **PTS-2** When a game ends, each logged-in player's final score is added to both balances and a game record is stored (with the class, if any). A 0-point game is still recorded as played.
- **PTS-3** Guests' scores are not banked.
- **PTS-4** The global leaderboard ranks by lifetime points, so spending never lowers rank. It shows the top 10 (the front page shows 8).

### 6.6 Outfits (OUT)
- **OUT-1** Everyone starts with the Classic outfit.
- **OUT-2** A roll costs 500 banked points and grants one outfit at random: Common 70%, Rare 25%, Legendary 5%. The starter outfit is not in the pool.
- **OUT-3** Outfit pool: Common (Midnight, Antelope Tee), Rare (Lopes Cap, Grad Cap), Legendary (Quiz Crown).
- **OUT-4** A duplicate is refunded in part: Common 100, Rare 250, Legendary 500 points.
- **OUT-5** A player can equip only outfits they own. The equipped outfit shows in the account chip and on leaderboard rows.
- **OUT-6** The roll happens in one database transaction so points and inventory cannot disagree.
- **OUT-7** The odds and cost are shown to the player before rolling. Outfits are cosmetic only and have no gameplay effect.

### 6.7 Classes (CLS)
- **CLS-1** Only teachers (and the admin) can create a class. A class has a name (1-40 characters) and a code like `MAT-4KQ`: the first three letters of the name plus three characters from a set without look-alike characters (no 0, O, 1 or I).
- **CLS-2** Only students can join, by entering the code (case- and space-insensitive). Joining twice is harmless. A student may be in several classes.
- **CLS-3 Privacy preview.** Before joining, the student sees the class name, the teacher's name and this text: the teacher sees your display name, your score in this class's games, how many games you played and when you last played, but not your other classes, password or outfits.
- **CLS-4** Students see their classes and the teacher's name and power-up setting, never the class code list.
- **CLS-5 Teacher report.** One row per student: games played, total score, best, average and last played, counting only games played in that class. Available as JSON and as CSV.
- **CLS-6** A teacher can read and change only their own classes. Another teacher or a student gets the same "not found" error as for a class that doesn't exist. The admin can manage any class.
- **CLS-7** The power-up switch is a strict true/false (a string like "false" is rejected).

### 6.8 Display and accessibility (ACC)
- **ACC-1** Text size can be increased and decreased (87.5%-150%) and the choice persists.
- **ACC-2** A high-contrast mode (black background, white text, yellow accents) persists.
- **ACC-3** Touch targets are at least 44 px. All controls are keyboard reachable with a visible focus ring. Dialogs use the native `<dialog>` element. A skip link is provided.
- **ACC-4** No horizontal scrolling at 375 px width, including at larger text sizes.
- **ACC-5** Palette is GCU purple (#522498), black and white. Measured on the front page: all text is 5.4:1 or better (most pairs are above 9:1), and control outlines (inputs, buttons, tabs) are 4.4:1 or better, above the 3:1 WCAG asks for. Decorative panel borders are intentionally faint and carry no information. High-contrast mode is pure black and white with yellow accents.
- **ACC-6** Motion respects `prefers-reduced-motion`.

## 7. Screens

Full mockups: `docs/QuizIt-All-Screens.png`. Flow: `docs/QuizIt-Wireframe.png`.

| # | Screen | Audience | Purpose | Status |
|---|---|---|---|---|
| 1 | Start Screen (before login) | Everyone | Join with a code, How to Play, leaderboard, log in / sign up | Built as one generic page |
| 2 | How to Play | Everyone | Four steps and live power-up prices | Built (dialog) |
| 3 | Global Leaderboard | Everyone | Top players by lifetime points | Built (panel) |
| 4 | Log in / Sign up | Everyone | Sign-up includes role choice | Built, role picker pending |
| 5 | Student Home | Student | Join a game, my classes, join a class, profile | Planned |
| 6 | Join a Class | Student | Enter code, read privacy note, confirm | Planned (API done) |
| 7 | Profile | Student | Avatar, points, outfits | Planned (API done) |
| 8 | Outfit Shop | Student | Odds, cost, roll | Planned (API done) |
| 9 | Teacher Home | Teacher | My classes, create class, create quiz, launch game | Planned |
| 10 | Class Dashboard | Teacher | Student table, export, power-up state | Planned (API done) |
| 11 | Class Settings | Teacher | Power-ups switch, difficulty, timer, volume, vibrations, text size, contrast, roster | Planned (switch API done) |
| 12 | Manage Users / Roster | Teacher, Admin | Search, add, remove | Planned |
| 13 | Create Quiz | Teacher | Topic, difficulty, players, AI answers on | Planned |
| 14 | Join / Lobby | Game | Who is ready | Planned |
| 15 | Play | Game | Question, four answers, timer, score, rank, power-up bar (hidden when disallowed) | Planned |
| 16 | Results | Game | Podium, points banked, print/PDF, links onward | Planned |

The original wireframe's to-do list maps as follows: **Contrast** is done (ACC-2); **See player score / print or PDF** is on Results (Planned); **Avatar selection** is covered by outfits (OUT).

## 8. Data model

SQLite, created and migrated automatically by `quiz/db.py`.

| Table | Key columns |
|---|---|
| `users` | id, name (unique, case-insensitive), salt, pw_hash, role (`student` / `teacher` / `admin`), points, lifetime, outfit, created |
| `sessions` | token (PK), user_id, expires |
| `inventory` | user_id, outfit_id (PK together) |
| `games` | id, user_id, score, played, class_id (nullable) |
| `classes` | id, teacher_id, name, code (unique), powerups_enabled, created |
| `class_members` | class_id, user_id, joined (PK: class_id + user_id) |

Older databases are upgraded on start (adds `games.class_id`, renames the earlier `player` role to `student`).

## 9. API

JSON over HTTP, cookie session. `401` = not logged in, `400` = rejected with an `error` message.

| Method and path | Who | Purpose |
|---|---|---|
| `POST /api/register` | Anyone | `{name, password, role}` then session cookie |
| `POST /api/login`, `/api/logout` | Anyone | Session start and end |
| `GET /api/me` | Anyone | Current user or `null` |
| `GET /api/leaderboard` | Anyone | Top 10 by lifetime points |
| `GET /api/outfits`, `/api/powerups` | Anyone | Catalog, cost and odds; base prices and multipliers |
| `POST /api/gacha` | Logged in | Outfit roll |
| `POST /api/equip` | Logged in | `{outfit}` |
| `GET /api/classes` | Logged in | Teacher: their classes with codes; student: their classes |
| `POST /api/classes` | Teacher | `{name}` then class with code |
| `GET /api/classes/preview?code=` | Logged in | Class, teacher, privacy note |
| `POST /api/classes/join` | Student | `{code}` |
| `POST /api/classes/powerups` | Class owner | `{id, enabled: bool}` |
| `GET /api/classes/<id>/report`, `.csv` | Class owner | Per-student report |

Not yet in the API: create quiz, start game, submit answer, game state (see Q7).

## 10. Architecture and technology

- **Language:** Python 3 (developed on 3.14; standard library only, no pip packages).
- **Server:** `http.server.ThreadingHTTPServer`, serves `web/` and the JSON API.
- **Database:** SQLite file on the Pi (`quizit.db`).
- **AI:** Ollama on the Pi with `qwen2.5:1.5b`. `quiz/llm.py` is the only file that talks to it. It asks for JSON and validates the reply.
- **Front end:** plain HTML, CSS and JavaScript (no framework, no build step). Avatars are generated SVG.
- **Hardware:** Raspberry Pi 3 or 4, served over the classroom network.
- **Layout:**
  - Game core: `quiz/game.py`, `question.py`, `player.py`, `inputs.py`, `llm.py`
  - Economy: `powerups.py`, `outfits.py`, `leaderboard.py`
  - Accounts and classes: `auth.py`, `classes.py`, `db.py`
  - Web: `server.py`, `web/`
  - Input is behind an `InputSource` interface so console, buttons or web input plug in the same way.

## 11. Non-functional requirements

- **Performance:** front page loads in under 2 s on the classroom LAN. Password hashing (scrypt) is intentionally slow, on the order of a fraction of a second on a laptop and slower on a Pi 3. That is acceptable for login but must be measured on the target Pi. LLM question generation on a Pi is the slowest step (timeout 60 s) and should happen before the game or between questions.
- **Offline:** everything runs without internet once Ollama and the model are installed.
- **Reliability:** database writes that move points (banking, outfit roll) run in transactions.
- **Browsers:** current Chrome, Edge, Safari, Firefox on desktop and phone.

## 12. Security and privacy

**Implemented:** salted scrypt hashing, constant-work login failures, random session tokens in HttpOnly SameSite=Strict cookies, parameterized SQL only, request body size cap (4 KB), static-file path containment, and teacher access limited to own classes (tested over real HTTP).

**Known limitations (acceptable for a trusted classroom LAN, not for the internet):**
- Plain HTTP, no TLS.
- No rate limiting on login or sign-up.
- No password reset or account deletion.
- Anyone can choose the teacher role at sign-up. There is no verification.
- CSRF is mitigated only by SameSite=Strict cookies.

**Privacy principles for student data:**
1. Collect the minimum: display name, scores, game counts, last played. No real names, emails or birthdates.
2. Tell students what a teacher can see before they join a class (CLS-3).
3. Teachers see only their own class. Public boards show display names only.
4. Data stays on the Pi. There is no third-party analytics or external service.

## 13. Ethics considerations (Computer Ethics)

| Issue | Concern | Mitigation in this design |
|---|---|---|
| **Loot-box mechanic** | Random rewards can normalize gambling, especially for minors | Play points only, no purchase path with money, odds and cost shown before rolling, duplicates refunded, cosmetic-only rewards. Whether to keep it for younger audiences is open (Q2). |
| **Pay-to-win** | Spending points for an advantage rewards the already strong | Rank-based pricing makes leaders pay more; spending reduces in-game score; teachers can turn power-ups off. |
| **Student data** | A dashboard exposes individual results | Data minimization, transparency notice, class-scoped access, local storage. |
| **Public comparison** | A global leaderboard can embarrass low scorers | Display names only, ranked by lifetime points. Opt-in or class-only boards are an open option (Q2). |
| **AI-written answers** | The model can produce a wrong answer that is actually correct, or something inappropriate | Duplicates of the correct answer are filtered. Stronger validation and a host review step are open (Q6). |
| **Fairness of speed scoring** | Faster devices and connections gain points | Scoring uses server-side timing once web play exists; latency handling is open (Q7). |

## 14. Testing

- **Automated:** 23 tests (`python -m unittest discover -s tests`). They cover rank pricing and rounding, purchases, 50/50, registration and login rules, role assignment, banking, leaderboard order, outfit roll odds, duplicate refunds, class codes and joining, report scoping, the engine refusing purchases when power-ups are off, and an end-to-end HTTP flow (teacher/student/rival teacher).
- **Manual (done):** front page flows in a browser at desktop and 375 px widths, including high contrast and larger text; a scripted console game with power-ups and banking.
- **Planned:** timing on a real Pi 3/4, LLM answer-quality sampling, a multi-device live game, and an accessibility pass with a screen reader.

## 15. Phasing

| Phase | Content | Exit criterion |
|---|---|---|
| **1: Foundation (done)** | Front page, accounts, points economy, classes backend, wireframes, this PRD | 23 tests pass; wireframe reviewed |
| **2: Playable demo** | Split landing/Student Home/Teacher Home; Lobby, Play, Results over the web; Create Quiz; Profile and Outfit Shop; Class Dashboard and Settings | A class of 3+ can play a full game on a Pi and the teacher sees the report |
| **3: Hardening and reach** | Hosted leaderboard sync, teacher verification, HTTPS, rate limiting, analytics | Needed only for a real deployment |

No calendar dates are set here because the course's deadlines for this project have not been confirmed (see Q11).

## 16. Risks

| Risk | Likelihood | Impact | Response |
|---|---|---|---|
| Web multiplayer needs a game-state layer that doesn't exist yet | High | High | Design in Phase 2 before screens; see Q7. Polling is the simplest option. |
| LLM is slow or unavailable on a Pi 3 | Medium | High | Pre-generate answers when the quiz is created; add a fallback (Q6) |
| LLM writes a "wrong" answer that is correct | Medium | Medium | Validation and a host review step |
| Scope is large for the course timeline | High | Medium | Phase 2 has a clear cut order: drop the dashboard, then outfits, before the core game |
| Instructor disapproves of scope or the loot-box mechanic | Medium | Medium | Get approval first; the outfit roll can be replaced by a fixed-price shop |
| Student-data handling questioned | Low | High | Data minimization, notice and class scoping are already built |

## 17. Current status (2026-09-25)

- **Working in a browser:** front page (join code box, How to Play, live leaderboard, login/sign-up, account chip, text size, high contrast).
- **Working via console and tests only:** the full game with power-ups and banking.
- **Backend done, no screens:** classes, teacher report and CSV, power-up switch, outfit roll and equip.
- **Not started:** web game (lobby, play, results), create quiz, homes, dashboard, shop, PDF export.
- **Known gaps:** the difficulty setting (1-5) and the Volume/Vibrations settings are wireframed but have no effect yet, and there is no LLM fallback.

---

## 18. Open questions

Questions that came up while writing this PRD. Each has the assumption I used so work could continue. Please confirm or correct.

| # | Question | Assumption used | Affects |
|---|---|---|---|
| **Q1** | Does the instructor approve the added scope (accounts, points, outfits, teacher dashboard) and a web-based interface instead of a screen on the Pi? | Approved in principle for a class demo, pending her answer | Everything in Phase 2 |
| **Q2** | Who is the audience: college or K-12? Should the outfit roll and public leaderboard exist for minors, or be opt-in or class-only? | College-level demo; roll and global board kept as designed | Section 13, PTS-4, OUT |
| **Q3** | What must the "data collected and analyzed" requirement (Likert, assistant data, notes, four records a week) look like for this project? Should QuizIt itself log any research data, or is that separate lab notes? | Separate from the app; the teacher report is not the course data | Sections 3, 12 |
| **Q4** | How should a teacher be verified? | Self-selected at sign-up for the demo | Section 12 |
| **Q5** | Should "global" mean one Pi, or shared across Pis via a hosted service? | One Pi for the demo; hosted sync in Phase 3 | PTS-4 |
| **Q6** | What should happen if the LLM is down, too slow, or writes a wrong answer that is actually correct? Today the question fails to build and there is no fallback. | Add a fallback (host-typed wrong answers) and a host review step in Phase 2 | GAME-2, GAME-4, risks |
| **Q7** | How should live multiplayer work over the web? The current engine asks players one after another in a console. Real play needs many players answering at once with a shared timer and server-side timing. | Server-held game state with browser polling (no extra libraries), a game code per session | Screens 14-16, section 9 |
| **Q8** | Do banked points and outfits follow a student across classes, and should class results ever appear on the global board? | Points and outfits belong to the account; class games count toward the global board | PTS, CLS |
| **Q9** | Should a game launched by a teacher always belong to one class (so results appear in that class's report)? | Yes. Guest and no-class games are not in any report | CLS-5, PTS-2 |
| **Q10** | What do the wireframe's Difficulty (1-5), Volume and Vibrations settings do on the web? | Difficulty steers the LLM prompt and question ordering; Volume is sound effects; Vibrations uses the phone vibrate feature where available. All three are deferred past the core game. | Screen 11, section 17 |
| **Q11** | What are the deadlines and deliverables for this project (proposal, PFD, development plan, final demo)? | Unknown, so phases have no dates | Section 15 |
| **Q12** | Should the old Admin Panel remain a separate screen, or stay folded into Teacher Home and Class Settings as in the current flowchart? | Folded in; the Pi owner reaches Manage Users from Teacher Home | Screens 9, 12 |
| **Q13** | May the product name be QuizIt, or should the repo name TestIt / PiQuiz be used? | QuizIt in the UI, TestIt as the repo name | Branding |
