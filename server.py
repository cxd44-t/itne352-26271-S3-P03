"""Single-threaded TCP server for Phase 1 Recipe Discovery System."""

import argparse
import json
import logging
import socket
from typing import Any, Dict, Tuple

from data_source import DataSourceError, RecipeDataSource

END_MARKER = "\n<<END>>\n"
MAX_BUFFER_BYTES = 65536

logger = logging.getLogger("recipe_server")


def configure_logging() -> None:
    """Configure root/server logging with timestamps and log levels."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def encode_message(payload: Dict[str, Any]) -> bytes:
    """Serialize a dictionary as JSON and append the protocol end marker."""
    raw = json.dumps(payload, ensure_ascii=False)
    return (raw + END_MARKER).encode("utf-8")


def send_framed_message(conn: socket.socket, payload: Dict[str, Any]) -> None:
    """Send an entire framed message reliably over a TCP socket."""
    data = encode_message(payload)
    conn.sendall(data)


def recv_framed_message(conn: socket.socket, buffer: bytearray) -> Tuple[str, bool]:
    """Read from socket until END_MARKER is found; return (message, client_disconnected)."""
    marker_bytes = END_MARKER.encode("utf-8")
    while True:
        idx = buffer.find(marker_bytes)
        if idx != -1:
            raw_msg = bytes(buffer[:idx]).decode("utf-8")
            del buffer[: idx + len(marker_bytes)]
            return raw_msg, False

        if len(buffer) > MAX_BUFFER_BYTES:
            raise ValueError("Incoming message exceeded maximum allowed size")

        chunk = conn.recv(4096)
        if not chunk:
            return "", True
        buffer.extend(chunk)


def make_error(code: str, message: str) -> Dict[str, Any]:
    """Build a standardized protocol error response dictionary."""
    return {"status": "error", "code": code, "message": message}


def handle_request(raw_line: str, ds: RecipeDataSource, client_name: str) -> Tuple[Dict[str, Any], str, bool]:
    """Parse and execute a client protocol message; return (response, updated_name, should_quit)."""
    line = raw_line.strip()
    if not line:
        return make_error("EMPTY_REQUEST", "Empty request received"), client_name, False

    if ":" in line:
        command, arg = line.split(":", 1)
        command = command.strip().upper()
        arg = arg.strip()
    else:
        command = line.strip().upper()
        arg = ""

    if command == "CLIENT_NAME":
        if not arg:
            return make_error("INVALID_INPUT", "Client name cannot be empty"), client_name, False
        safe_name = "".join(ch for ch in arg if ch.isalnum() or ch in ("_", "-")) or "client"
        logger.info("Client handshake completed: name=%s", safe_name)
        return {"status": "ok", "type": "handshake", "data": {"name": safe_name}}, safe_name, False

    if command == "QUIT":
        logger.info("Client %s requested QUIT", client_name)
        return {"status": "ok", "type": "bye", "data": {"message": "BYE"}}, client_name, True

    if command == "SEARCH_NAME":
        if not arg:
            return make_error("INVALID_INPUT", "Search query is required"), client_name, False
        results = ds.search_by_name(arg)
        return {"status": "ok", "type": "list", "option": "1.1", "data": results}, client_name, False

    if command == "FILTER_CAT":
        if not arg:
            return make_error("INVALID_INPUT", "Category is required"), client_name, False
        results = ds.filter_by("category", arg)
        return {"status": "ok", "type": "list", "option": "1.2", "data": results}, client_name, False

    if command == "FILTER_AREA":
        if not arg:
            return make_error("INVALID_INPUT", "Area is required"), client_name, False
        results = ds.filter_by("area", arg)
        return {"status": "ok", "type": "list", "option": "1.3", "data": results}, client_name, False

    if command == "FILTER_ING":
        if not arg:
            return make_error("INVALID_INPUT", "Ingredient is required"), client_name, False
        results = ds.filter_by("ingredient", arg)
        return {"status": "ok", "type": "list", "option": "1.4", "data": results}, client_name, False

    if command == "GET_DETAILS":
        if not arg:
            return make_error("INVALID_ID", "Recipe ID is required"), client_name, False
        details = ds.get_details(arg)
        if details is None:
            return make_error("INVALID_ID", f"No recipe found for ID '{arg}'"), client_name, False
        return {"status": "ok", "type": "details", "data": details}, client_name, False

    if command == "RANDOM":
        details = ds.get_random()
        if details is None:
            return make_error("NO_RESULTS", "No recipes available"), client_name, False
        return {"status": "ok", "type": "details", "option": "1.5", "data": details}, client_name, False

    if command == "LIST_CATEGORIES":
        refs = ds.get_reference_lists()
        return {"status": "ok", "type": "reference", "option": "2.1", "data": refs["categories"]}, client_name, False

    if command == "LIST_AREAS":
        refs = ds.get_reference_lists()
        return {"status": "ok", "type": "reference", "option": "2.2", "data": refs["areas"]}, client_name, False

    if command == "LIST_INGREDIENTS":
        refs = ds.get_reference_lists()
        return {"status": "ok", "type": "reference", "option": "2.3", "data": refs["ingredients"]}, client_name, False

    return make_error("UNKNOWN_OPTION", f"Unknown command '{command}'"), client_name, False


def serve_client(conn: socket.socket, addr: Tuple[str, int], ds: RecipeDataSource) -> None:
    """Handle one client connection sequentially until QUIT or disconnect."""
    client_name = f"{addr[0]}_{addr[1]}"
    buffer = bytearray()
    logger.info("Client connected from %s:%d", addr[0], addr[1])
    try:
        while True:
            raw_msg, disconnected = recv_framed_message(conn, buffer)
            if disconnected:
                logger.info("Client %s (%s:%d) disconnected", client_name, addr[0], addr[1])
                break

            try:
                response, client_name, should_quit = handle_request(raw_msg, ds, client_name)
            except (ValueError, KeyError, TypeError) as exc:
                logger.warning("Request handling error from %s: %s", client_name, exc)
                response = make_error("INVALID_INPUT", "Malformed request data")
                should_quit = False

            send_framed_message(conn, response)
            if should_quit:
                break
    except (ConnectionResetError, BrokenPipeError, OSError) as exc:
        logger.warning("Socket error with client %s (%s:%d): %s", client_name, addr[0], addr[1], exc)
    finally:
        try:
            conn.close()
        except OSError:
            pass
        logger.info("Closed connection for %s (%s:%d)", client_name, addr[0], addr[1])


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the TCP server."""
    parser = argparse.ArgumentParser(description="Phase 1 Recipe Discovery TCP Server")
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host IP address to bind (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        required=True,
        help="TCP port number to listen on",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default="sample_data",
        help="Directory containing sample JSON files (default: sample_data)",
    )
    return parser.parse_args()


def main() -> None:
    """Start the single-threaded TCP server and accept client connections."""
    configure_logging()
    args = parse_args()

    try:
        data_source = RecipeDataSource(data_dir=args.data_dir)
    except DataSourceError as exc:
        logger.error("Failed to initialize data source: %s", exc)
        return

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        server_sock.bind((args.host, args.port))
        server_sock.listen(5)
        logger.info("Server listening on %s:%d", args.host, args.port)

        while True:
            conn, addr = server_sock.accept()
            serve_client(conn, addr, data_source)
    except KeyboardInterrupt:
        logger.info("Server shutdown requested via keyboard interrupt")
    except OSError as exc:
        logger.error("Server socket error: %s", exc)
    finally:
        try:
            server_sock.close()
        except OSError:
            pass
        logger.info("Server socket closed")


if __name__ == "__main__":
    main()

phase1_code/client
"""Command-line TCP client for Phase 1 Recipe Discovery System."""

import argparse
import json
import socket
import sys
from typing import Any, Dict, List, Tuple

END_MARKER = "\n<<END>>\n"

MENU_TEXT = """
=== Recipe Discovery Menu ===
1.1 - Search recipes by name
1.2 - Filter recipes by category
1.3 - Filter recipes by area (cuisine)
1.4 - Filter recipes by one main ingredient
1.5 - Random recipe
2.1 - List all categories
2.2 - List all areas
2.3 - List all ingredients
Quit - Close connection cleanly
==============================
"""


def send_command(sock: socket.socket, command_str: str) -> None:
    """Send a framed command string to the server."""
    payload = (command_str + END_MARKER).encode("utf-8")
    sock.sendall(payload)


def receive_response(sock: socket.socket, buffer: bytearray) -> Dict[str, Any]:
    """Receive framed JSON response from server across TCP chunks."""
    marker_bytes = END_MARKER.encode("utf-8")
    while True:
        idx = buffer.find(marker_bytes)
        if idx != -1:
            raw_json = bytes(buffer[:idx]).decode("utf-8")
            del buffer[: idx + len(marker_bytes)]
            return json.loads(raw_json)

        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("Server closed the connection unexpectedly")
        buffer.extend(chunk)


def display_summary_list(items: List[Dict[str, str]]) -> None:
    """Print up to 15 recipe summaries clearly."""
    if not items:
        print("No matching recipes found.")
        return
    print(f"Found {len(items)} recipe(s) (max 15 shown):")
    for idx, item in enumerate(items[:15], start=1):
        meal_id = item.get("id", "")
        name = item.get("name", "")
        thumb = item.get("thumbnail", "")
        print(f"  {idx}. [{meal_id}] {name} | Thumbnail: {thumb}")


def display_recipe_details(details: Dict[str, Any]) -> None:
    """Print full recipe details including ingredients and multi-line instructions."""
    print("
--- Recipe Details ---")
    print(f"ID:       {details.get('id', '')}")
    print(f"Name:     {details.get('name', '')}")
    print(f"Category: {details.get('category', '')}")
    print(f"Area:     {details.get('area', '')}")
    print(f"Thumb:    {details.get('thumbnail', '')}")
    print("Ingredients:")
    for pair in details.get("ingredients", []):
        ing = pair.get("ingredient", "")
        msr = pair.get("measure", "")
        print(f"  - {ing}: {msr}".rstrip(": "))
    print("Instructions:")
    print(details.get("instructions", ""))
    print("----------------------
")
