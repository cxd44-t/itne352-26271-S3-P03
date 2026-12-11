# Team
- **Team Members:** Tamer Alhaj, Omar Alhanafi
- **GitHub Usernames:** cxd44-t, omarr-ahmed

# Overview
This project implements a multithreaded Recipe Discovery System featuring a Python TCP server and command-line client. In Phase 3, the system serves recipe queries from the live TheMealDB API and reference lists from `reference_<group_ID>.json` (fetched once at startup), with one thread per client, `threading.Lock` synchronization, thread-aware logging, and per-client JSON output files.

# How to Run
Run all components from a terminal (CMD, PowerShell, or bash) with command-line arguments rather than the VS Code Run button or double-clicking files. Never hard-code `localhost` in the final version.

### Requirements
- Python 3 standard library (`argparse`, `json`, `logging`, `os`, `re`, `socket`, `sys`, `threading`, `typing`).
- `requests` (install with `pip install -r requirements.txt`).

### Start the Server
```bash
python server.py --host 0.0.0.0 --port 12000 --group-id 03
```

### Start the Client
```bash
python client.py --host <server_IP> --port 12000 --name alice --group-id 03
```

# Protocol Design

## 1. Action Table
For options 1.1–1.4, the server first returns up to 15 matching items (ID, name, thumbnail URL), and the client then requests full recipe details by ID. Options 1.5 and 2.1–2.3 return their results in a single step.

| Option / Action | Request Format | Response Format |
|---|---|---|
| Handshake | `CLIENT_NAME:<name>` (framed with `\n<<END>>\n`) | JSON status object confirming client handshake |
| 1.1 Search by name | `SEARCH_NAME:<query>` | Step 1: Up to 15 recipes (ID, name, thumbnail URL) or error; Step 2: `GET_DETAILS:<id>` -> full recipe details |
| 1.2 Filter by category | `FILTER_CAT:<category>` | Step 1: Up to 15 recipes (ID, name, thumbnail URL) or error; Step 2: `GET_DETAILS:<id>` -> full recipe details |
| 1.3 Filter by area | `FILTER_AREA:<area>` | Step 1: Up to 15 recipes (ID, name, thumbnail URL) or error; Step 2: `GET_DETAILS:<id>` -> full recipe details |
| 1.4 Filter by ingredient | `FILTER_ING:<ingredient>` | Step 1: Up to 15 recipes (ID, name, thumbnail URL) or error; Step 2: `GET_DETAILS:<id>` -> full recipe details |
| 1.5 Random recipe | `RANDOM` | Full recipe details directly (ID, name, category, area, thumbnail, ingredients with measures, instructions) |
| 2.1 List categories | `LIST_CATEGORIES` | List of all categories |
| 2.2 List areas | `LIST_AREAS` | List of all areas |
| 2.3 List ingredients | `LIST_INGREDIENTS` | List of all ingredients |
| Quit | `QUIT` | `BYE` confirmation and clean socket close |

## 2. Message Format and Boundary Decision
**Format:** UTF-8 encoded JSON response payloads and text command strings structured with command prefixes (`COMMAND:argument`).

**Message Boundary Decision:** Because TCP is a byte stream and does not preserve message boundaries while recipe instructions contain internal line breaks, every message is terminated with the explicit delimiter `\n<<END>>\n` and accumulated in a receive buffer until the delimiter is found. This prevents partial reads and multi-line instruction truncation.

## 3. Error Responses
Errors are returned as framed JSON objects (`{"status": "error", "code": "<code>", "message": "<details>"}`) using these codes:
- `UNKNOWN_OPTION` — Unrecognized command or invalid menu selection.
- `INVALID_ID` — Missing recipe ID or no matching recipe found for `GET_DETAILS`.
- `INVALID_INPUT` — Input fails the regex check (e.g. empty name, non-numeric ID, ingredient with more than one word) or malformed request data.
- `EMPTY_REQUEST` — Blank command received.
- `NO_RESULTS` — TheMealDB returned no results (`meals` is null).
- `API_ERROR` — TheMealDB timeout, connection problem, or HTTP error.
- `SERVER_ERROR` — The server cannot read its reference file.

**List-Fields Decision:** List responses contain only `id`, `name`, and `thumbnail` for at most 15 recipes; full details are sent only after the user selects one recipe.

## 4. Diagrams

### Two-Step Search Sequence Diagram (Option 1.1)
```mermaid
sequenceDiagram
    participant Client
    participant Server
    participant DataSource

    Client->>Server: CLIENT_NAME:alice
    Server-->>Client: Handshake OK
    Client->>Server: SEARCH_NAME:chicken
    Server->>DataSource: search_by_name("chicken")
    DataSource-->>Server: Up to 15 summaries (id, name, thumbnail)
    Server-->>Client: Recipe list (max 15)
    Client->>Server: GET_DETAILS:52772
    Server->>DataSource: get_details("52772")
    DataSource-->>Server: Full recipe details and ingredients
    Server-->>Client: Full recipe details
```

### One-Step Random Recipe Sequence Diagram (Option 1.5)
```mermaid
sequenceDiagram
    participant Client
    participant Server
    participant DataSource

    Client->>Server: RANDOM
    Server->>DataSource: get_random()
    DataSource-->>Server: Full recipe details and ingredients
    Server-->>Client: Full recipe details
```

### Server Flowchart
```mermaid
flowchart TD
    A[Start Server and Load DataSource] --> B[Bind host and port and Listen]
    B --> C[Accept Client Connection]
    C --> D[Spawn Client Thread]
    D --> E[Receive Framed Message Until Delimiter]
    E --> F{Client Disconnected?}
    F -- Yes --> G[Close Client Socket in finally and Log]
    F -- No --> H[Parse Command and Validate Input]
    H --> I{QUIT?}
    I -- Yes --> J[Send BYE and Close Socket in finally]
    I -- No --> K[Query data_source.py Under Lock and Build Response]
    K --> L[Send Framed Response]
    L --> E
```

# Feature Status
- Handshake (`CLIENT_NAME`): Done
- 1.1 Search recipes by name: Done
- 1.2 Filter recipes by category: Done
- 1.3 Filter recipes by area (cuisine): Done
- 1.4 Filter recipes by ingredient: Done
- 1.5 Random recipe: Done
- 2.1 List all categories: Done
- 2.2 List all areas: Done
- 2.3 List all ingredients: Done
- Quit & clean disconnect: Done
- One thread per client & `threading.Lock` synchronization: Done
- Per-client JSON output files (`<client_name>_<option>_<group_ID>.json`): Done
- Live TheMealDB data and reference file `reference_<group_ID>.json`: Done
- API error handling (timeout, HTTP error, no results): Done
- Regex validation on client and server: Done

# Shared State and Locks

| Shared Item | Why It Is Shared | Lock Protecting It |
|---|---|---|
| `active_clients` (`set` of active client sessions) in `server.py` | Accessed and mutated concurrently by multiple client handler threads on connect, handshake, disconnect, and `QUIT` | `clients_lock` (`threading.Lock`) |
| `reference_<group_ID>.json` file in `data_source.py` | Written once at startup and read concurrently by client threads serving reference lists | `RecipeDataSource._lock` (`threading.Lock`) |
| Server logging stream in `server.py` | Written concurrently by the main accept thread and per-client worker threads | `log_lock` (`threading.Lock`) |

# Two-Machine Test
- **Server machine:** Windows laptop, Wi-Fi IP `192.168.100.12`, started with `python server.py --host 0.0.0.0 --port 12000 --group-id 03`.
- **Client:** Connected to `192.168.100.12:12000` (the real Wi-Fi IP, not `localhost`). Search, details, random, and quit worked, and the server log showed the connection from `192.168.100.12`.
- **Network Mode:** Wi-Fi (same network).
- **Second machine:** Not tested yet. The client will run on a second machine at the demo.
- **Problems Solved:** None so far.

![Server log](capture.png)

# Additional Work
None.
--
# Contributions and AI Use

| Member | Work |
|---|---|
| Tamer Alhaj | Protocol design, diagrams, `server.py`, `client.py` |
| Omar Alhanafi | `data_source.py`, Phase 3 changes, README |

| Phase | Tool | Used for | What we took | What we checked |
|---|---|---|---|---|
| Phase 0–1 | ChatGPT | Understanding TCP client-server communication, message framing, and protocol design | Explanations and suggestions for improving the protocol structure | Verified the protocol design against the project requirements |
| Phase 1–2 | ChatGPT | Understanding Python threading, synchronization, and socket handling | Conceptual guidance and debugging suggestions | Tested concurrent client connections and verified synchronization |
| Phase 2–3 | ChatGPT | Understanding API integration, JSON handling, and error handling | Explanations and troubleshooting suggestions | Tested API responses, error handling, and recipe retrieval |
| Phase 0–3 | ChatGPT | Documentation and README preparation | Suggestions for documentation structure, formatting, and diagrams | Reviewed all documentation against the actual project implementation |

**AI Usage Statement:** AI tools were used as supplementary learning, troubleshooting, and documentation resources throughout development. All suggestions were reviewed by the team, and implementation decisions and final testing were performed by the team members.
# Version History
- `phase-0` (v0): Initial protocol design and diagrams in `README.md`.
- `phase-1` (v1): Single-threaded TCP server, CLI client, and sample `data_source.py` layer.
- `phase-2` (v2): Multithreaded server (one thread per client), `threading.Lock` synchronization, thread names and client addresses in logs, and per-client JSON output files.
- `phase-3` (v3): Live TheMealDB data, reference file, API error handling, and regex validation.
