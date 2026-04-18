"""
Simple ReAct Agent with Tools — powered by Ollama (free, local, no API key).

Tools use only free public services (no API keys required):
  - calculator:  Evaluate math expressions
  - search:      Web search via DuckDuckGo
  - weather:     Weather info via wttr.in
  - wikipedia:   Article summaries via Wikipedia API

Setup:
  1. Install Ollama:  curl -fsSL https://ollama.com/install.sh | sh
  2. Pull a model:    ollama pull llama3.2
  3. Install deps:    pip install requests duckduckgo-search
  4. Run:             python agent.py
"""

import datetime
import json
import os
import re
import subprocess

import requests
from ddgs import DDGS

# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

TOOLS = {
    "calculator": {
        "description": "Evaluate a math expression. Input: a math expression string like '2**10 + 3'.",
        "function": None,  # set below
    },
    "search": {
        "description": "Search the web. Input: a search query string. Returns top results.",
        "function": None,
    },
    "weather": {
        "description": "Get current weather for a city. Input: city name like 'Paris'.",
        "function": None,
    },
    "wikipedia": {
        "description": "Get a Wikipedia summary. Input: a topic like 'Python programming'.",
        "function": None,
    },
    "datetime": {
        "description": "Get current date, time, or day of week. Input: 'now', 'date', 'time', or 'day'.",
        "function": None,
    },
    "timer": {
        "description": "Start a countdown timer. Input: number of seconds like '5'.",
        "function": None,
    },
    "listfiles": {
        "description": "List files in a directory. Input: a directory path like '.' or '/home'.",
        "function": None,
    },
    "wordcount": {
        "description": "Count words, lines, and characters in text. Input: any text string.",
        "function": None,
    },
    "convert": {
        "description": "Convert units. Input: 'value from_unit to_unit' like '100 celsius fahrenheit' or '10 km miles'.",
        "function": None,
    },
    "shell": {
        "description": "Run a safe read-only shell command. Input: a command like 'uname -a' or 'df -h'.",
        "function": None,
    },
    "write_desktop": {
        "description": "Write a text file to the user's Desktop. Input MUST be in the form 'filename|||content' using the literal delimiter '|||' between filename and content. Example: 'notes.txt|||Hello World'.",
        "function": None,
    },
}


def calculator(expression: str) -> str:
    """Safely evaluate a math expression."""
    expression = expression.strip().strip("\"'")
    allowed = set("0123456789+-*/.() %")
    if not all(c in allowed for c in expression.replace("**", "")):
        return f"Error: unsafe expression '{expression}'"
    try:
        result = eval(expression, {"__builtins__": {}})  # noqa: S307
        return str(result)
    except Exception as e:
        return f"Error: {e}"


def search(query: str) -> str:
    """Search the web via DuckDuckGo (no API key)."""
    try:
        results = list(DDGS().text(query, max_results=3))
        if not results:
            return "No results found."
        lines = []
        for r in results:
            lines.append(f"- {r['title']}: {r['body']}")
        return "\n".join(lines)
    except Exception as e:
        return f"Search error: {e}"


def weather(city: str) -> str:
    """Get weather from wttr.in (free, no API key)."""
    try:
        resp = requests.get(
            f"https://wttr.in/{city}?format=j1", timeout=10
        )
        resp.raise_for_status()
        data = resp.json()
        cur = data["current_condition"][0]
        desc = cur["weatherDesc"][0]["value"]
        temp_c = cur["temp_C"]
        humidity = cur["humidity"]
        wind = cur["windspeedKmph"]
        return f"{city}: {desc}, {temp_c}°C, humidity {humidity}%, wind {wind} km/h"
    except Exception as e:
        return f"Weather error: {e}"


def wikipedia(topic: str) -> str:
    """Get a Wikipedia summary (free, no API key)."""
    try:
        resp = requests.get(
            "https://en.wikipedia.org/api/rest_v1/page/summary/"
            + requests.utils.quote(topic),
            headers={"User-Agent": "SimpleAgent/1.0 (learning project)"},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("extract", "No summary available.")[:500]
    except Exception as e:
        return f"Wikipedia error: {e}"


def get_datetime(mode: str) -> str:
    """Return current date/time info."""
    now = datetime.datetime.now()
    mode = mode.lower().strip()
    if mode == "date":
        return now.strftime("%Y-%m-%d")
    elif mode == "time":
        return now.strftime("%H:%M:%S")
    elif mode == "day":
        return now.strftime("%A")
    else:
        return now.strftime("%A, %Y-%m-%d %H:%M:%S")


def timer(seconds: str) -> str:
    """Countdown timer."""
    import time
    try:
        secs = int(seconds)
        if secs > 60:
            return "Error: max 60 seconds."
        time.sleep(secs)
        return f"Timer done! {secs} seconds elapsed."
    except ValueError:
        return f"Error: '{seconds}' is not a valid number of seconds."


def listfiles(path: str) -> str:
    """List files in a directory."""
    path = os.path.expanduser(path.strip())
    try:
        entries = sorted(os.listdir(path))
        if not entries:
            return f"{path} is empty."
        lines = []
        for e in entries[:30]:
            full = os.path.join(path, e)
            tag = "[dir]" if os.path.isdir(full) else "[file]"
            lines.append(f"  {tag} {e}")
        result = f"Contents of {path} ({len(entries)} items):\n" + "\n".join(lines)
        if len(entries) > 30:
            result += f"\n  ... and {len(entries) - 30} more"
        return result
    except Exception as e:
        return f"Error: {e}"


def wordcount(text: str) -> str:
    """Count words, lines, and characters."""
    lines = text.count("\n") + 1
    words = len(text.split())
    chars = len(text)
    return f"Lines: {lines}, Words: {words}, Characters: {chars}"


UNIT_CONVERSIONS = {
    ("celsius", "fahrenheit"): lambda v: v * 9 / 5 + 32,
    ("fahrenheit", "celsius"): lambda v: (v - 32) * 5 / 9,
    ("km", "miles"): lambda v: v * 0.621371,
    ("miles", "km"): lambda v: v / 0.621371,
    ("kg", "lbs"): lambda v: v * 2.20462,
    ("lbs", "kg"): lambda v: v / 2.20462,
    ("meters", "feet"): lambda v: v * 3.28084,
    ("feet", "meters"): lambda v: v / 3.28084,
    ("cm", "inches"): lambda v: v / 2.54,
    ("inches", "cm"): lambda v: v * 2.54,
    ("liters", "gallons"): lambda v: v * 0.264172,
    ("gallons", "liters"): lambda v: v / 0.264172,
}


def convert(input_str: str) -> str:
    """Convert between units."""
    parts = input_str.lower().split()
    if len(parts) != 3:
        return "Format: 'value from_unit to_unit' (e.g. '100 celsius fahrenheit')"
    try:
        value = float(parts[0])
    except ValueError:
        return f"Error: '{parts[0]}' is not a number."
    key = (parts[1], parts[2])
    if key not in UNIT_CONVERSIONS:
        supported = ", ".join(f"{a}->{b}" for a, b in UNIT_CONVERSIONS)
        return f"Unknown conversion. Supported: {supported}"
    result = UNIT_CONVERSIONS[key](value)
    return f"{value} {parts[1]} = {result:.4f} {parts[2]}"


SAFE_COMMANDS = {"uname", "whoami", "hostname", "uptime", "date", "df", "free", "pwd", "cat", "head", "wc", "ls"}


def shell(command: str) -> str:
    """Run a safe read-only shell command."""
    cmd_name = command.strip().split()[0] if command.strip() else ""
    if cmd_name not in SAFE_COMMANDS:
        return f"Blocked: only these commands are allowed: {', '.join(sorted(SAFE_COMMANDS))}"
    try:
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=10
        )
        output = result.stdout or result.stderr
        return output.strip()[:500] if output.strip() else "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: command timed out (10s limit)."
    except Exception as e:
        return f"Error: {e}"


def write_desktop(input_str: str) -> str:
    """Write a text file to the user's Desktop. Input: 'filename|||content'."""
    if "|||" not in input_str:
        return "Error: input must be 'filename|||content' (literal '|||' delimiter)."
    filename, content = input_str.split("|||", 1)
    filename = filename.strip()
    if not filename:
        return "Error: filename is empty."
    if "\x00" in filename:
        return "Error: NUL byte in filename."
    if "/" in filename or "\\" in filename or filename in ("..", ".") or os.path.isabs(filename):
        return f"Error: invalid filename '{filename}' (no path separators, '..', or absolute paths)."

    try:
        result = subprocess.run(
            ["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5
        )
        desktop = result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else ""
    except Exception:
        desktop = ""
    if not desktop:
        desktop = os.path.expanduser("~/Desktop")

    try:
        os.makedirs(desktop, exist_ok=True)
        desktop_real = os.path.realpath(desktop)
        target = os.path.join(desktop_real, filename)
        target_real = os.path.realpath(target)
        if os.path.commonpath([desktop_real, target_real]) != desktop_real:
            return f"Error: resolved path '{target_real}' escapes Desktop directory."
        fd = os.open(target_real, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Wrote {len(content.encode('utf-8'))} bytes to {target_real}"
    except Exception as e:
        return f"Error: {e}"


TOOLS["calculator"]["function"] = calculator
TOOLS["search"]["function"] = search
TOOLS["weather"]["function"] = weather
TOOLS["wikipedia"]["function"] = wikipedia
TOOLS["datetime"]["function"] = get_datetime
TOOLS["timer"]["function"] = timer
TOOLS["listfiles"]["function"] = listfiles
TOOLS["wordcount"]["function"] = wordcount
TOOLS["convert"]["function"] = convert
TOOLS["shell"]["function"] = shell
TOOLS["write_desktop"]["function"] = write_desktop

# ---------------------------------------------------------------------------
# Ollama LLM call
# ---------------------------------------------------------------------------

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "llama3.2:1b"


def build_system_prompt() -> str:
    tool_descriptions = "\n".join(
        f"  - {name}: {info['description']}" for name, info in TOOLS.items()
    )
    return f"""You are a helpful assistant. You MUST use tools to answer questions. Do NOT make up answers.

Available tools (use the EXACT name on the left):
{tool_descriptions}

To call a tool, output EXACTLY two lines like this:
TOOL: weather
INPUT: Tokyo

Rules:
- Use ONLY the exact tool names listed above.
- One tool call per reply.
- After seeing the TOOL RESULT, give your final answer in plain text (no TOOL/INPUT lines).
- NEVER guess or fabricate information. Always use a tool."""


def call_ollama(messages: list[dict]) -> str:
    """Send messages to Ollama and return the assistant response."""
    payload = {"model": MODEL, "messages": messages, "stream": False}
    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=300)
        resp.raise_for_status()
        return resp.json()["message"]["content"]
    except requests.ConnectionError:
        print("\n[Error] Cannot connect to Ollama. Is it running?")
        print("  Start it with:  ollama serve")
        raise SystemExit(1)
    except Exception as e:
        return f"LLM error: {e}"


# ---------------------------------------------------------------------------
# Agent loop
# ---------------------------------------------------------------------------

def parse_tool_call(text: str) -> tuple[str, str] | None:
    """Extract TOOL and INPUT from assistant response."""
    tool_match = re.search(r"^TOOL:\s*(.+)$", text, re.MULTILINE)
    input_match = re.search(r"^INPUT:\s*(.+)$", text, re.MULTILINE)
    if tool_match and input_match:
        tool = tool_match.group(1).strip().lower()
        inp = input_match.group(1).strip().strip("\"'")
        return tool, inp
    return None


def run_agent(user_query: str, max_steps: int = 5) -> str:
    """Run the ReAct agent loop for a single query."""
    messages = [
        {"role": "system", "content": build_system_prompt()},
        {"role": "user", "content": user_query},
    ]

    for step in range(max_steps):
        response = call_ollama(messages)
        print(f"\n--- Step {step + 1} ---")
        print(response)

        tool_call = parse_tool_call(response)
        if not tool_call:
            return response  # final answer

        tool_name, tool_input = tool_call
        # Fuzzy match: if exact name not found, find the closest tool
        if tool_name not in TOOLS:
            for name in TOOLS:
                if name in tool_name or tool_name in name:
                    tool_name = name
                    break
        if tool_name not in TOOLS:
            tool_result = f"Unknown tool '{tool_name}'. Use EXACTLY one of: {', '.join(TOOLS)}"
        else:
            print(f"\n  [Calling {tool_name}({tool_input!r})]")
            tool_result = TOOLS[tool_name]["function"](tool_input)
            print(f"  [Result] {tool_result[:200]}")

        messages.append({"role": "assistant", "content": response})
        messages.append({"role": "user", "content": f"TOOL RESULT:\n{tool_result}"})

    return "Reached maximum steps without a final answer."


# ---------------------------------------------------------------------------
# Interactive REPL
# ---------------------------------------------------------------------------

def main():
    print("=" * 60)
    print("  Simple Agent  (Ollama + Free Tools)")
    print(f"  Model: {MODEL}")
    print(f"  Tools: {', '.join(TOOLS)}")
    print("  Type 'quit' to exit")
    print("=" * 60)

    while True:
        try:
            query = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break
        if not query or query.lower() in ("quit", "exit"):
            print("Bye!")
            break

        answer = run_agent(query)
        print(f"\nAgent: {answer}")


if __name__ == "__main__":
    main()
