# Graduation Project

A drone telemetry, tracking, and flight management system consisting of a **Backend** service and a **Flutter Frontend** application.

## Repository Structure

```text
graduation-project/
├── backend/                 # Backend services (API, telemetry processing, etc.)
└── frontend/                # Flutter cross-platform client
    └── lib/
        ├── main.dart
        ├── app/             # App entry widget, routing, theme, DI setup
        ├── core/            # Shared utilities, constants, extensions, errors
        ├── shared/
        │   ├── domain/      # Domain models & abstract repository contracts
        │   └── data/
        │       ├── platform/     # Python & Android native bridge (Pigeon / EventChannel)
        │       ├── sources/      # Simulator & real telemetry data sources
        │       ├── repositories/ # Repository implementations
        │       ├── database/     # Drift SQLite database
        │       └── preferences/  # Local preferences storage
        └── features/
            ├── map/
            ├── drone_tracking/
            ├── telemetry_dashboard/
            ├── flight_history/
            ├── flight_replay/
            ├── offline_maps/
            ├── data_export/
            ├── connection/
            └── settings/
```

## Getting Started

### Frontend (Flutter)

```bash
cd frontend
flutter pub get
flutter run
```

### Backend

See [`backend/README.md`](backend/README.md) for backend setup instructions.
