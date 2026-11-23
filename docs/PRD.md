# QuizIt: Product Requirements Document

| | |
|---|---|
| **Product** | QuizIt (repo: TestIt) |
| **Author** | Chris Luciano |
| **Version** | 0.3 (draft) |
| **Date** | 2026-09-25 |
| **Status** | Draft. The instructor approved the scope and the web interface (reported by the author, 2026-09-25). The data-collection requirement is still unknown (Q3). |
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
| Power-ups are off by default, and while off no purchase can succeed | Enforced by the engine (verified by test) |
| No question is played until its wrong answers are verified (AI check or teacher) | Enforced by the engine (verified by test) |
| Front page passes contrast check | WCAG AA: text 4.5:1, control outlines 3:1, in normal and high-contrast modes (measured, see ACC-5) |
| Automated tests | All pass; currently 181 (47 at the foundation phase) |

## 4. Users

| Role | Who | Needs | Can do |
|---|---|---|---|
| **Guest** | Anyone with a game code | Join fast, no sign-up | Join a live game, see How to Play and the global leaderboard. Points are **not** banked. |
| **Student** | Player with an account | Earn and keep points, unlock outfits, belong to classes | Everything a guest can, plus bank points, roll outfits, join classes with a code |
| **Teacher** | Runs classes | Know who played and how they did; control the rules | Create classes, see the report for their own classes only, export CSV, turn power-ups on (they start off), create quizzes, review and approve wrong answers, launch games |
| **Admin (Pi owner)** | First account created on a Pi | Manage the device | Everything a teacher can, and manage any class |

Role is chosen at sign-up (student or teacher). The first account on a fresh Pi becomes admin regardless of the choice.

## 5. Scope

### 5.1 Status legend
**Built** = works and is tested. **Backend** = API and logic exist and are tested, no screen yet. **Planned** = design only.

### 5.2 In scope: MVP for the class demo

| # | Capability | Status |
|---|---|---|
| 1 | Front page: join box, How to Play, live leaderboard, login/sign-up, Settings button; staff links shown by role | **Built** (single generic page; role split pending) |
| 2 | Accounts: register, login, logout, sessions | **Built** (web) |
| 3 | Role at sign-up (student/teacher) | **Backend** (the sign-up form has no role picker yet) |
| 4 | Question generation with LLM wrong answers | **Built** (console game) |
| 5 | Scoring by speed | **Built** (console game) |
| 6 | Power-ups with rank-based pricing | **Built** (console game), **Backend** for web |
| 7 | Score banking to accounts | **Built** (engine, database, and every finished live game) |
| 8 | Global leaderboard | **Built** (live on front page) |
| 9 | Outfit roll and equip | **Backend** (API and avatar art; no shop screen) |
| 10 | Classes: create, join by code, privacy preview | **Backend** |
| 11 | Teacher report + CSV export | **Backend** |
| 12 | Per-class power-up switch, off by default, engine-enforced | **Backend** |
| 13 | Student Home, Teacher Home, generic landing page | Planned (Phase 2) |
| 14 | Join/Lobby, Play, Results screens over the web | **Built** (host and join by code or QR, question rounds, results; the page polls once a second, no websockets) |
| 15 | Quizzes: build, edit, start and delete a named set of questions (`web/quizzes.html`), plus the question bank page | **Built** (AI-generated wrong answers in the web UI remain Planned) |
| 16 | Class Dashboard screen (struggle by question and topic, growth, participation) | **Built** (`web/teacher.html`; needs a game hosted for a class) |
| 16b | Class Settings screen | Planned (Phase 2) |
| 17 | Profile and Outfit Shop screens | Planned (Phase 2) |
| 18 | Print scores / PDF from Results | Planned (Phase 2) |
| 19 | Wrong-answer verification: separate AI check, teacher approval, fail-safe rules | **Backend** (engine and console; tested, incl. against a real model) |
| 20 | Review Answers screen for teachers | Planned (Phase 2) |
| 21 | Admin tools: accounts (role, password reset, delete), running games (end, delete), host lock setting | **Built** (`web/admin.html`) |
| 22 | Scores: live leaderboard each question, podium, MVP and other awards, saved game history with CSV | **Built** (`host.html`, `join.html`, `scores.html`) |
| 23 | Music and sound effects (offline, synthesized), sound settings | **Built** (`web/audio.js`) |
| 24 | Settings on every page: colours (dark, light, colour-blind safe), high contrast, text size, reduce motion, sound | **Built** (`web/settings.js`) |
| 25 | Multiplayer: many lobbies at once, up to 60 players each, roster, reconnect, host removes a player | **Built** (60 simulated phones tested) |
| 26 | Power-ups inside the web game: 50/50, time freeze, double points, bought with in-game score at a rank-based price | **Built** (off unless the class's teacher turns them on; guest games always off) |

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
- **GAME-2** Each question has three wrong answers, written by the LLM or typed by a teacher, plus the correct answer. The four choices are shuffled.
- **GAME-3** Each question has a time limit (default 15 s). An answer after the limit scores zero.
- **GAME-4** A question is played only after its wrong answers are verified (section 6.2a). A question that is not verified is skipped, with a message, and waits for a teacher.
- **GAME-5** Results rank players by final score, and the final score is banked (see 6.5).
- **GAME-6 Question phases.** Every question has a *question* phase and a *reveal* phase. The right answer stays on the server until the reveal. The reveal shows the correct answer, how many players picked each choice, and the leaderboard. The host presses one button to move on, and the game also reveals by itself when the timer (plus a one-second grace) runs out or every player has answered.
- **GAME-7 Late answers.** An answer in the grace second after the timer is accepted as late: it counts for accuracy and the streak but scores 0. After that, answers are refused.
- **GAME-8 Choices.** A question has 2 to 4 choices (MIN/MAX_CHOICES). The host screen shows them with a letter and a shape as well as a colour.

### 6.2a Answer verification (VER)
Decision (2026-09-25): wrong answers must be verified before they are used, by the teacher or by a separate AI.

- **VER-1** A question can be played only if it is *verified* (the separate AI check passed every wrong answer shown) or *approved* (a teacher approved it or wrote the wrong answers). Anything else waits for a teacher.
- **VER-2** The generator asks for 5 candidates, so a rejected answer is replaced by a spare and only 3 need to pass.
- **VER-3** Before the AI check, a fixed rule removes any candidate that is the correct answer in disguise. Differences in capitals, accents, punctuation or a leading "the/a/an" are ignored, but a lone "A" is still a real answer (a letter, a grade).
- **VER-4** The check is a separate model call with its own fact-checker prompt, asking whether the proposed answer is also correct or means the same as the known answer, with a short reason. Its model is configured separately from the writer (`VERIFIER_MODEL`), so a stronger or different model can be used where the hardware allows.
- **VER-5 Fail safe.** If the checker is unreachable, times out or gives an unusable reply, the question goes to teacher review. That is never treated as a pass. After the first such failure the remaining candidates are not tried, which avoids repeated timeouts.
- **VER-6 Status of a question:**

| Status | Meaning | Playable |
|---|---|---|
| `draft` | Not built yet | No |
| `verified` | The AI check passed every answer shown | Yes (unless VER-9) |
| `needs_review` | The check rejected too many, was unavailable, never ran, or the writer failed | No |
| `approved` | A teacher approved it, replaced the answers, or wrote them | Yes |

- **VER-7** A teacher can approve as is, replace the wrong answers (exactly 3, none matching the correct answer, none blank), or type the wrong answers up front so no AI is used (status `approved`).
- **VER-8** Each question keeps an audit list (candidate, pass or fail, reason) for the Review Answers screen. When a question needs review the teacher sees what the AI wrote, unfiltered.
- **VER-9** Setting `REQUIRE_TEACHER_REVIEW` (default off): when on, an AI pass is not enough and a teacher must approve every question.
- **VER-10** Review happens when a quiz is prepared, not during a live game.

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
- **POW-4 Off by default (instructor requirement).** Power-ups are off unless a teacher turns them on for a class. New classes start off, and games with no class (guest games) start off too. While off, no purchase can succeed. This is enforced in the game engine (the purchase function raises), not only by hiding the buttons. A class's own setting always wins over a caller asking for them to be on. The console demo turns them on explicitly to show them.
- **POW-6 In the web game.** A lobby has power-ups only if it was opened for a class whose switch is on; the setting is fixed when the lobby opens. Guest games use the default (off). Hosts flip a class's switch from the host setup screen (same class setting as POW-4). The engine refuses every purchase otherwise, even for a direct API call.
- **POW-7 When you can buy.** During a question before you answer (it works on this question), or during the reveal (it works on the next question). Not in the lobby, not after answering, not after the last question. One of each kind at a time, and each lasts one question: a power-up not used by the reveal is lost.
- **POW-8 Effects.** *50/50* hides every wrong answer but one for the buyer only (not offered on a two-choice question, and not charged); the right answer is never hidden and a hidden answer can't be submitted. *Time freeze* gives the buyer 5 extra seconds on their own clock (the host screen and the automatic reveal wait for it). *Double points* doubles the buyer's next right, on-time answer; a wrong or late answer wastes it with no refund.
- **POW-9 Visibility.** The price list on a player's phone shows each price, why a button is disabled (not enough points, two choices, already ready), and what is active. The host screen lists who used what on the current question. Spending lowers the player's score, so the saved and banked score is the score after spending.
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
- **CLS-3 Privacy preview.** Before joining, the student sees the class name, the teacher's name and this text: the teacher sees your display name, your score in this class's games, how many games you played and when you last played. When you log in and answer in the class's live games, the teacher also sees for each answer the question, the answer you picked, whether it was right, how long it took and when; playing as a guest records none of this. The teacher cannot see your other classes, password or outfits.
- **CLS-4** Students see their classes and the teacher's name and power-up setting, never the class code list.
- **CLS-5 Teacher report.** One row per student: games played, total score, best, average and last played, counting only games played in that class. Available as JSON and as CSV.
- **CLS-6** A teacher can read and change only their own classes. Another teacher or a student gets the same "not found" error as for a class that doesn't exist. The admin can manage any class.
- **CLS-7** The power-up switch is a strict true/false (a string like "false" is rejected).

### 6.7a Class analytics (ANL)
Shows a teacher where students are struggling and where the class is growing. Teacher or admin only.

- **ANL-1 Class games.** A logged-in teacher or admin may host a live game for one of their classes. Hosting without a class is unchanged (guest game, nothing recorded).
- **ANL-2 What is recorded.** When a student who is logged in **and** a member of the lobby's class answers a question, one `responses` row is written: user, class, question, the answer text picked, correct, elapsed seconds, late, timestamp, plus an opaque id for that game. Guests, non-members and guest lobbies write nothing. No IP address, device data or free text is stored.
- **ANL-3 Live play first.** A failure writing a response never fails the answer or loses the score.
- **ANL-4 Struggling.** A question or student is "struggling" when under 50% of answers are correct, and only once there are at least 5 attempts (question) or 10 answers (student). Below the minimum the dashboard shows "not enough data yet", never a percentage. Thresholds are constants in `quiz/config.py`.
- **ANL-5 Growth.** Accuracy (share of answers that were right) per game session over time. Trend = last 3 sessions against the 3 before (needs 6 sessions of at least 5 answers); per student = their first 3 games against their last 3 (needs 6 games of at least 3 answers, so the groups never overlap). Under 5 points counts as flat.
- **ANL-6 Views.** Needs attention; struggle by question (miss rate, attempts, median answer time, late share, and the spread across every choice with the most chosen wrong answer marked); struggle by topic (topics are set per question on the question bank page); growth with a per-student sparkline; participation.
- **ANL-7 Charts.** Inline SVG, no libraries and no network. Each chart has direct value labels and a "View as table" toggle, states are written in words as well as colour, and the layout fits down to 375 px and follows the text-size setting and high contrast.
- **ANL-8 Access.** Same rule as CLS-6: another teacher or a student gets the same "Class not found" error; the admin can read any class.
- **ANL-9 Synthetic data.** `scripts/seed_demo_class.py` fills a throwaway database with a made-up class (`demo_` accounts). The dashboard shows a "synthetic demo data" banner for any class containing a `demo_` student. The script refuses the default database and any database with real accounts.

### 6.7b Live games, multiplayer and scores (LIVE)
- **LIVE-1 Many lobbies.** Any number of lobbies (up to 30) run at once, each with its own 6-character code and host token. Starting a new one does not end another. An unended lobby is dropped after 3 hours, an ended one after 1 hour.
- **LIVE-2 Players.** Up to 60 players per lobby. Names are unique per lobby (case-insensitive, 16 characters). Nobody can join after the game starts, except a logged-in player coming back to their own seat.
- **LIVE-3 Reconnect.** A phone remembers its seat for the browser tab, so a refresh returns the player to the right screen. A logged-in player joining twice gets the same seat.
- **LIVE-4 Host controls.** Start (with a chosen quiz, shuffle, and a question limit), show answer / next, end now, delete the game, and remove a player before the game starts. Reloading the host screen resumes the game.
- **LIVE-5 Host lock.** The admin can limit hosting to logged-in teachers and the admin. Players can always join.
- **LIVE-6 Ranking.** Equal scores share a rank (1, 2, 2, 4). Ties are listed by correct answers, then faster average, then name. The leaderboard shows how far each player moved after each question (not after the first, when everyone is tied).
- **LIVE-7 Streaks and awards.** Each player's streak of right answers is tracked. At the end: **MVP** (top score), **Sharpshooter** (best accuracy, 3+ answers), **Speedster** (best average on right answers, 2+ right) and **Streak master** (best streak, 3+). Accuracy, speed and streak awards need at least two players; nothing is awarded for a score of zero.
- **LIVE-8 Podium.** The final screen shows the top three on a podium, the awards, and every player's score, correct answers and best streak.
- **LIVE-9 Saving scores.** When a game ends (or an admin ends it) its standings are saved once: game, class, host, and each player's display name, rank, score, answers, streak and awards. A logged-in player's score is also banked to their account (points, lifetime, a `games` row, linked to the class only if they belong to it). A failure while saving never blocks or undoes the game.
- **LIVE-10 Seeing scores.** Teachers see games they hosted or hosted for their classes; the admin sees all (another teacher gets the same "not found"). Each game has a detail view and a CSV download.
- **LIVE-11 Load.** The poll interval is chosen by the server (1 s during a question, 1.5 s on the reveal, 2 s in the lobby, 4 s at the end). 60 simulated phones played a 5-question game with no errors at about 67 requests per second (95th percentile 28 ms on a development PC; not yet measured on a Pi).

### 6.7c Quizzes and admin tools (ADM)
- **ADM-1 Quizzes.** A teacher or the admin builds a quiz: a name (1-60 characters) and 1-100 questions from the bank in a chosen order. They can edit, delete and start it. A quiz belongs to its maker; the admin can manage any. Another teacher gets "Quiz not found". Deleting a bank question removes it from every quiz.
- **ADM-2 Questions.** Build, edit and delete questions (2-4 choices, optional topic) on the question bank page.
- **ADM-3 Accounts.** The admin lists accounts, changes a role between student and teacher (not while the teacher still has classes), sets a new password (which logs that person out everywhere), and deletes an account with everything tied to it (a teacher with classes must be dealt with first). The admin account cannot be changed or deleted this way, so a device always has an admin.
- **ADM-4 Games.** The admin sees every running game and can end it (scores so far are saved) or delete it (nothing saved).
- **ADM-5 Setting.** One device-wide setting: hosting limited to teachers and the admin (off by default).

### 6.8a Sound (SND)
- **SND-1** Music and sound effects are made in the browser with the Web Audio API. No audio files, no network.
- **SND-2** Music: a calm track in the lobby, an upbeat track during questions, a brighter track while the leaderboard is up, and a fanfare with the podium music at the end. Effects: right, wrong, countdown tick, player joined, answer reveal, game start.
- **SND-3** The host screen starts with sound on; players' phones start muted so a class of phones is not noisy. Browsers only allow sound after a tap, so the host screen shows a "turn on sound" prompt until then.
- **SND-4** Music and effects have separate on/off and volume controls (Settings, and a quick mute button). Audio pauses while the tab is hidden. Nothing important is conveyed by sound alone.

### 6.8 Display and accessibility (ACC)
- **ACC-1** Text size can be changed from 87.5% to 175% (Settings, or A+/A- on the front page) and the choice persists across pages.
- **ACC-2** A high-contrast mode (black background, white text, yellow accents) persists and works on top of any theme.
- **ACC-2a Settings panel.** Every page has a Settings button: colours (dark purple default, light, or colour-blind safe blue and orange), high contrast, text size, reduce motion (follows the system setting until chosen), and the sound controls. Choices are kept on this device only.
- **ACC-3** Touch targets are at least 44 px. All controls are keyboard reachable with a visible focus ring. Dialogs use the native `<dialog>` element. A skip link is provided.
- **ACC-4** No horizontal scrolling at 375 px width, including at larger text sizes.
- **ACC-5** Palette is GCU purple (#522498), black and white. Measured on the front page: all text is 5.4:1 or better (most pairs are above 9:1), and control outlines (inputs, buttons, tabs) are 4.4:1 or better, above the 3:1 WCAG asks for. Decorative panel borders are intentionally faint and carry no information. High-contrast mode is pure black and white with yellow accents.
- **ACC-6** Motion respects `prefers-reduced-motion` and the Settings switch.
- **ACC-7 Colour is never the only signal.** Answers carry a letter and a shape; right and wrong carry a tick or cross and words; the most-chosen wrong answer, struggling flags and rank changes are written out. Screen-reader announcements are made for each question, answer reveal and the final result.
- **ACC-8 Measured contrast.** In all three themes, with and without high contrast, every text colour pair the app uses is at least 4.5:1 and every control outline at least 3:1 (checked on the CSS variables in a real browser).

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
| 10 | Class Dashboard | Teacher | Needs attention, struggle by question and topic, growth, participation | **Built** (`teacher.html`; student table and CSV export remain the report API) |
| 11 | Class Settings | Teacher | Power-ups switch (off by default), difficulty, timer, volume, vibrations, text size, contrast, roster | Planned (switch API done) |
| 12 | Manage Users / Roster | Admin | Search, change role, set password, delete | **Built** (class roster management for teachers remains Planned) |
| 13 | Create Quiz | Teacher, Admin | Name, pick and order questions, start | **Built** (`quizzes.html`; difficulty and AI answers Planned) |
| 14 | Review Answers | Teacher | Each question with its wrong answers, the AI check result and reason; edit, replace or approve | Planned (rules built) |
| 15 | Join / Lobby | Game | Who is ready, QR and code, roster | **Built** |
| 16 | Play | Game | Question, 2-4 answers, timer, score, rank, answer reveal and leaderboard | **Built** (power-up bar Planned) |
| 17 | Results | Game | Podium, awards, standings, saved scores page and CSV | **Built** (print/PDF Planned) |

The original wireframe's to-do list maps as follows: **Contrast** is done (ACC-2); **See player score** is built (leaderboard, podium, saved scores, CSV; print/PDF is Planned); **Avatar selection** is covered by outfits (OUT).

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
| `questions` | id, text, correct, wrong (JSON), topic (nullable), seconds, builtin, created |
| `responses` | id, session_id, user_id, class_id, question_id, chosen (answer text), correct, elapsed, late, ts |
| `quizzes` / `quiz_questions` | quiz id, owner, name, created / quiz id, question id, position |
| `live_games` | id, session_id (unique), host_user_id (nullable), class_id, quiz_name, question_count, players, started, ended |
| `live_scores` | game_id, rank, name (display only), user_id (nullable), score, answered, correct, best_streak, avg_correct_seconds, awards |
| `settings` | key, value (one key today: `host_requires_login`) |

Older databases are upgraded on start (adds `games.class_id` and `questions.topic`, creates `responses` and its indexes, renames the earlier `player` role to `student`). The changes are additive and safe to run twice.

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
| `GET /api/classes/<id>/analytics/attention` | Class owner | Students and questions below the line, and how many lack enough data |
| `GET /api/classes/<id>/analytics/questions` | Class owner | Miss rate, attempts, median seconds, late share per question |
| `GET /api/classes/<id>/analytics/questions/<qid>` | Class owner | Spread of answers across every choice |
| `GET /api/classes/<id>/analytics/topics` | Class owner | Same roll-up by topic |
| `GET /api/classes/<id>/analytics/growth` | Class owner | Accuracy per session, class trend, per-student series and trend |
| `GET /api/classes/<id>/analytics/participation` | Class owner | Live games, answers and last active per student |
| `POST /api/live/host` | Anyone; `{class_id}` needs the class owner | Open a lobby, optionally for a class |
| `POST /api/live/join` | Anyone | Join a lobby. A logged-in player is linked to their account (score banked); a member of the lobby's class also has answers recorded |
| `GET /api/live/state?code=` | Anyone | Public state: phase, question (no answer until reveal), leaderboard, results and awards when ended |
| `POST /api/live/me` | Player | The same plus this player's rank, streak and last result |
| `POST /api/live/start`, `/next`, `/end`, `/delete`, `/kick` | Host (token) | `start` takes `quiz_id` (staff), `ids`, `shuffle`, `limit` |
| `GET/POST /api/quizzes`, `/api/quizzes/update`, `/api/quizzes/delete` | Teacher, admin | Build, edit, delete quizzes |
| `GET /api/games`, `/api/games/<id>`, `/api/games/<id>.csv` | Teacher, admin | Saved game scores |
| `GET /api/admin/users`, `/lobbies`, `/settings`, `/overview` | Admin | Accounts, running games, setting, counts |
| `POST /api/admin/users/role`, `/reset`, `/delete`, `/api/admin/lobbies/end`, `/delete`, `/api/admin/settings` | Admin | Manage accounts, games and the host lock |
| `GET /api/settings` | Anyone | Whether hosting is limited to staff |

Not yet in the API: create quiz, start game, submit answer, game state (see Q7).

## 10. Architecture and technology

- **Language:** Python 3 (developed on 3.14; standard library only, no pip packages).
- **Server:** `http.server.ThreadingHTTPServer`, serves `web/` and the JSON API.
- **Database:** SQLite file on the Pi (`quizit.db`).
- **AI:** Ollama on the Pi with `qwen2.5:1.5b`. Every model request goes through `ask_json()` in `quiz/llm.py`, which asks for JSON and validates the reply. Two separate roles use it: the writer (`quiz/llm.py`) and the fact-checker (`quiz/verify.py`, model set by `VERIFIER_MODEL`).
- **Front end:** plain HTML, CSS and JavaScript (no framework, no build step). Avatars are generated SVG.
- **Hardware:** Raspberry Pi 3 or 4, served over the classroom network.
- **Layout:**
  - Game core: `quiz/game.py`, `question.py`, `player.py`, `inputs.py`
  - AI: `llm.py` (writer), `verify.py` (fact-checker), `text.py` (answer matching)
  - Economy: `powerups.py`, `outfits.py`, `leaderboard.py`
  - Accounts and classes: `auth.py`, `classes.py`, `db.py`
  - Web: `server.py`, `web/`
  - Input is behind an `InputSource` interface so console, buttons or web input plug in the same way.

## 11. Non-functional requirements

- **Performance:** front page loads in under 2 s on the classroom LAN. Password hashing (scrypt) is intentionally slow, on the order of a fraction of a second on a laptop and slower on a Pi 3. That is acceptable for login but must be measured on the target Pi. Question preparation is the slowest step: on the development laptop (CPU only, `llama3.2:3b`) writing and checking one question took about 35-45 s (one generation plus three fact-checks). A Pi will be slower, so answers are prepared and reviewed when the quiz is created, never during a live game (VER-10).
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
5. The dashboard's per-answer data (ANL-2) exists only for logged-in members of the class who played a game hosted for it. It holds no IP, device or free-text data, and the privacy preview names it before the student joins.

## 13. Ethics considerations (Computer Ethics)

| Issue | Concern | Mitigation in this design |
|---|---|---|
| **Loot-box mechanic** | Random rewards can normalize gambling, especially for minors | Play points only, no purchase path with money, odds and cost shown before rolling, duplicates refunded, cosmetic-only rewards. Whether to keep it for younger audiences is open (Q2). |
| **Pay-to-win** | Spending points for an advantage rewards the already strong | Rank-based pricing makes leaders pay more; spending reduces in-game score; power-ups are off by default and a teacher turns them on per class. |
| **Student data** | A dashboard exposes individual results | Data minimization, transparency notice, class-scoped access, local storage. |
| **Public comparison** | A global leaderboard can embarrass low scorers | Display names only, ranked by lifetime points. Opt-in or class-only boards are an open option (Q2). |
| **AI-written answers** | The model can produce a wrong answer that is actually correct, or something inappropriate | Disguised copies of the correct answer are removed by a fixed rule, a separate AI fact-checks every wrong answer, and a teacher can approve, replace or write answers (section 6.2a). The AI check is a first filter, not a guarantee (see section 14). Content-safety screening of generated text is not built yet. |
| **Fairness of speed scoring** | Faster devices and connections gain points | Scoring uses server-side timing once web play exists; latency handling is open (Q7). |

## 14. Testing

- **Automated:** 47 tests (`python -m unittest discover -s tests`). They cover rank pricing and rounding, purchases, 50/50, registration and login rules, role assignment, banking, leaderboard order, outfit roll odds, duplicate refunds, class codes and joining, report scoping, power-ups off by default (classes, no-class games, and a class overriding a caller), the engine refusing purchases when off, an end-to-end HTTP flow (teacher/student/rival teacher), and the verification rules: answer matching (including a lone "A"), the writer and checker against a fake Ollama server over real HTTP, spares replacing rejects, fail-safe on a down or garbled checker, teacher approve/replace/write, and unverified questions being skipped.
- **Manual (done):** front page flows in a browser at desktop and 375 px widths, including high contrast and larger text; a scripted console game with power-ups and banking.
- **Real-model check (2026-09-25):** `llama3.2:3b` was used for both writing and checking (separate calls), CPU only, on 4 questions. Results:
  1. All 4 questions came out `verified`, and the checker rejected none of the 12 candidates.
  2. One false pass: for "Name a prime number between 10 and 14" (correct: 11) the writer offered "thirteen", which is also a correct answer, and the checker passed it with a wrong reason ("13 is not between 10 and 14").
  3. Two candidates were implausible near-misses ("twelve and a half", "ten nine"). Not unsafe, but they don't fool anyone.
  4. About 35-45 s per question.

  This is a small sample and a small model, so treat it as a warning and not a measurement. It supports keeping teacher review available, and turning `REQUIRE_TEACHER_REVIEW` on for open-ended questions ("name a...", numbers, lists), where more than one answer can be right (Q15).
- **Class analytics (2026-10-13):** `tests/test_analytics.py` covers response recording (member, guest, no-class lobby, recorder failure), aggregation math on a hand-computed fixture, the minimum-data and 50% boundary rules, growth trends, cross-teacher and student denial, the migration on an old database, the seed script's refusals, and 150 parallel dashboard requests. Browser-checked at 1280 px and 375 px in normal and high-contrast, with no console errors, every chart toggled to its table, and a game played end to end by a logged-in member and a guest. Contrast was measured on the CSS variables the charts use (text pairs 8.0:1 or better, control outlines 4.4:1 or better).
- **Live game, admin and settings (2026-11-08):** `tests/test_live.py` (engine: lobbies, phases, timers on a controllable clock, scoring, ranking and ties, awards, finisher, player state), `tests/test_manage.py` (quizzes, saved scores and banking, admin tools, host lock, 30 phones over HTTP), 181 tests in total. A browser run (Playwright, real Chrome) covered admin, quiz building, a host screen plus three phones through a whole class game, the audio engine (music cues lobby, play, board, podium; opt-in on a phone), the Settings panel and persistence across pages, contrast for all themes, and no horizontal scroll at 375 px on every page: 86 checks, no unexpected console errors. Load: 60 simulated phones, 0 errors.
- **Planned:** timing on a real Pi 3/4, a larger answer-quality sample with the model the Pi will actually run, a multi-device live game, and an accessibility pass with a screen reader.

## 15. Phasing

| Phase | Content | Exit criterion |
|---|---|---|
| **1: Foundation (done)** | Front page, accounts, points economy, classes backend, answer verification rules, wireframes, this PRD | 47 tests pass; scope approved |
| **2: Playable demo** | Split landing/Student Home/Teacher Home; Lobby, Play, Results over the web; Create Quiz; Profile and Outfit Shop; Class Dashboard and Settings; Review Answers | A class of 3+ can play a full game on a Pi and the teacher sees the report |
| **3: Hardening and reach** | Hosted leaderboard sync, teacher verification, HTTPS, rate limiting, analytics | Needed only for a real deployment |

Deadlines are not tracked in this document (decision, section 18.1).

## 16. Risks

| Risk | Likelihood | Impact | Response |
|---|---|---|---|
| Web multiplayer needs a game-state layer that doesn't exist yet | High | High | Design in Phase 2 before screens; see Q7. Polling is the simplest option. |
| LLM is slow or unavailable on a Pi 3 | Medium | High | Prepare answers when the quiz is created; an unavailable model sends the question to teacher review, and teachers can write answers by hand (both built) |
| A "wrong" answer is actually correct and gets past the AI check (seen once in testing) | Medium | Medium | Separate checker plus teacher review; `REQUIRE_TEACHER_REVIEW` for open-ended questions (Q15) |
| A Pi 3 cannot hold a writer model and a different checker model at once | Medium | Medium | Same model with a separate prompt (tested); a second model only where memory allows (Q16) |
| Scope is large for the course timeline | High | Medium | Phase 2 has a clear cut order: drop the dashboard, then outfits, before the core game |
| Instructor disapproves of scope or the loot-box mechanic | Medium | Medium | Get approval first; the outfit roll can be replaced by a fixed-price shop |
| Student-data handling questioned | Low | High | Data minimization, notice and class scoping are already built |

## 17. Current status (2026-09-25)

- **Working in a browser:** front page (join code box, How to Play, live leaderboard, login/sign-up, account chip, text size, high contrast).
- **Working via console and tests only:** the full game with power-ups and banking.
- **Backend done, no screens:** classes, teacher report and CSV, power-up switch (off by default), outfit roll and equip, answer verification and review rules.
- **Built since:** web game (host and join lobby, question rounds, results), question bank page, admin overview, and the teacher Class Dashboard fed by recorded answers (ANL).
- **Finished since (2026-11-08):** the Sprint 4 and 5 scope: admin tools (accounts, running games, host lock), quizzes (build, edit, start, delete), saved player scores with CSV, music and sound effects, a Settings panel on every page (three themes, high contrast, text size, reduce motion, sound), a per-question leaderboard with podium and MVP and other awards, and many simultaneous multiplayer lobbies.
- **Power-ups in the web game (2026-11-08):** built. `tests/test_powerups.py` (31 tests: off by default and engine-enforced, rank pricing and ties, the three effects, buying windows, and the class switch over HTTP) and a real-browser run (36 checks) with a class game with the switch off, then on.
- **Not started:** student and teacher home pages, class settings screen (the power-up switch is on the host setup screen), outfit shop and profile screens, PDF/print export, the Review Answers screen, AI-written wrong answers from the web UI.
- **Known gaps:** the difficulty setting (1-5) and the Volume/Vibrations settings are wireframed but have no effect yet, and the Review Answers screen and its API do not exist yet, so verification only runs in the engine and console game.

---

## 18. Decisions and open questions

### 18.1 Decided

| # | Decision | Date | Effect |
|---|---|---|---|
| **Q1** | The instructor approved the added scope (accounts, points, outfits, teacher features) and the web interface | 2026-09-25 | Phase 2 proceeds |
| **D1** | The instructor said to keep the added features off by default. Applied to power-ups. Whether it also covers the outfit roll and the public leaderboard is Q14 | 2026-09-25 | POW-4; new classes start with power-ups off |
| **Q6** | Wrong answers must be verified before use, by the teacher or by a separate AI | 2026-09-25 | Section 6.2a; Review Answers screen |
| **Q11** | Deadlines are not a concern for this document | 2026-09-25 | Phasing has no dates |

### 18.2 Still open

Each has the assumption used so work could continue. Please confirm or correct.

| # | Question | Assumption used | Affects |
|---|---|---|---|
| **Q2** | Who is the audience: college or K-12? Should the outfit roll and public leaderboard exist for minors, or be opt-in or class-only? | College-level demo; roll and global board kept as designed | Section 13, PTS-4, OUT |
| **Q3** | **Still unknown.** What must the "data collected and analyzed" requirement (Likert, assistant data, notes, four records a week) look like for this project? Should QuizIt itself log any research data, or is that separate lab notes? Needs the instructor. | Separate from the app; the teacher report is not the course data | Sections 3, 12 |
| **Q4** | How should a teacher be verified? | Self-selected at sign-up for the demo | Section 12 |
| **Q5** | Should "global" mean one Pi, or shared across Pis via a hosted service? | One Pi for the demo; hosted sync in Phase 3 | PTS-4 |
| **Q7** | How should live multiplayer work over the web? The current engine asks players one after another in a console. Real play needs many players answering at once with a shared timer and server-side timing. | Server-held game state with browser polling (no extra libraries), a game code per session | Screens 15-17, section 9 |
| **Q8** | Do banked points and outfits follow a student across classes, and should class results ever appear on the global board? | Points and outfits belong to the account; class games count toward the global board | PTS, CLS |
| **Q9** | Should a game launched by a teacher always belong to one class (so results appear in that class's report)? | Yes. Guest and no-class games are not in any report | CLS-5, PTS-2 |
| **Q10** | What do the wireframe's Difficulty (1-5), Volume and Vibrations settings do on the web? | Difficulty steers the LLM prompt and question ordering; Volume is sound effects; Vibrations uses the phone vibrate feature where available. All three are deferred past the core game. | Screen 11, section 17 |
| **Q12** | Should the old Admin Panel remain a separate screen, or stay folded into Teacher Home and Class Settings as in the current flowchart? | Folded in; the Pi owner reaches Manage Users from Teacher Home | Screens 9, 12 |
| **Q13** | May the product name be QuizIt, or should the repo name TestIt / PiQuiz be used? | QuizIt in the UI, TestIt as the repo name | Branding |
| **Q14** | The instructor said "keep them off as default". Does that mean power-ups only, or also the outfit roll and the public leaderboard? | Power-ups only. If the roll and board should also start off, each gets a class or account setting using the same pattern as POW-4 | POW-4, OUT, PTS-4 |
| **Q15** | Should teacher approval always be required (`REQUIRE_TEACHER_REVIEW` on) given the real-model results in section 14? | Off, so an AI pass alone is enough. Recommendation: turn it on, at least for open-ended questions where several answers can be right | VER-9, risks |
| **Q16** | Should the fact-checker use a different model from the writer? Two models at once may not fit in a Pi 3's memory. | Same model, separate call and prompt (tested). A different model is one config line where memory allows | VER-4 |
| **Q17** | When a teacher launches a game that still has questions needing review, what should happen? | Those questions are skipped with a message, and the launch screen warns "N questions need review" | GAME-4, screen 15 |
