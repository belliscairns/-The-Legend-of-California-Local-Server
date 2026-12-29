# The Legend of California: local server

Play your own copy of **The Legend of California Playtest** on your own PC, by yourself.

(The only reason the .exe it patched and needs replacing is to add our local sever entry on the community server list.)

The game only came with the player's half: it has no server you can run. This is that missing server, written in Python.
It's reversed from the games code using Ghidra with Claude & the Wiki

IT'S UNFINISHED WITH A LOT OF BUGS HOWEVER, THE GAME IS FULLY PLAYABLE

This python server also doubles as an MCP 

- **Only on your PC.** It talks to `127.0.0.1` and sends nothing to the internet.
- **Joined from the game's own menu**, under **Play, Community, Local**.
- **Your character is saved** on your PC.

>This is an unofficial fan project, not affiliated with or endorsed by Kintsugiyama. It does not represent the real game or its servers, and it is provided "as is", with no warranty: use it at your own risk.

## What you need

| The game, playtest version 0.1.25612 
| The changed `AltaClient-Win64-Test.exe` in alta-local-server\patched exe 
| [Python](https://www.python.org/downloads/) 3.12 or newer

## Use it with Claude (optional)

The server has a built-in MCP server, so Claude can run chat commands and read the log to help you find problems while you play. It only accepts connections from your own PC, but anything Claude reads is sent to Anthropic. Start `run_server.bat`, then run this once in the server folder:

`claude mcp add --transport http alta-local-server http://127.0.0.1:5110/mcp`

## Set up (once)

1. In the game's folder, open `Alta\Binaries\Win64`. Make a copy of your own `AltaClient-Win64-Test.exe` somewhere safe.
2. Put the changed exe in its place.
3. In this folder, double-click `setup.bat`.
4. It asks where the game is. Press **Enter** to take the folder it shows, or copy and paste the game folder directory in steamapps.
    (or copy the game files to a different location)
5. Wait for **Ready**.

Setup never changes an exe. It installs what Python needs, and adds two settings to the game so it can talk to your server.

## Play

1. Double-click `run_server.bat`. A cmd window opens. **Leave it open.**
2. Start the game.
3. Choose **Play**, then **Community**, then **Local**.

**To stop:** leave the game with Esc, Logout. Then type `stop` in the cmd window.

## Your save

- Your character is saved in `data\saved_game.json`.
- It saves by itself every 10 seconds, and when you leave.
- Every time you start `run_server.bat`, it first copies your save into `data\save-backups`.
- To go back to an older save: stop the server, then copy the files from one of those backup folders into `data`.
- Animals and people are made new each time you join.

## Commands

Type these in the game's chat. Mostly for testing.

| Command | What it does |
|---|---|
| `/help` | Lists every command. |
| `/save` | Saves now. |
| `/logout` | Saves, then leaves the server. |
| `/bug the door will not open` | Writes down a problem, with where you are and what you hold. |
| `/note a fence would look good here` | Keeps an idea or a reminder, with where you are. Its own list, apart from the problems. |
| `/unstuck` | Frees you from a rock or a wall. Stand still for 30 seconds. |
| `/test` | Puts things to try in front of you. |
| `/god` | Nothing can hurt you. `/god off` turns it off. |
| `/startover character yes` | A new character, from the next start. The old one is kept. |
| `/startover world yes` | A new world, from the next start. The old one is kept. |

## When something goes wrong

| Problem | What to do |
|---|---|
| **Local** is not in the game's list | Start `run_server.bat` first, and keep its window open. |
| "The game was not found" | You moved the game. Run `setup.bat` again. |
| "Missing local Python environment" | Run `setup.bat`. |
| Setup says the exe is unchanged | Put the changed exe in the game's `Alta\Binaries\Win64`, then run setup again. |
| The server will not start | Another one may be running. Close all server windows and try again. |
| The game closes by itself | Turn off the newest extras: open `run_server.bat`, and put `REM ` in front of the line ending in `playtest_switches.bat"`. |

## Where things are

| Folder or file | What is in it |
|---|---|
| `run_server.bat` | Starts the server. This is the one you use. |
| `setup.bat` | Sets everything up. Run it once. |
| `test tools\` | Helpers for testing. |
| `switches\` | The features, one per line. Put `REM ` in front of a line to turn one off. |
| `settings\` | Where your game folder is remembered (`game_dir.json`). |
| `data\` | The game's information the server needs, and your save. |
| `logs\`, `captures\` | What happened while you played. |
| `ds\` | The server's code. |
| `tools\`, `tests\`, `scripts\` | For people who work on the server. |

## For developers

Run only the test for the file you changed, for example
`.venv\Scripts\python.exe -B -m tests.test_bow`.
