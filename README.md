# 弈 · PlayGo

[English](README.md) · [中文](README.zh-CN.md)

A local Go (weiqi/baduk) game with a **KataGo-powered AI**
offering 20K–9D human-style rank profiles, live AI hints and territory estimation,
byo-yomi clocks, undo, automatic SGF saving and AI deep review — all running
on your own machine, no account, no network required after setup.

![Engine](https://img.shields.io/badge/AI-KataGo%20v1.19.0-blue) ![License](https://img.shields.io/badge/license-MIT-green)

## ✨ Features

- **Board size** — open **Play vs AI** or **Two players** and select **9×9, 13×13 or 19×19**.
  The first game defaults to 19×19. Later games on the same page reuse your last choice.
  All three sizes offer the same komi options, clocks, undo, hints, variations, territory
  estimates and scoring. Records and resume buttons show the board size. Review and
  takeover use the original size. If the dialog only offers 19×19 and asks for a restart,
  finish your current game and restart the PlayGo server.
- **Local two-player** — hot-seat play, black first, Chinese (area) scoring
- **Play vs AI** — **20K/15K/10K/5K/1K/1D/3D/5D/7D/9D**, plus
  **Maximum**. The default is Quick practice at 10K. Kyu counts down as strength increases; dan counts up.

  | Level | Model and method | Limits |
  |---|---|---|
  | Quick practice: 15K/10K/5K/1K/1D/3D | Existing main model, KaTrain-style calibrated rank algorithm, 1 visit | Estimates only; calibration does not transfer unchanged across models |
  | Human style: 20K–9D presets | Official Human SL `b18c384nbt-humanv0`, original-probability policy sampling | Human-style targets, not PlayGo match-calibrated ranks; high-dan strength may fall short |
  | Maximum, CPU | `g170e-b10c128`, best searched move, 160 visits | Model-dependent, no fixed dan claim |
  | Maximum, GPU | TF3 Transformer `b11c768` or classic CNN `b18c384nbt`, best searched move, 800 visits | Model-dependent, no fixed dan claim |

  Quick practice needs no additional model. Choose **Human style** and download
  its optional model (~95MB) to use human-style targets; the new-game dialog also links to this download. Without it,
  Quick practice and Maximum remain available using your existing main model. The download restarts
  the engine automatically. Human-style play uses the same 18-block, 384-channel human
  model on CPU and GPU; CPU inference may be slower than the lite model. The main
  model uses 64 visits only to decide when to pass. Hints and review still use the
  main model at their own analysis budgets.

  These labels follow [KataGo's Human SL profiles and recommended sampling recipe](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md#human-sl-analysis-guide),
  also used by [KaTrain's human-like AI](https://github.com/sanderland/katrain#ais).
  All three board sizes offer the same ranks. [Human SL has less training data for
  smaller boards](https://github.com/lightvector/KataGo/issues/1020), so playing strength
  may differ from 19×19. Quick practice adapts KaTrain’s
  calibrated-rank candidate-count formula, uniform sampling without replacement,
  and key-move/endgame safeguards; it stays within the reference 15K–3D range.
  PlayGo has not match-calibrated either mode. Neither mode gives equivalents of Chinese rank certificates
  or any particular server's ranks; **9D is not professional 9 dan**. Raw high-dan
  policy can be weaker than its target, especially in complex fights. The dialog
  shows the actual main model, network scale (`b` = blocks, `c` = channels), backend
  and visit budget; the game sidebar follows the active engine, including fallback.

- **Clock & byo-yomi** — default 30:00 main time, then 60 s ×3 Japanese-style
  byo-yomi: each turn restarts at a full period, and a period is spent only
  when it expires mid-turn (several can burn in one turn); loss when they run
  out (presets: 5:00 / 60:00 / free)
- **Undo** — in a review variation, click **Undo** or press Ctrl+Z to remove
  all trailing passes and the last stone played. If the history contains only
  passes, this restores the starting position. Normal two-player games undo
  one move. Against the AI, undo returns to your previous turn. In a replay,
  Ctrl+Z moves the cursor back before the last stone. Arrow keys still step
  through every move, including passes.
- **Resume from the menu** — **Resume game** or **Resume variation** reopens the
  live game. **Resume review** restores the last record and move you viewed,
  even after a refresh in the same tab. Both shortcuts can appear together.
  **Return to review** from a variation still goes back to the original takeover
  position. Clocks and AI play continue while the menu is open.
- **Recent moves** — choose 1, 2 or 5 in the left sidebar during play or review.
  The default is 1. The board shows actual move numbers with a red ring around
  the last stone. A pass advances the number without using a stone label.
  Captured stones lose their labels. Both screens share the browser setting.
- **AI hints** — up to five green markers, A–E, follow the engine ranking.
  The left sidebar shows coordinates, grades and win rates for the side to move.
  Hover over a row or point to locate its counterpart. The gold double ring
  marks the engine's top pick, which may have a lower win rate than another move.
  If Pass ranks first, the sidebar shows Pass and the board clears the A–E markers.
  Markers lighten as the loss in win rate or expected score increases.
- **Move grades** — hints, the last move, the recorded move and review all use
  the same scale. The engine's first choice earns **Top pick**. PlayGo compares
  each other move with that pick from the mover's perspective and uses **the worse
  of the two grades**. Gains count as zero loss. The cutoffs below are PlayGo's
  estimates. Reaching a cutoff puts the move in the next grade.

  | Grade | Win rate loss (percentage points) | Expected score loss (points) |
  |---|---:|---:|
  | Good | Under 1 | Under 0.5 |
  | Solid | 1 to under 3 | 0.5 to under 1 |
  | Slow | 3 to under 8 | 1 to under 2 |
  | Dubious | 8 to under 15 | 2 to under 5 |
  | Mistake | 15 or more | 5 or more |

  If two moves both show 99.9% but the top pick leads by 20 points and the
  other by 14, the six-point loss makes the other move a Mistake. The sidebar
  shows points lost under the grade when score loss determines the worse grade.
  Hover over a row or marker to see both losses. If the top pick lacks a complete
  estimate, PlayGo compares the move with the position before it.
- **Last move** — enable hints during play, a trial game or review. The sidebar
  shows the move number, color, coordinate or pass, and the mover's win rate
  after the move. The engine's first choice in the preceding position earns
  **Top pick**. Other moves use the scale above. The row appears after the first move. If you enable
  hints midgame, the win rate appears while the engine analyzes the prior position.
  When you click a hint to start a trial game, the first move keeps its top-pick
  status from review.
- **Win rate change** — each candidate and the next recorded move show the change
  from the current position in percentage points (pp). If White has a 45.0% chance
  now and playing A would raise it to 48.0%, A shows **+3.0** in green. Losses
  appear in red with a minus sign. The last move compares the mover's win rate
  before and after that move. Hover over a row or board marker to see both estimates.
- **Compare the recorded move** — in review, enable hints to see the next move
  in the record as a muted green circle marked **P**. Its separate **Played** row shows
  the move number, coordinate, win rate for the player who made it and grade.
  The same grading scale applies even outside the top five. Only the engine's
  first choice earns **Top pick**. Click the row to preview the next 10 or 20
  AI replies. All five candidate slots remain
  available. When the move matches a candidate, a small dot appears below the
  candidate letter. The top pick keeps its gold double ring.
  Both rows share the same estimate, grade and line. A recorded pass appears only in
  the sidebar. The row disappears at the end of the record. Use the replay
  controls to follow the actual game or click the board to play a move yourself.
- **Variation preview** — click a candidate row to see the line on the main board.
  The letter marks your choice, followed by 10 numbered replies by default.
  Switch to 20, use the slider or arrow keys to step through the line, or select
  another candidate. Click the selected row again, use **Exit preview** or
  press Esc to return. The game clock keeps running. To play a move yourself,
  exit the preview first. The preview uses the KataGo line at the time of the
  click and extends short lines with further analysis until two passes or the
  selected limit. It leaves the game, record and review curve untouched.
- **Progressive search** — one continuous search reports early results about every
  **0.25 seconds** and keeps deepening toward the configured **100,000-visit**
  engine ceiling on both CPU and GPU. It keeps the same search tree, with room
  reserved below the ceiling for search threads finishing. Actual visits and
  search status are visible; hints use the active main model without rank
  weakening. A healthy search can run beyond 30 seconds while you think.
  The first result has a **30-second wait limit**, including startup and queueing;
  afterward, **15 seconds without any visit growth** stops the search and keeps
  the latest available hint. Repeated reports with unchanged visits do not reset
  this timeout. Moving, passing, undoing, starting a new game or entering scoring
  actively terminates stale game hints on the server before scheduling new engine
  work. Navigating away or turning hints off cancels the stream as well.
  More search improves the basis for a recommendation but does not guarantee
  that every move is better.
  Enabling hints immediately shows calculating or waiting for your turn; failures
  show a retry message. Requests for the same position share one search and new
  subscribers receive its current progress, avoiding duplicate searches queueing
  behind a long-running analysis.
- **Territory estimation** works alongside **AI hints** in play and review. Toggle either
  independently. Black and white squares mark likely ownership, with stronger opacity
  for more certain points. A white square on a black stone or a black square on a
  white stone means the AI expects that stone to die. This preview does not affect
  final scoring. Green hints take priority at shared points. Turning hints
  off reveals the squares there. Live hints can show territory before the full review
  reaches the current move.
- **Auto-save** — finished games are written as SGF under `records/`
- **Import local records** — choose **Import record** in Records or on the review screen.
  Select an `.sgf`, `.gib`, `.ngf`, `.ugf` or `.ugi` file up to 2 MB. After validation,
  PlayGo saves a separate UTF-8 SGF under `records/imported/` and opens review
  automatically. The original file and the current game stay intact.
  - Fox SGFs work directly, including the Fox convention of `KM[375]` for 7.5 points.
    Open SGFs already under `records/` from the library without importing a second copy.
  - SGF copies retain comments and branches. Review follows the first variation of
    the first game. PlayGo reads UTF-8, UTF-16/32 with a BOM and common East Asian
    encodings. With no declaration it tries UTF-8, then GB18030. Other formats
    retain the main line and basic game info. Conversion omits comments, variations and clocks.
  - Square boards from 2×2 to 19×19 support setup stones, handicap games and an
    explicit starting player. SGFs with two or more handicap stones must give their
    coordinates. Review, takeover and undo share the starting position at move zero.
    Midgame setup edits and player overrides are unsupported.
- **AI review** — replay any saved game with a clickable win-rate curve,
  per-move grades, engine suggestions, and territory replay. With hints on,
  the review panel uses the same live estimates as the Last move row. Both
  freeze during a variation preview. Turning hints off uses the full-game
  analysis again. Estimates can change with search depth.
  **Opening a record starts analysis automatically**, using the active engine's
  strongest AI budget per position: **800 visits on GPU / 160 on CPU**, regardless
  of the game's rank setting. It evaluates N+1 positions from the starting board
  through the last move, progressively drawing the curve and displaying progress
  and budget. Its horizontal axis is moves
  played; its vertical axis is always Black's win rate (100% at the top, 50% at
  the center, 0% at the bottom). Adjacent positions are joined by straight lines,
  without smoothing or alternating perspectives. The canvas fits the sidebar and
  screen pixel density, displaying the entire record through its last move after
  resizing. Start/current/end move labels and click-to-jump use the same full-game
  scale. This batch analysis is separate
  from live hints, which can search up to 100,000 visits at the current position;
  enabling hints does not update the full-game curve. Complete results are saved
  and reused for the same model and record version when their budget is sufficient.
  Old results missing the top pick's score, 64-visit results and results from
  other models are upgraded automatically.
  The **AI review** button retries failures or manually recalculates; duplicate
  requests share an existing job. Analysis can continue in the background and uses
  one engine instance throughout; an engine switch interrupts it without replacing
  the previous complete result.
- **Review hints** — at any replay position, request up to five live candidate moves
  with win rates and compare what you played against the engine's pick — no
  full-game analysis needed first. Uses the same continuous, visit-capped search;
  completed results are cached for up to 64 positions, isolated by engine,
  record version, board size and komi
- **Try a move** — click an empty intersection in review, including an AI
  suggestion, to play the first move of a variation. An illegal move leaves the
  current game intact. Starting a variation replaces the current game. You play
  both sides without a clock, with the original board size and komi. Hints,
  territory and undo remain available. Variations are never saved.
- **Scoring** — two consecutive passes start scoring in regular games. In a
  variation you can keep passing or playing, and use **Score** when ready.
  Red crosses mark dead stones. Click any stone to change its status and see the
  updated scores in the right sidebar. Confirm to finish or resume play with every move intact.

Open a game in Records and use the arrows, slider or win-rate curve to choose
a position. Click the board to try a move, or choose **Take over** if you want
to pass first. **Return to review** restores the exact position before your
first trial move. **AI hint** shows win rates for the side to move and refreshes
as you navigate. Loading and error messages reflect the current position.
Switching languages preserves the board size and position.

## 📄 License

- **PlayGo's own code** (everything in this repository except downloaded
  binaries): **MIT** — see [LICENSE](LICENSE).
- **KataGo engine** and its **neural networks** are third-party works by
  David J Wu ("lightvector") and katagotraining.org contributors. The engine,
  GPU network and Human SL use MIT-style licenses. The CPU model uses
  [CC0 for g170 networks](https://katagotraining.org/network_license/). The app
  downloads them on demand from official sources into `backend/engines/`.
  The default offline build includes the CPU engine, lightweight model and license texts.
- NVIDIA runtimes are optional downloads for TensorRT and retain their own licenses.
- Full details: [docs/licenses/THIRD-PARTY-NOTICES.md](docs/licenses/THIRD-PARTY-NOTICES.md)

## 🏗️ Architecture

```
┌─────────────────────────── Browser ───────────────────────────┐
│  TypeScript + Canvas 2D (no framework, ~40 KB gzipped)        │
│  main.ts (router)  board.ts (renderer)  audio.ts (WebAudio)   │
│  screens/menu · play · review                                  │
└───────▲───────────────────────────────────────▲───────────────┘
        │ REST  /api/...                         │ WebSocket /ws
        │ (commands & queries)                   │ (state, clocks, downloads…)
┌───────┴───────────────────────────────────────┴───────────────┐
│  Python 3.11+ · FastAPI + uvicorn          playgo.main        │
│                                                                │
│  ┌────────────┐  ┌──────────────┐  ┌────────────────────┐    │
│  │ GameSession │  │ EngineManager│  │ DownloadManager    │    │
│  │ (game.py)   │  │ (katago.py)  │  │ (downloader.py)    │    │
│  │ rules.py    │  │  ↕ stdin/    │  │  GitHub releases + │    │
│  │ Board, ko,  │  │    stdout    │  │  katagotraining.org│    │
│  │ area score, │  │  JSON lines  │  │  exe + model, zip  │    │
│  │ clocks,     │  └──────┬───────┘  │  extract, progress │    │
│  │ byo-yomi,   │         │          └────────────────────┘    │
│  │ undo        │  katago.exe analysis (subprocess)            │
│  └────────────┘  CPU Lite / GPU Classic / Transformer         │
│                  On failure, try the next installed package   │
│                                                                │
│  sgf.py (SGF read/write)   settings.py (presets & URLs)       │
│  records/ (SGF + analysis cache)   ticker task (clock → WS)   │
└────────────────────────────────────────────────────────────────┘
```

### Source layout

```
├── start.bat               One-click launcher (build if needed → serve → open browser)
├── dev.bat                 Debug entry (kill old instance → force frontend rebuild → serve)
├── package.bat             Bundles frontend+backend+engines into dist-app/ (offline-ready)
├── backend/                Python package (uv-managed)
│   ├── src/playgo/
│   │   ├── rules.py        Go rules: legal moves, captures, positional superko,
│   │   │                   Chinese area scoring (数子法) — pure, fully unit-tested
│   │   ├── game.py         Authoritative game state machine: turn order, per-player
│   │   │                   clocks, byo-yomi periods, undo semantics, scoring flow
│   │   │                   (manual scoring only in review variations)
│   │   ├── katago.py       KataGo **analysis engine** wrapper: subprocess lifecycle,
│   │   │                   JSON-line protocol, perspective pinned to Black
│   │   │                   (reportAnalysisWinratesAs=BLACK — winrate/scoreLead/
│   │   │                   ownership arrive black-viewpoint, no flipping),
│   │   │                   ranks = Human SL policy; Maximum = main-model search
│   │   ├── variations.py   Replay candidate lines and stream additional replies
│   │   ├── main.py         FastAPI app: REST + /ws, AI move orchestration,
│   │   │                   auto dead-stone detection, review batch analysis,
│   │   │                   review hints & position takeover
│   │   ├── downloader.py   On-demand engine/model download with progress callbacks
│   │   ├── sgf.py          SGF (FF4) writer/parser + records library
│   │   ├── record_import.py  GIB, NGF, UGF and UGI main line conversion and import
│   │   └── settings.py     Time presets, difficulty table, engine-package
│   │                       registry, official download URLs
│   ├── tests/              Tests: rules, ko, scoring, clocks/byo-yomi timeout,
│   │                       engine normalization (black-perspective),
│   │                       engine-package selection & defaulting
│   └── engines/            Runtime home of katago.exe + networks (git-ignored)
│       ├── bundled/eigen-v1.19.0/   CPU engine
│       ├── downloaded/       GPU engines, optional runtimes and model weights
│       └── choice.json       User's package choice (written on explicit switch)
├── frontend/               TypeScript + Vite (no runtime framework)
│   └── src/
│       ├── board.ts        Canvas renderer: flat kaya-toned board, gradient stones,
│       │                   place/capture animations, hover ghost, hint rings,
│       │                   ownership heatmap, dead-stone marking, review nav
│       ├── hint-panel.ts   Last move, candidate win rate changes and variation controls
│       ├── hint-history.ts Reuse or analyze the position before the last move
│       ├── move-grade.ts   Shared win rate and score loss grading for play and review
│       ├── audio.ts        Stone "clack" synthesized via WebAudio (no assets)
│       ├── api.ts          REST helper + WebSocket bus with auto-reconnect
│       ├── types.ts        DTOs mirroring the backend
│       ├── style.css       Design system (dark-theme tokens)
│       └── screens/        menu.ts · play.ts · review.ts
├── records/                Saved games: YYYY-MM-DD/NNN-Result.sgf (+ .analysis.json)
└── docs/licenses/          KataGo engine & network license texts, third-party notices
```

### How a move travels

1. Player clicks an intersection → `POST /api/game/move {point}`.
2. `GameSession.play` validates turn, legality (captures / suicide / superko)
   via `rules.py`, settles the mover's clock, records the move.
3. The new state is broadcast on `/ws`; the frontend animates the stone and
   any captures, plays the synthesized sound.
4. In AI mode `schedule_ai()` asks the engine for a move at the selected rank's
   visit budget; the reply is validated against turn state (so undo/new-game
   races can't corrupt the game) and applied the same way.
5. Hints / territory are `GET` queries with a cache keyed by the full move
   sequence — undo-and-replay correctly invalidates it.

### Coordinate systems (a real pitfall, handled in `katago.py` / `sgf.py`)

| Representation | Origin | Notes |
|---|---|---|
| Internal `point = y*size+x` | top-left, y down | `size` is the current board width |
| KataGo analysis `"Q16"` | bottom-left, letters skip **I** | converted in/out |
| SGF `pd` | top-left, letters a–s (no skip) | converted in/out |
| Perspective | — | the engine is pinned with `reportAnalysisWinratesAs=BLACK` (matching the shipped config): winrate / scoreLead / ownership always arrive in **Black's viewpoint** regardless of whose turn it is, and flow through unmodified |

### API surface

`GET /api/state` advertises `board_sizes`. Send an integer `size` of 9, 13 or 19
to `POST /api/game/new`. Omitting it defaults to 19. Game snapshots, record lists
and record details all include `size`.

`GET /api/game/hint?previous=true` analyzes the position before the last move
without changing the game. It returns `null` at move zero or if the game changes.
Review uses `GET /api/review/hint?file=…&moves=N-1`. Hint reports include
`pass_winrate_black` and `pass_score_lead_black`, Black's win rate and score lead
after a pass, or `null` when unavailable. Each review position's `best` includes
the pick's coordinates, win rate and lead. A pass has a `null` point.

REST: `GET /api/state` · `POST /api/game/new|move|pass|resign|undo|dead-stones|confirm-score` ·
`GET /api/game/hint|territory` · `GET /api/records[/{file}]` · `POST /api/review/analyze` ·
`GET /api/review/hint` · `GET /api/game/hint/stream` · `GET /api/review/hint/stream?file&moves` (NDJSON) · `POST /api/hint/variation` (NDJSON) · `POST /api/review/takeover` ·
`GET /api/engines/status` · `POST /api/engines/download` · `POST /api/engines/select`

WS `/ws` events: `state`, `clocks`, `engine`, `download`, `saved`,
`review_progress|done|error`, `error`.

## 🛠️ Technology choices

| Layer | Choice | Why |
|---|---|---|
| Backend | **Python 3.11+ / FastAPI / uvicorn** | subprocess management and async I/O for the engine pipes; typed request models; first-class WebSocket |
| Backend tooling | **uv** (deps + venv), **ruff** (lint/format), **pytest** | modern, fast, one-file config; the package builds via `uv_build` so `uv run uvicorn playgo.main:app` just works |
| Frontend | **TypeScript + Canvas 2D, Vite** | a Go board is one big custom-drawn surface; no framework overhead (~40 KB gz), full control of rendering, DPR-correct drawing |
| Charts | hand-rolled canvas lines, colors validated for CVD | the win-rate curve is one diverging series; a charting library would outweigh it |
| Audio | WebAudio synthesis | zero audio assets to license or ship |
| Persistence | plain **SGF** files + JSON analysis cache | open format readable by any Go tool |

### How KataGo is used (and other open-source software)

- PlayGo **does not link or modify KataGo code**. It spawns the official
  release executable as a child process in **analysis mode**
  (`katago analysis -config … -model …`), speaks its documented JSON-line
  protocol over stdin/stdout, and terminates it on shutdown.
  One persistent process serves every need: AI moves, hints, territory,
  review analysis. When installed, the auxiliary human model is loaded via
  `-human-model` in this same process.
- **Difficulty** uses per-query `humanSLProfile=rank_*`, `includePolicy=true`,
  and `ignorePreRootHistory=false`. Ranked moves sample the full `humanPolicy`
  after legal-move filtering; the main model's top pass is respected. Maximum
  takes the main model's best move. Missing human policies raise an explicit
  error, preserving the selected rank. Old API IDs `easy/medium/hard` migrate
  to `15k/1d/max` (a strategy migration, not a strength equivalence).
  `ai_style=rank|human` selects Quick practice or Human style; default `rank`.
  Quick practice requests the main network policy with 1 visit, with no Human SL
  dependency. Unsupported combinations and missing policies fail explicitly.
- **Black-viewpoint contract**: the subprocess is started with
  `reportAnalysisWinratesAs=BLACK` (the same value the official config ships
  since v1.13), so every winrate, score lead and ownership value — for AI
  moves, hints, territory and review alike — already is from Black's
  perspective. The UI converts hint win rates for the side to move. Review
  caches carry a `perspective` marker and pre-fix caches are treated as
  un-analyzed.
- **Dead-stone detection** at scoring reuses the analysis `ownership` vector:
  stones sitting on points owned by the opponent beyond a threshold are
  proposed as dead; the player can override by clicking.
- PlayGo checks SHA-256 digests before installing [KataGo v1.19.0](https://github.com/lightvector/KataGo/releases/tag/v1.19.0),
  models and runtimes from official sources. The server warms the engine at
  startup and caches GPU tuning results. Query timeouts scale with search size.
- Other open-source components and their licenses are inventoried in
  [docs/licenses/THIRD-PARTY-NOTICES.md](docs/licenses/THIRD-PARTY-NOTICES.md).

## 🚀 Getting started

### Prerequisites

- **Python 3.11+** and [uv](https://docs.astral.sh/uv/)
- **Node.js 18+** (only to build the frontend once)
- Optional GPU with OpenCL support. For TensorRT, use an NVIDIA RTX GPU with a
  driver that supports CUDA 13.2.

### One click (Windows)

```
double-click  start.bat
```

The launcher builds the frontend if needed, syncs the backend dependencies and
opens your browser when the [PlayGo home page](http://127.0.0.1:8900/) is ready.
Keep the terminal open while playing. Press `Ctrl+C` to stop the server.
Double-click again to reopen the running game without restarting it.
If the browser does not open, use the link above. If startup fails, the terminal
stays open so you can read the error.

### Manual, step by step

```bash
# 1. Frontend: install dev tools and build the static bundle
cd frontend
npm install
npm run build            # outputs frontend/dist/

# 2. Backend: install dependencies (creates .venv via uv)
cd ../backend
uv sync                  # add --group dev for pytest/ruff/ty

# 3. Run the server (it also serves frontend/dist at /)
uv run uvicorn playgo.main:app --host 127.0.0.1 --port 8900

# 4. Open http://127.0.0.1:8900
```

### First-run engine setup

In the main menu, click **Download** or **Update**, then **Switch to this engine**.
The status line shows the running KataGo version, backend and model.
The current package is marked **Active**.

| Package | Main model and requirements | Approx. initial download |
|---|---|---:|
| CPU Lite (default) | Eigen with [g170e-b10c128](https://katagoarchive.org/g170/neuralnets/index.html) | 17 MB |
| GPU Classic | OpenCL with the b18c384nbt convolutional network | 100 MB |
| Transformer · OpenCL | TF3 for OpenCL GPUs | 256 MB |
| Transformer · TensorRT | TF3 for NVIDIA RTX, including TensorRT 10.16.1 and CUDA 13.2 runtimes | 2 GB |

Both Transformer packages use the same [official weights](https://katagotraining.org/networks/)
(`kata1-tf3-b11c768-s12802M-d6703M`). PlayGo downloads shared files once and
shows the size of the remaining downloads. On NVIDIA RTX, try TensorRT first.
Its local runtimes only affect the KataGo subprocess. The system PATH stays unchanged.
First-time GPU tuning can take several minutes. Even with a tuning cache, TensorRT
can take tens of seconds to start. Wait until the engine is ready
before starting a timed game. Switching engines interrupts active analysis
and preserves the game and running clocks. Enabled hints resume when the engine is ready.

PlayGo remembers explicit choices in `backend/engines/choice.json`. Otherwise
it tries installed packages in order of preference, starting with TensorRT,
then Transformer OpenCL, GPU Classic and CPU Lite. Startup failures use the
same fallback order and leave the saved choice intact. Older CPU and GPU
Classic installations can start offline. Updates keep the old files, including
the 19×19-specific `lionffen_b6c64`. Update CPU Lite for smaller boards.

To distribute the default CPU-only offline copy: download the CPU package, then
`package.bat` → `dist-app/PlayGo` (CPU engine/model and license texts included).

The default `package.bat` distribution includes only the CPU lite engine and model.
GPU engines, NVIDIA runtimes, GPU models and Human SL (~95 MB) are optional
in-app downloads and are excluded from the release.

### Development mode

One-click debug entry (restart + redeploy: kills any old instance on port
8900, force-rebuilds the frontend, starts the server; safe to run
repeatedly):

```
double-click  dev.bat
```

Or manually, in two terminals:

```bash
# terminal 1 — backend (do NOT add --reload: on Windows, reload mode
# disables asyncio subprocesses and the KataGo engine cannot start;
# restart manually after backend changes)
cd backend && uv run uvicorn playgo.main:app --port 8900

# terminal 2 — Vite dev server with /api and /ws proxied to 8900
cd frontend && npm run dev    # http://localhost:5173

# tests & lint
cd backend && uv run pytest && uv run ruff check .
cd frontend && npm test && npx tsc --noEmit
```

## 📊 Project status

All core flows are covered by automated tests (rules/ko/scoring/clocks) and
were verified end-to-end in a real browser against the live engine:
game → AI reply → hints → territory → undo → scoring → SGF save → review
analysis. Each server instance holds one game at a time.

**UI languages**: Chinese and English — follows your browser language on first
visit, switchable anytime from the header toggle (persisted).

## 🤝 Credits

- [KataGo](https://github.com/lightvector/KataGo) by David J Wu
  ("lightvector") and contributors — engine and training infrastructure
- Networks by the [KataGo distributed training](https://katagotraining.org/) community
- PlayGo is an independent project; it is not affiliated with KataGo
