# GSDv2, the GSD dial lab

One known Hamiltonian at a time, many seeds: grow them from the empty graph and from random ones, watch every one of them do it, and count what they turn into. It is a code base of its own beside [Atyzze/GSD](https://github.com/Atyzze/GSD). GSD searches for laws; this explores one. The engines, the law and the probes are GSD's own code, copied unchanged into `gsd/` (`gsd/VENDORED.json` has the commit and the hash of every file).

## Start it

```fish
git clone https://github.com/Atyzze/GSD2
cd GSD2
uv run python run.py
```

It opens http://127.0.0.1:8770 in your browser (`--no-browser` if you do not want that; without a screen, as over ssh, it does nothing). It needs Python 3.12 or newer and a C compiler (`cc`, `gcc` or `clang`); uv fetches numpy and scipy. GSD's engines are built on first use, into `gsd/var/engines/`.

**It starts from nothing.** No results come with it and it looks for none. The first start asks for 100 seeds of Degree 4 at 64, 256, 1,024 and 4,096 nodes, 50 of them from the empty graph and 50 from a random one, and begins to compute; other laws run once you add them; the page fills as they end. Everything it shows was made on this machine, in this folder's `data/`, which git ignores.

Ctrl+C saves the runs under way. At the next start they wait for a press on **Resume all**, and then go on from the same move. To update: Ctrl+C, `git pull`, start again; your runs stay. The lab's build number (`BUILD_NUMBER`) stands beside its name on the page and is kept with every result.

| | |
|---|---|
| `--workers 32` | runs at once (default: one a core; can be changed on the page) |
| `--port 8800` | another port |
| `--host 0.0.0.0 --allow-host mybox` | reach it from another machine, as `http://mybox:8770` |
| `--data ~/other` | keep the runs in another folder |
| `--go` | go on with waiting runs at once, without the press |
| `--no-browser` | do not open the page |
| `--base-path /research` | only where a proxy passes the path of the site on to the lab; see below |

The Rust engine is the only one that needs a step of its own: `tools/build_rust.sh` (needs cargo).

## Who may change it

**Everyone who reaches the page may look; only who signs in can change anything.** A visitor has Compare, the films, the live view, the state of the runs, the race and the studies, and the CSV. The server refuses every change that comes without this start's token, wherever it comes from. You sign in in one of these ways:

- **By the browser that the lab opens at its start.** That one is signed in already, by an address that works once.
- **By the admin link** in `data/admin-link`, a file that only you can read. Every start writes a new one, so the last one ends with the lab.
- **By a passphrase**, if there is a file `.admin-passphrase` with four characters or more on its first line, in this folder or one above it; the nearest counts. It is GSD's file and works as it does there, `GSD_DASHBOARD_ADMIN_PASSPHRASE_FILE` and `#snek=...` too. Press **Sign in** on the page. It outlives a restart. Wrong guesses are judged one a second, from everywhere together; still, on a public site choose a long one, and reach it over HTTPS only.

The browser stays signed in, in all its tabs, until you sign out or the lab is started again.

## On a site, in place of GSD

```fish
uv run python run.py --port 8765 --allow-host example.org
```

Stop GSD first if it has that port. The site's own web server (nginx, Caddy or another) passes requests on to that port, as it did for GSD, and adds the HTTPS. The page works under any path, such as `/research/`, with the slash at the end; if the web server passes that path on instead of taking it away, add `--base-path /research`. If it runs on another machine, add `--host 0.0.0.0`. What many visitors ask for is made once for all of them and sent pressed together, and a visitor's page asks half as often as yours.

## Watching

- **The card and the table.** On Compare stands GSD's card of the chosen law, beside the table of laws by sizes. Above its dashed line is the law. Under it is what its ended runs became: a line for every size that has any, the largest on top, with the share of each shape, the number of runs and a stripe shared out in the shapes' colours. Point at a share to read which shapes are counted in it.
- **The grid of laws.** Degree 4 is its first row, and stays. Every law goes by its hash as the card writes it. Press the hash to open the law on the Custom tab: any change there makes another law, with its own hash, its own row and its own seeds, and the first one stays as it is. Beside each law stand *Seeds* (how many run at each size), *Stop* or *Resume*, and *Delete*, which takes the law, its runs and their films, and asks first when there are any. Deleting degree 4 deletes its runs alone. *Add a law* is under the grid.
- **What an outcome is made of.** At the lowest energy of the degree-4 law every piece is flat and closed, and there are two such surfaces, the torus and the Klein bottle. So an outcome is a list of pieces, and of each the page tells the nodes and "round × long": "torus 158 (6 × 26) + torus 98 (9 × 11)". Round is the shortest way round in steps that brings left back as left, and long is the nodes over it. A Klein bottle also has ways that come back mirrored, which count twice. A way that runs across the squares takes more steps than it is long, so a thick piece can be longer round than it is long. (`lab/pieces.py`; in the CSV: `made_of`, `thin`.)
- **Thin or thick.** An outcome whose largest piece is more than four times as long as it is round is thin, and is drawn thin: in the bars, and as a flat dot. The name of a surface does not say which dimension the probes read, but this does. Of 46 seeds of degree 4 at 256 nodes the 5 thin ones read d_s from 1.00 to 1.06 and 34 others from 1.59 to 2.06; 7 could not be read, 6 of them exactly four times as long as round. "What the probes read" tells both apart.
- **One colour for an outcome.** The page counts and colours outcomes as the card does: a torus is amber, a Klein bottle pink, several closed sheets apart are green whichever they are, another closed sheet is orange, a flat space of three dimensions is lime, and what is no closed sheet is grey. In the table those classes are added up, and each keeps its own name below it. A graph that is not done has a pale colour or is hatched.
- **How far there is to go.** The curve of a run is its energy above the lowest, on a log scale both ways: each faint line is ten times nearer to the lowest energy than the one above it. No log scale reaches the lowest energy itself, so the level line stands a little under the last step, which is one unit of energy in the whole graph, and only a graph that is there touches it. The small curves under *Running now* begin at ten sweeps.
- **Both starts together.** Half of the seeds begin with no links at all, half with a random graph, and Compare shows them side by side: a stripe for each in the table, a bar for each over the seeds, dashed lines for the random ones in *The way down*. *Links a node* shows how the seeds come to the degree the law wants from both sides. "Start" above the table leaves one of them. Each random start draws its own mean degree, evenly between 0 and twice the law's own (0 to 8 links a node at degree 4), so about half of them begin with too few links and half with too many. The same seed draws the same one again, at that size. The page and the CSV (`start_mean_degree`) tell it. Until build 15 every random start had 3.64; the engine race and the studies keep that one, so that their results can still be held against earlier ones.
- **Films.** Every run is filmed from the graph it began with: 24 frames for each tenfold of sweeps (12 above 1,024 nodes), each the exact graph at that moment. Filming changes no move. On the page a film plays to the last graph. There no link changes any more, but the drawing goes on until the shape has relaxed; it rests four seconds and plays again, while it keeps turning. A run that you watch live ends the same way: its last graph stays and relaxes before the film begins. Drag to turn it yourself, scroll to come nearer, press or drag on the line under it to go to a moment.
- **Where nodes sit is only drawing.** Links pull and nodes push, and as the last graph fills in, each node is drawn to its place in it, so the shape opens instead of ending in a tangle. Which links exist at each moment is the run.
- **Run this seed first.** It gets a core at once, takes no turns and gives way to nobody until it ends. It stands on top of *Running now*, in amber, and stays there. The run it displaces is saved and goes on later. While everything is stopped, only seeds put first run. "Live" shows its graph as it is now, about three times a second.
- **The grid on the Run page** says how many seeds of a law there are at each size, from the empty graph and from random ones. Choose the law on top; your own stand there too. Then type a number, or press ▲ and ▼ for ten more or fewer. A higher number asks for more seeds. A lower one drops those that have not ended: first those that have not begun, the highest seeds first. If that is not enough, the page says how many have begun and how much time would be lost, and asks. What has ended stays, so a number never goes below that. Smaller graphs go first, ten seeds of each size at a time.
- **Stop all and Resume all**, under the grid and at the top of the page, hold for every law. Stop all saves every run at its move, and Resume all goes on from there; nothing is lost. "Stop" beside a law does the same for that law. A paused run stays on the Compare page and in the CSV.
- **Running now** shows every run under way, whatever law the grid is on, by the law's hash as the card writes it. Press a box anywhere to open the run. Its colour is the state it is in: amber for one put first, blue for one that takes its turn, green for one at the lowest energy, grey for one that is being saved. The boxes put first come before all others. In each stand the time the run has had in all its slots and in this one. The bar under it fills up in its slot of one minute; a run put first has a striped bar, for it keeps its slot until it ends.
- **Every run as CSV**: the link beside Resume all, with the number of runs and their processor time.
- **Other starts, engines and limits**, at the foot of the Run page, holds what the grid does not: ordered starts, one engine by hand, limits, GSD's own rule for the end, and every request made so far, to pause, resume or drop as a whole. Runs made with an engine by hand are told in the grid but not counted in its numbers.
- **When a waiting seed has its next slot.** Open it: under its name stand how many runs wait before it and when its slot comes, and a bar fills up until then. The time follows from the slots still to be given before it. One that has had fewer turns can get several of them, and a slot counts for as long as runs of that law and size have kept theirs so far, a minute at most. It is an estimate: it moves when you ask for more runs, put one first or change the number of workers.
- **Two rooms.** *At the lowest energy* holds seeds that ended with an energy equal to the lower bound of the law, so no graph can go lower. *Still on their way* holds the rest, with what each looks like so far. A run ends on the move that gets it there. Both show one seed of each type first, then a second of each, as many as fit.

### What a seed "looks like so far"

`lab/leaning.py` takes the squares whose four nodes are right already, glues them along every link that lies in exactly two of them, thinks each remaining hole closed by a disc, and reads the Euler number and the side of what results. As long as a hole is left the shape is called torn.

It says what a graph is now, not what it becomes. In a separate study, none of it in this lab, of 1,000 seeds at degree 4 and N=64, all reached the lowest energy: 804 became a torus, 195 a Klein bottle and 1 two tori. Every film frame of those seeds before the end, counted by what the graph looked like then, against what the seed became:

| Looked like | Frames | Became a torus |
|---|---|---|
| no shape yet | 132,366 | 80.3% |
| sheet or tube | 26,722 | 80.9% |
| one-sided tangle | 18,307 | 78.2% |
| torn Klein bottle | 8,228 | 84.1% |
| torn torus | 2,226 | 85.8% |

None of these looks tells much more than the 80.4% of all seeds does, and a torn Klein bottle still becomes a torus most of the time. Under "Still on their way" the page makes the same count for your own seeds, from their films.

## Optimizations

The fourth tab holds two studies of the degree-4 law; the switch at its top chooses. Press **Start the study**; while it runs, the ordinary runs give way to it. It can be paused, stopped with the lab and gone on with at any time: a trial under way goes on from the same move.

### Temperature by size

A larger graph has more ways to be disordered, so its sheets melt sooner, and it has to be grown colder. The lab couples the two:

**β(N) = 0.9 + 0.55 ln N**, which is 3.19, 3.95, 4.71 and 5.47 at N = 64, 256, 1,024 and 4,096: 0.76 more for every four times the nodes. The law **Degree 4** runs at it.

It goes down the middle of the flat valley in which every seed closes soonest: β 3.0 to 3.6 at N = 64, 3.8 to 4.1 at N = 256. Warmer than the valley sheets soon melt; colder, every step that costs energy takes longer. The valley gets narrower with N. The coupled β lies 7 to 16% above the melting β of each size measured so far (2.74, 3.00, 3.34, 3.53, 4.40 and 4.86 at 64, 100, 144, 256, 1,024 and 4,096 nodes; the last one the least sure).

The study checks this on your machine, at three sizes:

1. **A little warmer or colder**: seeds at 0.88 to 1.25 times the coupled β.
2. **Cooling instead**: the same five profiles at every size, told by that size's coupled β and by the time a sheet takes there. The best of them then meets the coupled β on fresh seeds that had no say in choosing it. Only that decides: the best of many profiles on a few seeds always looks better than it is.
3. The same two steps at N = 1,024, where a seed takes many minutes.
4. **Where a sheet melts** (`lab/melting.py`), at 64 to 4,096 nodes. Not by waiting for it: the free energies of the two states are set against each other. The sheet's is known, 4 below zero a node and about n!/8n ways to name each folding. That of the disordered state is the count of random graphs with four links a node, which is known too, less the area under its mean energy from infinite heat down to that β, which is measured. Where the two are level, the sheet melts. Section 6 of GSD's paper sets the sheet against a wholly random graph, which gives a bound; this sets it against the state that runs really pass through.

### The other terms

1. **Fixed temperatures** at N = 64 and 256: nine, then finer steps around the best.
2. **Square, overlap, anchor and swap share**, each alone up and down; then all together, with the temperature. Every winner is run again on fresh seeds.
3. **Breaking points.** From the law as it is, each term alone is moved up and down until some seed no longer ends as a torus or Klein bottle.
4. **Map.** Temperature against square reward, and against the anchor.

### What the numbers mean

- **Sweeps to the final state** is the mean: all sweeps the seeds of a setting spent, divided by the sheets they made. A seed may use a fixed amount of work, some thirty times what most need. "Every seed" means every seed within that budget.
- **The final state** is the first perfect sheet: every node with four links, every link in exactly two squares, every piece a torus or Klein bottle by GSD's own sheet reader. It is found to the move, and there the trial ends.
- **Only ratios count.** Square, overlap and anchor all doubled is exactly half the temperature, so one of the four numbers is always redundant. Where terms are searched together, the overlap is the unit.
- **The engines** are GSD's, called directly (`lab/trial.py`), with the same moves at the same chances. A cooling is a staircase of 24 short stretches at a fixed temperature. GSD uses its sampler for this law only from β 3.75 up; the lab uses it at any temperature (the older of the two samplers, `babe_draws`, so that a trial begun before build 7 stays the same trial), after `tools/check_draws.py` found the chance of every move the same as in GSD's reference engine. These trials use random numbers of their own, so a seed here is not the run of the same seed on the Compare page.

## Custom Hamiltonian

The fifth tab is GSD's law card and its editor. It opens on the known degree-4 law; "Start from" puts any other law of the grid on it, or degree 3, 5 or 6, and "Open a file" one that GSD or this page saved. Press or drag a part of the card to change it: any of GSD's terms and how each goes with N, where and how moves are tried, and the temperature. **Add it and set its seeds** puts the law in the grid under GSD's own hash of it and opens the Run page with that law chosen, where you set how many seeds run. Under the card stand all laws of the grid.

**The temperature can follow the size of the graph.** Press the thermometer and choose how. β is then the one at 256 nodes, and the page shows the β of every size:

| | β at N nodes | in the law's file, `dynamics.beta_scale` |
|---|---|---|
| + r × ln(N/256) | β + r ln(N/256) | `{"scale": "plus_log_N", "r": 0.55}` |
| × (N/256)^p | β (N/256)^p | `{"scale": "power", "p": 0.14}` |
| × ln N / ln 256, and its inverse | β ln N / ln 256 | `log_N`, `inv_log_N` |
| × 256/N, × √(256/N) | β 256/N | `inv_N`, `inv_sqrt_N` |

The ratio is typed as r or p, or as what four times the nodes do to β. For a law with the energy of Degree 4 the page also says at which β a sheet of each size melts, and warns where the law is warmer than that. "Temperature by size" under Optimizations has a button that puts its coupling on the card.

A coupled law is a law of its own, with its own hash. GSD reads the same file from its pull request 220 on, and the same seed gives the same graph there. Where GSD knows no lowest energy for a law, its runs end by GSD's own rule instead of at the floor.

## The laws

The lab begins with degree 4 alone. The other three stand under "Start from" on the Custom tab, to be added or changed. In a folder of an earlier build they stay where they have runs. The energy of all is `anchor (d-k)^2 - square [ind] + overlap [pairs of squares on a link]`, at beta 4 (but for Degree 4), with GSD's 42.5% add, 42.5% delete, 15% swap.

| Law | k | anchor | square | overlap | Aims at |
|---|---|---|---|---|---|
| Degree 3 | 3 | 5 | 6 | 1 | separate cubes |
| Degree 4 | 4 | 5 | 6 | 1 | tori and Klein bottles, at a beta that follows N |
| Degree 5 | 5 | 5 | 6 | 1 | negatively curved sheets |
| Degree 6 | 6 | 10 | 14 | 1 | flat 3D space |

"Your own setting" on the Run page adds any other law of this family. The page tells how many squares a link likes best under it.

Until build 9 there was a fifth: degree 4 at β 4 for every size, GSD's `a283415b`. At that β a sheet of 1,024 nodes melts, so it has gone from the page. Runs of it that had ended stay in your data and in the CSV; those that still waited are let go of. The Custom Hamiltonian tab can still write it.

## What a run is

1. GSD's `one_shot.run_one_shot`, under study 204's policy for that size (`lab/policies.json`, written by GSD's own `one_shot_policy`), but for one thing: the engines. The lab uses GSD's newest setting for them, `gsd-quiet-phase-5`. Under a law and a temperature its fastest engines cover (squares 6 to overlap 1, β 3.75 or more: degree 3, 4 and 5), a run is made without its refused moves from the first move on: by the Sampler, and by Sheet or Tally where the Sampler would try too often in vain. Other laws (degree 6, and degree 4 at N = 64, whose β is 3.19) begin with a plain engine for 1,000 sweeps and go on with Sheet or Quiet. The Engines page says what each engine is made of, what it is good and bad at, and races them on your machine: every engine from the same empty or random graph, one core each, and the first at the lowest energy wins. A run that a build before 7 left half done goes on from its move with these engines too. The same seed gives another run than under those builds, at the same chances.
2. There is no sweep limit. **A run ends on the very move that reaches the lowest energy any graph can have under its law**, and that graph is the one that is read and named. The lab sees every accepted move, between GSD and its engines (`Floor` in `lab/film.py`), without changing GSD's code. What the shape would do if the run went on is not computed. "By GSD's own rule" on the Run page brings back GSD's way, which rests there a while, and "Set limits" adds a limit in sweeps or seconds. The one ceiling left is the engines' own move counter, 2^52 moves (7e13 sweeps at N=64).
3. GSD's four dimension probes, its sheet reader and its curvature probe read the last graph.

Runs take turns, so that one slow run never blocks the rest: each gets a slot of one minute on a core. When it is over, the run is saved and the next in line takes its place; if no other run is due, it goes straight into its next slot. One that stands at the lowest energy gets three minutes, and the next free core if it had to stop there. A run always goes on from the move it was saved at. Among runs that had as many turns, the first ten seeds of every size go first, the smallest graphs before the larger ones; then the next ten.

These things are the lab's own, not GSD's: when a run ends, the turns, the films, the reading of unfinished graphs, fewer recorded points at large N (they change no move), and `lab/cubes.py`, which counts cubes and names flat 3D space for the degree-6 law. And one choice of engine: a random graph with many links to a node, soon after its start, stays with the plain engine for as long as one move in a hundred or more is still made (`FromTheFirstMove` in `lab/film.py`). Left to GSD's own rule, such a graph of 4,096 nodes went to engines that cannot hold it, and hung at its eighth sweep. Every engine makes each move at the same chance, so this changes how soon a run gets somewhere, not what it can become. The files in `gsd/` are not changed; `lab/runner.py` holds the rest of it.

"Reached the floor" means that the last graph has the lowest energy any graph can have under its law. A few floor graphs, most of them at degree 5, flicker off the floor and straight back for ever; the lab ends such a run once it spent most of a doubling there. At degree 4 every such graph is a closed flat sheet, a torus or a Klein bottle.

## What is in `data/`

Your runs: `lab.sqlite` (results and last graphs), `films/` and `states/` (where unfinished runs were saved). To begin again from nothing, stop the lab and delete this folder.

## Newer GSD builds

```fish
python3 tools/vendor_gsd.py ~/path/to/GSD          # copy the engines, the probes and the law card anew
python3 tools/vendor_gsd.py --card ~/path/to/GSD   # the law card alone
python3 tools/check_vendored.py                    # are gsd/ and web/card/ still what was copied?
uv run python tools/check_custom.py                # are custom laws GSD's own, and run at the temperature of their size?
uv run python tools/check_draws.py                 # are the engines under the Optimizations page exact?
uv run python tools/check_slots.py                 # does every run get its slots of one minute, in turn? (made-up runs on a made-up clock)
uv run python tools/check_line.py                  # does a waiting run get its slot when the page says it will? (the same)
uv run python tools/check_run_page.py              # do runs put first stay on top, and is the time told of a run all it has had? (the same)
uv run python tools/check_door.py                  # can a visitor change anything, or learn what lets one in? (over HTTP)
uv run python tools/check_laws.py                  # are laws added, changed and deleted each by itself, and are the pieces of a graph measured right?
uv run python tools/check_outcomes.py              # do the page and the card call and colour an outcome alike?
uv run python tools/check_seeds.py                 # does the grid give the seeds it is set to, and does every random start draw its own links? (made-up runs again)
uv run python tools/check_bulk.py                  # are runs paused, resumed and dropped in bulk, and does that hold? (the same)
uv run python tools/check_runs.py                  # does a run on the Compare page, its film and its end hold, change by change? (some five minutes)
```

## Files

- `lab/laws.py` holds the laws, those of the dial and any other, and how a temperature follows N.
- `lab/door.py` says who may change the lab, with `web/door.js` on the page; `lab/shared.py` keeps the answers that many ask for.
- `web/laws.js` is what stands beside every law; `lab/pieces.py` measures what an ended graph is made of.
- `web/seeds.js` is the grid of the Run page; `Lab.seeds` and `Lab.line` in `lab/server.py` do what it asks. `start_degree` in `lab/laws.py` draws the links of a random start.
- `web/custom.js` is the Custom Hamiltonian tab. The card itself, `web/card/`, is GSD's own, copied unchanged (`web/card/FROM_GSD.json` has the commit).
- `lab/study.py` plans the study and reckons its answers, `lab/trial.py` makes one trial of it, `lab/melting.py` measures where a sheet melts.
- `run.py` starts the server (standard library only), `web/` is the page.
- `lab/film.py` is the camera, `lab/leaning.py` reads unfinished graphs, `lab/watching.py` serves films, live view and the seed that goes first, `lab/line.py` reckons when a waiting run has its next slot.
- `lab/runner.py` makes one run through GSD, `lab/worker.py` is a process that makes them, `lab/bench.py` races the engines to the lowest energy, `lab/store.py` keeps the results.
- `gsd/` is GSD's own code, under GSD's licence (`gsd/LICENSE`), as is `web/card/`. The page's font, Barlow Semi Condensed, is under the Open Font License (`web/fonts/OFL.txt`).
