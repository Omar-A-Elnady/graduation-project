# PROJECT MASTER BLUEPRINT
## Offline Location Tracking & Navigation Platform
### AI Office Multi-Agent Development Edition

> **Document Status:** Master Technical & Execution Reference (Pre-Implementation Baseline)  
> **Scope Rule:** Planning, architecture, contracts, and multi-agent task coordination only. Zero application code, zero hardware/firmware design, zero INS/CV algorithms.

---

## 1. Executive Summary

This blueprint defines the architecture, technology stack, data contracts, offline operational model, and multi-agent execution plan for the **Offline Location Tracking & Navigation Platform**.

The platform is an **offline-first, device-agnostic, provider-agnostic web application** that ingests geographic coordinates and dynamic telemetry from external positioning systems, renders tracked entities on offline 2D maps, records and replays historical movement sessions, and provides modular navigation capabilities.

Our first hardware integration target is an external **Raspberry Pi + Microcontroller + INS + Computer Vision (Visual Localization)** unit communicating via a local ground receiver/gateway. However, **the core platform never assumes a drone, never embeds INS/CV logic, and never hardcodes a single hardware protocol or sensor suite**. Instead, the Raspberry Pi system connects through a replaceable `PositionProvider` adapter—allowing drones, vehicles, robots, personnel, or simple GPS trackers to coexist seamlessly.

To maximize **modularity, maintainability, and parallel AI-assisted development**, the system uses:
- **Backend:** Python 3.11+ **Modular Monolith** built on **FastAPI**, **Pydantic v2**, and **SQLite (WAL mode)** via **SQLAlchemy Async**, enforcing Clean Architecture boundaries and an internal `EventBus`.
- **Frontend:** **Feature-First React 19 + TypeScript 5 + Vite 6** application using **MapLibre GL JS**, **PMTiles**, **Zustand**, **TanStack Query**, and **PWA** app-shell caching.
- **Workflow:** Contract-first schemas frozen in Phase 2 so Frontend, Backend, UI/UX, and QA/Review agents execute in parallel without merge collisions.

---

## 2. Project Vision and Scope

### 2.1 Vision
Deliver a portable, zero-internet-dependency tracking and navigation platform capable of running on a laptop, mini PC, or dedicated ground station over localhost or a local field network—while keeping every subsystem cleanly replaceable as sensors, maps, databases, and routing engines evolve.

### 2.2 Scope Separation: MVP vs. Post-MVP

| Capability Area | MVP Scope (Phases 1–10) | Post-MVP / Future Scope |
|---|---|---|
| **Entity Support** | Generic `TrackedEntity` & `EntityProfile` (`drone`, `vehicle`, `robot`, `person`, `generic`) | Multi-entity fleet grouping, geofencing, formation/swarm views |
| **Position Ingestion** | `IPositionProvider` port, `SimulatedPositionProvider` (MVP), `RPiGatewayProvider` (Phase 9) | Concurrent multi-provider fusion, NMEA GNSS, LoRaWAN, ROS2 bridge |
| **Telemetry** | Dynamic capability-driven schema (`lat/lon`, `heading`, `speed`, `altitude`, `battery`, `signal`, custom fields) | Advanced sensor analytics, threshold alert rules engine, live telemetry charts |
| **Maps** | 2D offline maps via MapLibre GL JS + `.pmtiles` / `.mbtiles`, limited test region import & management | 3D terrain/DEM, 3D building extrusions, altitude-aware 3D trajectories, GeoPackage layers |
| **History & Replay** | Session recording, list/details, deterministic replay (`1x–10x`), **GPX** & **GeoJSON** export | Multi-entity synchronized replay, KML/CSV export, session comparison |
| **Navigation** | Independent module: `NavigationProfile`, `IRouteProvider`, destination/waypoints, `DirectLineRouteProvider` | Local OSRM / Valhalla road & pedestrian routing, obstacle-aware robotics routing, 3D waypoints |
| **Device Control** | **Excluded** (read-only tracking & navigation) | Optional isolated command-and-control plugins per device type |
| **Hardware / Algorithms** | **Explicitly Out of Scope** (no PCB, firmware, INS, or Computer Vision design) | Handled externally by positioning hardware teams |

---

## 3. Functional Requirements

| ID | Domain | Requirement Description | Target |
|---|---|---|---|
| **FR-01** | Position Ingestion | Receive standardized `LocationUpdate` payloads via replaceable `PositionProvider` adapters. | MVP |
| **FR-02** | Entity Management | Create, configure, and assign `EntityProfile` and `PositionSource` to any `TrackedEntity`. | MVP |
| **FR-03** | Live Tracking | Render real-time position, movement trail, heading vector (when available), last known position, and stale status. | MVP |
| **FR-04** | Dynamic Telemetry | Adaptively display only the telemetry fields declared by each entity/provider without fabricating missing values. | MVP |
| **FR-05** | Connection Health | Track and display connection status across Browser↔Backend, Backend↔Gateway, and Gateway↔PositionSource. | MVP |
| **FR-06** | Offline Maps | Import, store, list, and render offline 2D map packages for a bounded test region with OSM attribution. | MVP |
| **FR-07** | Session History | Start/stop `TrackingSession`s, persist position history, browse past sessions, and inspect summary stats. | MVP |
| **FR-08** | Session Replay | Replay recorded trajectories on the map with Play/Pause, speed control, timeline scrubbing, and synced telemetry. | MVP |
| **FR-09** | Data Export | Export any recorded `TrackingSession` as standard **GPX 1.1** or **GeoJSON** files. | MVP |
| **FR-10** | Navigation (Phase 8) | Select destination/waypoints, choose a `NavigationProfile`, compute direct-line distance/bearing/ETA, and render route. | MVP Phase 8 |
| **FR-11** | Advanced Routing | Plug in road/pedestrian/robotic routing engines via `IRouteProvider` without UI or core changes. | Post-MVP |
| **FR-12** | Multi-Entity Fleet | Track multiple active entities simultaneously with layer filtering and per-entity focus. | Post-MVP |

---

## 4. Non-Functional Requirements

| ID | Quality Attribute | Measurable Target / Architectural Constraint |
|---|---|---|
| **NFR-01** | **Offline Autonomy** | 100% of MVP features operate with zero internet access and zero external CDN requests at runtime. |
| **NFR-02** | **Modularity & Isolation** | Changing a provider, map library, DB engine, or export format must leave unrelated modules unmodified (Section 24). |
| **NFR-03** | **Ingestion Throughput** | Sustain ≥ 10 Hz updates per active entity with < 150 ms end-to-end backend-to-browser WebSocket latency on LAN. |
| **NFR-04** | **Data Integrity** | Deduplicate repeated packets, preserve out-of-order history safely, and survive abrupt backend restarts via SQLite WAL. |
| **NFR-05** | **Cross-Platform Portability** | Run identically on Linux, Windows, and macOS (laptop, mini PC, or ground station) using Python 3.11+ and modern browsers. |
| **NFR-06** | **Responsive Usability** | Fully usable on desktop ground stations (≥1280px) and mobile/tablet field browsers (360px–768px). |
| **NFR-07** | **Verifiability** | Every module exposes testable interfaces; automated unit, contract, and integration tests guard boundaries. |

---

## 5. Device-Agnostic Architecture

To ensure the platform never couples to drones or to the initial Raspberry Pi visual-INS stack, the entire system is modeled around ten core domain abstractions:

| Concept | Definition | Device-Agnostic Guarantee |
|---|---|---|
| **`PositionSource`** | Registered physical or virtual origin of coordinates (RPi unit, GPS receiver, Simulator). | Knows transport metadata; core tracking ignores how coordinates were computed. |
| **`PositionProvider`** | Software adapter (`IPositionProvider`) converting raw source frames into `LocationUpdate`. | Isolates hardware/receiver protocols outside the core domain. |
| **`TrackedEntity`** | Logical moving subject being monitored (`drone`, `vehicle`, `robot`, `person`, `asset`). | Never assumes wings, wheels, roads, or altitude. |
| **`EntityProfile`** | Reusable capability template specifying entity type, icon key, and supported telemetry fields. | Drives UI rendering dynamically instead of per-device hardcoded views. |
| **`LocationUpdate`** | Versioned, standardized geographic state envelope with required position + optional kinematics/telemetry. | Missing fields stay `null`; core never fabricates altitude, heading, or speed. |
| **`TelemetryData`** | Key-value metric map paired with `TelemetryCapability` descriptors (unit, type, widget hint). | Arbitrary future sensors work without altering DB tables or map code. |
| **`TrackingSession`** | Time-bounded recording linking a `TrackedEntity` to ordered `PositionRecord`s. | Works identically for a flight, drive, walk, or robot test run. |
| **`NavigationProfile`** | Movement rule set (`aerial_direct`, `road_vehicle`, `pedestrian`, `ground_robot`). | Prevents assuming all entities follow roads or move at fixed speeds. |
| **`RouteProvider`** | Replaceable strategy (`IRouteProvider`) computing routes under a `NavigationProfile`. | Allows swapping direct-line math for OSRM/Valhalla/custom planners. |
| **`MapProvider`** | Replaceable offline tile source (`IMapPackageProvider`) for PMTiles/MBTiles. | Decouples tile storage format from MapLibre rendering and tracking. |

---

## 6. Clean and Modular Architecture

### 6.1 Architectural Style Selection
We adopt a **Feature-First Modular Monolith** combined with **Clean Architecture (Ports & Adapters)**, **SOLID principles**, **Repository Pattern**, and **Dependency Injection**—and explicitly avoid premature microservices or overengineered Domain-Driven Design ceremony (no separate event-sourcing stores, no message brokers required for MVP).

**Why this fits:** A single Python process + single React SPA deploys effortlessly onto a field laptop or mini PC, while strict internal module boundaries give us full replaceability and parallel AI-agent development.

```mermaid
flowchart TB
    subgraph FE["Frontend (Feature-First React + TS)"]
        FE_Pages["Screens & Feature Views"]
        FE_Stores["Zustand (Live) & TanStack Query (REST)"]
        FE_Adapters["IMapAdapter (MapLibre) / WS & API Clients"]
        FE_Contracts["Frozen TypeScript Contracts"]
    end

    subgraph BE["Backend (FastAPI Modular Monolith)"]
        BE_API["API Layer (REST Routers + WS Broadcaster)"]
        BE_Core["Feature Services (Tracking, Entities, Telemetry, Sessions, Maps, Navigation)"]
        BE_Ports["Domain Models & Ports (IPositionProvider, IRouteProvider, IRepos, ISessionExporter)"]
        BE_Bus["In-Process Async EventBus"]
        BE_Infra["Infrastructure Adapters (SQLite WAL Repos, Sim/RPi Providers, PMTiles Reader, DirectRoute)"]
    end

    FE_Pages --> FE_Stores --> FE_Adapters --> FE_Contracts
    FE_Contracts <-->|JSON / REST + WebSocket| BE_API
    BE_API --> BE_Core
    BE_Core --> BE_Ports
    BE_Core <--> BE_Bus
    BE_Infra -.->|implements| BE_Ports
```

### 6.2 Strict Dependency & Anti-Coupling Rules
1. **Inward Dependencies Only**: `API` → `Feature Services` → `Domain Models & Ports`. `Infrastructure Adapters` implement `Domain Ports` and are wired only in `app/main.py` (Composition Root).
2. **Zero Cross-Module Internal Imports**: Module `A` may never import `models.py` or `repository.py` from Module `B`. Modules interact exclusively via public service interfaces or `EventBus` domain events.
3. **No Circular Dependencies**: Enforced by layered imports and CI lint checks.
4. **No Business Logic in UI**: React renders state and dispatches user intent; deduplication, stale timeouts, session math, and exports live in the backend.

### 6.3 Module Boundary Specification Matrix (Per Section 6.4)

| Module | Responsibility | Public Interfaces / Ports | Dependencies | Data Ownership | Emitted / Consumed Events | Testing Boundary |
|---|---|---|---|---|---|---|
| **`providers`** | Connect external sources, normalize raw payloads, emit updates & link health | `IPositionProvider`, `ProviderRegistry` | `core.events`, `contracts` | `position_sources` | Emits `RawLocationReceived`, `ProviderStatusChanged` | Mock transport stream → assert valid `LocationUpdate` |
| **`entities`** | Manage `TrackedEntity` & `EntityProfile` metadata | `EntityService`, `IEntityRepository` | `persistence` (port), `telemetry` | `tracked_entities`, `entity_profiles` | Emits `EntityUpdated` | In-memory/SQLite repo CRUD tests |
| **`telemetry`** | Capability registry & metric metadata validation | `TelemetryRegistry`, `TelemetryCapability` | `contracts` | Capability definitions | None (stateless validation + profile schema) | Capability schema & missing-field safety tests |
| **`tracking`** | Ingestion pipeline, dedup, out-of-order guard, latest state, stale watchdog | `TrackingService`, `ILatestPositionRepository` | `entities` (port), `core.events` | `latest_positions` | Consumes `RawLocationReceived`; Emits `PositionUpdated`, `EntityStale` | Pure ingestion state-machine tests + async watchdog tests |
| **`sessions`** | Record active sessions, store trajectory points, serve replay data, export files | `SessionService`, `ISessionRepository`, `ISessionExporter` | `core.events`, `gpxpy` | `tracking_sessions`, `position_records`, `telemetry_records` | Consumes `PositionUpdated`; Emits `SessionStateChanged` | Exporter output validation (GPX/GeoJSON) & query pagination tests |
| **`maps`** | Import/validate offline `.pmtiles`/`.mbtiles`, serve byte-range tiles | `MapService`, `IMapPackageRepository`, `ITileReader` | `persistence` (port) | `map_packages`, `data/maps/*` | Emits `MapPackageChanged` | HTTP `206` range-request & invalid-file rejection tests |
| **`navigation`** | Manage `NavigationProfile`, compute routes & waypoints via strategies | `NavigationService`, `IRouteProvider` | `persistence` (port) | `navigation_profiles`, `routes`, `waypoints` | None | Geodesic math unit tests & `IRouteProvider` contract tests |
| **`api`** | HTTP/WS transport, auth/API-key checks, DTO serialization | REST Routers, `WebSocketManager` | Feature Services, `core.events` | None | Consumes `PositionUpdated`, `EntityStale`, `ProviderStatusChanged` | `httpx.AsyncClient` REST & WebSocket integration tests |

---

## 7. Position Provider Architecture

```mermaid
flowchart LR
    RPI["RPi + INS + CV<br/>(External Hardware)"] -->|Vendor Link| GW["Ground Receiver / Gateway<br/>(External Process/Link)"]
    GW -->|Protocol-Specific Adapter| RPI_P["RPiGatewayProvider<br/>(Phase 9)"]
    SIM["SimulatedPositionProvider<br/>(Phase 5 MVP)"] -->|Synthetic Stream| ING
    FUT["Future Provider<br/>(NMEA / LoRa / ROS2)"] -->|New Adapter| ING
    RPI_P -->|Standard LocationUpdate v1| ING["Tracking Ingestion Service"]
```

- **`IPositionProvider` Contract**: Every provider implements `start()`, `stop()`, `get_status()`, `get_capabilities() -> list[TelemetryCapability]`, and emits `LocationUpdate` objects to the ingestion callback/event bus.
- **Why This Isolates Hardware**: Changing the Raspberry Pi's radio, serial baud rate, or JSON field names touches **only** `RPiGatewayProvider`. Simulated providers let Frontend, Map, Session, and QA work complete before hardware arrives.

---

## 8. Frontend Architecture

- **Feature-First Organization**: Each domain capability (`map`, `tracking`, `telemetry`, `entities`, `sessions`, `navigation`, `settings`) owns its components, hooks, and local feature store.
- **Dual State Strategy**:
  - **TanStack Query (`@tanstack/react-query`)**: Manages REST server state (entities, profiles, session history, map packages, navigation profiles, settings) with caching and background invalidation.
  - **Zustand (`zustand`)**: Manages high-frequency real-time state (latest entity positions updated at 10 Hz, WS connection status, active replay timestamp, UI drawer state). Components subscribe with `useShallow` or field selectors to prevent unnecessary full-tree re-renders.
- **Map Abstraction (`IMapAdapter`)**: MapLibre GL JS calls are confined inside `features/map/adapters/maplibre_adapter.ts`. No other feature imports `maplibre-gl` directly.
- **PWA App Shell**: `vite-plugin-pwa` caches static JS/CSS/HTML/icons for instant offline reload, while explicitly excluding `/api/*`, `/ws/*`, and `/maps/tiles/*` from stale Service Worker interception.

---

## 9. Python Backend Architecture

- **FastAPI Modular Monolith**: Runs inside a single Uvicorn ASGI process with `asyncio` background tasks for:
  1. Active `PositionProvider` listeners.
  2. Batched `position_records` DB writer (prevents SQLite lock thrashing at 10+ Hz).
  3. Periodic Stale-Entity Watchdog (checks `now - latest_timestamp > threshold`).
  4. WebSocket fan-out broadcaster.
- **Dependency Injection**: FastAPI `Depends()` + a central `AppContainer` built in `app/main.py` injects concrete repositories, providers, and route strategies into services.

---

## 10. Technology Stack

| Layer | Selected Technology | Rationale |
|---|---|---|
| **Frontend Runtime** | React 19 + TypeScript 5 + Vite 6 | Fast HMR, strict type contracts, native ESM Web Worker bundling for MapLibre. |
| **UI & Icons** | Custom CSS Design System (CSS Variables + Grid/Flex) + `lucide-react` | Zero external CSS/CDN dependencies, full anti-AI-slop design control, lightweight offline bundle. |
| **Frontend State** | Zustand + TanStack Query + React Router | Separates 10 Hz live telemetry from REST queries and multi-screen routing. |
| **Offline Mapping** | MapLibre GL JS + PMTiles | GPU-accelerated vector rendering, single-file offline archives, 3D-ready for Post-MVP. |
| **Backend Runtime** | Python 3.11+ + FastAPI + Uvicorn | Async I/O, WebSockets, Pydantic v2 validation, auto-generated OpenAPI schema. |
| **Database** | SQLite (WAL mode) + SQLAlchemy 2 Async + `aiosqlite` + Alembic | Zero-ops local file persistence, portable across OSes, clean migration path to PostgreSQL/PostGIS. |
| **Testing & Quality** | `pytest` + `pytest-asyncio` + `httpx` + `vitest` + `ruff` | Fast, automated verification across backend, frontend, and contracts. |

---

## 11. Library Recommendations

> All versions and official documentation URLs below were verified against current stable releases. Do not invent unverified packages.

### 11.1 Essential MVP Dependencies

| Package | Technology | Purpose | Verified Version | Official Documentation | Alternative | Advantages | Limitations | Compatibility |
|---|---|---|---|---|---|---|---|---|
| `react` / `react-dom` | Frontend | UI component rendering | `19.x` | https://react.dev/ | Vue 3, Svelte | Ubiquitous ecosystem, strong TS support | Requires selector discipline for 10 Hz updates | Vite 6, TS 5 |
| `typescript` | Frontend | Static type checking | `5.x` | https://www.typescriptlang.org/docs/ | Plain JS + JSDoc | Enforces API/WS contract alignment at compile time | Build step required | React 19, Vite 6 |
| `vite` | Frontend | Build tool & dev server | `6.x` | https://vite.dev/ | Webpack, Parcel | Instant HMR, native `?worker&url` bundling | ESM-centric plugin API | React 19, MapLibre 6 |
| `react-router` | Frontend | Client-side screen routing | `8.5.3` | https://reactrouter.com/ | TanStack Router | Mature URL routing & nested layouts | Breaking changes across major versions | React 19, Vite 6 |
| `zustand` | Frontend | Real-time & UI state store | `5.1.0` | https://zustand.docs.pmnd.rs/ | Redux Toolkit | Lightweight, `useShallow` prevents 10 Hz lag | Less rigid conventions | React 18+/19 |
| `@tanstack/react-query` | Frontend | REST caching & async state | `5.108.4` | https://tanstack.com/query/latest | SWR | Retries, cache invalidation, loading/error states | Not suited for high-freq WS streams | React 18+/19 |
| `maplibre-gl` | Frontend | 2D/3D WebGL map renderer | `6.20.0` | https://maplibre.org/maplibre-gl-js/docs/ | Leaflet, OpenLayers | Smooth vector tiles, offline-friendly, 3D-ready | Larger bundle; requires explicit worker URL in Vite | Vite 6, PMTiles 4 |
| `pmtiles` | Frontend | Offline vector tile protocol | `4.x` | https://docs.protomaps.com/pmtiles/ | MBTiles tile server | Single file per region via HTTP `Range` requests | Needs HTTP `206` Range support | MapLibre GL JS 6 |
| `vite-plugin-pwa` | Frontend | Service Worker & offline shell | `2.0.0` | https://vite-pwa-org.netlify.app/ | Custom Workbox | Reliable offline UI reload on field devices | Must exclude `/api` & `/ws` from caching | Vite 6 |
| `vitest` | Frontend | Unit & component tests | `5.1.2` | https://vitest.dev/ | Jest | Shares Vite config, very fast | JSDOM lacks full WebGL context (mock map) | Vite 6, TS 5 |
| `fastapi` | Backend | Async REST & WebSocket API | `0.115+` | https://fastapi.tiangolo.com/ | Litestar, Django | Fast async I/O, OpenAPI generation, WS support | Requires ASGI server (Uvicorn) | Python 3.11+ |
| `uvicorn` | Backend | ASGI server | `0.55.0` | https://www.uvicorn.dev/ | Hypercorn, Daphne | Standard high-speed ASGI + WebSocket runner | Single-process unless managed | FastAPI |
| `pydantic` | Backend | Contract validation & schemas | `2.14.4` | https://docs.pydantic.dev/ | Marshmallow | Fast validation, strict bounds, JSON schema export | v2 syntax differs from v1 | FastAPI |
| `pydantic-settings` | Backend | Typed env/config loading | `2.16.3` | https://docs.pydantic.dev/latest/concepts/pydantic_settings/ | `python-dotenv` | Validates config on startup | Extra package in Pydantic v2 | Pydantic 2 |
| `SQLAlchemy` | Backend | Async ORM & Repository base | `2.0.58` LTS / `2.1.9` | https://www.sqlalchemy.org/docs/ | Tortoise ORM, raw SQL | Abstracts SQLite now, enables Postgres/PostGIS later | Async session scoping discipline required | `aiosqlite` |
| `aiosqlite` | Backend | Non-blocking SQLite driver | `0.22.1` | https://aiosqlite.omnilib.dev/ | Sync `sqlite3` | Keeps FastAPI event loop unblocked | Single writer lock (mitigated via WAL + batching) | SQLAlchemy 2.x |
| `alembic` | Backend | Database migrations | `1.20.1` | https://alembic.sqlalchemy.org/ | Manual SQL files | Versioned, repeatable schema upgrades | Needs `render_as_batch=True` for SQLite | SQLAlchemy 2.x |
| `structlog` | Backend | Structured diagnostics logging | `26.1.0` | https://www.structlog.org/ | stdlib `logging` | Contextual JSON/dev logs for offline debugging | Initial config boilerplate | Python 3.11+ |
| `gpxpy` | Backend | GPX 1.1 export generation | `1.6.2` | https://pypi.org/project/gpxpy/ | Custom XML builder | Reliable standard GPX serialization | GPX-only (use stdlib `json` for GeoJSON) | Python 3.11+ |
| `pytest` | Backend | Test runner | `9.2.0` | https://docs.pytest.org/en/stable/ | `unittest` | Fixtures, parametrization, clean assertions | Needs `pytest-asyncio` for coroutines | Python 3.11+ |
| `pytest-asyncio` | Backend | Async test execution | `1.5.0` | https://pytest-asyncio.readthedocs.io/ | `anyio` plugin | Clean `@pytest.mark.asyncio` fixture support | Event-loop scope config in v1.x | `pytest` 9 |
| `httpx` | Backend | Async API test client | `0.28.1` | https://www.python-httpx.org/ | `aiohttp` | Official FastAPI `TestClient` / `AsyncClient` | Keep on `0.28.x` stable stream | FastAPI, `pytest` |
| `ruff` | Backend | Fast linter & formatter | `0.16+` | https://docs.astral.sh/ruff/ | Flake8 + Black | Single fast tool for style & bug checks | Strict rules must be tuned in `pyproject.toml` | Python 3.11+ |

### 11.2 Optional / Phase 9–10 Dependencies

| Package | Technology | Purpose | Verified Version | Official Documentation | Alternative | Phase Needed |
|---|---|---|---|---|---|---|
| `pyserial` | Backend | Serial/USB UART Ground Receiver reader | `3.5` | https://pyserial.readthedocs.io/ | `pyserial-asyncio` | Phase 9 (if receiver uses USB/Serial) |
| `playwright` | QA / E2E | Offline & cross-browser E2E test automation | `1.59+` | https://playwright.dev/python/docs/intro | Cypress | Phase 10 (E2E acceptance suite) |
| `lucide-react` | Frontend | Lightweight offline SVG icon set | Latest stable | https://lucide.dev/ | Heroicons | Phase 4 (UI shell) |
| `paho-mqtt` / `aiomqtt` | Backend | Local MQTT receiver subscription | Verify at Phase 9 | https://eclipse.dev/paho/ | Direct REST push | Phase 9 (if receiver uses MQTT) |


---

## 12. Complete Folder Structures

```text
tracking-navigation-platform/
├── PROJECT_MASTER_BLUEPRINT.md
├── docs/
│   └── adr/                                  # Architectural Decision Records
├── backend/
│   ├── pyproject.toml                        # Dependencies, ruff, pytest config
│   ├── alembic.ini
│   ├── alembic/
│   │   └── versions/                         # Database migration scripts
│   ├── data/
│   │   ├── db/                               # Local SQLite database + WAL files
│   │   ├── maps/                             # Offline .pmtiles / .mbtiles archives
│   │   └── backups/                          # Local DB snapshots
│   ├── app/
│   │   ├── main.py                           # FastAPI app factory, lifespan, DI wiring
│   │   ├── config.py                         # Pydantic Settings (paths, stale timeout, auth)
│   │   ├── contracts/                        # Frozen Pydantic v2 API/WS/LocationUpdate schemas
│   │   │   ├── location.py
│   │   │   ├── telemetry.py
│   │   │   ├── events.py
│   │   │   └── common.py
│   │   ├── core/
│   │   │   ├── events.py                     # Async in-process EventBus
│   │   │   ├── exceptions.py                 # Domain error hierarchy
│   │   │   ├── security.py                   # API key & optional local auth helpers
│   │   │   └── logging.py                    # structlog setup
│   │   ├── persistence/
│   │   │   ├── database.py                   # AsyncEngine, WAL pragma, session factory
│   │   │   ├── models.py                     # SQLAlchemy ORM tables
│   │   │   └── repositories/                 # Concrete SQLite async repositories
│   │   ├── modules/
│   │   │   ├── providers/                    # IPositionProvider, Registry, Simulator, RPi Adapter
│   │   │   ├── entities/                     # TrackedEntity & EntityProfile services/ports
│   │   │   ├── telemetry/                    # TelemetryCapability registry & validation
│   │   │   ├── tracking/                     # Ingestion, dedup, ordering, latest state, stale watchdog
│   │   │   ├── sessions/                     # Recording, replay query, GPX/GeoJSON exporters
│   │   │   ├── maps/                         # Offline map manager, metadata, byte-range reader
│   │   │   └── navigation/                   # NavigationProfile, IRouteProvider, DirectLineRouteProvider
│   │   └── api/
│   │       ├── deps.py                       # FastAPI DI dependencies
│   │       ├── ws.py                         # WebSocket connection manager & broadcaster
│   │       └── routers/                      # health, ingest, entities, sessions, maps, navigation, settings
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── contracts/
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts                        # Vite + MapLibre worker + vite-plugin-pwa
    ├── index.html
    └── src/
        ├── app/                              # App shell, React Router, QueryClientProvider
        ├── contracts/                        # Frozen TypeScript interfaces mirroring backend Pydantic
        ├── shared/
        │   ├── styles/                       # CSS design tokens (palette, type scale, spacing)
        │   ├── ui/                           # Generic primitives (Button, Badge, Drawer, Table)
        │   ├── api/                          # Typed fetch client + error handling
        │   └── ws/                           # Reconnecting WebSocket client + backoff
        └── features/
            ├── map/                          # IMapAdapter, MapLibre adapter, PMTiles registration
            ├── tracking/                     # Zustand live store, entity markers, trails, stale badges
            ├── telemetry/                    # Dynamic capability-driven telemetry widget renderer
            ├── entities/                     # Entity & Profile CRUD views
            ├── sessions/                     # Session list, details, replay clock, export actions
            ├── navigation/                   # Destination/waypoint picker, profile selector, route layer
            └── settings/                     # Offline maps UI, connection health, system settings
```

---

## 13. UI/UX Specifications

### 13.1 Design Direction (Operational Craft, Anti-AI-Slop)
- **Visual Identity**: Clean, high-contrast tactical/field-telemetry aesthetic with dark-first ground-station theme and high-legibility light theme for bright outdoor sunlight. Avoid decorative gradients, nested card clutter, or generic SaaS templates.
- **Typography**: Crisp sans-serif UI headings paired with **monospaced / `tabular-nums`** numerals for coordinates (`30.044420°`), speeds, altitudes, and UTC timestamps so numbers never jitter at 10 Hz.
- **Adaptive Responsive Layout**:
  - **Desktop (≥ 1024px)**: Left navigation rail (`64px` collapsed / `220px` expanded), central interactive 2D Map (`≥ 70%` area), right collapsible Telemetry & Entity Inspector (`340px`), top slim Connection & Session bar.
  - **Mobile / Tablet (< 1024px)**: Full-screen Map View with floating top Connection pill, bottom navigation bar, and swipeable **Bottom Sheet** for Telemetry, Entity selection, Replay controls, and Navigation.

```text
Desktop Layout (>= 1024px):
+------------------------------------------------------------------------+
| [Logo]  [Entity Selector v]   [LIVE ● 10Hz]  [Rec ● 00:12:41] [Conn ✓] |
+------+----------------------------------------------+------------------+
| Map  |                                              | TELEMETRY PANEL  |
| Ent  |             2D OFFLINE MAP                   | Entity: Rover-01 |
| Sess |             (MapLibre + PMTiles)             | Status: LIVE     |
| Nav  |                                              | Lat: 30.044420   |
| Maps |        [Marker + Heading Arrow]              | Lon: 31.235712   |
| Set  |        ~~~~ Historical Trail ~~~~            | [Dynamic Cards]  |
|      |                                              | (Only supported  |
|      |                                              |  capabilities)   |
+------+----------------------------------------------+------------------+
```

### 13.2 Complete 12-Screen Specification

| # | Screen Name | Primary Purpose & Key Elements |
|---|---|---|
| **1** | **Main Tracking Dashboard** | Unified operational entry view: active map, top status strip, quick entity switcher, active session recorder toggle, and summary telemetry drawer. |
| **2** | **Map View** | Full-bleed offline 2D MapLibre viewport with zoom/bearing/center-on-entity controls, scale bar, grid/trail toggles, and layer switcher. |
| **3** | **Entity Management** | List/create/edit `TrackedEntity` & `EntityProfile` items; choose entity type icon (`vehicle`, `drone`, `robot`, `person`, `generic`), link `PositionSource`, inspect declared capabilities. |
| **4** | **Telemetry Panel** | Dynamically generated metric widgets driven by `EntityProfile.capabilities`. Displays `"N/A"` or hides unsupported metrics—never invents data. |
| **5** | **Tracking Sessions** | Searchable/filterable table of active and past `TrackingSession`s showing entity name, start/end UTC, duration, point count, and status. |
| **6** | **Session Details** | Deep inspection of a single session: min/max/avg metrics (only for available fields), total distance, bounding box preview, and export actions. |
| **7** | **History and Replay** | Interactive trajectory playback on the map with Play/Pause, timeline scrubber, speed selector (`1x`, `2x`, `5x`, `10x`), progressive trail, and synced Telemetry Panel. |
| **8** | **Offline Map Management** | Upload/import `.pmtiles` or `.mbtiles` files, inspect region bounds/size/OSM attribution, validate integrity, and set active offline basemap. |
| **9** | **Navigation Interface** | Independent navigation mode: click map to drop destination/waypoints, select `NavigationProfile` (`aerial_direct`, `road_vehicle`, `pedestrian`, `ground_robot`), trigger route calculation. |
| **10** | **Route Details** | Displays computed route legs, total distance, bearing, estimated travel time (based on profile speed), waypoint list, and clear/recalculate actions. |
| **11** | **Settings** | Configure stale-data timeout (`seconds`), trail length limit, unit preferences (`m/s` vs `km/h`), local API key management, and DB backup trigger. |
| **12** | **Connection Status** | Diagnostic panel separating: Browser↔Backend WebSocket, Backend↔Gateway link, Gateway↔PositionSource link, last packet timestamp, and error log summary. |

---

## 14. Entity and Position Data Models

### 14.1 Standardized `LocationUpdate` Contract (v1.0)
- **Required Fields**: `schema_version` (`"1.0"`), `entity_id`, `source_id`, `timestamp` (ISO-8601 UTC with `Z`), `crs` (`"EPSG:4326"`), `position.latitude` (`-90.0` to `90.0`), `position.longitude` (`-180.0` to `180.0`).
- **Optional Fields**: `message_id`, `session_id`, `sequence_number`, `position.altitude` + `altitude_reference` (`"WGS84_ELLIPSOID"` | `"MSL"` | `"AGL"`), `kinematics` (`heading_deg` `[0, 360)`, `speed_mps` `>=0`, `velocity` `{vx, vy, vz}`), `telemetry` (dynamic map), `quality` (`horizontal_accuracy_m`, `confidence` `[0,1]`, `fix_type`), `metadata`.

### 14.2 Representative JSON Examples (Heterogeneous Entities)

**Example A: Vehicle (Position + Speed + Heading + Battery — No Altitude)**
```json
{
  "schema_version": "1.0",
  "message_id": "msg_veh_8821",
  "entity_id": "ent_truck_04",
  "source_id": "src_gnss_veh_04",
  "session_id": "ses_20261202_01",
  "sequence_number": 412,
  "timestamp": "2026-12-02T21:30:05.100Z",
  "crs": "EPSG:4326",
  "position": { "latitude": 30.044420, "longitude": 31.235712 },
  "kinematics": { "heading_deg": 92.4, "speed_mps": 11.8 },
  "telemetry": { "battery_pct": 76.5 }
}
```

**Example B: Raspberry Pi Visual-INS Entity (Full Telemetry + Quality Metadata)**
```json
{
  "schema_version": "1.0",
  "message_id": "msg_rpi_1042",
  "entity_id": "ent_unit_01",
  "source_id": "src_rpi_vins_01",
  "session_id": "ses_20261202_02",
  "sequence_number": 1042,
  "timestamp": "2026-12-02T21:31:10.250Z",
  "crs": "EPSG:4326",
  "position": {
    "latitude": 30.045100,
    "longitude": 31.236200,
    "altitude": 42.5,
    "altitude_reference": "AGL"
  },
  "kinematics": {
    "heading_deg": 185.0,
    "speed_mps": 3.4,
    "velocity": { "vx": -0.3, "vy": -3.38, "vz": 0.05 }
  },
  "telemetry": { "battery_pct": 84.0, "signal_dbm": -62, "board_temp_c": 48.2 },
  "quality": { "horizontal_accuracy_m": 0.6, "confidence": 0.96, "fix_type": "visual_ins" }
}
```

**Example C: Minimal Positioning Device (Lat/Lon Only)**
```json
{
  "schema_version": "1.0",
  "entity_id": "ent_beacon_09",
  "source_id": "src_lora_09",
  "timestamp": "2026-12-02T21:32:00.000Z",
  "crs": "EPSG:4326",
  "position": { "latitude": 30.046010, "longitude": 31.234100 }
}
```

### 14.3 Validation, Duplicate, Out-of-Order & Stale Rules
1. **Validation**: Reject malformed coordinates (`NaN`, out-of-range lat/lon, invalid ISO timestamp) with HTTP `422` + structured log warning. Never coerce missing fields to `0` (`0` altitude != `null` altitude).
2. **Duplicate Messages**: Track `(source_id, sequence_number)` and `(entity_id, timestamp)` in a bounded LRU cache. Duplicates return `200 OK` (`{"status": "duplicate_ignored"}`) without duplicating DB rows.
3. **Out-of-Order Messages**: If `incoming.timestamp < latest_position.timestamp`:
   - If `session_id` is active, still insert into `position_records` (sorted by `timestamp` on query) so history remains complete.
   - **Do NOT** overwrite `latest_positions` so the live map marker never jumps backward.
4. **Stale Detection**: Background watchdog runs every `1s`. If `now - latest_position.timestamp > stale_threshold_sec` (default `10s`), entity transitions `LIVE` → `STALE` and emits `entity.status_changed`.

---

## 15. Dynamic Telemetry and Capability System

Each `EntityProfile` or `IPositionProvider` declares a list of `TelemetryCapability` objects:

| Field | Type | Description |
|---|---|---|
| `field_id` | `string` | Canonical key matching `LocationUpdate.telemetry` (e.g. `"battery_pct"`, `"board_temp_c"`) |
| `display_name` | `string` | Human-readable label (e.g. `"Battery"`, `"Board Temperature"`) |
| `data_type` | `"number" \| "string" \| "boolean"` | Used for safe formatting and validation |
| `unit` | `string \| null` | Unit symbol (`"%"`, `"m/s"`, `"°C"`, `"dBm"`, `"m"`) |
| `availability` | `"required" \| "optional"` | Whether field is expected on every packet or intermittent |
| `display_config` | `object (optional)` | `{ "widget": "numeric" \| "gauge" \| "compass" \| "badge", "min": 0, "max": 100, "warn_below": 20, "decimals": 1 }` |

**How Zero-Rewrite Extensibility Works**: When a new sensor (e.g., `humidity_pct`) is added to a provider, the provider registers its `TelemetryCapability` descriptor and emits `"humidity_pct": 55.2` inside `telemetry`. The backend stores it in the JSON telemetry payload and forwards it via WebSocket; the frontend Telemetry Panel automatically renders a matching numeric/gauge card without a single line of frontend or DB migration code changing.

---

## 16. API and Communication Contracts

### 16.1 Boundary Protocol Selection
1. **External Position Provider ↔ Ground Receiver**: Hardware-specific (Radio, UART, UDP). Left outside platform core.
2. **Ground Receiver / Gateway ↔ Backend**: Local **REST Push (`POST /api/v1/ingest/position`)** as primary universal gateway contract, with optional adapter support for **Serial/USB** (`pyserial`) or **Local MQTT** (`aiomqtt`) in Phase 9.
3. **Backend ↔ Frontend**: **REST (`/api/v1/...`)** for commands, CRUD, history, map packages, and routing; **WebSocket (`/ws/v1/live`)** for sub-second live position and status updates.

### 16.2 REST API Contract Summary

| Method | Endpoint | Purpose | Auth |
|---|---|---|---|
| `GET` | `/api/v1/health` | System, SQLite, active providers, and disk status | Public (Local) |
| `POST` | `/api/v1/ingest/position` | Ingest `LocationUpdate` v1.0 | `X-API-Key` |
| `GET` / `POST` | `/api/v1/entities` | List or create `TrackedEntity` | Local Auth (if enabled) |
| `GET` / `PATCH` / `DELETE` | `/api/v1/entities/{entity_id}` | Inspect entity + capabilities, update, or deactivate | Local Auth |
| `GET` / `POST` | `/api/v1/profiles` | List or create `EntityProfile` templates | Local Auth |
| `GET` / `POST` | `/api/v1/sessions` | List sessions or start recording for an entity | Local Auth |
| `POST` | `/api/v1/sessions/{session_id}/stop` | End active `TrackingSession` | Local Auth |
| `GET` | `/api/v1/sessions/{session_id}/positions` | Retrieve ordered trajectory points (`limit`, `offset`, `stride`) | Local Auth |
| `GET` | `/api/v1/sessions/{session_id}/export` | Export session (`?format=gpx` or `?format=geojson`) | Local Auth |
| `GET` / `POST` | `/api/v1/maps` | List or upload offline `.pmtiles` / `.mbtiles` package | Local Auth |
| `GET` | `/maps/tiles/{package_id}` | Byte-range (`206 Partial Content`) offline archive endpoint | Public (Local) |
| `GET` / `POST` | `/api/v1/navigation/profiles` | List or configure `NavigationProfile`s | Local Auth |
| `POST` | `/api/v1/navigation/route` | Calculate route for origin, waypoints, destination, and profile | Local Auth |
| `GET` / `PATCH` | `/api/v1/settings` | Read or update stale threshold, units, and retention settings | Local Auth |

### 16.3 WebSocket Contract (`/ws/v1/live`)
- **`entity.position_updated`**: Broadcasts latest coordinates, kinematics, dynamic `telemetry`, and `LIVE` status.
- **`entity.status_changed`**: Broadcasts transitions (`LIVE` → `STALE` → `OFFLINE`) with `last_seen_at`.
- **`provider.connection_changed`**: Broadcasts gateway/provider link state (`CONNECTED`, `RECONNECTING`, `DISCONNECTED`).
- **`session.updated`**: Broadcasts session start/stop events.

---

## 17. Database Design

**Selected Engine**: **SQLite in WAL mode** (`PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON;`) accessed through **SQLAlchemy 2 Async + `aiosqlite`**.

```mermaid
erDiagram
    POSITION_SOURCES ||--o{ TRACKED_ENTITIES : supplies
    ENTITY_PROFILES ||--o{ TRACKED_ENTITIES : defines
    TRACKED_ENTITIES ||--o| LATEST_POSITIONS : current_state
    TRACKED_ENTITIES ||--o{ TRACKING_SESSIONS : records
    TRACKING_SESSIONS ||--o{ POSITION_RECORDS : contains
    POSITION_RECORDS ||--o{ TELEMETRY_RECORDS : stores_extra
    NAVIGATION_PROFILES ||--o{ ENTITY_PROFILES : default_for
    NAVIGATION_PROFILES ||--o{ ROUTES : governs
    ROUTES ||--o{ WAYPOINTS : orders
```

### 17.1 Table Inventory (All 12 Core Tables)
1. **`position_sources`**: `id (PK)`, `name`, `provider_type`, `connection_config_json`, `status`, `last_heartbeat_at`.
2. **`entity_profiles`**: `id (PK)`, `name`, `entity_type`, `icon_key`, `capabilities_json`, `default_nav_profile_id (FK)`.
3. **`tracked_entities`**: `id (PK)`, `name`, `profile_id (FK)`, `source_id (FK)`, `is_active`, `created_at`.
4. **`latest_positions`**: `entity_id (PK, FK)`, `source_id`, `sequence_number`, `timestamp`, `latitude`, `longitude`, `altitude`, `altitude_ref`, `heading_deg`, `speed_mps`, `telemetry_json`, `quality_json`, `status` *(kept separate from history so dashboard queries are constant-time `O(1)`)*.
5. **`tracking_sessions`**: `id (PK)`, `entity_id (FK)`, `name`, `status` (`ACTIVE` | `COMPLETED`), `started_at`, `ended_at`, `point_count`, `total_distance_m`.
6. **`position_records`**: `id (PK)`, `session_id (FK)`, `entity_id (FK)`, `sequence_number`, `timestamp`, `latitude`, `longitude`, `altitude`, `heading_deg`, `speed_mps`, `telemetry_json`, `quality_json`.
7. **`telemetry_records`**: `id (PK)`, `position_record_id (FK)`, `field_id`, `value_num`, `value_text`, `timestamp` *(normalized EAV table populated only when explicit time-series queries/indexing on a sensor field are requested; otherwise `position_records.telemetry_json` avoids join overhead)*.
8. **`navigation_profiles`**: `id (PK)`, `name`, `mode`, `default_speed_mps`, `constraints_json`.
9. **`routes`**: `id (PK)`, `name`, `nav_profile_id (FK)`, `total_distance_m`, `estimated_duration_sec`, `geometry_geojson`, `created_at`.
10. **`waypoints`**: `id (PK)`, `route_id (FK)`, `seq_order`, `label`, `latitude`, `longitude`, `altitude`.
11. **`map_packages`**: `id (PK)`, `name`, `format` (`pmtiles` | `mbtiles`), `file_path`, `bounds_json`, `min_zoom`, `max_zoom`, `attribution`, `size_bytes`, `is_active`, `imported_at`.
12. **`app_settings`**: `key (PK)`, `value_json`, `updated_at`.

### 17.2 Indexing, Query & Retention Strategy
- **Indexes**: `ix_pos_session_ts` on `position_records(session_id, timestamp ASC)` for sequential replay/export; `ix_pos_entity_ts` on `position_records(entity_id, timestamp DESC)` for recent trails; `ux_pos_dedup` unique/lookup index on `(source_id, session_id, sequence_number)` where sequence is present.
- **Historical Querying**: Replay queries support `?stride=N` or time-window pagination so long 10 Hz sessions (e.g., 36,000 pts/hr) stream smoothly to the browser without memory spikes.
- **Retention**: Configurable retention setting (`max_session_age_days` or manual archive/delete) + scheduled `PRAGMA wal_checkpoint(TRUNCATE)`.

---

## 18. Mapping and Geospatial Architecture

- **Primary Renderer**: **MapLibre GL JS (v6.20.0)** wrapped behind `IMapAdapter`.
- **Tile Format Evaluation**:
  - **PMTiles (`4.x`) — Primary MVP Choice**: Single-file cloud-native/offline archive queried via HTTP `Range` requests (`206 Partial Content`). Eliminates needing a dedicated tile server binary.
  - **MBTiles — Secondary Import Support**: SQLite tile container; backend `MBTilesTileReader` extracts `(z, x, y)` tiles on demand if a user imports an existing `.mbtiles` region.
  - **GeoPackage — Deferred Post-MVP**: Useful later for vector GIS overlays/obstacles.
  - **Vector vs. Raster Tiles**: Vector tiles (`.pmtiles` from OpenStreetMap via `tilemaker` or `planetiler`) are recommended for crisp zoom at tiny disk footprints (a city/test-region vector `.pmtiles` is typically 10–80 MB vs. gigabytes for raster pyramids), while raster tiles remain supported for satellite imagery imports.
- **Licensing**: All OpenStreetMap-derived offline packages must store and render `© OpenStreetMap contributors` (ODbL) attribution inside the map UI.

---

## 19. Navigation Architecture

Navigation is isolated inside `backend/app/modules/navigation/` and `frontend/src/features/navigation/`:

- **`IRouteProvider` Interface**: `compute_route(origin, waypoints, destination, profile: NavigationProfile) -> RouteResult`.
- **MVP Strategy (`DirectLineRouteProvider` — Phase 8)**:
  - Computes geodesic (Haversine/Vincenty) distances, leg bearings, total distance, and ETA using `NavigationProfile.default_speed_mps`.
  - Works 100% offline with zero road-network graph files—immediately useful for aerial, open-field, or initial rover tests.
- **Post-MVP Strategies (Plug-in Ready)**:
  - **`OSRMRouteProvider` / `ValhallaRouteProvider`**: Local offline road and pedestrian routing engines bound to `road_vehicle` and `pedestrian` profiles.
  - **`GridPathRouteProvider`**: Obstacle-aware 2D/3D robotics path planner.

---

## 20. Offline Architecture

### 20.1 Local Hosting Hardware Evaluation
| Option | Pros | Cons | Recommendation |
|---|---|---|---|
| **Laptop** | Built-in screen, keyboard, battery UPS during field tests | Bulkier if mounted inside a field case | **Best for MVP dev & field trials** |
| **Mini PC (NUC / N100)** | Compact, low power, headless server + local Wi-Fi AP for tablets/phones | Requires external monitor or client device | **Best for dedicated portable deployment** |
| **Dedicated Ground Station** | Ruggedized, integrated radio/battery | High cost, custom enclosure | **Best for final field production** |

### 20.2 Progressive Web App (PWA) Evaluation
**Verdict: Recommended (`vite-plugin-pwa`)**. Caching the frontend shell in the browser Service Worker ensures field operators on tablets/phones do not get a blank white screen if Wi-Fi drops briefly or the backend restarts—displaying a clear offline/reconnecting indicator instead.

### 20.3 Six-Failure-Mode Resilience Matrix

| Failure Mode | Remains Available | Degraded / Unavailable | Recovery Mechanism |
|---|---|---|---|
| **1. No Internet Access** | **100% of MVP** (live tracking, offline PMTiles, DB, history, replay, GPX/GeoJSON, direct routing). | Nothing. | N/A (normal operating state). |
| **2. No Local Network (Wi-Fi Down)** | Localhost browser on host device; backend continues receiving USB/Serial data & recording sessions. | Remote mobile/tablet browsers lose live feed. | PWA shell remains loaded on mobile with "Reconnecting to Host" banner; catches up via REST + WS on reconnect. |
| **3. Position Provider Disconnection** | Map, entity list, last known position, history, replay, export, settings. | Live coordinates for affected entity stop; status changes `LIVE` → `STALE` → `OFFLINE`. | Provider adapter runs exponential backoff reconnect; resumes updates cleanly. |
| **4. Receiver / Gateway Disconnection** | Same as #3 across all entities routed through that gateway. | Gateway health turns `DISCONNECTED`; live tracking pauses. | Gateway watchdog alerts operator; any gateway-buffered frames replay with sequence deduplication. |
| **5. Backend Disconnection / Restart** | Browser PWA shell + cached UI state + visible "Backend Disconnected" banner. | Live WS stream, API writes, and local tile fetches pause. | SQLite WAL preserves all committed records; on restart, unfinished `ACTIVE` sessions are cleanly recovered or marked interrupted; browser WS auto-reconnects. |
| **6. Browser Disconnection / Refresh** | Backend continues ingesting, recording active sessions, and writing to SQLite unaffected. | Only that client's visual view is closed. | Reopening browser fetches `latest_positions` + current active session trail via REST and re-subscribes to `/ws/v1/live`. |

---

## 21. Tracking History and Replay

- **High-Throughput Recording**: Tracking service queues incoming points for active sessions and flushes batches to SQLite every 250 ms (or 20 points) inside WAL transactions, guaranteeing durability without blocking the async event loop.
- **Deterministic Replay**: Frontend Replay Engine fetches `/api/v1/sessions/{id}/positions`, maintains a virtual `replayTimeMs` cursor, supports `Play / Pause`, speed multipliers (`1x`, `2x`, `5x`, `10x`), timeline scrubbing, and linear interpolation between adjacent timestamps—updating the map marker, traveled trail, and Telemetry Panel simultaneously.
- **Exporters (`ISessionExporter`)**:
  - `GpxExporter` (`gpxpy`): Generates valid GPX 1.1 `<trk>` with `<ele>` (only if altitude exists) and `<time>`.
  - `GeoJsonExporter`: Generates a `FeatureCollection` containing a `LineString` track plus `Point` features carrying dynamic `telemetry` properties.

---

## 22. Security and Reliability

Because a local field Wi-Fi network can have untrusted devices nearby:
- **Ingestion Authentication**: `POST /api/v1/ingest/position` requires a configurable `X-API-Key` bearer token so rogue LAN clients cannot inject fake coordinates.
- **Operator Access Control**: Local operator login (JWT/session cookie) or optional field-kiosk mode configurable in `app_settings`.
- **Strict Input Validation**: Pydantic v2 enforces coordinate bounds, string lengths, and JSON depth limits.
- **Transport Hygiene**: Bind `127.0.0.1` by default; require explicit flag for LAN `0.0.0.0` binding with strict CORS origins and optional self-signed TLS (HTTPS/WSS) for mobile PWA compatibility.
- **Diagnostics & Backups**: `structlog` rotating local log files (`data/logs/`), `/api/v1/health` metrics (DB size, ingestion rate, dropped packets), and one-click SQLite `.backup()` snapshot into `data/backups/`.

---

## 23. Modularity and Extensibility Strategy

1. **Ports & Adapters Everywhere**: Every volatile boundary (`IPositionProvider`, `ITileReader`, `IRouteProvider`, `ISessionExporter`, `IEntityRepository`, `IMapAdapter`) is defined as an explicit interface.
2. **Contract-First Synchronization**: Pydantic schemas (`backend/app/contracts/`) generate OpenAPI specs that map 1:1 to `frontend/src/contracts/`.
3. **Bounded Feature Slices**: Features never share mutable global singletons or reach into another module's database tables.

---

## 24. Architectural Acceptance Scenarios

| # | Change Scenario | Modules That Change | Interfaces Affected | Existing Modules Unchanged | Tests to Update / Add |
|---|---|---|---|---|---|
| **1** | **Adding battery monitoring** | Provider adapter (include `battery_pct` in capability manifest & payload) | None | Core tracking, DB schema, Map, Sessions, Replay, Frontend UI | Provider adapter unit test |
| **2** | **Adding a new telemetry field** (e.g., `ambient_temp_c`) | Provider capability manifest + payload | None | Ingestion, Tracking, DB, Map, Sessions, Frontend Telemetry Panel | Telemetry capability & ingestion contract test |
| **3** | **Integrating a new Position Provider** (e.g., NMEA GPS) | New file in `backend/app/modules/providers/` + DI registration in `main.py` | Implements `IPositionProvider` | Entities, Tracking, Maps, Sessions, Navigation, API, Frontend | New provider unit/adapter tests |
| **4** | **Replacing map rendering library** (MapLibre → Leaflet) | `frontend/src/features/map/` adapter files | Implements `IMapAdapter` | Tracking store, Telemetry, Sessions, Navigation UI, Entire Backend | Frontend MapAdapter component tests |
| **5** | **Replacing the database** (SQLite → PostgreSQL/PostGIS) | `backend/app/persistence/` + `alembic.ini` | Implements existing `I*Repository` ports | API Routers, Feature Services, Providers, Frontend | Repository integration test suite |
| **6** | **Adding a new tracked entity type** (e.g., `boat` / `autonomous_cart`) | `EntityProfile` seed/config + Frontend icon map entry | None | Ingestion, Tracking, DB schema, Sessions, Maps, Navigation | Entity profile validation test |
| **7** | **Adding a new navigation profile** (e.g., `coastal_vessel`) | Seed/DB entry in `navigation_profiles` | None | Tracking, Maps, Providers, Core Navigation API, Frontend | Navigation profile CRUD test |
| **8** | **Replacing the routing engine** (DirectLine → OSRM) | New class in `backend/app/modules/navigation/` + DI switch | Implements `IRouteProvider` | Tracking, Entities, Maps, Sessions, Frontend Navigation UI | `IRouteProvider` contract & integration tests |
| **9** | **Adding a new export format** (e.g., KML or CSV) | New exporter in `backend/app/modules/sessions/exporters/` + format enum | Implements `ISessionExporter` | Ingestion, Tracking, Maps, DB, Replay UI (auto-lists formats) | Exporter unit test + `/export` API test |


---

## 25. AI Office Team Structure

The platform is built by our seven-agent AI Office team with these exact role and model assignments:

| Agent | Model | Responsibility |
|---|---|---|
| CTO / Project Manager | `gemini-4-hydrogen-medium` | Project management and task coordination |
| Software Architect | `gemini-4-hydrogen-high` | Architecture and technical decisions |
| UI/UX Designer | `gemini-4-hydrogen-medium` | Interface and user experience |
| Frontend Developer | `gemini-4-hydrogen-medium` | Frontend implementation |
| Backend Developer | `gemini-4-hydrogen-medium` | Python backend implementation |
| Prompt Engineer | `gemini-4-hydrogen-low` | Task prompt preparation and token efficiency |
| Senior Code Reviewer | `gemini-4-hydrogen-high` | Code review, QA, testing, and edge cases |

---

## 26. Agent Responsibilities

- **CTO / Project Manager (`gemini-4-hydrogen-medium`)**: Owns the master task backlog, assigns tasks in dependency order, manages milestones, resolves scheduling conflicts, and verifies MVP readiness.
- **Software Architect (`gemini-4-hydrogen-high`)**: Owns system boundaries, Clean Architecture enforcement, frozen Pydantic/TypeScript contracts, ADRs, and structural sign-offs.
- **UI/UX Designer (`gemini-4-hydrogen-medium`)**: Produces screen layouts, responsive mobile/desktop specs, design tokens, and capability-adaptive telemetry/navigation UX (applying anti-AI-slop craft).
- **Frontend Developer (`gemini-4-hydrogen-medium`)**: Implements React/TS/Vite features, MapLibre/PMTiles integration, Zustand/TanStack Query state, replay UI, and Vitest component tests.
- **Backend Developer (`gemini-4-hydrogen-medium`)**: Implements FastAPI modular monolith, SQLite WAL repositories, `PositionProvider` adapters, ingestion, sessions/exports, navigation services, and pytest suites.
- **Prompt Engineer (`gemini-4-hydrogen-low`)**: Translates each backlog task into a lean, token-efficient execution brief listing exact owned files, contract schemas, dependencies, and acceptance criteria without altering architecture.
- **Senior Code Reviewer (`gemini-4-hydrogen-high`)**: Audits all FE/BE deliverables against module boundaries, security, error handling, edge cases, and test coverage; approves or rejects tasks back to the Prompt Engineer/Developer.

---

## 27. Collaboration Workflow

```mermaid
flowchart LR
    SA["1. Software Architect<br/>Freeze Contracts & Boundaries"] --> CTO["2. CTO / PM<br/>Schedule Milestone Tasks"]
    UX["3. UI/UX Designer<br/>Screen & Design Specs"] --> PE["4. Prompt Engineer<br/>Minimal Token Task Briefs"]
    CTO --> PE
    PE --> FE["5a. Frontend Dev<br/>Parallel FE Track"]
    PE --> BE["5b. Backend Dev<br/>Parallel BE Track"]
    FE --> REV["6. Senior Code Reviewer<br/>QA, Edge Cases & Approval"]
    BE --> REV
    REV -->|Pass| CTO
    REV -->|Reject with Notes| PE
```

### Ownership & Handoff Protocol
1. **Strict File Ownership**:
   - `backend/app/contracts/` & `docs/adr/` → **Software Architect**
   - `backend/app/modules/*`, `backend/app/persistence/`, `backend/app/api/` → **Backend Developer**
   - `frontend/src/*` → **Frontend Developer** (guided by **UI/UX Designer** specs)
   - `tests/` → Primary Developer writes unit/integration tests; **Senior Code Reviewer** adds adversarial edge-case reviews.
2. **Contract-First Parallelism**: No FE or BE feature task starts until `T-201` (Frozen Contracts) is approved by the Software Architect.
3. **Completion Report Format**: Every agent finishes a task with: `(a) Owned files modified, (b) Commands & test results observed, (c) Deviations or edge cases noted` → handed to **Senior Code Reviewer**.

---

## 28. Detailed Task Backlog

### Phase 1: Requirements and Technical Feasibility
- **T-101 | Validate Requirements & Scope Baseline**
  - **Objective**: Confirm MVP vs. Post-MVP scope, device-agnostic constraints, and offline assumptions.
  - **Detailed Actions**: Audit all 34 blueprint sections; verify zero drone-only or hardware-algorithm assumptions.
  - **Primary / Supporting**: CTO / Software Architect
  - **Owned Files**: `PROJECT_MASTER_BLUEPRINT.md`
  - **Inputs**: Project Vision & Scope | **Outputs**: Approved Blueprint Baseline | **Deps**: None | **Integration**: All phases
  - **Libs**: None | **Priority**: P0 | **Difficulty**: Low | **Size**: S
  - **Acceptance Criteria**: All team roles, constraints, and unresolved defaults documented.
  - **Testing & Review**: Architect & CTO sign-off checklist.

### Phase 2: Architecture and Project Foundation
- **T-201 | Freeze Data, REST & WebSocket Contracts**
  - **Objective**: Define `LocationUpdate` v1.0, `TelemetryCapability`, REST OpenAPI schemas, and WS events.
  - **Detailed Actions**: Create Pydantic v2 contract schemas and matching TypeScript interfaces; generate sample JSON fixtures (vehicle, RPi visual-INS, lat/lon-only).
  - **Primary / Supporting**: Software Architect / Prompt Engineer
  - **Owned Files**: `backend/app/contracts/`, `frontend/src/contracts/`
  - **Inputs**: T-101 | **Outputs**: Frozen schema files & fixtures | **Deps**: T-101 | **Integration**: FE/BE boundary
  - **Libs**: `pydantic` (`2.14.4`), `typescript` (`5.x`) | **Priority**: P0 | **Difficulty**: High | **Size**: M
  - **Acceptance Criteria**: All fields typed, nullable optionals explicit, zero hardware assumptions.
  - **Testing & Review**: Contract JSON-schema validation tests; Senior Code Reviewer check.

- **T-202 | Initialize Monorepo Skeleton & Quality Tooling**
  - **Objective**: Scaffold `backend/` and `frontend/` projects with linters, formatters, and test runners.
  - **Detailed Actions**: Configure `pyproject.toml` (`ruff`, `pytest`, `pytest-asyncio`), `package.json` (`vite`, `vitest`, `eslint`, `tsc`), and folder skeletons.
  - **Primary / Supporting**: Backend Dev & Frontend Dev / Software Architect
  - **Owned Files**: `backend/pyproject.toml`, `frontend/package.json`, `frontend/vite.config.ts`
  - **Inputs**: T-101 | **Outputs**: Runnable empty health/app shells | **Deps**: T-101 | **Integration**: CI/local dev
  - **Libs**: `fastapi`, `pytest`, `ruff`, `vite`, `vitest` | **Priority**: P0 | **Difficulty**: Low | **Size**: S
  - **Acceptance Criteria**: `pytest`, `ruff check`, `tsc --noEmit`, and `vitest` run cleanly.
  - **Testing & Review**: Smoke test passes in both stacks; Reviewer verifies folder boundaries.

### Phase 3: Backend Foundation
- **T-301 | Backend Core Config, Structured Logging & Async EventBus**
  - **Objective**: Build `config.py`, `core/events.py`, `core/exceptions.py`, and `core/logging.py`.
  - **Detailed Actions**: Implement `pydantic-settings` config, `structlog` rotating logs, and typed async `EventBus`.
  - **Primary / Supporting**: Backend Dev / Software Architect
  - **Owned Files**: `backend/app/config.py`, `backend/app/core/`
  - **Inputs**: T-202 | **Outputs**: Core runtime utilities | **Deps**: T-202 | **Integration**: All backend modules
  - **Libs**: `pydantic-settings`, `structlog` | **Priority**: P0 | **Difficulty**: Medium | **Size**: S
  - **Acceptance Criteria**: Events dispatch asynchronously with zero circular imports.
  - **Testing & Review**: Unit tests for EventBus pub/sub & exception handling; Reviewer sign-off.

- **T-302 | SQLite WAL Database Engine, Alembic & Repositories**
  - **Objective**: Implement async SQLAlchemy engine (WAL mode), all 12 ORM tables, and Repository interfaces/impls.
  - **Detailed Actions**: Write `persistence/database.py`, `models.py`, initial Alembic migration, and `I*Repository` ports.
  - **Primary / Supporting**: Backend Dev / Software Architect
  - **Owned Files**: `backend/app/persistence/`, `backend/alembic/`
  - **Inputs**: T-201, T-301 | **Outputs**: Migrated SQLite schema & repo implementations | **Deps**: T-201, T-301 | **Integration**: Tracking, Entities, Sessions, Maps, Navigation
  - **Libs**: `SQLAlchemy`, `aiosqlite`, `alembic` | **Priority**: P0 | **Difficulty**: High | **Size**: L
  - **Acceptance Criteria**: `WAL` pragma active; indexes on `(session_id, timestamp)` and `(entity_id, timestamp)` verified.
  - **Testing & Review**: Async integration tests against temp SQLite DB; Reviewer checks repo isolation.

- **T-303 | PositionProvider Port, Ingestion Pipeline & Stale Watchdog**
  - **Objective**: Build `IPositionProvider`, packet validation, deduplication, out-of-order guard, and stale watchdog.
  - **Detailed Actions**: Implement `modules/providers/interfaces.py`, `modules/tracking/service.py`, `POST /api/v1/ingest/position`, and `X-API-Key` guard.
  - **Primary / Supporting**: Backend Dev / Senior Code Reviewer
  - **Owned Files**: `backend/app/modules/providers/`, `backend/app/modules/tracking/`, `backend/app/api/routers/ingest.py`
  - **Inputs**: T-201, T-302 | **Outputs**: Ingestion endpoint & live state manager | **Deps**: T-201, T-302 | **Integration**: Providers, Sessions, WebSocket
  - **Libs**: `fastapi`, `pydantic` | **Priority**: P0 | **Difficulty**: High | **Size**: L
  - **Acceptance Criteria**: Duplicate seq ignored; out-of-order updates preserve `latest_positions`; entity marks `STALE` after timeout.
  - **Testing & Review**: Unit tests for all edge cases (NaN, duplicate, out-of-order, stale transition); Reviewer sign-off.

- **T-304 | Entity/Capability APIs & WebSocket Live Broadcaster**
  - **Objective**: Expose Entity/Profile/Settings REST endpoints and `/ws/v1/live` fan-out stream.
  - **Detailed Actions**: Build `modules/entities/`, `modules/telemetry/`, `api/ws.py`, and health endpoint.
  - **Primary / Supporting**: Backend Dev / Software Architect
  - **Owned Files**: `backend/app/modules/entities/`, `backend/app/modules/telemetry/`, `backend/app/api/`
  - **Inputs**: T-303 | **Outputs**: Complete core REST + WS API | **Deps**: T-303 | **Integration**: Frontend WS & REST clients
  - **Libs**: `fastapi`, `uvicorn` | **Priority**: P0 | **Difficulty**: Medium | **Size**: M
  - **Acceptance Criteria**: Connected WS clients receive `entity.position_updated` and `entity.status_changed` < 150ms.
  - **Testing & Review**: `httpx.AsyncClient` REST & WebSocket integration tests; Reviewer sign-off.

### Phase 4: Frontend Foundation
- **T-401 | Design System Tokens & Responsive App Shell (12-Screen Nav)**
  - **Objective**: Build CSS design system (dark/light, `tabular-nums`, anti-AI-slop) and responsive desktop/mobile shell.
  - **Detailed Actions**: Implement `shared/styles/`, navigation rail/bottom bar, drawer/bottom sheet primitives, and Connection Status strip.
  - **Primary / Supporting**: UI/UX Designer & Frontend Dev / Prompt Engineer
  - **Owned Files**: `frontend/src/shared/styles/`, `frontend/src/shared/ui/`, `frontend/src/app/`
  - **Inputs**: T-202, Section 13 Specs | **Outputs**: Responsive layout shell | **Deps**: T-202 | **Integration**: All frontend feature views
  - **Libs**: `react`, `react-router`, `lucide-react` | **Priority**: P0 | **Difficulty**: Medium | **Size**: M
  - **Acceptance Criteria**: Clean layout at 375px mobile and 1440px desktop; zero hardcoded drone labels.
  - **Testing & Review**: Vitest component tests; UI/UX & Reviewer visual/code review.

- **T-402 | Typed API Client, Reconnecting WebSocket & Zustand/Query Stores**
  - **Objective**: Implement REST client, TanStack Query setup, auto-reconnecting WS client, and Zustand live store.
  - **Detailed Actions**: Create `shared/api/`, `shared/ws/`, and `features/tracking/store.ts` using `useShallow`.
  - **Primary / Supporting**: Frontend Dev / Software Architect
  - **Owned Files**: `frontend/src/shared/api/`, `frontend/src/shared/ws/`, `frontend/src/features/tracking/`
  - **Inputs**: T-201, T-401 | **Outputs**: Data & live-stream plumbing | **Deps**: T-201, T-401 | **Integration**: Backend `/api/v1` & `/ws/v1/live`
  - **Libs**: `zustand`, `@tanstack/react-query` | **Priority**: P0 | **Difficulty**: Medium | **Size**: M
  - **Acceptance Criteria**: WS reconnects with exponential backoff on drop and triggers REST resync.
  - **Testing & Review**: Mocked WS disconnect/reconnect unit tests; Reviewer sign-off.

- **T-403 | PWA Offline App-Shell & Caching Rules**
  - **Objective**: Configure `vite-plugin-pwa` for reliable offline browser reload.
  - **Detailed Actions**: Configure Workbox manifest and cache rules excluding `/api/*`, `/ws/*`, and `/maps/tiles/*`.
  - **Primary / Supporting**: Frontend Dev / Senior Code Reviewer
  - **Owned Files**: `frontend/vite.config.ts`, `frontend/public/`
  - **Inputs**: T-401 | **Outputs**: Installable offline PWA build | **Deps**: T-401 | **Integration**: Local browser offline mode
  - **Libs**: `vite-plugin-pwa` | **Priority**: P1 | **Difficulty**: Low | **Size**: S
  - **Acceptance Criteria**: Production build loads UI shell when network is offline.
  - **Testing & Review**: Offline build & SW registration check; Reviewer sign-off.

### Phase 5: Simulated Data Integration
- **T-501 | SimulatedPositionProvider & Multi-Entity Test Streams**
  - **Objective**: Implement configurable simulator emitting vehicle, drone-like, and lat/lon-only streams.
  - **Detailed Actions**: Build `providers/simulator.py` with linear/circle/waypoint generators and start/stop control API.
  - **Primary / Supporting**: Backend Dev / Prompt Engineer
  - **Owned Files**: `backend/app/modules/providers/simulator.py`
  - **Inputs**: T-303 | **Outputs**: Hardware-free live data generator | **Deps**: T-303 | **Integration**: Ingestion & WS stream
  - **Libs**: `asyncio` | **Priority**: P0 | **Difficulty**: Medium | **Size**: M
  - **Acceptance Criteria**: Streams 1–10 Hz valid `LocationUpdate` packets across multiple capability profiles.
  - **Testing & Review**: Unit tests verifying packet rate and profile accuracy; Reviewer sign-off.

- **T-502 | Dynamic Telemetry Panel & End-to-End Live Integration**
  - **Objective**: Build capability-driven Telemetry Panel and Entity Management UI connected to Simulator + Backend.
  - **Detailed Actions**: Implement `features/telemetry/` widget mapper (`numeric`, `gauge`, `compass`, `badge`) and `features/entities/` CRUD views.
  - **Primary / Supporting**: Frontend Dev / UI/UX Designer
  - **Owned Files**: `frontend/src/features/telemetry/`, `frontend/src/features/entities/`
  - **Inputs**: T-304, T-402, T-501 | **Outputs**: Adaptive live telemetry & entity UI | **Deps**: T-304, T-402, T-501 | **Integration**: Backend WS & `/api/v1/entities`
  - **Libs**: `react`, `zustand`, `@tanstack/react-query` | **Priority**: P0 | **Difficulty**: Medium | **Size**: M
  - **Acceptance Criteria**: Lat/Lon-only entity shows only coordinates; vehicle/drone profiles adapt automatically; missing values show `N/A`.
  - **Testing & Review**: Component tests with partial/empty telemetry payloads; Reviewer sign-off.

### Phase 6: Mapping and Geospatial Foundation
- **T-601 | Offline Map Package Manager & HTTP Range Server (Backend)**
  - **Objective**: Store/import `.pmtiles` & `.mbtiles` packages and serve byte-range requests offline.
  - **Detailed Actions**: Implement `modules/maps/` (`IMapPackageRepository`, `ITileReader`, `/api/v1/maps`, `/maps/tiles/{id}`).
  - **Primary / Supporting**: Backend Dev / Software Architect
  - **Owned Files**: `backend/app/modules/maps/`, `backend/app/api/routers/maps.py`
  - **Inputs**: T-302 | **Outputs**: Local offline tile & package API | **Deps**: T-302 | **Integration**: Frontend MapLibre + PMTiles
  - **Libs**: `fastapi` | **Priority**: P0 | **Difficulty**: Medium | **Size**: M
  - **Acceptance Criteria**: HTTP `206 Partial Content` range responses work offline; invalid files rejected cleanly.
  - **Testing & Review**: Range-header & file-validation tests; Reviewer sign-off.

- **T-602 | MapLibre GL JS + PMTiles Viewport & Live Tracking Layers (Frontend)**
  - **Objective**: Render offline 2D map behind `IMapAdapter`, plus live markers, heading arrows, trails, and Map Management UI.
  - **Detailed Actions**: Implement `features/map/` (`MapLibreAdapter`, `pmtiles` protocol, Vite worker URL) and live GeoJSON trail layer.
  - **Primary / Supporting**: Frontend Dev / UI/UX Designer
  - **Owned Files**: `frontend/src/features/map/`, `frontend/src/features/settings/` (Map Mgmt tab)
  - **Inputs**: T-402, T-601 | **Outputs**: Interactive 2D offline tracking map | **Deps**: T-402, T-601 | **Integration**: Backend `/maps/tiles/{id}` & WS live store
  - **Libs**: `maplibre-gl`, `pmtiles` | **Priority**: P0 | **Difficulty**: High | **Size**: L
  - **Acceptance Criteria**: Offline map pans/zooms smoothly with OSM attribution; markers & trails update live with zero internet.
  - **Testing & Review**: Adapter unit tests + manual offline verification; Reviewer sign-off.

### Phase 7: Tracking, History and Replay
- **T-701 | Session Recording, Batched Persistence & GPX/GeoJSON Exporters (Backend)**
  - **Objective**: Implement `SessionService`, batched `position_records` writer, replay query endpoint, and `ISessionExporter`.
  - **Detailed Actions**: Build `modules/sessions/`, `exporters/gpx.py`, `exporters/geojson.py`, and session REST endpoints.
  - **Primary / Supporting**: Backend Dev / Senior Code Reviewer
  - **Owned Files**: `backend/app/modules/sessions/`, `backend/app/api/routers/sessions.py`
  - **Inputs**: T-303 | **Outputs**: Full session lifecycle, replay API & GPX/GeoJSON downloads | **Deps**: T-303 | **Integration**: Tracking events & Frontend Sessions UI
  - **Libs**: `gpxpy` | **Priority**: P0 | **Difficulty**: Medium | **Size**: M
  - **Acceptance Criteria**: Valid GPX 1.1 & GeoJSON exported; stride/pagination works on large sessions; restart recovers active sessions safely.
  - **Testing & Review**: Exporter schema tests & batched write durability tests; Reviewer sign-off.

- **T-702 | Session History, Details & Deterministic Replay UI (Frontend)**
  - **Objective**: Build Sessions list, Session Details, Export buttons, and `1x–10x` Replay Scrubber synchronized with Map & Telemetry.
  - **Detailed Actions**: Implement `features/sessions/` replay clock engine and map trajectory playback layer.
  - **Primary / Supporting**: Frontend Dev / UI/UX Designer
  - **Owned Files**: `frontend/src/features/sessions/`
  - **Inputs**: T-602, T-701 | **Outputs**: Complete History & Replay feature | **Deps**: T-602, T-701 | **Integration**: Backend sessions/export APIs & MapAdapter
  - **Libs**: `react`, `zustand`, `maplibre-gl` | **Priority**: P0 | **Difficulty**: Medium | **Size**: L
  - **Acceptance Criteria**: Play/Pause/Scrub/Speed (`1x–10x`) moves marker along historical trail and updates dynamic telemetry accurately.
  - **Testing & Review**: Replay clock interpolation unit tests; Reviewer sign-off.

### Phase 8: Navigation Foundation
- **T-801 | Navigation Profiles & DirectLineRouteProvider (Backend)**
  - **Objective**: Implement `NavigationProfile` CRUD, `IRouteProvider` port, and `DirectLineRouteProvider`.
  - **Detailed Actions**: Build `modules/navigation/` geodesic distance/bearing/leg/ETA calculator and `/api/v1/navigation/*` endpoints.
  - **Primary / Supporting**: Backend Dev / Software Architect
  - **Owned Files**: `backend/app/modules/navigation/`, `backend/app/api/routers/navigation.py`
  - **Inputs**: T-302 | **Outputs**: Modular navigation API | **Deps**: T-302 | **Integration**: Frontend Navigation UI
  - **Libs**: `pydantic` | **Priority**: P1 | **Difficulty**: Medium | **Size**: M
  - **Acceptance Criteria**: Calculates multi-waypoint geodesic routes per `NavigationProfile`; swapping `IRouteProvider` requires zero API changes.
  - **Testing & Review**: Geodesic math accuracy & API tests; Reviewer sign-off.

- **T-802 | Navigation Interface, Waypoint Picker & Route Details UI (Frontend)**
  - **Objective**: Build destination/waypoint map picker, `NavigationProfile` selector, route overlay, and Route Details screen.
  - **Detailed Actions**: Implement `features/navigation/` interacting with `IMapAdapter` and `/api/v1/navigation/route`.
  - **Primary / Supporting**: Frontend Dev / UI/UX Designer
  - **Owned Files**: `frontend/src/features/navigation/`
  - **Inputs**: T-602, T-801 | **Outputs**: Interactive route planning UI | **Deps**: T-602, T-801 | **Integration**: MapAdapter & Backend navigation API
  - **Libs**: `react`, `maplibre-gl` | **Priority**: P1 | **Difficulty**: Medium | **Size**: M
  - **Acceptance Criteria**: User selects waypoints/destination on offline map and views route line, distance, and ETA.
  - **Testing & Review**: Navigation store & route-state unit tests; Reviewer sign-off.

### Phase 9: Real Hardware Integration *(Requires External Hardware)*
- **T-901 | Raspberry Pi Ground Receiver Adapter (`RPiGatewayProvider`)**
  - **Objective**: Integrate real Raspberry Pi + Visual-INS Ground Receiver stream into `IPositionProvider`.
  - **Detailed Actions**: Implement protocol adapter (per ADR/unresolved decision #1), map RPi fields to `LocationUpdate` v1.0, add reconnect/buffering & live diagnostics.
  - **Primary / Supporting**: Backend Dev / Software Architect
  - **Owned Files**: `backend/app/modules/providers/rpi_gateway.py`
  - **Inputs**: T-303, Ground Receiver Protocol Spec | **Outputs**: Live hardware position adapter | **Deps**: T-303 (and hardware link availability) | **Integration**: Core tracking pipeline
  - **Libs**: `pyserial` or `aiomqtt` or `httpx` (per chosen transport) | **Priority**: P0 (for field launch) | **Difficulty**: High | **Size**: L
  - **Acceptance Criteria**: Real RPi coordinates stream onto offline map, handle receiver disconnect/reconnect cleanly, and never leak vendor fields into core.
  - **Testing & Review**: Captured-packet replay tests + live bench verification; Reviewer sign-off.

### Phase 10: Testing, Hardening and MVP Release
- **T-1001 | Offline Resilience, Security Audit & MVP E2E Acceptance Suite**
  - **Objective**: Execute full E2E verification across all 6 offline failure scenarios, security checks, and 10 Hz load test.
  - **Detailed Actions**: Run Playwright E2E suite, test network cuts/backend restarts, validate `X-API-Key` & input bounds, verify backup/restore, sign off MVP checklist.
  - **Primary / Supporting**: Senior Code Reviewer / CTO, Backend Dev, Frontend Dev
  - **Owned Files**: `backend/tests/integration/`, `frontend/tests/e2e/`
  - **Inputs**: All MVP Phases (1–8, plus Phase 9 if hardware ready) | **Outputs**: MVP Acceptance & Security Report | **Deps**: T-702, T-802 (and T-901 for field sign-off) | **Integration**: Full stack
  - **Libs**: `pytest`, `vitest`, `playwright`, `httpx` | **Priority**: P0 | **Difficulty**: High | **Size**: L
  - **Acceptance Criteria**: 100% pass on Section 33 MVP Acceptance Checklist; zero P0/P1 defects.
  - **Testing & Review**: Automated E2E + manual offline failure matrix verification.

---

## 29. Task Dependencies and Critical Path

```mermaid
flowchart LR
    T101 --> T201
    T101 --> T202
    T202 --> T301 --> T302
    T201 --> T302 --> T303 --> T304
    T202 --> T401 --> T402
    T201 --> T402
    T401 --> T403
    T303 --> T501
    T304 --> T502
    T402 --> T502
    T501 --> T502
    T302 --> T601 --> T602
    T402 --> T602
    T303 --> T701 --> T702
    T602 --> T702
    T302 --> T801 --> T802
    T602 --> T802
    T303 --> T901
    T702 --> T1001
    T802 --> T1001
    T901 -.->|Field Release| T1001
```

- **Critical Path**: `T-101` → `T-201` → `T-302` → `T-303` → `T-304` → `T-502` → `T-602` → `T-702` → `T-1001`.
- **Milestones**:
  - **M1 (Foundation Ready)**: `T-201`, `T-202` complete (contracts frozen).
  - **M2 (Live Simulated Stack)**: `T-304`, `T-402`, `T-502` complete (live dynamic telemetry flowing end-to-end).
  - **M3 (Offline Map & Replay Complete)**: `T-602`, `T-702` complete (full tracking, offline maps, replay, GPX/GeoJSON).
  - **M4 (MVP Software Complete)**: `T-802`, `T-1001` software acceptance passed (ready for field hardware plug-in).
  - **M5 (Field Hardware Operational)**: `T-901` + `T-1001` field sign-off passed.
- **Parallelizable Work**: Once `T-201` is frozen, Backend (`T-301`–`T-304`) and Frontend (`T-401`–`T-403`) execute fully in parallel. Similarly, `T-601`, `T-701`, and `T-801` run in parallel on the backend.
- **Hardware-Required Tasks**: **Only `T-901`** requires physical Raspberry Pi / Ground Receiver hardware; **100% of Phases 1–8** build and verify cleanly using `SimulatedPositionProvider`.
- **Definition of Done (DoD)**: Code obeys module boundary rules, passes `ruff`/`tsc` with zero errors, includes unit/integration tests, passes Senior Code Reviewer inspection, and updates no unrelated modules.

---

## 30. Testing Strategy

| Level | Tooling | Scope & Boundaries |
|---|---|---|
| **Contract Tests** | `pytest` + JSON fixtures | Validate `LocationUpdate` v1.0, partial telemetry, and WS event serialization. |
| **Backend Unit Tests** | `pytest` + `pytest-asyncio` | Deduplication, out-of-order protection, stale detection, geodesic routing math, GPX/GeoJSON exporters. |
| **Backend Integration** | `pytest` + `httpx.AsyncClient` | SQLite WAL repositories, REST endpoints, WebSocket broadcasting, HTTP `206` PMTiles range responses. |
| **Frontend Unit/Comp** | `vitest` | Zustand store selectors, replay clock interpolation, Dynamic Telemetry Panel with missing/partial fields. |
| **Offline & E2E Tests** | `playwright` + Manual Matrix | Offline browser reload (PWA), 10 Hz live tracking stability, backend restart recovery, all 6 failure scenarios. |

---

## 31. Architectural Decision Register

### 31.1 Classification Summary
- **Confirmed Requirements**: Device-agnostic domain, Python backend + React web frontend, offline-first operation, 2D map MVP, GPX/GeoJSON export, dynamic capability-based telemetry, fixed 7-agent AI models.
- **Recommended Decisions**: Modular Monolith (FastAPI), SQLite WAL + SQLAlchemy Async, MapLibre GL JS + PMTiles, Zustand + TanStack Query, `vite-plugin-pwa`, `DirectLineRouteProvider` for MVP navigation.
- **Assumptions**: Host device runs Python 3.11+ and a modern WebGL-capable browser; initial test region map extract fits locally (< 500 MB); Raspberry Pi outputs final WGS84 geographic coordinates (`EPSG:4326`).
- **Future Requirements**: 3D maps & 3D trajectories, OSRM/Valhalla road routing, multi-entity fleet coordination, device command/control plugins.

### 31.2 Formal Architectural Decision Records (ADRs)

| ID | Title | Decision | Consequences & Migration Path |
|---|---|---|---|
| **ADR-01** | Modular Monolith vs. Microservices | **Modular Monolith** (FastAPI) | Simple local deployment on laptop/mini PC; zero inter-service latency; internal ports allow extracting services later if ever needed. |
| **ADR-02** | SQLite WAL vs. PostgreSQL/PostGIS | **SQLite WAL** via SQLAlchemy Async | Zero database server setup; portable single-file backups; Repository pattern preserves clean upgrade path to PostGIS. |
| **ADR-03** | MapLibre + PMTiles vs. Leaflet/Raster | **MapLibre GL JS + PMTiles** | Hardware-accelerated vector rendering, HTTP Range tile serving without external tile server daemon, native 3D support later. |
| **ADR-04** | Contract-First Pydantic + TypeScript | **Frozen JSON/OpenAPI Schemas** | Unblocks parallel Frontend & Backend AI agents from Phase 2 onward. |
| **ADR-05** | PWA App Shell Caching | **`vite-plugin-pwa`** | Prevents blank screens during local Wi-Fi or backend drops while bypassing cache for live `/api` & `/ws`. |

---

## 32. Risks and Unresolved Questions

### 32.1 Technical Risks
- **R-01 (High)**: Ground Receiver transport protocol not yet finalized → *Mitigation*: Strictly isolated inside `T-901` (`IPositionProvider`); Phases 1–8 develop against `SimulatedPositionProvider`.
- **R-02 (Medium)**: 10+ Hz updates causing React UI lag on mobile browsers → *Mitigation*: Update MapLibre GeoJSON source directly via ref/imperative adapter + throttle React telemetry panel state with Zustand `useShallow`.
- **R-03 (Medium)**: SQLite write lock under rapid bursts → *Mitigation*: Enable WAL mode + batch `position_records` commits every 250 ms.

### 32.2 Unresolved Decisions (With A/B/C/D Options & Recommended Defaults)

1. **Ground Receiver ↔ Backend Communication Protocol (`T-901` only)**
   - **A)** Local HTTP REST push (`POST /api/v1/ingest/position`) *(Recommended Default — language-agnostic, trivial for any gateway script)*
   - **B)** Direct USB/Serial UART (`pyserial`) into Python backend
   - **C)** Local MQTT broker (`aiomqtt`)
   - **D)** Raw UDP/TCP socket stream
   - *Impact*: Affects **only** `backend/app/modules/providers/rpi_gateway.py` (`T-901`). Zero impact on Phases 1–8.

2. **Local Operator Authentication Mode**
   - **A)** No UI login; `X-API-Key` required on Ingestion endpoint only *(Recommended Default for rapid field testing)*
   - **B)** Full username/password + JWT login on all UI/API routes
   - **C)** Simple shared PIN lock screen
   - **D)** Mutual TLS certificates on LAN
   - *Impact*: Affects `core/security.py` middleware and `settings/` UI only.

3. **Test Region Offline Map Packaging**
   - **A)** Pre-generated `.pmtiles` vector extract from OpenStreetMap *(Recommended Default)*
   - **B)** Existing `.mbtiles` archive (converted via `pmtiles convert` or read via `MBTilesTileReader`)
   - **C)** Local raster `.png` tile directory
   - **D)** Vector GeoJSON-only basemap
   - *Impact*: Affects `T-601` map importer & `T-602` style URL only.

---

## 33. MVP Acceptance Checklist

- [ ] **Device-Agnostic Verified**: Vehicles, drones, robots, and minimal lat/lon-only trackers work using the same core pipeline and UI without device-specific code.
- [ ] **Dynamic Telemetry Verified**: UI renders only declared capabilities; missing fields display `N/A` and are never fabricated.
- [ ] **Zero-Internet Offline Verified**: Full app (PWA shell, PMTiles map, SQLite DB, tracking, replay, GPX/GeoJSON export, direct routing) works with internet completely disabled.
- [ ] **Live 10 Hz Tracking Verified**: Simulated provider streams smoothly to MapLibre markers, trails, and Telemetry Panel via WebSocket.
- [ ] **Resilience & Stale Verified**: Duplicate/out-of-order packets handled cleanly; provider disconnect triggers `STALE` → `OFFLINE`; backend restart preserves SQLite data.
- [ ] **History, Replay & Export Verified**: Sessions record, replay at `1x–10x`, and export valid GPX 1.1 & GeoJSON files.
- [ ] **Navigation Foundation Verified**: Waypoints/destination selectable on offline map with accurate geodesic distance, bearing, and ETA.
- [ ] **Quality & Modularity Verified**: `pytest`, `vitest`, `ruff`, and `tsc` pass; all 9 Architectural Acceptance Scenarios hold; Senior Code Reviewer signs off.

---

## 34. Future Roadmap (Post-MVP)

1. **Phase 11 — Pluggable Road & Robotics Routing**: Add `OSRMRouteProvider` / `ValhallaRouteProvider` (road & pedestrian) and obstacle-aware `GridPathRouteProvider` (robotics) behind `IRouteProvider`.
2. **Phase 12 — 3D Maps & Altitude Trajectories**: Activate MapLibre 3D terrain/DEM, building extrusions, altitude-colored 3D paths, and 3D waypoints.
3. **Phase 13 — Multi-Entity Fleet & Geofencing**: Simultaneous multi-provider fleet tracking, group filters, and polygon geofence alerts.
4. **Phase 14 — Device Control Plugins**: Optional, sandboxed command-and-control extensions cleanly separated from the core tracking platform.
