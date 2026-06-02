import os
import sqlite3
import asyncio
from datetime import datetime
import discord
from discord import app_commands
from discord.ext import tasks, commands
import dateparser

# --- Configuration & Database Setup ---
TOKEN = os.getenv("DISCORD_TOKEN")
DB_PATH = "/app/data/reminders.db"

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                channel_id INTEGER,
                content TEXT,
                target_timestamp INTEGER
            )
        """)
        conn.commit()

init_db()

# --- Bot Initialization ---
class ReminderBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        # Start background loop to check for due reminders
        self.check_reminders.start()
        # Sync slash commands globally (across all servers)
        await self.tree.sync()
        print("Slash commands synced globally.")

    @tasks.loop(seconds=60)
    async def check_reminders(self):
        now = int(datetime.utcnow().timestamp())
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.cursor()
            # Fetch reminders that are due or overdue
            cursor.execute(
                "SELECT id, channel_id, user_id, content FROM reminders WHERE target_timestamp <= ?", 
                (now,)
            )
            due_reminders = cursor.fetchall()

            for rem_id, channel_id, user_id, content in due_reminders:
                channel = self.get_channel(channel_id) or await self.fetch_channel(channel_id)
                if channel:
                    try:
                        await channel.send(f"🔔 <@{user_id}> Hey, Reminder **'{content}'** has run out!")
                    except Exception as e:
                        print(f"Failed to send reminder {rem_id}: {e}")
                
                # Delete reminded item from the database
                cursor.execute("DELETE FROM reminders WHERE id = ?", (rem_id,))
            conn.commit()

    @check_reminders.before_loop
    async def before_check_reminders(self):
        await self.wait_until_ready()

bot = ReminderBot()

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user.name} (ID: {bot.user.id})")

# --- Slash Commands ---

@bot.tree.command(name="add", description="Add a new reminder using a date/time string.")
@app_commands.describe(
    content="What do you want to be reminded of?",
    when="When? (e.g., 'tomorrow at 5pm', 'in 3 hours', '2026-12-25 10:00')",
    timezone="Your timezone if not UTC (e.g., 'EST', 'Europe/Berlin', 'America/New_York')"
)
async def add_reminder(
    interaction: discord.Interaction, 
    content: str, 
    when: str, 
    timezone: str = "UTC"
):
    # Configurations for the date parsing tool
    settings = {
        'PREFER_DATES_FROM': 'future',
        'TIMEZONE': timezone,
        'RETURN_AS_TIMEZONE_AWARE': True
    }

    # Parse the natural language input string
    parsed_date = dateparser.parse(when, settings=settings)

    if not parsed_date:
        await interaction.response.send_message(
            "Sorry, I couldn't understand that date format. Try something like `tomorrow at 3pm`, `in 2 hours`, or `YYYY-MM-DD HH:MM`.",
            ephemeral=True
        )
        return

    # Convert the timezone-aware datetime object safely to a Unix timestamp
    target_timestamp = int(parsed_date.timestamp())
    now = int(datetime.utcnow().timestamp())

    if target_timestamp <= now:
        await interaction.response.send_message(
            f"That time appears to be in the past, you dummy! (Interpreted as: <t:{target_timestamp}:F>)",
            ephemeral=True
        )
        return

    # Store tracking details inside SQLite
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO reminders (user_id, channel_id, content, target_timestamp) VALUES (?, ?, ?, ?)",
            (interaction.user.id, interaction.channel_id, content, target_timestamp)
        )
        conn.commit()

    # Discord markdown native tokens: :R gives relative countdown, :F gives explicit absolute time
    await interaction.response.send_message(
        f"Reminder added! I'll remind you about **'{content}'** <t:{target_timestamp}:R> (on <t:{target_timestamp}:F>)."
    )

@bot.tree.command(name="list", description="List your active reminders in this channel.")
async def list_reminders(interaction: discord.Interaction):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, content, target_timestamp FROM reminders WHERE user_id = ? AND channel_id = ?",
            (interaction.user.id, interaction.channel_id)
        )
        rows = cursor.fetchall()

    if not rows:
        await interaction.response.send_message("You have no active reminders in this channel.", ephemeral=True)
        return

    response = "**Your active reminders here:**\n"
    for rem_id, content, target_ts in rows:
        response += f"• `ID: {rem_id}` | **{content}** - Due <t:{target_ts}:R>\n"
    
    await interaction.response.send_message(response, ephemeral=True)

@bot.tree.command(name="delete", description="Delete a reminder using its ID.")
@app_commands.describe(reminder_id="The ID of the reminder to delete (find it using /list)")
async def delete_reminder(interaction: discord.Interaction, reminder_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        # Verify ownership of the ID prior to deletion (we dont want to delete other people's reminders)
        cursor.execute(
            "SELECT id FROM reminders WHERE id = ? AND user_id = ?", 
            (reminder_id, interaction.user.id)
        )
        row = cursor.fetchone()

        if not row:
            await interaction.response.send_message("Reminder not found or you don't own it.", ephemeral=True)
            return

        cursor.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        conn.commit()

    await interaction.response.send_message(f"❌ Reminder `ID: {reminder_id}` has been deleted.", ephemeral=True)

if __name__ == "__main__":
    if not TOKEN:
        print("ERROR: DISCORD_TOKEN environment variable not set.")
    else:
        bot.run(TOKEN)