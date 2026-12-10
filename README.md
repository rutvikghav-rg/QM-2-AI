# RouteWise CVRP Planner

An interactive Streamlit decision-support app for the classical single-depot capacitated vehicle routing problem (CVRP). The app accepts standard `.vrp` uploads in memory, builds a feasible plan, displays routes and operational summaries, and supports a separate vehicle-capacity scenario.

## Method

The solver is implemented in `route_solver.py`. It computes the required rounded `EUC_2D` edge distances, constructs routes with a Clarke–Wright savings heuristic, and improves them with first-improvement 2-opt. Search uses a monotonic wall-clock deadline and retains a feasible incumbent. Every result is independently checked for customer coverage, duplicates, depot endpoints, route loads, and total edge distance. It has no routing-solver dependency. Search is deterministic; the reported seed is retained for the required default interface but is not used.

The benchmark defaults are the instance's original capacity, unrestricted homogeneous fleet, total integer edge distance, 30 seconds, and seed 42. Capacity overrides in the app and CLI are separate scenario runs.

## Run locally

On Windows, double-click `run_project.bat`. On first launch it creates a local
Python environment, installs the required packages, and opens the app in your
browser. Keep the terminal window open while using RouteWise. The first launch
needs an internet connection to download packages.

To build a plan, upload one of the included `Instance_1.vrp`, `Instance_2.vrp`,
or `Instance_3.vrp` files in the app.

Use a project-specific virtual environment:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

Upload any compatible `.vrp` file in the app. No supplied instance is bundled into the deployed app.

The same solver and defaults are available without a browser:

```powershell
python route_solver.py path\to\instance.vrp
```

The CLI emits JSON with complete depot-to-depot routes, feasibility, distance, elapsed optimization time, best-solution discovery time, capacity, and seed handling. Set a scenario capacity with `--capacity N`; use `--time-limit N` to choose a limit up to 30 seconds.

## Input support

The parser accepts standard single-depot CVRP `.vrp` text with `TYPE: CVRP`, `EDGE_WEIGHT_TYPE: EUC_2D`, `DIMENSION`, `CAPACITY`, `NODE_COORD_SECTION`, `DEMAND_SECTION`, and one depot in `DEPOT_SECTION`. IDs may be nonconsecutive. The depot demand must be zero, and every customer must fit in the selected vehicle capacity.

## Deploy

Push the source to a public GitHub repository, then create a Streamlit Community Cloud app using `app.py` as the entry point. `requirements.txt` contains the runtime dependencies. Keep `NOTE.md`, the supplied `.vrp` files, `.venv`, secrets, and private logs out of the public repository. `.gitignore` excludes the development record and virtual environment.

The Streamlit page accepts uploaded files directly and does not read local benchmark files. Publishing requires the project group's GitHub and Streamlit Community Cloud access.
