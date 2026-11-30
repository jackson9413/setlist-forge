# Setlist Forge

**A local-first setlist, running-time and stage-run planner for bands, soloists,
choirs and house bands.**

Paste the set brief you already have in a notes file. Get back a setlist that
fits the slot, the running time with talk time included, a capo plan, the gear
list, the vocal load, a rehearsal plan, and a scored list of the things that
will go wrong on the night.

Everything runs on your machine. No API keys, no network calls, no LLM, no
account. The database is a SQLite file next to the app.

---

## Why this exists

A band knows its songs. What it does not know, until the night, is:

- Whether the set actually fits the slot once you count the talking.
- Whether the key of song 7 is reachable when song 6 ended in a different key.
- Which song to cut when you are four minutes over.
- Which songs need their charts transposed before the show, not during it.
- Where the crowd energy peaks, and whether the encore is stronger than the
  song before it.

Setlist Forge answers those from one plain-text brief, in seconds, and prints
the answer you can carry to the stage.

---

## What it does

**Builds the setlist.** The songs are ordered for energy arc, key flow, artist
variety and tempo variety, using a deterministic simulated-annealing search -
the same brief always produces the same setlist. Songs tagged `opener`,
`closer` or `encore` are placed accordingly.

**Gets the running time right.** Music time plus talk time between songs,
compared against the slot. When the set is over, the trim plan names the
songs to drop (fillers first, then the lowest-energy ones) and tells you the
running time you land on.

**Plans the keys.** Every song gets its key, the distance from the singer's
home key, a vocal-strain rating based on where the chorus top lands, and a
move to reach the home key: capo where a capo works, transposition where it
does not. Adjacent key jumps are graded, so the big move in the set is the one
you rehearse.

**Maps the gear.** Instrument and setup requirements are pulled from the song
notes, counted, and listed with the songs that need them, plus the number of
capo changes mid-set.

**Scores the set.** Five weighted axes - runtime and pacing (25%), key flow and
vocal load (20%), energy arc (25%), variety and set balance (15%), readiness
and logistics (15%) - with structural caps so a set with no slot length cannot
look ready just because nothing was flagged.

**Plans the rehearsals.** Songs that need work come first, then new songs,
then covers with no key recorded, then the peaks. Four sessions are scheduled
back from the show date with an honest time estimate for each.

**Exports what you need.** Markdown setlist to print, CSV for the band
sheet, JSON for anything else, and an iCalendar file with the show and the
rehearsal sessions.

---

## Quick start

    cd setlist-forge
    python3 -m pip install -r requirements.txt   # Flask only
    python3 app.py                               # http://127.0.0.1:5055

Or:

    ./run.sh

Then open http://127.0.0.1:5055, press one of the sample buttons, or paste your
own brief.

---

## The brief format

Plain text. A `[Set]` section for the show details and a `[Songs]` section
for the material.

    [Set]
    Name: Friday at The Rusty Nail
    Venue: The Rusty Nail
    Date: 2026-12-04
    Slot: 45
    Sets: 1
    Talk: 15
    Encore: yes
    Style: soul / classic rock
    Band: The Nightjar Trio
    Home key: G

    [Songs]
    Wild Horses | Rolling Stones | G | 138 | 3:22 | 5 | opener
    Proud Mary | CCR | D | 116 | 3:32 | 4 | cover, capo 2
    Route 66 | Bobby Fuller | E | 167 | 2:40 | 5 | cover
    Gimme Shelter | Rolling Stones | A | 128 | 5:52 | 5 | closer, needs practice
    Spirit in the Sky | Norman Greenbaum | A | 129 | 3:32 | 4 | encore

**Set fields.** Name, Venue, Date, Slot (total minutes on stage), Sets, Talk
(seconds between songs), Encore, Style, Vibe, Band, Home key, Notes. `[Set 1]`
and `[Set 2]` headings split the songs into specific sets.

**Song columns.** `Title | Artist | Key | BPM | Length | Energy | notes`.
The order does not matter - use `key=value` fields instead if you prefer:

    Wild Horses | artist=Rolling Stones | key=G | bpm=138 | len=3:22 | energy=5 | tags=opener

- **Key** - `G`, `Bb`, `F#m`, `C major`. A single letter is read as a key,
  not an artist.
- **Length** - `3:22`, `3m22s`, `3.5` (minutes), or seconds.
- **Energy** - 1 (sparse) to 5 (peak), or words like `high`, `med`, `ballad`.
- **Notes** - free text. Recognised tags include `opener`, `closer`,
  `encore`, `cooldown`, `filler`, `cover`, `capo 2`, `acoustic guitar`,
  `keys`, `drums`, `sax`, `click track`, `needs practice`, `new`,
  `rusty`, `optional`.

---

## Command line

    python3 -m setlistforge analyze brief.txt                 # readable summary
    python3 -m setlistforge analyze brief.txt --format markdown --out setlist.md
    python3 -m setlistforge analyze brief.txt --format csv|json|ics
    python3 -m setlistforge samples                           # list the samples
    python3 -m setlistforge samples --write samples/          # write them to disk
    python3 -m setlistforge serve --port 5055                 # run the web app
    python3 -m setlistforge list                              # saved setlists
    python3 -m setlistforge export 3 --format markdown        # export a saved one

---

## HTTP API

| Method | Path | What it does |
|---|---|---|
| GET | `/api/health` | Liveness and saved-set count |
| GET | `/api/samples` | The four built-in sample briefs |
| POST | `/api/analyze` | `{"brief": "..."}` - the full analysis |
| POST | `/api/sets` | `{"brief": "..."}` - analyse and save, returns the id |
| GET | `/api/sets` | Saved setlists |
| GET | `/api/sets/<id>` | One saved setlist with its analysis |
| POST | `/api/sets/<id>/rating` | `{"rating": 1-5, "notes": "..."}` |
| DELETE | `/api/sets/<id>` | Remove a saved setlist |
| GET | `/api/songs` | The song library |
| POST | `/api/export` | `{"brief": "...", "format": "markdown|csv|json|ics"}` |
| GET | `/api/sets/<id>/export/<format>` | Export a saved setlist |

---

## How the scoring works

Each axis starts at 100 and loses points for its findings: critical 30,
high 15, medium 8, low 3. The overall score is the weighted sum of the five
axes.

Structural caps stop a thin brief scoring well on thin evidence:

| Situation | Effect |
|---|---|
| No slot length in the brief | runtime axis capped at 35, overall at 55 |
| A quarter of the songs have no length | runtime axis capped at 45, overall at 62 |
| The set overruns the slot | runtime axis capped at 35, overall at 58 |
| No keys recorded | key axis capped at 30, overall at 55 |
| No energy ratings | energy axis capped at 40, overall at 60 |
| Fewer than three songs | overall capped at 45 |

Bands: 85+ stage ready, 72+ solid set, 56+ needs work, below that rehearsal
required.

---

## The maths behind the advice

- **Key flow.** The circle of fifths gives the distance between two keys.
  A move of one or two semitones is smooth, three or four is workable, five
  to seven is a big move, more than seven is a huge move. Same root in a
  different mode is easy but changes the mood.
- **Vocal strain.** A chorus top usually sits an octave plus a fifth above the
  tonic of the written key: a song in D peaks around A4, in G around D5, in A
  around E5. Above G5 is a strain flag, below F4 is a flag for losing energy
  in a loud room.
- **Capo.** A capo lifts everything one semitone per fret, so capo 2 on a song
  written in G sounds in A and the shapes stay the same. The plan suggests a
  capo only when the fret stays at 4 or below; above that it tells you to
  transpose the charts down instead, and above five semitones it tells you to
  sing it as written.
- **Home key.** The most common key in the set, with ties broken by how
  comfortable that key sits for a typical voice. Override it with
  `Home key:` in the brief.
- **Energy arc.** The target shape opens around 3, builds through 4, peaks at 5
  in the last third and closes strong. A `cooldown` tag drops the slot before
  the encore so the encore lands.

---

## Project layout

    setlistforge/
      music.py      pitch classes, capo arithmetic, vocal ceilings
      brief.py      the brief parser
      planner.py    partitioning, ordering, running time, capo and gear plans
      findings.py   the rules engine
      scoring.py    the scorecard and structural caps
      engine.py     analysis, rehearsal plan, summary
      exporters.py  Markdown, CSV, JSON, iCalendar
      store.py      SQLite: saved setlists and the song library
      api.py        REST routes
      cli.py        command line
      web.py        Flask app factory
      samples.py    the four built-in sample briefs
    static/         the dark vanilla-JS front end
    tests/          50 tests
    samples/        the sample briefs as files

---

## Tests

    python3 -m pytest tests -q

50 tests covering the parser, the key maths, the ordering search, every
structural cap, the exports, the SQLite store and the HTTP API.

---

## Privacy

The app never makes a network request. Briefs, saved setlists and the song
library live in `data/setlistforge.db` on this machine. Set
`SETLISTFORGE_DB` to point it somewhere else.

## Licence

MIT.
