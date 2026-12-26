# <img src="frontend/src/brand/ifgo.svg" alt="" width="40" align="absmiddle"> 如弈 · IfGo

**Play your move. Explore the what-ifs.**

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
  finish your current game and restart the IfGo server.
- **Local two-player** — hot-seat play, black first, Chinese (area) scoring
- **Play vs AI** — **20K/15K/10K/5K/1K/1D/3D/5D/7D/9D**, plus
  **Maximum**. The default is 10K. IfGo starts with **Human style** when the
  Human SL model is installed and **Quick practice** otherwise. The page remembers
  manual mode selections. Installing the model leaves ongoing games unchanged.
  Kyu counts down as strength increases, then dan counts up.

  | Level | Model and method | Limits |
  |---|---|---|
  | Human style, 20K–9D presets | Official Human SL `b18c384nbt-humanv0`, sampling legal moves at their original relative probabilities | Recommended for practicing against a rank. High-dan strength may fall short |
  | Quick practice, 15K/10K/5K/1K/1D/3D | Existing main model, 1 visit, sampling adjusted by model and rank | Estimates may vary across networks |
  | Maximum, CPU | `g170e-b10c128`, best searched move, 160 visits | Model-dependent, no fixed dan claim |
  | Maximum, GPU | TF3 Transformer `b11c768` or classic CNN `b18c384nbt`, best searched move, 800 visits | Model-dependent, no fixed dan claim |

  Quick practice needs no additional model. Choose **Human style** and download
  its optional model (~95MB) to use human-style targets; the new-game dialog also links to this download. Without it,
  Quick practice and Maximum remain available using your existing main model. The download restarts
  the engine automatically. Human-style play uses the same 18-block, 384-channel human
  model on CPU and GPU; CPU inference may be slower than the lite model. The main
  model uses 64 visits only to decide when to pass. Hints and review still use the
  main model at their own analysis budgets.

  For example, at 10K, Human style uses [KataGo's `rank_10k` profile](https://github.com/lightvector/KataGo/blob/v1.19.0/docs/Analysis_Engine.md#human-sl-analysis-guide) for either color.
  Quick practice uses separate sampling settings for TF3, GPU Classic and CPU Lite.
  See the [rank comparison and test procedure (Chinese)](docs/rank-calibration.md).
  It no longer forces the main model's favorite move in sharp fights at low ranks.
  Both modes check every candidate against the same unmodified board position.
  All three board sizes offer the same ranks. [Human SL has less training data for
  smaller boards](https://github.com/lightvector/KataGo/issues/1020), so playing strength
  may differ from 19×19. Ranks can differ from Chinese rank certificates and
  individual servers' ratings. **9D is an amateur target**. Raw high-dan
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
  through every move, including passes. While a different record loads, replay controls
  stay at the last accepted move until the new board is ready.
- **Resume from the menu** — **Resume game** or **Resume trial** reopens the
  live game. **Resume review** restores the last record and move you viewed,
  even after a refresh in the same tab. Both shortcuts can appear together.
  **Return to review** restores the takeover position if the original record
  is unchanged. Clocks and AI play continue while the menu is open.
- **Save & pause** freezes the clocks and AI and returns to the menu during play or scoring.
  Simply returning to the menu keeps both clocks visible and play continues. A server keeps one
  unfinished regular game. Choose **Save & explore** to pause it before starting a trial from
  review. Returning to the regular game keeps your trial. Replacing an unfinished regular
  game still requires separate confirmation.
- **Recent trials** — start another trial from the review board or **Take over** without
  a discard prompt. Use **Previous trial** to switch back and forth, or choose either
  trial by its starting position and last move in the menu. All records share two slots. Starting a third trial successfully
  removes the least recently used one. Both survive server restarts in `records/.trials.json`.
  You can view the result of an ended trial. If saving fails, keep the position open,
  check write access and retry. Update older servers and refresh to enable trial autosaves.
- **Automatic recovery** updates `records/.unfinished.json` locally after key changes and about
  every 10 seconds during main time or every second during byo-yomi. After a server restart,
  the menu shows the last successful save time. Select **Continue game** or **Continue scoring**
  to resume. Closing a tab leaves the server running. Use **Save & pause** to stop the clock.
  If saving fails, check disk access and retry. A crash can only restore the last successful save.
  The recovery file is cleared after the finished game is saved as SGF.
  If the result is still pending, choose **Retry save** before exiting. New games and trials
  stay blocked until saving finishes. IfGo retries a pending result written to disk on restart
  and keeps finished games out of the resume list. It preserves incomplete saves for inspection.
  On a server without game protection, you can browse records and finish the current game.
  Update the server and refresh before starting another game. Reopen externally edited records before takeover.
- **Exit IfGo** in the top right (the power icon on narrow screens) asks for confirmation,
  saves your unfinished game or trial, and stops the local server and KataGo. You can then
  close all tabs connected to that server. If saving fails, IfGo stays open so you can
  retry. Wait for any engine download and installation to finish before exiting.
- **Reading analysis** — Black's win-rate curve leaves gaps for moves without reports. Changes compare
  the mover's win rate before and after play. Losses use the top pick when available. Scoring shows
  board area, komi and the winning margin in points.
- **Review this game** opens the saved record after a regular game. Select Black, White or both.
  New local AI games default to the human side. As analysis progresses, IfGo selects up to
  three mistakes by severity. Both the shortlist and **All key moves** follow the original
  move order. **Next move** opens the next key move in the list.
- **Reading key moves** — win rate changes compare the mover's chances before and after the
  move in percentage points (pp). Point loss is relative to the top pick. A move can raise
  White's chances from 45% to 48% (+3.0 pp) and still lose 3 points against the top pick.
  Reveal the comparison to see the change for each evaluated choice.
- **Try again** in place on an independent board before the move. Play, pass or reveal the comparison.
  The markers show the played move, your choice and the top pick. Choose **Compare lines**
  to step through the two AI continuations together. Both lines advance only as far as the
  shorter one. On a narrow screen, switch lines at the same step. Esc returns to the comparison.
  Retry, move on or return to the record. A new choice is left
  ungraded when the original model and budget are unavailable.
  If a new analysis changes this exercise, the original comparison stays visible.
  When it can no longer be matched, return to the record and reopen the exercise.
- **Quick setup** — Home puts unfinished games first and groups review and trials under
  **Resume study**. Start a game, import a record or open the separate Library.
  The setup preview follows your board size. Clocks show the turn and keep running on Home.
  Open **Engines** for
  downloads and switching. Use **9×9 · No clock** or reuse the last successful settings for this
  mode. Selecting 0.5 komi adds no handicap stones. Esc returns focus to the previous control.
- **Recent moves** — choose 1, 2 or 5 in the analysis panel. At narrow widths the controls and
  analysis move below the board.
  The default is 1. The board shows actual move numbers with a red ring around
  the last stone. A pass advances the number without using a stone label.
  Captured stones lose their labels. Both screens share the browser setting.
- **Resize the board** — drag the **Board size** slider in Play or Review, use **−** and **+**
  for small changes, or select the curved arrow to restore automatic fit. On narrow screens,
  open the diagonal arrows first. Arrow keys adjust the focused slider. The browser remembers
  your relative setting, including in practice and side-by-side comparisons. Available space
  limits enlargement. Resizing keeps the grid size and the clock running as before.
- **Keyboard and contrast** — Use Tab to reach buttons, Space or Enter to activate them and Esc to cancel a confirmation. In forced colors, selections are underlined and destructive actions have dashed borders.
- **Board style** — preview four presets or mix four boards, four stone styles and four AI
  marks (Cobalt, Jade, Iris, Ink) for 64 combinations. The default is Kaya, Shell and Cobalt.
  Original green preferences switch to Jade while keeping your board and stones. Grayscale only affects the
  preview. **Apply** remembers your choices in this browser. The clock keeps running.
- **AI hints** — up to five markers, A–E, follow the engine ranking.
  The hints panel shows coordinates, grades and win rates for the side to move.
  Hover over a row or point to locate its counterpart. The gold double ring
  marks the engine's top pick, which may have a lower win rate than another move.
  If Pass ranks first, the sidebar shows Pass and the board clears the A–E markers.
  Markers lighten as the loss in win rate or expected score increases.
- **Move grades** — hints, the last move, the recorded move and review all use
  the same scale. The engine's first choice earns **Top pick**. IfGo compares
  each other move with that pick from the mover's perspective and uses **the worse
  of the two grades**. Gains count as zero loss. The cutoffs below are IfGo's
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
  estimate, IfGo compares the move with the position before it.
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
  in the record as a red square marked **P**. Its separate **Played** row shows
  the move number, coordinate, win rate for the player who made it and grade.
  The same grading scale applies even outside the top five. Only the engine's
  first choice earns **Top pick**. Click the row to preview the next 10 or 20
  AI replies. All five candidate slots remain
  available. When the move matches a candidate, a small dot appears below the
  candidate letter. The top pick keeps its gold double ring.
  Both rows share the same estimate, grade and line. A recorded pass appears only in
  the sidebar. The row disappears at the end of the record. Use the replay
  controls to follow the actual game or click the board to play a move yourself.
- **Review estimates** — quick searches for the last move and the next recorded move
  use the version you opened. If a file has been replaced, reopen it to refresh the
  estimates. You can still replay the loaded game. Unavailable figures and grades show a dash.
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
  IfGo saves a separate UTF-8 SGF under `records/imported/` and opens review
  automatically. The original file and the current game stay intact.
  - Fox SGFs work directly, including the Fox convention of `KM[375]` for 7.5 points.
    Open SGFs already under `records/` from the library without importing a second copy.
  - SGF copies retain comments and branches. Review follows the first variation of
    the first game. IfGo reads UTF-8, UTF-16/32 with a BOM and common East Asian
    encodings. With no declaration it tries UTF-8, then GB18030. Other formats
    retain the main line and basic game info. Conversion omits comments, variations and clocks.
  - Square boards from 2×2 to 19×19 support setup stones, handicap games and an
    explicit starting player. SGFs with two or more handicap stones must give their
    coordinates. Review, takeover and undo share the starting position at move zero.
    Midgame setup edits and player overrides are unsupported.
- **Recent games** — resume any of the last three records from home. The library shows 30 records
  per page, ordered by recent viewing, import or save time. It shows analysis status, the last move
  viewed and the number of unreadable files. Open records during indexing or use **Rescan** after
  replacing a file externally. **Resume review** and **Return to review** start at move zero
  if the record changed or the saved position has no version. If the file was deleted, IfGo
  hides the shortcut and keeps your variation. After a failed index write, restore write access and
  rescan to retry saving. You can keep browsing in the meantime.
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
  Pause after the current position, resume, or use **Current move only** to focus on a recommendation.
  One game runs at a time in the background. After three positions the sidebar estimates the
  remaining time. Matching checkpoints survive restarts. Choose **Reanalyze** beside a paused or
  completed review to start over, or **Retry** after a failure. The model label and visit budget
  describe the displayed analysis. For example, KataGo TF3 is a Transformer model for evaluating
  Go positions. The label stays with the result when you switch engines.
  Duplicate requests share an existing job. Analysis uses
  one engine instance throughout; an engine switch interrupts it without replacing
  the previous complete result.
- **Review hints** — on desktop the next recorded move and candidates appear on the left.
  The last move stays at the top right above the curve and key moves, even with hints off.
  The compact curve leaves more room for **All key moves** on taller screens. Long lists
  scroll independently so you can keep the graph and analysis controls in view.
  The played row identifies the estimate source. Loss in the hints panel uses the live pick,
  while exercises use the full review. Narrow windows have **Moves**, **Key moves** and
  **Graph** tabs below or beside the board. When the next move is on the list, use **Retry**
  next to the replay controls to practice it.
  At any replay position, request up to five live candidate moves
  with win rates and compare what you played against the engine's pick — no
  full-game analysis needed first. Uses the same continuous, visit-capped search;
  completed results are cached for up to 64 positions, isolated by engine,
  record version, board size and komi
- **Try a move** — click an empty intersection in review, including an AI
  suggestion, to play the first move of a variation. An illegal move leaves the
  current game intact. If a game is in progress, save it before exploring. You play
  both sides without a clock, with the original board size and komi. Hints,
  territory and undo remain available. Trials are saved separately and never added to Records.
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

- **IfGo's own code** (everything in this repository except downloaded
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
│  Vue 3 + TypeScript + Canvas 2D                  │
│  main.ts (router)  board.ts (renderer)  audio.ts (WebAudio)   │
│  screens/menu · play · review                                  │
└───────▲───────────────────────────────────────▲───────────────┘
        │ REST  /api/...                         │ WebSocket /ws
        │ (commands & queries)                   │ (state, clocks, downloads…)
┌───────┴───────────────────────────────────────┴───────────────┐
│  Python 3.11+ · FastAPI + uvicorn          ifgo.main        │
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
├── dev.bat                 Debug entry (save and exit → rebuild frontend → serve)
├── package.bat             Bundles frontend+backend+engines into dist-app/ (offline-ready)
├── backend/                Python package (uv-managed)
│   ├── src/ifgo/
│   │   ├── rules.py        Go rules: legal moves, captures, superko (board and next player),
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
│   │   ├── main.py            FastAPI factory and route assembly
│   │   ├── api/               HTTP and WebSocket endpoints
│   │   ├── application.py     Application resources and background tasks
│   │   ├── sessions.py        Game commands, AI, timers, scoring and persistence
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
├── frontend/               Vue 3 + TypeScript + Canvas 2D + Vite
│   └── src/
│       ├── board-art.ts    Shared board, stone and AI marker drawing
│       ├── kit-picker.ts   Board style preview and local preferences
│       ├── board-scale.ts  Board display size and relative preference
│       ├── practice-lines.ts  Single and synchronized exercise continuations
│       ├── board.ts        Canvas renderer with selectable boards and stones,
│       │                   place/capture animations, hover ghost, hint rings,
│       │                   ownership heatmap, dead-stone marking, review nav
│       ├── hint-panel.ts   Last move, candidate win rate changes and variation controls
│       ├── hint-history.ts Reuse or analyze the position before the last move
│       ├── review-quick.ts Validate the record version, move count, turn and estimates
│       ├── move-grade.ts   Shared win rate and score loss grading for play and review
│       ├── audio.ts        Stone "clack" synthesized via WebAudio (no assets)
│       ├── api.ts          REST helper + WebSocket bus with auto-reconnect
│       ├── types.ts        DTOs mirroring the backend
│       ├── style.css       Common typography, colors and controls
│       └── screens/        menu.ts · play.ts · review.ts
├── records/                Saved games: YYYY-MM-DD/NNN-Result.sgf (+ .analysis.json)
└── docs/licenses/          KataGo engine & network license texts, third-party notices
```

### How a move travels

1. Player clicks an intersection → `POST /api/game/move {point, revision}`.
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

`GET /api/state` and WS `state` events include `session` with the current revision, paused game
summary, recovery indicator and save error. `session.trials` lists the most recent trial first.
`session.trial_error` reports trial errors separately. Restore a trial via `POST /api/session/trial`
with `id` and `revision`. Add `decision="suspend"` when pausing an active regular game.
`POST /api/app/exit` accepts local same-origin JSON with the `revision` shown at confirmation.
Tabs that receive the `exiting` event stop reconnecting.
Send `revision` with `POST /api/game/suspend`,
`/api/game/restore` or `/api/game/retry-save`. Conflicting new games, takeovers and restores
return 409. Confirm with the original revision and an explicit decision. Resigning and confirming
a score require the current `revision`. Takeover requires the `record_version` from the record
detail and a valid move number. While `session.finishing` is true, the server prioritizes the
pending result in `records/.pending-result`. The UI posts new games and takeovers to
`/api/session/new` and `/api/session/takeover` with a mandatory revision. An older server
cannot execute these requests. See the
[recovery protocol](docs/engineering/game-state.md#恢复与并发).

Send the current `revision` with moves, passes, undo, scoring, adjudication, resuming play, resignation and score confirmation. Missing or stale versions return HTTP 409.

Reopen a replaced game record to start a fresh recommendation stream or variation. Outdated reports cannot update the new position.

IfGo keeps each tab’s updates independent. A lagging tab reconnects and reads current state without repeating a move.

`GET /api/state` advertises `board_sizes`. Send an integer `size` of 9, 13 or 19
to `POST /api/game/new`. Omitting it defaults to 19. Game snapshots, record lists
and record details all include `size`.

`GET /api/game/hint?previous=true` analyzes the position before the last move
without changing the game. It returns `null` at move zero or if the game changes.
Review uses `GET /api/review/hint?file=…&moves=N&record_version=…` for the position
after N moves. The record detail version is required. The response includes the actual
version. A changed record or out-of-range prefix returns 409 `record.stale`.
Update the frontend and backend together. Hint reports include
`pass_winrate_black` and `pass_score_lead_black`, Black's win rate and score lead
after a pass, or `null` when unavailable. Each review position's `best` includes
the pick's coordinates, win rate and lead. A pass has a `null` point.

REST: `GET /api/state` · `POST /api/game/new|move|pass|resign|undo|dead-stones|confirm-score` ·
`GET /api/game/hint|territory` · `GET /api/records[/{file}]` · `POST /api/records/cursor` · `POST /api/review/analyze` · `POST /api/review/practice` ·
`GET /api/review/hint` · `GET /api/game/hint/stream` · `GET /api/review/hint/stream?file&moves&record_version` (NDJSON) · `POST /api/hint/variation` (NDJSON) · `POST /api/review/takeover` ·
`GET /api/engines/status` · `POST /api/engines/download` · `POST /api/engines/select` · `POST /api/app/exit`

WS `/ws` events: `state`, `clocks`, `engine`, `download`, `saved`,
`review_progress|done|error`, `error`, `exiting`.

## 🛠️ Technology choices

| Layer | Choice | Why |
|---|---|---|
| Backend | **Python 3.11+ / FastAPI / uvicorn** | subprocess management and async I/O for the engine pipes; typed request models; first-class WebSocket |
| Backend tooling | **uv** (deps + venv), **ruff** (lint/format), **pytest** | Built with `uv_build`. Run the local server with `uv run python -m ifgo` |
| Frontend | **Vue 3 + TypeScript + Canvas 2D, Vite** | Vue renders the desk, records, engines, play, review and dialogs. Canvas handles board drawing and pointer input |
| Charts | hand-rolled canvas lines, colors validated for CVD | the win-rate curve is one diverging series; a charting library would outweigh it |
| Audio | WebAudio synthesis | zero audio assets to license or ship |
| Persistence | plain **SGF** files + JSON analysis cache | open format readable by any Go tool |

### How KataGo is used (and other open-source software)

- IfGo **does not link or modify KataGo code**. It spawns the official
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
  Omitting `ai_style` or passing `auto` selects a mode based on the installed model.
  Explicit `rank` selects Quick practice and `human` selects Human style.
  Game snapshots and SGF names record the resolved mode.
  With Human SL installed, run `uv run python scripts/check_ranks.py --rank 10k --pairs 6`
  in `backend/` to compare both modes with colors reversed. The default comparison
  measures the estimated score after 150 moves. It cannot establish final win rates or human ranks.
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
- IfGo checks SHA-256 digests before installing [KataGo v1.19.0](https://github.com/lightvector/KataGo/releases/tag/v1.19.0),
  models and runtimes from official sources. The server warms the engine at
  startup and caches GPU tuning results. Query timeouts scale with search size.
- Other open-source components and their licenses are inventoried in
  [docs/licenses/THIRD-PARTY-NOTICES.md](docs/licenses/THIRD-PARTY-NOTICES.md).

## 🚀 Getting started

### Prerequisites

- **Python 3.11+** and [uv](https://docs.astral.sh/uv/)
- **Node.js 24.22.1 and npm** for source builds only
- Optional GPU with OpenCL support. For TensorRT, use an NVIDIA RTX GPU with a
  driver that supports CUDA 13.2.

### One click (Windows)

```
double-click  start.bat
```

The launcher prepares Python 3.12 and locked dependencies online on first use. It builds missing frontend assets in a source checkout and
opens your browser when the [IfGo home page](http://127.0.0.1:8900/) is ready.
Keep the terminal open while playing. Select **Exit IfGo** in the top right and
confirm, or press `Ctrl+C` in the terminal to stop the server.
Double-click again to reopen the running game without restarting it.
Run `start.bat --prepare` once online and `start.bat --offline` for offline use. Only a matching service build and protocol may be reused. Save and exit the existing session first if there is a conflict. After a source upgrade, rebuild the frontend and rerun preparation.

Packaged versions share records, recovery data and optional engines under `%LOCALAPPDATA%\IfGo` or a dedicated `IFGO_HOME`. Source checkouts use `records/` and `backend/engines/`. Exit and back up the data before upgrading to a separate directory. To roll back, exit and launch the previous prepared folder. Run only one service per data directory. Relative `IFGO_HOME` paths resolve from the launcher directory. Use an absolute directory outside the version folder to share data across releases.

**Upgrading from PlayGo** — Save and exit the old app first. IfGo honors `PLAYGO_HOME` unless you set `IFGO_HOME`. With neither set, IfGo continues using `%LOCALAPPDATA%\PlayGo` if only that location holds packaged data. If both contain data, IfGo uses the new folder and leaves them separate. Existing game records and saves still work. Open the same address in the same browser to keep your preferences and review position.
If the browser does not open, use the link above. If startup fails, the terminal
stays open so you can read the error.

### Local backup and recovery

Each records folder supports one active writer. Exit IfGo before running these commands. Packaged builds back up existing data before switching builds. Backups go in `backups` under the active data folder. The command prints the exact path.

```bat
start.bat --backup
start.bat --check-backup "D:\backup\20261225-120000-abcd1234"
start.bat --restore "D:\backup\20261225-120000-abcd1234" --target "D:\restored" --only records saves
```

Use the path printed by the first command. The target must be a new directory. Omit `--only` for all data. Choose `records` for SGFs and review cursors, `saves` for unfinished games, trials and pending results, or `settings` for engine choice. Browser preferences, model binaries and analysis caches are excluded. Check the copy, then set `IFGO_HOME` to the new folder for a packaged build. Retain the original for rollback.

Browser writes and WebSocket connections must match the loopback origin. Requests without an Origin header are rejected for these operations.

### Manual, step by step

```bash
# 1. Frontend: install dev tools and build the static bundle
cd frontend
npm ci
npm run build            # outputs frontend/dist/

# 2. Backend: install dependencies (creates .venv via uv)
cd ../backend
uv sync                  # add --group dev for pytest/ruff/ty

# 3. Run the server (it also serves frontend/dist at /)
uv run python -m ifgo --port 8900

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
(`kata1-tf3-b11c768-s12802M-d6703M`). IfGo downloads shared files once and
shows the size of the remaining downloads. On NVIDIA RTX, try TensorRT first.
Its local runtimes only affect the KataGo subprocess. The system PATH stays unchanged.
First-time GPU tuning can take several minutes. Even with a tuning cache, TensorRT
can take tens of seconds to start. Wait until the engine is ready
before starting a timed game. Switching engines interrupts active analysis
and preserves the game and running clocks. Enabled hints resume when the engine is ready.

IfGo remembers explicit choices in `backend/engines/choice.json`. Otherwise
it tries installed packages in order of preference, starting with TensorRT,
then Transformer OpenCL, GPU Classic and CPU Lite. Startup failures use the
same fallback order and leave the saved choice intact. Older CPU and GPU
Classic installations can start offline. Updates keep the old files, including
the 19×19-specific `lionffen_b6c64`. Update CPU Lite for smaller boards.

To distribute the default CPU-only offline copy: download the CPU package, then
`package.bat` → `dist-app/IfGo-<build>` (CPU engine, model and license texts included). A modified source tree produces a local `candidate-<build>` folder. Use `start.bat --verify` to check the files against `manifest.json`.

Run `python tools/check.py` at the repository root for isolated regression checks. See the [delivery guide](docs/engineering/delivery.md) for prerequisites and the CPU upgrade rehearsal.

The default `package.bat` distribution includes only the CPU lite engine and model.
GPU engines, NVIDIA runtimes, GPU models and Human SL (~95 MB) are optional
in-app downloads and are excluded from the release.

### Development mode

The debug launcher checks Node 24.22.1, asks a matching development service to save and exit, then rebuilds and starts IfGo. A conflicting port or failed save stops the restart.

```
double-click  dev.bat
```

Or manually, in two terminals:

```bash
# terminal 1 — backend (do NOT add --reload: on Windows, reload mode
# disables asyncio subprocesses and the KataGo engine cannot start;
# restart manually after backend changes)
cd backend && uv run python -m ifgo --port 8900

# terminal 2 — Vite dev server with /api and /ws proxied to 8900
cd frontend && npm run dev    # http://localhost:5173

# tests & lint
cd backend && uv run pytest && uv run ruff check .
cd frontend && npm test && npx tsc --noEmit
```

### OpenSpec for contributors

[OpenSpec](https://github.com/Fission-AI/OpenSpec) is optional for development. IfGo runs independently of it.
From the source repository root, run `openspec list` for active changes, `openspec list --specs` for documented
capabilities, and `openspec validate --all --strict` to check both. In Codex, use `$openspec-explore` to investigate
a requirement and `$openspec-propose` to draft a change. Before archiving, use `$openspec-verify-change <change-name>`
to check the implementation and test coverage against the tasks, specs and design. Change documents use Simplified Chinese.

Start with the task index in the source repository's `AGENTS.md` and read the relevant specifications in
`openspec/specs/`. The engineering guides are in Chinese.

- [Game state](docs/engineering/game-state.md) covers legal moves, clocks, scoring, undo and trial play.
- [Records and review](docs/engineering/record-compatibility.md) covers imports, initial positions and review caches.
- [AI analysis](docs/engineering/ai-analysis.md) covers hints, grading, variations and territory estimation.
- [KataGo runtime](docs/engineering/katago-runtime.md) covers engine selection and fallback, package updates,
  offline distribution and AI playing styles. See [rank calibration](docs/rank-calibration.md) for the comparison method.

Check documentation on every change and update the affected files. Record behavior
changes in the relevant specs, user-facing changes in both READMEs, and shared development rules or index
changes in `AGENTS.md`. Keep implementation details in the relevant engineering guide.

## 📊 Project status

All core flows are covered by automated tests (rules/ko/scoring/clocks) and
were verified end-to-end in a real browser against the live engine:
game → AI reply → hints → territory → undo → scoring → SGF save → review
analysis. Each server instance holds one game at a time.

**Upgrading.** Finish games held in memory by an older server before restarting it and refreshing
the page. They cannot be converted automatically. Use a separate records directory per server.

The [product assessment and proposals](docs/product/README.md) include
[test results](docs/product/findings.md) and a [standalone review prototype](docs/product/review.html)
in Chinese. Download the HTML file and open it locally to try the proposed exercises
without affecting a live game.

**UI languages**: Chinese and English — follows your browser language on first
visit, switchable anytime from the header toggle (persisted).

For slow AI responses, open **Local diagnostics** under engine management. Trace for 10 minutes, preview the anonymous timings and save JSONL locally. Nothing is uploaded. Only one continuous search runs at a time. Close an unused recommendation stream in another tab if the first result times out.

Arrow keys step one move at a time on the review slider. If you leave or open a different record during import, a successful import stays in the library without interrupting the current view. When the library refreshes, the focused game stays selected for keyboard use as long as its row is still on the page. For UI development, see the [view lifecycle guide](docs/engineering/ui.md).

Local protocol 4 checks the session and analysis messages before updating the board or grades. Close older local builds normally before switching versions.

## 🤝 Credits

- [KataGo](https://github.com/lightvector/KataGo) by David J Wu
  ("lightvector") and contributors — engine and training infrastructure
- Networks by the [KataGo distributed training](https://katagotraining.org/) community
- IfGo is an independent project; it is not affiliated with KataGo
