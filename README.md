
# Countdown Bot

A lightweight Discord bot for simple, human-friendly reminders. Tell it when you want a reminder using natural language, and it will post a countdown and notify you when time's up.

## Features

- Natural-language scheduling (e.g., "tomorrow at 5pm", "in 3 hours").
- Slash commands: `/add`, `/list`, `/delete`.
- Uses SQLite for persistent reminders.

## Quickstart

1. Set your Discord token in the environment: `DISCORD_TOKEN`.
2. Run the bot locally:

```bash
python main.py
```

Or use Docker / docker-compose as provided in the repo.

## Notes

- Database file is stored at `/app/data/reminders.db` inside the container.
- The bot parses dates with `dateparser` and stores reminders in SQLite.
- If you get a past time, the bot will politely reject it.

