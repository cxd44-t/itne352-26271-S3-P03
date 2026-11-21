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


def display_reference_list(title: str, entries: List[str]) -> None:
    """Print a reference list such as categories, areas, or ingredients."""
    print(f"
--- {title} ({len(entries)}) ---")
    for entry in entries:
        print(f"  - {entry}")
    print("----------------------------
")


def handle_two_step_flow(
    sock: socket.socket,
    buffer: bytearray,
    command_prefix: str,
    prompt_label: str,
) -> None:
    """Execute a two-step search/filter flow followed by ID selection for full details."""
    term = input(f"Enter {prompt_label}: ").strip()
    if not term:
        print("Input cannot be empty.")
        return

    send_command(sock, f"{command_prefix}:{term}")
    resp = receive_response(sock, buffer)
    if resp.get("status") != "ok":
        print(f"Error [{resp.get('code', 'ERR')}]: {resp.get('message', 'Unknown error')}")
        return

    summaries = resp.get("data", [])
    display_summary_list(summaries)
    if not summaries:
        return

    selection = input("Select number (1-N) or enter Recipe ID (or press Enter to cancel): ").strip()
    if not selection:
        return

    chosen_id = selection
    if selection.isdigit():
        num = int(selection)
        if 1 <= num <= len(summaries):
            chosen_id = summaries[num - 1].get("id", selection)

    send_command(sock, f"GET_DETAILS:{chosen_id}")
    detail_resp = receive_response(sock, buffer)
    if detail_resp.get("status") != "ok":
        print(f"Error [{detail_resp.get('code', 'ERR')}]: {detail_resp.get('message', 'Unknown error')}")
        return

    display_recipe_details(detail_resp.get("data", {}))


def run_session(sock: socket.socket, client_name: str) -> None:
    """Perform handshake and run the interactive menu loop."""
    buffer = bytearray()
    send_command(sock, f"CLIENT_NAME:{client_name}")
    handshake_resp = receive_response(sock, buffer)
    if handshake_resp.get("status") != "ok":
        print(f"Handshake failed: {handshake_resp.get('message', 'Unknown error')}")
        return
    print(f"Connected to server as '{client_name}'.")

    while True:
        print(MENU_TEXT)
        choice = input("Select an option: ").strip()

        if choice.lower() == "quit":
            send_command(sock, "QUIT")
            bye_resp = receive_response(sock, buffer)
            print(f"Server: {bye_resp.get('data', {}).get('message', 'BYE')}")
            break

        if choice == "1.1":
            handle_two_step_flow(sock, buffer, "SEARCH_NAME", "recipe name keyword")
        elif choice == "1.2":
            handle_two_step_flow(sock, buffer, "FILTER_CAT", "category")
        elif choice == "1.3":
            handle_two_step_flow(sock, buffer, "FILTER_AREA", "area (cuisine)")
        elif choice == "1.4":
            handle_two_step_flow(sock, buffer, "FILTER_ING", "main ingredient")
        elif choice == "1.5":
            send_command(sock, "RANDOM")
            resp = receive_response(sock, buffer)
            if resp.get("status") == "ok":
                display_recipe_details(resp.get("data", {}))
            else:
                print(f"Error [{resp.get('code', 'ERR')}]: {resp.get('message', 'Unknown error')}")
        elif choice == "2.1":
            send_command(sock, "LIST_CATEGORIES")
            resp = receive_response(sock, buffer)
            if resp.get("status") == "ok":
                display_reference_list("Categories", resp.get("data", []))
            else:
                print(f"Error [{resp.get('code', 'ERR')}]: {resp.get('message', 'Unknown error')}")
        elif choice == "2.2":
            send_command(sock, "LIST_AREAS")
            resp = receive_response(sock, buffer)
            if resp.get("status") == "ok":
                display_reference_list("Areas", resp.get("data", []))
            else:
                print(f"Error [{resp.get('code', 'ERR')}]: {resp.get('message', 'Unknown error')}")
        elif choice == "2.3":
            send_command(sock, "LIST_INGREDIENTS")
            resp = receive_response(sock, buffer)
            if resp.get("status") == "ok":
                display_reference_list("Ingredients", resp.get("data", []))
            else:
                print(f"Error [{resp.get('code', 'ERR')}]: {resp.get('message', 'Unknown error')}")
        else:
            print("Invalid menu choice. Please choose 1.1-1.5, 2.1-2.3, or Quit.")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the TCP client."""
    parser = argparse.ArgumentParser(description="Phase 1 Recipe Discovery TCP Client")
    parser.add_argument(
        "--host",
        type=str,
        required=True,
        help="Server IP address to connect to",
    )
    parser.add_argument(
        "--port",
        type=int,
        required=True,
        help="Server TCP port number",
    )
    parser.add_argument(
        "--name",
        type=str,
        required=True,
        help="Client name used for handshake and output filenames",
    )
    return parser.parse_args()


def main() -> None:
    """Connect to the TCP server and start the client session."""
    args = parse_args()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((args.host, args.port))
        run_session(sock, args.name)
    except (OSError, ConnectionError, json.JSONDecodeError) as exc:
        print(f"Connection/protocol error: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("
Client interrupted by user.")
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
