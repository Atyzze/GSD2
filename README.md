# GSD dial lab

One known Hamiltonian at a time, many seeds: grow them from the empty graph, watch every one of them do it, and count what they turn into. It is a code base of its own beside [Atyzze/GSD](https://github.com/Atyzze/GSD). GSD searches for laws; this explores one. The engines, the law and the probes are GSD's own code, copied unchanged into `gsd/` (`gsd/VENDORED.json` has the commit and the hash of every file).

## Start it

```fish
git clone https://github.com/Atyzze/GSD2
cd GSD2
uv run python run.py
```

Then open http://127.0.0.1:8770. It needs Python 3.12 or newer and a C compiler (`cc`, `gcc` or `clang`); uv fetches numpy and scipy. GSD's engines are built on first use, into `gsd/var/engines/`.

**It starts from nothing.** No results come with it and it looks for none. The first start asks for 100 seeds of each law at 64, 256, 1,024 and 4,096 nodes and begins to compute; the page fills as they end. (The control only at 64 and 256: at its β of 4 a sheet of 1,024 nodes melts. "Degree 4, colder with size" takes its place there.) Everything it shows was made on this machine, in this folder's `data/`, which git ignores.

Ctrl+C saves the runs under way. At the next start they wait for a press on **Go on**, and then go on from the same move. To update: Ctrl+C, `git pull`, start again; your runs stay. The lab's build number (`BUILD_NUMBER`) stands beside its name on the page and is kept with every result.

| | |
|---|---|
| `--workers 32` | runs at once (default: one a core; can be changed on the page) |
| `--port 8800` | another port |
| `--host 0.0.0.0 --allow-host mybox` | reach it from another machine, as `http://mybox:8770` |
| `--data ~/other` | keep the runs in another folder |
| `--go` | go on with waiting runs at once, without the press |

The Rust engine is the only one that needs a step of its own: `tools/build_rust.sh` (needs cargo).

## Watching

- **Films.** Every run is filmed from the empty graph on: 24 frames for each tenfold of sweeps (12 above 1,024 nodes), each the exact graph at that moment. Filming changes no move. On the page a film plays, rests four seconds and plays again, while the shape keeps turning. Drag to turn it yourself, scroll to come nearer, press or drag on the line under it to go to a moment.
- **Where nodes sit is only drawing.** Links pull and nodes push, and as the last graph fills in, each node is drawn to its place in it, so the shape opens instead of ending in a tangle. Which links exist at each moment is the run.
- **Run this seed first.** It gets a core at once, takes no turns and gives way to nobody until it ends. The run it displaces is saved and goes on later. While the queue is paused, only seeds put first run. "Live" shows its graph as it is now, about three times a second.
- **Two rooms.** *At the lowest energy* holds seeds that ended with an energy equal to the lower bound of the law, so no graph can go lower. *Still on their way* holds the rest, with what each looks like so far. A run ends once it has rested at the lowest energy, so a finished shape can stand there for a moment longer; the page says so where it does, and such a run goes before the others that wait. Both show one seed of each type first, then a second of each, as many as fit.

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

The fourth tab holds two studies; the switch at its top chooses. The first, **Temperature and terms**, asks one question about the degree-4 law: which setting makes its final state soonest, and how far can each term be moved before no torus or Klein bottle forms any more? N = 64 and 256, from the empty and a random start, always target degree 4. Press **Start the study**; while it runs, the ordinary runs give way to it. It can be paused, stopped with the lab and gone on with at any time.

1. **Temperature.** Nine fixed temperatures, then finer steps around the best. Then cooling profiles: from hot to cold once, or again and again. The best of each meet on fresh seeds that had no say in choosing them.
2. **The other terms.** Square, overlap, anchor and swap share, each alone up and down; then all together, with the temperature; then one setting for both sizes. Every winner is run again on fresh seeds.
3. **Breaking points.** From the law as it is, each term alone is moved up and down until some seed no longer ends as a lasting torus or Klein bottle.
4. **Map.** Temperature against square reward, and against the anchor.

### Temperature by size

The second half of the tab asks how cold a larger graph has to be. A larger graph has more ways to be disordered, so its sheets melt sooner, and warmer than its melting point no run can end on a sheet, however long it is.

1. **Where a sheet melts** (`lab/melting.py`), at 64 to 4,096 nodes. Not by waiting for it: the free energies of the two states are set against each other. The sheet's is known, 4 below zero a node and about n!/8n ways to name each folding. That of the disordered state is the count of random graphs with four links a node, which is known too, less the area under its mean energy from infinite heat down to that β, which is measured. Where the two are level, the sheet melts. This takes section 6 of GSD's paper a step further: there the sheet is set against a wholly random graph, which gives a bound; here against the state that runs really pass through.
2. **How soon a sheet forms** at 1 to 1.65 times the melting β, at 64 to 256 nodes. From there the page reckons ahead to 1,024 and 4,096, and says that it does.

The law **Degree 4, colder with size** is the control's energy at β = 1.15 (3.535 + 0.516 ln(N/256)): 3.24, 4.07, 4.89 and 5.71 at the four sizes. The line runs through first measurements with this method at six sizes, each within 0.15 of it; the study measures them again on your machine. The large sizes are the least sure: near their melting point the disordered state begins to order and is slow to settle.

### What the numbers of the first half mean

- **Sweeps to the final state** is the mean: all sweeps the seeds of a setting spent, divided by the sheets they made. A seed may use 3e8 sweeps at N = 64 and 2e10 at N = 256, some thirty times what the law as it is needs, and a fixed amount of work. "Every seed" means every seed within that budget.
- **The final state** is the first perfect sheet: every node with four links, every link in exactly two squares, every piece a torus or Klein bottle by GSD's own sheet reader. It is found to the move. A setting only counts where the sheet then stands at least 90% of the time.
- **Only ratios count.** Square, overlap and anchor all doubled is exactly half the temperature, so one of the four numbers is always redundant. Where terms are searched together, the overlap is the unit.
- **The engines** are GSD's, called directly (`lab/trial.py`), with the same moves at the same chances. A cooling is a staircase of 24 short stretches at a fixed temperature. GSD uses its fastest engine for this law only from β 3.75 up; the lab uses it at any temperature, after `tools/check_draws.py` found the chance of every move the same as in GSD's reference engine. These trials use random numbers of their own, so a seed here is not the run of the same seed on the Compare page.

## Custom Hamiltonian

The fifth tab is GSD's law card and its editor. It opens on the known degree-4 law; "Start from" puts any other law of the lab on it, and "Open a file" one that GSD or this page saved. Press or drag a part of the card to change it: any of GSD's terms and how each goes with N, where and how moves are tried, and the temperature. **Keep it and run** keeps the law under GSD's own hash of it and starts its seeds, which stand on the Compare page beside the others.

**The temperature can follow the size of the graph.** Press the thermometer and choose how. β is then the one at 256 nodes, and the page shows the β of every size:

| | β at N nodes | in the law's file, `dynamics.beta_scale` |
|---|---|---|
| + r × ln(N/256) | β + r ln(N/256) | `{"scale": "plus_log_N", "r": 0.593}` |
| × (N/256)^p | β (N/256)^p | `{"scale": "power", "p": 0.14}` |
| × ln N / ln 256, and its inverse | β ln N / ln 256 | `log_N`, `inv_log_N` |
| × 256/N, × √(256/N) | β 256/N | `inv_N`, `inv_sqrt_N` |

The ratio is typed as r or p, or as what four times the nodes do to β. For a law with the control's energy the page also says at which β a sheet of each size melts, and warns where the law is warmer than that. "Temperature by size" under Optimizations has a button that puts the line it measured on the card.

A coupled law is a law of its own, with its own hash. GSD reads the same file from its pull request 220 on, and the same seed gives the same graph there. Where GSD knows no lowest energy for a law, its runs end by GSD's own rule instead of at the floor.

## The laws

These five come with the lab.


The energy of all is `anchor (d-k)^2 - square [ind] + overlap [pairs of squares on a link]`, at beta 4 (but for the third row), with GSD's 42.5% add, 42.5% delete, 15% swap.

| Law | k | anchor | square | overlap | Aims at |
|---|---|---|---|---|---|
| Degree 3 | 3 | 5 | 6 | 1 | separate cubes |
| Degree 4, the control | 4 | 5 | 6 | 1 | tori and Klein bottles (your `a283415b`) |
| Degree 4, colder with size | 4 | 5 | 6 | 1 | the same, at a beta that follows N |
| Degree 5 | 5 | 5 | 6 | 1 | negatively curved sheets |
| Degree 6 | 6 | 10 | 14 | 1 | flat 3D space |

"Your own setting" on the Run page adds any other law of this family. The page tells how many squares a link likes best under it.

## What a run is

1. GSD's `one_shot.run_one_shot`, under study 204's policy for that size (`lab/policies.json`, written by GSD's own `one_shot_policy`), with its quiet phase `gsd-quiet-phase-3`: a plain engine for the first 1,000 sweeps, then the engine without refused moves that fits.
2. There is no sweep limit. A run goes on until it rests on the floor, the lowest energy any graph can have under its law. This also carries it past the place where GSD's own rule stops, a long level stretch of energy above the floor. "By GSD's own rule" on the Run page brings that rule back, and "Set limits" adds a limit in sweeps or seconds. The one ceiling left is the engines' own move counter, 2^52 moves (7e13 sweeps at N=64).
3. GSD's four dimension probes, its sheet reader and its curvature probe read the last graph.

Runs take turns, so that one slow run never blocks the rest: half a minute each, then a minute, then two, and so on. One that stands at the lowest energy gets three times as long, and the next free core if it had to stop there. A run always goes on from the move it was saved at. Among runs that had as many turns, the ones you asked for last go first.

These things are the lab's own, not GSD's: when a run ends, the turns, the films, the reading of unfinished graphs, fewer recorded points at large N (they change no move), and `lab/cubes.py`, which counts cubes and names flat 3D space for the degree-6 law. The files in `gsd/` are not changed; `lab/runner.py` holds all of it.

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
```

## Files

- `lab/laws.py` holds the laws, those of the dial and any other, and how a temperature follows N.
- `web/custom.js` is the Custom Hamiltonian tab. The card itself, `web/card/`, is GSD's own, copied unchanged (`web/card/FROM_GSD.json` has the commit).
- `lab/study.py` plans the study and reckons its answers, `lab/trial.py` makes one trial of it, `lab/melting.py` measures where a sheet melts.
- `run.py` starts the server (standard library only), `web/` is the page.
- `lab/film.py` is the camera, `lab/leaning.py` reads unfinished graphs, `lab/watching.py` serves films, live view and the seed that goes first.
- `lab/runner.py` makes one run through GSD, `lab/worker.py` is a process that makes them, `lab/bench.py` races the engines, `lab/store.py` keeps the results.
- `gsd/` is GSD's own code, under GSD's licence (`gsd/LICENSE`), as is `web/card/`. The page's font, Barlow Semi Condensed, is under the Open Font License (`web/fonts/OFL.txt`).
