"""
Страйк табло — статус канал, който целият екип вижда, но само ботът пише в него.

Най-отгоре стоят правилата, а под тях винаги има само едно табло. Менторите дават и махат страйкове с бутоните
под него. При всяка промяна излиза ново табло, за да има известие, а старото се трие.
"""

import asyncio
import json
import os
import sqlite3
import time

import discord
from discord.ext import commands

# key -> name. The key is what's stored; rename the text freely, not the key.
CATEGORIES = {
    "deadlines":  "Спазване на срокове",
    "attendance": "Присъствие",
    "accuracy":   "Точност",
    "quality":    "Качество на работа",
}
# What each category means and when it earns a strike, shown above the board
CATEGORY_RULES = {
    "deadlines": (
        "Оценява способността на члена на екипа да изпълнява възложените задачи в предварително договорените "
        "срокове. Страйк се получава при неспазване на срок без предварително уведомяване и основателна причина."
    ),
    "attendance": (
        "Оценява редовното присъствие на задължителни срещи, обучения и други организационни дейности. Страйк се "
        "получава при отсъствие без основателна причина или предварително уведомяване."
    ),
    "accuracy": (
        "Оценява спазването на предварително уговорените часове за срещи, обучения и организационни дейности. "
        "Страйк се получава при неоправдано закъснение или преждевременно напускане без предварителна уговорка."
    ),
    "quality": (
        "Оценява пълнотата, прецизността и съответствието на изпълнените задачи с поставените изисквания. Страйк се "
        "получава при небрежно, непълно или незадоволително изпълнение на задача, когато са предоставени ясни "
        "инструкции и необходимите условия за нейното изпълнение."
    ),
}
MAX_PER_CATEGORY = 3  # this many in one category -> membership review
REVIEW_TOTAL = 5      # ...or this many altogether

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "strikes.db")
# {"<Discord user id>": "Име Фамилия"}. Kept out of git: these are real people.
NAMES_PATH = os.path.join(BASE_DIR, "names.json")

# Discord allows 25 fields in an embed, and one is for the recent changes
MAX_PEOPLE = 24
# How many recent changes the board lists
RECENT = 5


class StrikeStore:
    """Every change is a row with delta +1 or -1; the counts are their sum."""

    def __init__(self, path=DB_PATH):
        if path != ":memory:":
            os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS strikes (
                id INTEGER PRIMARY KEY,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                delta INTEGER NOT NULL,
                reason TEXT NOT NULL,
                mentor_id INTEGER NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS boards (
                guild_id INTEGER PRIMARY KEY,
                channel_id INTEGER NOT NULL,
                message_id INTEGER
            );
            CREATE TABLE IF NOT EXISTS rules (
                guild_id INTEGER PRIMARY KEY,
                channel_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL
            );
        """)

    def counts(self, guild_id):
        """user_id -> {category: count}, only for people who have any."""
        result = {}
        rows = self.db.execute(
            "SELECT user_id, category, SUM(delta) FROM strikes WHERE guild_id = ? "
            "GROUP BY user_id, category HAVING SUM(delta) > 0", (guild_id,))
        for user_id, category, count in rows:
            result.setdefault(user_id, {})[category] = count
        return result

    def change(self, guild_id, user_id, category, delta, reason, mentor_id):
        """Returns the person's new counts, or None if already at 0 or the maximum."""
        current = self.counts(guild_id).get(user_id, {}).get(category, 0)
        if not 0 <= current + delta <= MAX_PER_CATEGORY:
            return None
        with self.db:
            self.db.execute(
                "INSERT INTO strikes (guild_id, user_id, category, delta, reason, mentor_id, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (guild_id, user_id, category, delta, reason, mentor_id, int(time.time())))
        return self.counts(guild_id).get(user_id, {})

    def recent(self, guild_id, user_ids):
        """The latest changes for these people, newest first."""
        marks = ",".join("?" * len(user_ids))
        return self.db.execute(
            "SELECT user_id, category, delta, reason, created_at FROM strikes "
            f"WHERE guild_id = ? AND user_id IN ({marks}) ORDER BY id DESC LIMIT ?",
            (guild_id, *user_ids, RECENT)).fetchall()

    def board(self, guild_id):
        """(channel_id, message_id), or (None, None)."""
        row = self.db.execute(
            "SELECT channel_id, message_id FROM boards WHERE guild_id = ?", (guild_id,)).fetchone()
        return row or (None, None)

    def save_board(self, guild_id, channel_id, message_id):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO boards VALUES (?, ?, ?)", (guild_id, channel_id, message_id))

    def rules(self, guild_id):
        """(channel_id, message_id) of the rules message, or (None, None)."""
        row = self.db.execute(
            "SELECT channel_id, message_id FROM rules WHERE guild_id = ?", (guild_id,)).fetchone()
        return row or (None, None)

    def save_rules(self, guild_id, channel_id, message_id):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO rules VALUES (?, ?, ?)", (guild_id, channel_id, message_id))


def load_names(path=NAMES_PATH):
    """user id -> full name. Without the file everyone keeps their Discord name."""
    try:
        with open(path, encoding="utf-8") as file:
            return {int(user_id): name for user_id, name in json.load(file).items()}
    except FileNotFoundError:
        return {}


def short_names(people, full_names):
    """
    member id -> name to show. The first name, plus the first letter of the
    surname when two people share it: "Мария", "Иван П.", "Иван Д."
    """
    known = {m.id: full_names[m.id].split() for m in people if m.id in full_names}
    first_names = [parts[0] for parts in known.values()]
    result = {}
    for member in people:
        parts = known.get(member.id)
        if parts is None:
            result[member.id] = member.display_name
        elif first_names.count(parts[0]) > 1 and len(parts) > 1:
            result[member.id] = f"{parts[0]} {parts[-1][0]}."
        else:
            result[member.id] = parts[0]
    return result


def needs_review(counts):
    return any(n >= MAX_PER_CATEGORY for n in counts.values()) or sum(counts.values()) >= REVIEW_TOTAL


def boxes(count):
    return "🔴" * count + "⚪" * (MAX_PER_CATEGORY - count)


def sheet(counts):
    """One person's strikes, one line per category they have any in."""
    lines = [f"{boxes(counts[key])}  {name}" for key, name in CATEGORIES.items() if counts.get(key)]
    if needs_review(counts):
        lines.append("🚨 **Преразглеждане на членството**")
    return "\n".join(lines)


def rules_embed():
    embed = discord.Embed(
        title="📋 Правила",
        description=(
            f"- До {MAX_PER_CATEGORY} страйка във всяка категория.\n"
            f"- При {MAX_PER_CATEGORY} страйка в една категория или общо {REVIEW_TOTAL} от различни се преразглежда "
            "членството в екипа и присъствието на срещи.\n"
            "- Страйкове дават и махат само менторите."
        ),
        colour=discord.Colour.blurple(),
    )
    for number, (key, name) in enumerate(CATEGORIES.items(), 1):
        embed.add_field(name=f"{number}. {name}", value=CATEGORY_RULES[key], inline=False)
    return embed


def board_embed(people, counts, names, recent):
    embed = discord.Embed(
        title="⚠️ Страйк табло",
        colour=discord.Colour.red() if counts else discord.Colour.green(),
    )
    # Full width, one under the other: side by side they wrap and are hard to read.
    # Only people with strikes get a sheet, the rest share one short list.
    people = people[:MAX_PEOPLE]
    marked = sorted((m for m in people if m.id in counts), key=lambda m: -sum(counts[m.id].values()))
    clean = [m for m in people if m.id not in counts]
    for member in marked:
        name = discord.utils.escape_markdown(names[member.id])
        total = sum(counts[member.id].values())
        embed.add_field(name=f"{name} · {total}", value=sheet(counts[member.id]), inline=False)
    if clean:
        clean_names = " · ".join(discord.utils.escape_markdown(names[m.id]) for m in clean)
        embed.add_field(name=f"✅ Без страйкове ({len(clean)})", value=clean_names[:1024], inline=False)
    if recent:
        embed.add_field(
            name="Последни промени", value="\n".join(recent_line(names, *row) for row in recent)[:1024], inline=False)
    embed.set_footer(text="Обновено")
    embed.timestamp = discord.utils.utcnow()
    return embed


def recent_line(names, user_id, category, delta, reason, created_at):
    name = discord.utils.escape_markdown(names[user_id])
    line = f"{'🔴' if delta > 0 else '✅ Махнат:'} **{name}** · {CATEGORIES.get(category, category)} · <t:{created_at}:d>"
    if reason:
        short = " ".join(reason.split())
        short = short if len(short) <= 80 else short[:79] + "…"
        line += f"\n-# {discord.utils.escape_markdown(short)}"
    return line


class StrikeModal(discord.ui.Modal):
    def __init__(self, cog, people, counts, delta, names):
        super().__init__(title="Дай страйк" if delta > 0 else "Махни страйк")
        self.cog = cog
        self.delta = delta
        self.person = discord.ui.Select(placeholder="Избери човек", options=[
            discord.SelectOption(
                label=names[m.id], value=str(m.id),
                description=f"Общо страйкове: {sum(counts.get(m.id, {}).values())}")
            for m in people
        ])
        self.category = discord.ui.Select(placeholder="Избери категория", options=[
            discord.SelectOption(label=name, value=key) for key, name in CATEGORIES.items()
        ])
        self.reason = discord.ui.TextInput(
            style=discord.TextStyle.paragraph, required=False, max_length=300)
        self.add_item(discord.ui.Label(text="Човек", component=self.person))
        self.add_item(discord.ui.Label(text="Категория", component=self.category))
        self.add_item(discord.ui.Label(
            text="Причина (по желание)", description="Вижда се от целия екип.", component=self.reason))

    async def on_submit(self, interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        text = await self.cog.apply(
            interaction, int(self.person.values[0]), self.category.values[0], self.delta, self.reason.value.strip())
        await interaction.followup.send(text, ephemeral=True)

    async def on_error(self, interaction, error):
        print(f"Strike modal failed: {error!r}")
        text = "❌ Нещо се обърка. Провери таблото, преди да опиташ пак."
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)


class BoardView(discord.ui.View):
    """Fixed custom_ids and no timeout, so the buttons survive a restart."""

    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    async def interaction_check(self, interaction):
        if self.cog.is_mentor(interaction.user):
            return True
        await interaction.response.send_message("❌ Само менторите дават и махат страйкове.", ephemeral=True)
        return False

    @discord.ui.button(label="Дай страйк", style=discord.ButtonStyle.danger, custom_id="strikes:give")
    async def give(self, interaction, button):
        await self.open_modal(interaction, +1)

    @discord.ui.button(label="Махни страйк", style=discord.ButtonStyle.secondary, custom_id="strikes:remove")
    async def remove(self, interaction, button):
        await self.open_modal(interaction, -1)

    async def open_modal(self, interaction, delta):
        counts = self.cog.store.counts(interaction.guild.id)
        people = self.cog.people(interaction.guild)[:MAX_PEOPLE]
        if delta < 0:
            people = [m for m in people if m.id in counts]
        if not people:
            text = "Никой няма страйкове." if delta < 0 else "❌ Няма хора с ролята на екипа."
            await interaction.response.send_message(text, ephemeral=True)
            return
        names = self.cog.names(interaction.guild)
        await interaction.response.send_modal(StrikeModal(self.cog, people, counts, delta, names))


class Strikes(commands.Cog):
    def __init__(self, bot, *, channel_name, category_name, team_role, mentor_role, overwrites, store=None, full_names=None):
        """`overwrites` is an async function: guild -> permissions, or None if roles are missing."""
        self.bot = bot
        self.channel_name = channel_name
        self.category_name = category_name
        self.team_role = team_role
        self.mentor_role = mentor_role
        self.overwrites = overwrites
        self.store = store or StrikeStore()
        self.full_names = load_names() if full_names is None else full_names
        self.lock = asyncio.Lock()

    async def cog_load(self):
        self.bot.add_view(BoardView(self))

    def is_mentor(self, user):
        return any(role.name == self.mentor_role for role in getattr(user, "roles", []))

    def people(self, guild):
        """Everyone who can get a strike: the team without the mentors and bots."""
        team = [
            m for m in guild.members
            if not m.bot and not self.is_mentor(m) and any(r.name == self.team_role for r in m.roles)
        ]
        if len(team) > MAX_PEOPLE:
            print(f"⚠️ {len(team)} people have the team role, only the first {MAX_PEOPLE} fit on the board")
        shown = short_names(team, self.full_names)
        return sorted(team, key=lambda m: shown[m.id].casefold())

    def names(self, guild):
        return short_names(self.people(guild), self.full_names)

    def is_board_channel(self, channel):
        return channel.id == self.store.board(channel.guild.id)[0]

    async def ensure_channel(self, guild):
        """Find or create the channel and keep it read-only. None if it can't be set up."""
        category = discord.utils.get(guild.categories, name=self.category_name)
        overwrites = await self.overwrites(guild)
        if category is None or overwrites is None:
            print(f"Strikes: skipping {guild.name}: the category or the team and mentor roles are missing")
            return None

        # By id first, so renaming the channel in Discord is fine
        channel = guild.get_channel(self.store.board(guild.id)[0] or 0) \
            or discord.utils.get(guild.text_channels, name=self.channel_name)
        if channel is None:
            channel = await guild.create_text_channel(
                self.channel_name, category=category, overwrites=overwrites,
                topic="Страйкове на екипа. Пише само ботът, страйкове дават само менторите.")
            print(f"Created text channel: {channel.name}")
        elif channel.overwrites != overwrites:
            await channel.edit(overwrites=overwrites)

        old_channel, message_id = self.store.board(guild.id)
        if old_channel != channel.id:
            self.store.save_board(guild.id, channel.id, None)
        return channel

    async def refresh(self, guild, headline=None, mentions=None):
        """
        Bring the board up to date. Quietly in place by default; with a headline
        it's posted anew, so Discord notifies, and the old one is deleted.
        """
        async with self.lock:
            channel = await self.ensure_channel(guild)
            if channel is None:
                return
            rules_are_new = await self.ensure_rules(channel, update=headline is None)
            old_id = self.store.board(guild.id)[1]
            # Fresh rules land under the old board, so then the board moves below them
            if old_id and headline is None and not rules_are_new:
                try:
                    await channel.get_partial_message(old_id).edit(embed=self.render(guild), view=BoardView(self))
                    return
                except discord.NotFound:
                    old_id = None

            # New one first: if sending fails, the old board is still there
            message = await channel.send(
                content=headline, embed=self.render(guild), view=BoardView(self),
                allowed_mentions=mentions or discord.AllowedMentions.none())
            self.store.save_board(guild.id, channel.id, message.id)
            if old_id:
                try:
                    await channel.get_partial_message(old_id).delete()
                except discord.NotFound:
                    pass

    async def ensure_rules(self, channel, update):
        """Keep one rules message above the board. True if it had to be posted."""
        channel_id, message_id = self.store.rules(channel.guild.id)
        if channel_id == channel.id:
            if not update:
                return False
            try:
                await channel.get_partial_message(message_id).edit(embed=rules_embed())
                return False
            except discord.NotFound:
                pass
        message = await channel.send(embed=rules_embed())
        self.store.save_rules(channel.guild.id, channel.id, message.id)
        return True

    async def clean_up(self, guild):
        """Delete the bot's own older messages, so only the rules and the board stay."""
        channel_id, message_id = self.store.board(guild.id)
        channel = guild.get_channel(channel_id or 0)
        if channel is None or message_id is None:
            return
        keep = {message_id, self.store.rules(guild.id)[1]}
        async for message in channel.history(limit=100):
            if message.author == self.bot.user and message.id not in keep:
                await message.delete()

    def render(self, guild):
        people = self.people(guild)
        ids = {m.id for m in people}
        counts = {uid: c for uid, c in self.store.counts(guild.id).items() if uid in ids}
        recent = self.store.recent(guild.id, list(ids))
        return board_embed(people, counts, self.names(guild), recent)

    async def apply(self, interaction, user_id, category, delta, reason):
        """Record one change and update the board. Returns the text for the mentor."""
        guild = interaction.guild
        # Checked again: the role may have been taken away while the form was open
        if not self.is_mentor(interaction.user):
            return "❌ Само менторите дават и махат страйкове."
        member = discord.utils.get(self.people(guild), id=user_id)
        if member is None:
            return "❌ Този човек вече не е в екипа."
        name = self.names(guild)[user_id]

        async with self.lock:
            counts = self.store.change(guild.id, user_id, category, delta, reason, interaction.user.id)
            if counts is None:
                limit = f"вече има {MAX_PER_CATEGORY} страйка" if delta > 0 else "няма страйкове"
                return f"❌ {name} {limit} в „{CATEGORIES[category]}“."

        # A new strike pings the whole team, a removed one only the person
        team = discord.utils.get(guild.roles, name=self.team_role) if delta > 0 else None
        headline = f"{'🔴 Нов страйк' if delta > 0 else '✅ Махнат страйк'}: {member.mention} · {CATEGORIES[category]}"
        if team:
            headline = f"{team.mention} {headline}"
        await self.refresh(guild, headline=headline, mentions=discord.AllowedMentions(
            users=[member], roles=[team] if team else False, everyone=False))
        return "✅ Записано."

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            try:
                await self.refresh(guild)
                await self.clean_up(guild)
            except discord.Forbidden:
                print(f"❌ Strikes: missing permissions in {guild.name} — see README, 'Страйк табло'")

    @commands.Cog.listener()
    async def on_message(self, message):
        """Administrators bypass channel permissions, so clean up after them."""
        if message.guild is None or message.author == self.bot.user or not self.is_board_channel(message.channel):
            return
        try:
            await message.delete()
        except (discord.Forbidden, discord.NotFound):
            pass

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        if before.roles != after.roles or before.display_name != after.display_name:
            await self.refresh(after.guild)

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        await self.refresh(member.guild)
