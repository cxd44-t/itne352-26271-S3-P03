# Team
- **Team Members:** Tamer Alhaj, Omar Alhanafi
- **GitHub Usernames:** cxdr44-t, omarr-ahmed 

# Overview
This project implements a multithreaded Recipe Discovery System featuring a Python TCP server and command-line client . The system answers recipe queries from TheMealDB and local reference storage using a hybrid pattern, with concurrency and thread synchronization locks introduced across phases .

# How to Run
Run all components from a terminal (CMD, PowerShell, or bash) with command-line arguments rather than the VS Code Run button or double-clicking files. Never hard-code `localhost` in the final version .

### Requirements
- Python 3 standard library (`argparse`, `json`, `logging`, `socket`, `sys`, `os`, `random`, `typing`) .
- Sample data directory (`sample_data/`) containing `meals.json` and `reference.json` for Phase 1 testing.

### Start the Server
```bash
python server.py --host 0.0.0.0 --port 12000 --data-dir sample_data
```

### Start the Client
```bash
python client.py --host <server_IP> --port 12000 --name alice
```

# Protocol Design

## 1. Action Table
For options 1.1–1.4, the server first returns up to 15 matching items (ID, name, thumbnail URL), and the client then requests full recipe details by ID. Options 1.5 and 2.1–2.3 return their results in a single step.

| Option / Action | Request Format | Response Format |
|---|---|---|
| Handshake | `CLIENT_NAME:<name>` (framed with `\n<<END>>\n`) | JSON status object confirming client handshake |
| 1.1 Search by name | `SEARCH_NAME:<query>` | Step 1: Up to 15 recipes (ID, name, thumbnail URL) or error; Step 2: `GET_DETAILS:<id>` → full recipe details |
| 1.2 Filter by category | `FILTER_CAT:<category>` | Step 1: Up to 15 recipes (ID, name, thumbnail URL) or error; Step 2: `GET_DETAILS:<id>` → full recipe details |
| 1.3 Filter by area | `FILTER_AREA:<area>` | Step 1: Up to 15 recipes (ID, name, thumbnail URL) or error; Step 2: `GET_DETAILS:<id>` → full recipe details |
| 1.4 Filter by ingredient | `FILTER_ING:<ingredient>` | Step 1: Up to 15 recipes (ID, name, thumbnail URL) or error; Step 2: `GET_DETAILS:<id>` → full recipe details |
| 1.5 Random recipe | `RANDOM` | Full recipe details directly (ID, name, category, area, thumbnail, ingredients with measures, instructions) [cite: 2, 14] |
| 2.1 List categories | `LIST_CATEGORIES` | List of all categories |
| 2.2 List areas | `LIST_AREAS` | List of all areas |
| 2.3 List ingredients | `LIST_INGREDIENTS` | List of all ingredients |
| Quit | `QUIT` | `BYE` confirmation and clean socket close |

## 2. Message Format and Boundary Decision
**Format:** UTF-8 encoded JSON response payloads and newline/text command strings structured with command prefixes (`COMMAND:argument`).

**Message Boundary Decision:** Because TCP is a byte stream and does not preserve message boundaries while recipe instructions contain internal line breaks, every message is terminated with the explicit delimiter `\n<<END>>\n` and accumulated in a receive buffer until the delimiter is found. This prevents partial reads and multi-line instruction truncation.

## 3. Error Responses
- `ERR: UNKNOWN_OPTION` / `UNKNOWN_OPTION` — Returned when a client sends an unrecognized command or invalid menu selection.
- `ERR: INVALID_ID` / `INVALID_ID` — Returned when a requested recipe ID is missing, invalid, or not found.
- `ERR: API_TIMEOUT` / `INVALID_INPUT` — Returned when upstream data retrieval times out or request input is empty/malformed.

## 4. Diagrams

### Two-Step Search Sequence Diagram (Option 1.1)
```mermaid
sequenceDiagram
    participant Client
    participant Server
    participant DataSource

    Client->>Server: CLIENT_NAME:alice\n<<END>>\n
    Server-->>Client: Handshake OK\n<<END>>\n
    Client->>Server: SEARCH_NAME:chicken\n<<END>>\n
    Server->>DataSource: search_by_name("chicken")
    DataSource-->>Server: Up to 15 summaries (id, name, thumbnail)
    Server-->>Client: Recipe list (max 15)\n<<END>>\n
    Client->>Server: GET_DETAILS:52772\n<<END>>\n
    Server->>DataSource: get_details("52772")
    DataSource-->>Server: Full recipe details & ingredients
    Server-->>Client: Full recipe details\n<<END>>\n
```

### One-Step Random Recipe Sequence Diagram (Option 1.5)
```mermaid
sequenceDiagram
    participant Client
    participant Server
    participant DataSource

    Client->>Server: RANDOM\n<<END>>\n
    Server->>DataSource: get_random()
    DataSource-->>Server: Full recipe details & ingredients
    Server-->>Client: Full recipe details\n<<END>>\n
```

### Server Flowchart
```mermaid
flowchart TD
    A[Start Server & Load DataSource] --> B[Bind --host and --port & Listen]
    B --> C[Accept Client Connection]
    C --> D[Receive Framed Message Until Delimiter]
    D --> E{Client Disconnected?}
    E -- Yes --> F[Close Client Socket & Log]
    F --> C
    E -- No --> G[Parse Command & Validate Input]
    G --> H{QUIT?}
    H -- Yes --> I[Send BYE & Close Socket]
    I --> C
    H -- No --> J[Query data_source.py & Build Response]
    J --> K[Send Framed Response]
    K --> D
```
```
