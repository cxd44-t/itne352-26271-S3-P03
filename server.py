"""Multithreaded TCP server for Recipe Discovery System (Phase 3)."""

import argparse
import json
import logging
import re
import socket
import threading
from typing import Any, Dict, Optional, Set, Tuple

from data_source import (
    ApiError,
    DataSourceError,
    NoResultsError,
    RecipeDataSource,
)

END_MARKER = "\n<<END>>\n"
MAX_BUFFER_BYTES = 65536

COMMAND_PATTERN = re.compile(r"[A-Z_]{3,20}")
ARG_PATTERNS = {
    "CLIENT_NAME": re.compile(r"[A-Za-z0-9_.-]{1,20}"),
    "SEARCH_NAME": re.compile(r"[A-Za-z][A-Za-z '-]{0,39}"),
    "FILTER_CAT": re.compile(r"[A-Za-z][A-Za-z ]{0,29}"),
    "FILTER_AREA": re.compile(r"[A-Za-z][A-Za-z ]{0,29}"),
    "FILTER_ING": re.compile(r"[A-Za-z]{2,30}(_[A-Za-z]{2,30})*"),
    "GET_DETAILS": re.compile(r"[0-9]{1,10}"),
}
NO_ARG_COMMANDS = {
    "RANDOM", "LIST_CATEGORIES", "LIST_AREAS", "LIST_INGREDIENTS", "QUIT"
}

logger = logging.getLogger("recipe_server")

active_clients: Set[str] = set()
clients_lock = threading.Lock()
log_lock = threading.Lock()


def configure_logging() -> None:
    """Configure server logging with timestamps, thread name, and log level."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] [%(threadName)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def log_info(msg: str, *args: Any) -> None:
    """Thread-safe info log helper."""
    with log_lock:
        logger.info(msg, *args)


def log_warning(msg: str, *args: Any) -> None:
    """Thread-safe warning log helper."""
    with log_lock:
        logger.warning(msg, *args)


def log_error(msg: str, *args: Any) -> None:
    """Thread-safe error log helper."""
    with log_lock:
        logger.error(msg, *args)


def encode_message(payload: Dict[str, Any]) -> bytes:
    """Serialize a dictionary as JSON and append the protocol end marker."""
    raw = json.dumps(payload, ensure_ascii=False)
    return (raw + END_MARKER).encode("utf-8")


def send_framed_message(conn: socket.socket, payload: Dict[str, Any]) -> None:
    """Send an entire framed message reliably over a TCP socket."""
    conn.sendall(encode_message(payload))


def recv_framed_message(
    conn: socket.socket, buffer: bytearray
) -> Tuple[str, bool]:
    """Read until END_MARKER is found; return (message, disconnected)."""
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


def validate_request(command: str, arg: str) -> Optional[Dict[str, Any]]:
    """Check a request with regular expressions; return an error or None."""
    if not COMMAND_PATTERN.fullmatch(command):
        return make_error("UNKNOWN_OPTION", f"Unknown command '{command}'")
    pattern = ARG_PATTERNS.get(command)
    if pattern is not None:
        if not pattern.fullmatch(arg):
            return make_error("INVALID_INPUT", f"Invalid value for {command}")
        return None
    if command in NO_ARG_COMMANDS:
        if arg:
            return make_error("INVALID_INPUT", f"{command} takes no value")
        return None
    return make_error("UNKNOWN_OPTION", f"Unknown command '{command}'")


def _register_client(
    addr: Tuple[str, int], new_name: str, old_key: str
) -> Tuple[str, str]:
    """Register the client name under clients_lock; return (name, key)."""
    safe_name = "".join(
        ch for ch in new_name if ch.isalnum() or ch in ("_", "-", ".")
    ) or "client"
    label = f"{safe_name}@{addr[0]}:{addr[1]}"
    with clients_lock:
        active_clients.discard(old_key)
        active_clients.add(label)
    return safe_name, label


def _run_query(command: str, arg: str, ds: RecipeDataSource) -> Dict[str, Any]:
    """Execute recipe or reference commands against RecipeDataSource."""
    list_commands = {
        "SEARCH_NAME": ("1.1", lambda: ds.search_by_name(arg)),
        "FILTER_CAT": ("1.2", lambda: ds.filter_by("category", arg)),
        "FILTER_AREA": ("1.3", lambda: ds.filter_by("area", arg)),
        "FILTER_ING": ("1.4", lambda: ds.filter_by("ingredient", arg)),
    }
    if command in list_commands:
        opt, fn = list_commands[command]
        return {"status": "ok", "type": "list", "option": opt, "data": fn()}

    if command == "GET_DETAILS":
        details = ds.get_details(arg)
        if details is None:
            return make_error("INVALID_ID", f"No recipe found for ID '{arg}'")
        return {"status": "ok", "type": "details", "data": details}

    if command == "RANDOM":
        details = ds.get_random()
        return {
            "status": "ok", "type": "details", "option": "1.5",
            "data": details,
        }

    ref_commands = {
        "LIST_CATEGORIES": ("2.1", "categories"),
        "LIST_AREAS": ("2.2", "areas"),
        "LIST_INGREDIENTS": ("2.3", "ingredients"),
    }
    if command in ref_commands:
        opt, key = ref_commands[command]
        refs = ds.get_reference_lists()
        return {
            "status": "ok", "type": "reference", "option": opt,
            "data": refs[key],
        }

    return make_error("UNKNOWN_OPTION", f"Unknown command '{command}'")


def _dispatch_query(
    command: str, arg: str, ds: RecipeDataSource
) -> Dict[str, Any]:
    """Run a query and turn data-layer errors into protocol errors."""
    try:
        return _run_query(command, arg, ds)
    except NoResultsError:
        log_info("No results for %s '%s'", command, arg)
        return make_error("NO_RESULTS", "No recipes found for your request")
    except ApiError as exc:
        log_warning("API error for %s '%s': %s", command, arg, exc)
        return make_error("API_ERROR", f"Recipe service problem: {exc}")
    except DataSourceError as exc:
        log_error("Data source error for %s: %s", command, exc)
        return make_error("SERVER_ERROR", "Server could not read its data")


def handle_request(
    raw_line: str,
    ds: RecipeDataSource,
    client_name: str,
    addr: Tuple[str, int],
    session_key: str,
) -> Tuple[Dict[str, Any], str, str, bool]:
    """Parse and run a client message; return (response, name, key, quit)."""
    line = raw_line.strip()
    if not line:
        error = make_error("EMPTY_REQUEST", "Empty request received")
        return error, client_name, session_key, False

    if ":" in line:
        command, arg = [part.strip() for part in line.split(":", 1)]
        command = command.upper()
    else:
        command, arg = line.upper(), ""

    error = validate_request(command, arg)
    if error is not None:
        log_warning("Rejected request from '%s': %s", client_name, line)
        return error, client_name, session_key, False

    if command == "CLIENT_NAME":
        safe_name, new_key = _register_client(addr, arg, session_key)
        log_info(
            "Handshake complete for client='%s' from %s:%d",
            safe_name, addr[0], addr[1],
        )
        return (
            {"status": "ok", "type": "handshake", "data": {"name": safe_name}},
            safe_name,
            new_key,
            False,
        )

    if command == "QUIT":
        log_info(
            "Client '%s' (%s:%d) requested QUIT",
            client_name, addr[0], addr[1],
        )
        return (
            {"status": "ok", "type": "bye", "data": {"message": "BYE"}},
            client_name,
            session_key,
            True,
        )

    return _dispatch_query(command, arg, ds), client_name, session_key, False


def _safe_handle(
    raw_msg: str,
    ds: RecipeDataSource,
    client_name: str,
    addr: Tuple[str, int],
    session_key: str,
) -> Tuple[Dict[str, Any], str, str, bool]:
    """Run handle_request and turn malformed data into an error reply."""
    try:
        return handle_request(raw_msg, ds, client_name, addr, session_key)
    except (ValueError, KeyError, TypeError) as exc:
        log_warning(
            "Invalid request from '%s' (%s:%d): %s",
            client_name, addr[0], addr[1], exc,
        )
        error = make_error("INVALID_INPUT", "Malformed request data")
        return error, client_name, session_key, False


def serve_client(
    conn: socket.socket, addr: Tuple[str, int], ds: RecipeDataSource
) -> None:
    """Serve one client in its own thread until QUIT or disconnect."""
    client_name = f"{addr[0]}_{addr[1]}"
    session_key = f"{client_name}@{addr[0]}:{addr[1]}"
    buffer = bytearray()

    with clients_lock:
        active_clients.add(session_key)

    log_info("Accepted connection from %s:%d", addr[0], addr[1])
    try:
        while True:
            raw_msg, disconnected = recv_framed_message(conn, buffer)
            if disconnected:
                log_info(
                    "Client '%s' (%s:%d) disconnected",
                    client_name, addr[0], addr[1],
                )
                break

            response, client_name, session_key, should_quit = _safe_handle(
                raw_msg, ds, client_name, addr, session_key
            )
            send_framed_message(conn, response)
            if should_quit:
                break
    except (ConnectionResetError, BrokenPipeError, OSError) as exc:
        log_warning(
            "Socket error for '%s' (%s:%d): %s",
            client_name, addr[0], addr[1], exc,
        )
    finally:
        with clients_lock:
            active_clients.discard(session_key)
        try:
            conn.close()
        except OSError:
            pass
        log_info(
            "Closed socket for '%s' (%s:%d)", client_name, addr[0], addr[1]
        )


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the multithreaded TCP server."""
    parser = argparse.ArgumentParser(
        description="Recipe Discovery TCP Server"
    )
    parser.add_argument(
        "--host", type=str, default="0.0.0.0",
        help="Host IP to bind (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port", type=int, required=True,
        help="TCP port number to listen on",
    )
    parser.add_argument(
        "--group-id", type=str, default="03",
        help="Group ID used in reference_<group_ID>.json",
    )
    return parser.parse_args()


def main() -> None:
    """Start the multithreaded TCP server and spawn a thread per client."""
    configure_logging()
    args = parse_args()

    try:
        log_info("Fetching reference lists from TheMealDB...")
        data_source = RecipeDataSource(group_id=args.group_id)
    except DataSourceError as exc:
        log_error("Failed to initialize data source: %s", exc)
        return

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    client_counter = 0

    try:
        server_sock.bind((args.host, args.port))
        server_sock.listen(10)
        log_info("Server listening on %s:%d", args.host, args.port)

        while True:
            conn, addr = server_sock.accept()
            client_counter += 1
            worker = threading.Thread(
                target=serve_client,
                args=(conn, addr, data_source),
                name=f"ClientThread-{client_counter}",
                daemon=True,
            )
            worker.start()
    except KeyboardInterrupt:
        log_info("Server shutdown requested via keyboard interrupt")
    except OSError as exc:
        log_error("Server socket error: %s", exc)
    finally:
        try:
            server_sock.close()
        except OSError:
            pass
        log_info("Server socket closed")


if __name__ == "__main__":
    main()
