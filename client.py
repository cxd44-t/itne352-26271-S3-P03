"""Command-line TCP client for Phase 2 Recipe Discovery System."""

import argparse
import json
import os
import socket
import sys
from typing import Any, Dict, List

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


def sanitize_filename_part(value: str) -> str:
    """Return a filesystem-safe identifier for output file names."""
    cleaned = "".join(ch for ch in value.strip() if ch.isalnum() or ch in ("_", "-", "."))
    return cleaned or "client"


def save_result_json(client_name: str, option: str, group_id: str, displayed_data: Any) -> str:
    """Save exact displayed result data to <client_name>_<option>_<group_ID>.json."""
    safe_client = sanitize_filename_part(client_name)
    safe_opt = sanitize_filename_part(option)
    safe_group = sanitize_filename_part(group_id)
    filename = f"{safe_client}_{safe_opt}_{safe_group}.json"
    with open(filename, "w", encoding="utf-8") as handle:
        json.dump(displayed_data, handle, indent=2, ensure_ascii=False)
    return filename


def send_command(sock: socket.socket, command_str: str) -> None:
    """Send a framed command string to the server."""
    sock.sendall((command_str + END_MARKER).encode("utf-8"))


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


def format_summary_list(items: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Return up to 15 summary items matching what is displayed to the user."""
    return [
        {
            "id": str(item.get("id", "")),
            "name": str(item.get("name", "")),
            "thumbnail": str(item.get("thumbnail", "")),
        }
        for item in items[:15]
    ]


def display_summary_list(shown_items: List[Dict[str, str]]) -> None:
    """Print up to 15 recipe summaries clearly."""
    if not shown_items:
        print("No matching recipes found.")
        return
    print(f"Found {len(shown_items)} recipe(s) (max 15 shown):")
    for idx, item in enumerate(shown_items, start=1):
        print(f"  {idx}. [{item['id']}] {item['name']} | Thumbnail: {item['thumbnail']}")


def display_recipe_details(details: Dict[str, Any]) -> None:
    """Print full recipe details including ingredients and multi-line instructions."""
    print("\n--- Recipe Details ---")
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
    print("----------------------\n")


def display_reference_list(title: str, entries: List[str]) -> None:
    """Print a reference list such as categories, areas, or ingredients."""
    print(f"\n--- {title} ({len(entries)}) ---")
    for entry in entries:
        print(f"  - {entry}")
    print("----------------------------\n")


def handle_two_step_flow(
    sock: socket.socket,
    buffer: bytearray,
    command_prefix: str,
    option_code: str,
    prompt_label: str,
    client_name: str,
    group_id: str,
) -> None:
    """Execute a two-step search/filter flow, save JSON files, and fetch full details."""
    term = input(f"Enter {prompt_label}: ").strip()
    if not term:
        print("Input cannot be empty.")
        return

    send_command(sock, f"{command_prefix}:{term}")
    resp = receive_response(sock, buffer)
    if resp.get("status") != "ok":
        print(f"Error [{resp.get('code', 'ERR')}]: {resp.get('message', 'Unknown error')}")
        return

    shown_summaries = format_summary_list(resp.get("data", []))
    display_summary_list(shown_summaries)
    save_result_json(client_name, option_code, group_id, shown_summaries)
    if not shown_summaries:
        return

    selection = input("Select number (1-N) or enter Recipe ID (or press Enter to cancel): ").strip()
    if not selection:
        return

    chosen_id = selection
    if selection.isdigit() and 1 <= int(selection) <= len(shown_summaries):
        chosen_id = shown_summaries[int(selection) - 1]["id"]

    send_command(sock, f"GET_DETAILS:{chosen_id}")
    detail_resp = receive_response(sock, buffer)
    if detail_resp.get("status") != "ok":
        print(f"Error [{detail_resp.get('code', 'ERR')}]: {detail_resp.get('message', 'Unknown error')}")
        return

    details = detail_resp.get("data", {})
    display_recipe_details(details)
    save_result_json(client_name, f"{option_code}_details", group_id, details)


def _handle_menu_choice(
    choice: str,
    sock: socket.socket,
    buffer: bytearray,
    client_name: str,
    group_id: str,
) -> None:
    """Handle one menu action and write the displayed output to a JSON file."""
    two_step_map = {
        "1.1": ("SEARCH_NAME", "recipe name keyword"),
        "1.2": ("FILTER_CAT", "category"),
        "1.3": ("FILTER_AREA", "area (cuisine)"),
        "1.4": ("FILTER_ING", "main ingredient"),
    }
    if choice in two_step_map:
        prefix, label = two_step_map[choice]
        handle_two_step_flow(sock, buffer, prefix, choice, label, client_name, group_id)
        return

    ref_map = {
        "2.1": ("LIST_CATEGORIES", "Categories"),
        "2.2": ("LIST_AREAS", "Areas"),
        "2.3": ("LIST_INGREDIENTS", "Ingredients"),
    }
    if choice == "1.5":
        send_command(sock, "RANDOM")
        resp = receive_response(sock, buffer)
        if resp.get("status") == "ok":
            details = resp.get("data", {})
            display_recipe_details(details)
            save_result_json(client_name, "1.5", group_id, details)
        else:
            print(f"Error [{resp.get('code', 'ERR')}]: {resp.get('message', 'Unknown error')}")
    elif choice in ref_map:
        cmd, title = ref_map[choice]
        send_command(sock, cmd)
        resp = receive_response(sock, buffer)
        if resp.get("status") == "ok":
            entries = list(resp.get("data", []))
            display_reference_list(title, entries)
            save_result_json(client_name, choice, group_id, entries)
        else:
            print(f"Error [{resp.get('code', 'ERR')}]: {resp.get('message', 'Unknown error')}")
    else:
        print("Invalid menu choice. Please choose 1.1-1.5, 2.1-2.3, or Quit.")


def run_session(sock: socket.socket, client_name: str, group_id: str) -> None:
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
        _handle_menu_choice(choice, sock, buffer, client_name, group_id)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the TCP client."""
    parser = argparse.ArgumentParser(description="Phase 2 Recipe Discovery TCP Client")
    parser.add_argument("--host", type=str, required=True, help="Server IP address to connect to")
    parser.add_argument("--port", type=int, required=True, help="Server TCP port number")
    parser.add_argument("--name", type=str, required=True, help="Client name for handshake and files")
    parser.add_argument(
        "--group-id",
        type=str,
        default=os.environ.get("GROUP_ID", "01"),
        help="Group ID used in output filenames (default: 01)",
    )
    return parser.parse_args()


def main() -> None:
    """Connect to the TCP server and start the client session."""
    args = parse_args()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((args.host, args.port))
        run_session(sock, args.name, args.group_id)
    except (OSError, ConnectionError, json.JSONDecodeError) as exc:
        print(f"Connection/protocol error: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nClient interrupted by user.")
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()
