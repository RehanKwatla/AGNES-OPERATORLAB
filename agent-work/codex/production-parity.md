# Production parity

The production column distinguishes recorded deployment evidence from live observations. Defaults are repository defaults and can be overridden by deployment environment settings.

| Component | Development | Production | Difference | Risk |
| --- | --- | --- | --- | --- |
| Backend commit | `4821878` | Render deployment record `c3eb82b` succeeded | Diverged history | High |
| Frontend commit | `4821878` | Vercel SHA unknown | Proxy responds; exact bundle provenance unverified | High |
| Sandbox config | `sandbox_os_isolation`, default auto, blueprint required | Main has no setting; live health lacks sandbox fields | Runtime policy unknown | High |
| Bubblewrap | Dockerfile installs bwrap; sandbox implements namespaces | Main Dockerfile does not install it | Target namespace permissions unverified; proposal probes runtime | High |
| Generation parameters | Chat default max_tokens 4096 | Main chat default 1024 | Batch request schema can independently specify 4096 | Medium |
| Timeout configuration | Default 60 seconds | Main default 30 seconds | Actual environment override unknown | Medium |
| FIR implementation | Corrected NumPy same-mode alignment and max-length output | Older baseline implementation in main | Different edge-case behavior | High |
| API schemas | 35 paths; candidate batch endpoints | Live 35 paths, matching schema property and required-field sets | Behavior and defaults require runtime validation | Medium |
| Database migrations | 0001_initial → 0002_candidate_batches | Identical migration tree on main | No revision change | Low |

## Evidence boundaries

The GitHub Render deployment record identifies the recorded deployment ref. Direct health and same-origin health returned HTTP 200. The live OpenAPI document exposes the batch generation, batch detail, intelligence and candidate detail routes. An unauthenticated request to a batch detail route returned HTTP 401. Authenticated generation and execution were not exercised in production.

The Render dashboard configuration and Vercel production branch settings were not inspected directly. Main is supported by Render deployment history. Vercel's exact deployed commit is unknown. Environment key names were compared in source, without reading or publishing secret values. `SANDBOX_OS_ISOLATION`, `AGNES_TIMEOUT_SECONDS` and related overrides must be confirmed in the service settings.
