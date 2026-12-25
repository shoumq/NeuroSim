# NeuroSim

NeuroSim models traffic-signal control. Open [NeuroSim.alp](anylogic/NeuroSim.alp) in AnyLogic 8.9.11 PLE and run **Simulation** to simulate the city locally. The project contains the complete traffic model, presentation and CSV output. See the [AnyLogic guide](anylogic/README.md) for parameters and verification.

The web research platform runs separately. Its Vue dashboard displays a live city, the Go API coordinates experiments, and the Python worker runs the reference model and trains PyTorch policies through Stable-Baselines3.

## Launch the web platform

From the repository root, run the following command with Docker Compose.

```sh
docker compose up -d --build
```

Open [the dashboard](http://127.0.0.1:8765). The first build downloads the CPU version of PyTorch. The default scenario starts a 2 × 2 grid with an adaptive controller. Click a junction to inspect its signal request and approach queues. Use **Configure scenario** to change demand, grid dimensions, episode length, seed, or per-junction policies.

| Task | Dashboard workflow |
|---|---|
| Observe a controller | Choose a signal controller, change speed, inject an incident, pause or reset. |
| Train a model | Open **AI training**, select PPO or DQN, enter a step budget divisible by 32, and start. Monitor returns, losses and checkpoints. Cancellation retains previously published checkpoints. |
| Evaluate models | Open **Comparison**, select baselines and compatible checkpoints, and supply distinct odd evaluation seeds. Select a metric to inspect its graph and confidence interval. |
| Reproduce a run | Open **Experiment history**. Download seed-level CSV, repeat the saved evaluation, or open one controller and seed as a paused simulation. |
| Use local agents | Configure local junction policies and optional neighbor exchange, then choose **Local agents** in the simulation or comparison. |

Run `docker compose stop` to stop the platform. PostgreSQL records and model files live in the named `database` and `checkpoints` volumes. Live sessions expire after an hour without inspection and are cleared on worker restart. The API reconciles active jobs when it restarts. A worker restart during a job marks the interrupted run failed when the API reconnects.

## Architecture

| Component | Responsibilities |
|---|---|
| `anylogic/NeuroSim.alp` | AnyLogic experiment, one-second event, vehicles, routing, signals, incidents, local controllers, animation and metrics. |
| `api/` | Go REST API, worker dispatch, PostgreSQL run records, progress reconciliation, WebSocket delivery, CSV export, static frontend hosting. |
| `worker/engine.py` | Seeded demand and incident generation, event timestamps, synchronous one-second transitions, lane capacity, signals and metrics. |
| `worker/environment.py`, `multi.py` | Gymnasium observations and actions, fixed/adaptive baselines and decentralized policies. |
| `worker/learning.py`, `optimizer.py` | Isolated CPU training process, callbacks, cancellation and versioned checkpoints. Process isolation keeps SB3's global random generators separate from concurrent inference. |
| `worker/service.py`, `evaluation.py` | Independent live sessions, simulation clock, bounded job concurrency, evaluation across common traffic seeds and Student t intervals. |
| `web/` | Vue 3, TypeScript, Pinia, Tailwind, Canvas network renderer, ECharts metrics, browser integration test. |

The browser uses one origin for REST and WebSocket traffic. Go dispatches jobs to the internal Python service and records configurations, status, results and checkpoint references in PostgreSQL. The worker publishes a model manifest after saving the weights. Inference verifies the artifact SHA-256 and grid dimensions. One optimizer and up to two total research jobs can run concurrently.

## Configuration

| Setting | Default | Scope |
|---|---|---|
| `PORT` | `8765` | Compose loopback port for the dashboard and API |
| `POSTGRES_PASSWORD` | `neurosim-local` | Local database password. Use URL-safe characters in the Compose connection string. |
| `DATABASE_URL` | Set by Compose | Go PostgreSQL connection string |
| `WORKER_URL` | `http://worker:8000` in Compose | Internal worker origin |
| `LISTEN_ADDR` | `:8080` | Go listener |
| `WEB_DIR` | `/web` in Compose | Built dashboard |
| `MODEL_DIR` | `/models` in Compose | Checkpoints and manifests |

This deployment targets one trusted local research workspace. The API binds to loopback through Compose and has no user accounts. The worker and database are internal services.

## Reproduce the research workflow

With the stack running, generate a new benchmark and its plot. The runner trains both models, saves initial and final checkpoints, evaluates all controllers, repeats the evaluation, checks exact equality, and verifies the CSV row count. It runs on CPU. Each run creates new IDs and additively records experiments and models in the research workspace.

```sh
docker compose run --rm --no-deps -v "./docs/reproduction:/out" worker python benchmark.py --output /out
```

The default budget is 32,768 simulation steps per algorithm. Pass `--steps 4096` for a shorter run. The [recorded experiment](docs/benchmark/experiment.json) includes model hashes, grid configuration, seeds, summary statistics and replay IDs. [Per-seed observations](docs/benchmark/per-seed.csv) support paired analyses. The [comparison figure](docs/benchmark/comparison.png) shows all six performance measures.

## Validation

```sh
docker compose exec -T worker python -m unittest discover -v
cd api
go test ./...
```

The multi-stage Compose build also runs the Go tests, Vue type checker and Vite production build. To exercise the deployed browser UI with a locally installed Chrome, run the following from `web/`. Set `CHROME_BIN` for a custom Chromium executable or `NEUROSIM_URL` for a different origin.

```sh
npm ci
node test-ui.mjs
```

The browser test creates an evaluation in the running database. It checks live clock updates, pause/reset, speed, incidents, scenario configuration, research pages, CSV availability and replay. The end-to-end benchmark exercises real optimization, checkpoint loading, PostgreSQL persistence, exports and independent evaluation through HTTP.

See the [model specification](docs/model.md) for scientific assumptions and the [HTTP and WebSocket contract](docs/api.md) for programmatic access.

