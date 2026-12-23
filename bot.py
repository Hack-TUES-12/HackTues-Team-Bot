import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

from strikes import Strikes

# This branch only runs the strike board. The full bot that builds the server
# (roles, categories, channels, permissions) lives on main.

load_dotenv()

intents = discord.Intents.default()
intents.members = True  # the board lists everyone with the team role
bot = commands.Bot(command_prefix=commands.when_mentioned, help_command=None, intents=intents)

# The bot makes this channel by itself on startup, inside the category below
STRIKES_CHANNEL = "⚠️│страйкове"
GENERAL_CATEGORY = "Общи"

# Everyone with this role is on the board, except the mentors
TEAM_ROLE = "Екип"
# Only this role gives strikes
MENTOR_ROLE = "Ментор"

# Roles that can see the channel. Nobody else can — not @everyone, not the old team.
VIEWER_ROLES = {
    TEAM_ROLE, MENTOR_ROLE,
    "Координатор", "ПР", "Спонсори", "Дизайн", "ИТ", "Логистика", "Видео",
}


async def strikes_overwrites(guild):
    """The team sees the channel, but only the bot writes. None if roles are missing."""
    found = {role.name: role for role in await guild.fetch_roles() if role.name in VIEWER_ROLES}
    if TEAM_ROLE not in found or MENTOR_ROLE not in found:
        return None
    read_only = dict(
        send_messages=False, add_reactions=False, send_messages_in_threads=False,
        create_public_threads=False, create_private_threads=False,
    )
    overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False, **read_only)}
    for role in found.values():
        overwrites[role] = discord.PermissionOverwrite(view_channel=True, **read_only)
    overwrites[guild.me] = discord.PermissionOverwrite(
        view_channel=True, send_messages=True, embed_links=True,
        read_message_history=True, manage_messages=True,
    )
    return overwrites


@bot.event
async def setup_hook():
    await bot.add_cog(Strikes(
        bot,
        channel_name=STRIKES_CHANNEL,
        category_name=GENERAL_CATEGORY,
        team_role=TEAM_ROLE,
        mentor_role=MENTOR_ROLE,
        overwrites=strikes_overwrites,
    ))


@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")


if __name__ == "__main__":
    bot.run(os.getenv("BOT_TOKEN"))
