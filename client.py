"""Command-line TCP client for the Recipe Discovery System (Phase 3)."""

import argparse
import json
import re
import socket
import sys
from typing import Any, Dict, List, Optional, Pattern

END_MARKER = "\n<<END>>\n"

MENU_PATTERN = re.compile(r"1\.[1-5]|2\.[1-3]|quit", re.IGNORECASE)
CLIENT_NAME_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,20}")
KEYWORD_PATTERN = re.compile(r"[A-Za-z][A-Za-z '-]{0,39}")
CATEGORY_AREA_PATTERN = re.compile(r"[A-Za-z][A-Za-z ]{0,29}")
INGREDIENT_PATTERN = re.compile(r"[A-Za-z]{2,30}(_[A-Za-z]{2,30})*")
SELECTION_PATTERN = re.compile(r"[0-9]{1,10}")

MENU_TEXT = """
=== Recipe Discovery Menu ===
1.1 - Search recipes by name
1.2 - Filter recipes by category
1.3 - Filter recipes by area (cuisine)
1.4 - Filter recipes by ingredient
1.5 - Random recipe
2.1 - List all categories
2.2 - List all areas
2.3 - List all ingredients
Quit - Close connection cleanly
==============================
"""


def sanitize_filename_part(value: str) -> str:
    """Return a filesystem-safe identifier for output file names."""
    cleaned = "".join(
        ch for ch in value.strip() if ch.isalnum() or ch in ("_", "-", ".")
    )
    return cleaned or "client"


def ask_valid(prompt: str, pattern: Pattern[str], hint: str) -> Optional[str]:
    """Ask the user for input and check it with a regular expression."""
    value = input(prompt).strip()
    if not value:
        return None
    if not pattern.fullmatch(value):
        print(f"Invalid input. {hint}")
        return None
    return value


def print_error(resp: Dict[str, Any]) -> None:
    """Print a protocol error response from the server."""
    code = resp.get("code", "ERR")
    print(f"Error [{code}]: {resp.get('message', 'Unknown error')}")


def save_result_json(
    client_name: str, option: str, group_id: str, displayed_data: Any
) -> str:
    """Save the displayed data to <client_name>_<option>_<group_ID>.json."""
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


def receive_response(
    sock: socket.socket, buffer: bytearray
) -> Dict[str, Any]:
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
        print(f"  {idx}. [{item['id']}] {item['name']}")
        print(f"      Thumbnail: {item['thumbnail']}")


def display_recipe_details(details: Dict[str, Any]) -> None:
    """Print full recipe details, ingredients and multi-line instructions."""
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


def _request_details(
    sock: socket.socket,
    buffer: bytearray,
    shown: List[Dict[str, str]],
    option_code: str,
    names: tuple,
) -> None:
    """Ask the user to pick a recipe from the list, then show its details."""
    selection = ask_valid(
        "Select number (1-N) or Recipe ID (Enter to cancel): ",
        SELECTION_PATTERN,
        "Use digits only.",
    )
    if selection is None:
        return
    chosen_id = selection
    if 1 <= int(selection) <= len(shown):
        chosen_id = shown[int(selection) - 1]["id"]

    send_command(sock, f"GET_DETAILS:{chosen_id}")
    detail_resp = receive_response(sock, buffer)
    if detail_resp.get("status") != "ok":
        print_error(detail_resp)
        return
    details = detail_resp.get("data", {})
    display_recipe_details(details)
    client_name, group_id = names
    save_result_json(client_name, f"{option_code}_details", group_id, details)


def handle_two_step_flow(
    sock: socket.socket,
    buffer: bytearray,
    command_prefix: str,
    option_code: str,
    input_rule: tuple,
    names: tuple,
) -> None:
    """Run a two-step search/filter: list (max 15), then recipe details."""
    label, pattern, hint = input_rule
    term = ask_valid(f"Enter {label}: ", pattern, hint)
    if term is None:
        return

    send_command(sock, f"{command_prefix}:{term}")
    resp = receive_response(sock, buffer)
    if resp.get("status") != "ok":
        print_error(resp)
        return

    shown_summaries = format_summary_list(resp.get("data", []))
    display_summary_list(shown_summaries)
    client_name, group_id = names
    save_result_json(client_name, option_code, group_id, shown_summaries)
    if shown_summaries:
        _request_details(sock, buffer, shown_summaries, option_code, names)


def _handle_menu_choice(
    choice: str,
    sock: socket.socket,
    buffer: bytearray,
    client_name: str,
    group_id: str,
) -> None:
    """Handle one menu action and write the displayed output to a JSON file."""
    letters = "Use letters and spaces only."
    two_step_map = {
        "1.1": ("SEARCH_NAME", ("recipe name keyword", KEYWORD_PATTERN,
                                "Use letters, spaces, ' or - only.")),
        "1.2": ("FILTER_CAT", ("category", CATEGORY_AREA_PATTERN, letters)),
        "1.3": ("FILTER_AREA", ("area (cuisine)", CATEGORY_AREA_PATTERN,
                                letters)),
        "1.4": ("FILTER_ING", ("one-word ingredient", INGREDIENT_PATTERN,
                               "One word only, e.g. chicken_breast.")),
    }
    if choice in two_step_map:
        prefix, rule = two_step_map[choice]
        handle_two_step_flow(
            sock, buffer, prefix, choice, rule, (client_name, group_id)
        )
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
            print_error(resp)
    elif choice in ref_map:
        cmd, title = ref_map[choice]
        send_command(sock, cmd)
        resp = receive_response(sock, buffer)
        if resp.get("status") == "ok":
            entries = list(resp.get("data", []))
            display_reference_list(title, entries)
            save_result_json(client_name, choice, group_id, entries)
        else:
            print_error(resp)


def run_session(sock: socket.socket, client_name: str, group_id: str) -> None:
    """Perform handshake and run the interactive menu loop."""
    buffer = bytearray()
    send_command(sock, f"CLIENT_NAME:{client_name}")
    handshake_resp = receive_response(sock, buffer)
    if handshake_resp.get("status") != "ok":
        print(f"Handshake failed: {handshake_resp.get('message', 'Error')}")
        return
    print(f"Connected to server as '{client_name}'.")

    while True:
        print(MENU_TEXT)
        choice = input("Select an option: ").strip()
        if not MENU_PATTERN.fullmatch(choice):
            print("Invalid menu choice. Choose 1.1-1.5, 2.1-2.3, or Quit.")
            continue
        if choice.lower() == "quit":
            send_command(sock, "QUIT")
            bye_resp = receive_response(sock, buffer)
            print(f"Server: {bye_resp.get('data', {}).get('message', 'BYE')}")
            break
        _handle_menu_choice(choice, sock, buffer, client_name, group_id)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the TCP client."""
    parser = argparse.ArgumentParser(
        description="Recipe Discovery TCP Client"
    )
    parser.add_argument(
        "--host", type=str, required=True, help="Server IP address"
    )
    parser.add_argument(
        "--port", type=int, required=True, help="Server TCP port number"
    )
    parser.add_argument(
        "--name", type=str, required=True,
        help="Client name (letters, digits, _ . - ; max 20)",
    )
    parser.add_argument(
        "--group-id", type=str, default="03",
        help="Group ID used in output filenames (default: 03)",
    )
    return parser.parse_args()


def main() -> None:
    """Connect to the TCP server and start the client session."""
    args = parse_args()
    if not CLIENT_NAME_PATTERN.fullmatch(args.name):
        print("Invalid --name: use letters, digits, _ . - (max 20).")
        return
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
