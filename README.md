# itne352-26271-S3-P03

# Team
- **Team Members:** Tamer Alhaj, Omar Alhanafi
- **GitHub Usernames:** cxdr44-t, omarr-ahmed

# Overview
This project implements a multithreaded Recipe Discovery System featuring a Python TCP server and command-line client[cite: 1]. The system fetches reference lists and recipe data via a hybrid architecture using TheMealDB API and local reference storage, ensuring concurrent client requests are safely handled with multi-threading and thread synchronization locks[cite: 2, 6].

# How to Run
*(Instructions will be updated in Phase 1)*

# Protocol Design

### 1. Action Table
| Option / Action | Request Format | Response Format |
| :--- | :--- | :--- |
| **Handshake** | `CLIENT_NAME:<name>\n` | `ACK\n` |
| **1.1 Search by name** | `SEARCH_NAME:<query>\n` | List of up to 15 recipes (ID, name, thumbnail) or error |
| **1.2 Filter by category** | `FILTER_CAT:<category>\n` | List of up to 15 recipes (ID, name, thumbnail) or error |
| **1.3 Filter by area** | `FILTER_AREA:<area>\n` | List of up to 15 recipes (ID, name, thumbnail) or error |
| **1.4 Filter by ingredient** | `FILTER_ING:<ingredient>\n` | List of up to 15 recipes (ID, name, thumbnail) or error |
| **1.5 Random recipe** | `RANDOM\n` | Full recipe details (instructions, area, category, ingredients) |
| **2.1 List categories** | `LIST_CATEGORIES\n` | Cached list of all categories |
| **2.2 List areas** | `LIST_AREAS\n` | Cached list of all areas |
| **2.3 List ingredients** | `LIST_INGREDIENTS\n` | Cached list of all ingredients |
| **Quit** | `QUIT\n` | `BYE\n` (closes connection cleanly)[cite: 2] |

### 2. Message Format and Boundary Decision
- **Format:** Plain text delimited by newline characters (`\n`), structured with command prefixes.
- **Message Boundary Decision:** Because TCP is a continuous byte stream and recipe instructions contain internal line breaks, each command request and response payload will be explicitly framed or prefixed with a length indicator or transmitted cleanly until a delimiter sequence (`\n\n`) marks the end of a multi-line body, preventing fragmentation issues.

### 3. Error Responses
1. `ERR: UNKNOWN_OPTION` — Sent when a client inputs a menu choice that does not exist.
2. `ERR: INVALID_ID` — Sent when a selected recipe ID cannot be resolved or is out of range.
3. `ERR: API_TIMEOUT` — Sent when the upstream data source fails to respond in time.

### 4. Diagrams

#### Two-Step Search Sequence Diagram (Option 1.1)
```mermaid
sequenceDiagram
    participant Client
    participant Server
    participant TheMealDB API
    Client->>Server: SEARCH_NAME:chicken
    Server->>TheMealDB API: HTTP GET search query
    TheMealDB API--Y Server: JSON list of recipes
    Server--Y Client: List of max 15 recipes (ID, name, thumb)
    Client->>Server: GET_DETAILS:52772
    Server->>TheMealDB API: HTTP GET lookup by ID
    TheMealDB API--Y Server: Full recipe details
    Server--Y Client: Full ingredients, measures, & instructions
```
