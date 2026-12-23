# Meeting Glass

A small Windows app that listens to a question in your meeting, writes it as text, and shows
an answer from **Claude Desktop** in an overlay window. It understands many languages, and it
was tested with English and Khmer.

| AI | Job |
|---|---|
| Claude (your Claude Desktop app) | Gives the answers. No API key needed. |
| Google Gemini (`gemini-3.5-flash-lite`) | Turns the sound into text, because Claude cannot take sound. Needs your own key. |

## What you need

- Windows 10 or 11
- [Python](https://www.python.org/downloads/) 3.12 or newer (tick **Add python.exe to PATH** when you install it)
- [Claude Desktop](https://claude.ai/download), opened and signed in at least once
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)
- About 2 GB of free disk space

## Set up (one time)

1. Get the code:

   ```
   git clone https://github.com/Ann-Arch-gif/meeting-glass.git
   ```

   Put it in a folder where it can stay. If you move it later, run `setup.bat` again.
2. Quit Claude Desktop fully: right-click its icon near the clock, then **Quit**.
3. Double-click `setup.bat`. It installs the packages and adds Meeting Glass to the Claude
   Desktop settings. It makes a backup of the settings first.
4. Open Claude Desktop. In a chat, click **+**, then **Connectors**: `meeting-glass` should be in the list.
5. Double-click `start.bat`. The first time, paste your Gemini key.

<details>
<summary>Connect Claude Desktop by hand (only if step 4 fails)</summary>

In Claude Desktop, open the developer settings and edit `claude_desktop_config.json`. Add this,
with your own folder, then quit Claude fully and open it again:

```json
{
  "mcpServers": {
    "meeting-glass": {
      "command": "C:\\path\\to\\meeting-glass\\venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\meeting-glass\\mcp_server.py"]
    }
  }
}
```

</details>

## Use it

1. Open the app with `start.bat`.
2. In Claude Desktop, write:

   > Answer live: use Meeting Glass, wait for my questions, and answer each one until I stop you.

   Allow the `meeting-glass` tools when Claude asks.
3. Click **Start question** (or Ctrl+Alt+S) and speak, or let the other person speak.
4. Click **Stop and answer**. The answer shows in the window.

Claude cannot start by itself, so step 2 is needed each time. If it stops, write "continue".

**Better answers:** write your agenda, names and facts in `context.md` (they help Gemini write
the words correctly), and give Claude your files or project folder in the chat.

**Listen to all** writes down the whole meeting and finds the questions by itself. Later you can
ask Claude: "Summarize my last meeting and list my to-dos."

## Keys

| Key | Action |
|---|---|
| Ctrl+Alt+S | Start / stop a question |
| Ctrl+Alt+R | Listen to all / stop |
| Ctrl+Alt+M | Show / hide the window (it keeps running) |
| Ctrl+Q | Quit |

Optional: run `add-command.bat` one time, then use `glass open`, `glass close` (hide) and
`glass quit` in Windows + R or a terminal.

## Privacy and fair use

- **Tell people first.** The app records what others say. In many places you need their permission.
- In an exam, interview or graded defense, use it only if the person in charge allows it.
- Sound clips, recent text and `context.md` go to Google Gemini. Claude gets the text and the questions.
- Sound is not saved. Text stays on your computer in `data\` and `meetings\`.
- Both AIs can be wrong. Check important facts.

## Problems

| Problem | Try this |
|---|---|
| No text shows | Run `check-sound.bat` while a video plays and you talk |
| It does not hear other people | The meeting must play on your default Windows speaker |
| It does not hear you | Windows Settings > Privacy & security > Microphone: allow desktop apps |
| Claude does not see Meeting Glass | Quit Claude fully, run `setup.bat` again, open Claude |
| "Waiting for Claude…" does not end | Write "answer live" in Claude again |
| The window does not open | Read `error.log` and `data\app.log` |
| "Gemini limit reached" | Your Gemini plan has a request limit. Wait a little |

To disconnect from Claude: `venv\Scripts\python.exe connect_claude.py --remove`

## Credits

The overlay window is based on [smooth-criminal](https://github.com/SeaHuyty/smooth-criminal) by SeaHuyty.
