# Copart Auction Recorder

This project captures live (or simulated) Copart auction bid activity, persists it to a
SQLite database, and stores associated vehicle photos. It ships with a simple command
line interface for recording lots and reviewing previously stored auctions.

> **Note**
> Live access to Copart websockets may require authentication tokens that are not part of
> this repository. The code automatically falls back to a deterministic simulator when no
> websocket URL is configured.

## Project layout

```
src/
├── cli.py                 # Command line entry point
├── config.py              # Environment-driven configuration
├── db/
│   ├── database.py        # SQLite helpers and schema definition
│   └── models.py          # Typed records shared across layers
├── ingestion/
│   ├── copart_client.py   # Websocket/simulated bid stream client
│   └── recorder.py        # Orchestrates ingestion, storage, and media
└── media/
    └── downloader.py      # Download and persist vehicle images
```

All runtime artefacts are written beneath the repository root:

- `data/ann.db`: SQLite database containing auctions, bids, and photo metadata.
- `media/<lot-number>/`: Local cache of vehicle imagery, organised by lot.

## Installation

Python 3.11+ is recommended.

1. Create and activate a virtual environment (optional but encouraged):

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

2. Install optional dependencies if you plan to ingest live data:

   ```bash
   pip install websockets
   ```

   The standard library is sufficient for the simulator and media downloads.

## Configuration

Settings are controlled through environment variables (with sensible defaults):

| Variable | Description | Default |
| --- | --- | --- |
| `ANN_DATABASE_PATH` | Location of the SQLite database file. | `data/ann.db` |
| `ANN_MEDIA_ROOT` | Directory where photos are stored. | `media` |
| `ANN_COPART_WS_URL` | Websocket endpoint for live Copart bids. When unset the simulator is used. | _None_ |
| `ANN_COPART_API_BASE` | Reserved for future REST enrichment calls. | _None_ |
| `ANN_RATE_LIMIT_SECONDS` | Delay applied between inbound bid messages. | `0.5` |

All directories are created on first use.

## Usage

### Recording an auction lot

Run the CLI via `python -m src.cli record` and provide the target lot number. The command
returns once a "final" bid event is observed or the optional duration expires.

```bash
python -m src.cli record 12345678
```

Limit the recording window to a specific duration (in seconds):

```bash
python -m src.cli record 12345678 --duration 120
```

### Reviewing stored auctions

List all recorded auctions with their current status and final prices:

```bash
python -m src.cli review
```

Inspect a single lot to view the captured bid history and downloaded photos:

```bash
python -m src.cli review --lot 12345678
```

## Extending for live ingestion

- Provide a valid `ANN_COPART_WS_URL` pointing at the official Copart websocket endpoint.
- Optionally implement additional parsing within `src/ingestion/copart_client.py` to match
  Copart's payloads (authentication headers, subscription format, etc.).
- Replace or augment the simulator with REST polling by extending `CopartClient`.

The ingestion stack is asynchronous, making it straightforward to run parallel lot
recordings by instantiating multiple `AuctionRecorder` instances in your own coroutine
supervisor.

## Development notes

- The database schema enforces referential integrity between auctions, bids, and photos.
- Each photo is stored once per lot and deduplicated using a hash of its download URL.
- The CLI can be used as a reference implementation; integrate the underlying modules into
  other services (e.g. REST APIs) as needed.
