import asyncio
import discord
from discord.ext import commands
from dotenv import load_dotenv
import os

from strikes import Strikes

# Load environment variables from .env file
load_dotenv()

# Access variables
discord_token = os.getenv("BOT_TOKEN")

# Set up the bot with appropriate intents
intents = discord.Intents.default()
intents.message_content = True  # Needed for !commands
intents.members = True          # Required if you ever manage roles
bot = commands.Bot(command_prefix="!", intents=intents)

# ─────────────────────────────────────────────────────────────────────────────
# Server structure — this is the part you edit.
# Add or remove lines, then run !init again. It only creates what's missing and
# never deletes anything, so channels you made yourself stay untouched.
# ─────────────────────────────────────────────────────────────────────────────

# Subteams. Each one gets its own category.
groups = ["Координатор", "ПР", "Спонсори", "Дизайн", "ИТ", "Логистика", "Видеа"]

# Channel where the bot is meant to be used. Survives !delete_all_channels.
BOT_CHANNEL = "bot-commands"

# Channels created inside every subteam category.
# "{role}" is replaced with the subteam name, lowercased.
SUBTEAM_CHANNELS = [
    ("text",  "💬│{role}-general"),
    ("text",  "🗑️│{role}-spam"),
    ("text",  "✅│to-do"),
    ("text",  "📧│имейли"),
    ("text",  "📝│notes"),
    ("voice", "{role}-voice"),
]

# The shared category the whole team uses.
GENERAL_CATEGORY = "Общи"
GENERAL_CHANNELS = [
    ("text",  BOT_CHANNEL),
    ("text",  "general"),
    ("text",  "announcements"),
    ("text",  "info"),
    ("text",  "links"),
    ("text",  "срещи"),
    ("text",  "дати"),
    ("text",  "теми"),
    ("text",  "ideas"),
    ("text",  "notes"),
    ("text",  "презентации"),
    ("text",  "видеа"),
    ("text",  "credentials"),
    ("text",  "emergency"),
    ("text",  "off-topic"),
    ("text",  "spam"),
    ("voice", "General"),
]

# The previous organising team — the people who ran HackTUES 12.
# They get exactly one category, shaped like the "HackTUES 11" category last
# year's team gave their own predecessors: a shared general, plus a chat and a
# voice per subteam so each team can talk to its counterpart. It is the only
# thing they can see.
LEGACY_ROLE = "HackTUES 12"
LEGACY_CATEGORY = "HackTUES 12"
LEGACY_CHANNELS = [
    ("text", "general"),
]
# ...plus these, once per subteam
LEGACY_SUBTEAM_CHANNELS = [
    ("text",  "💬│{role}-chat"),
    ("voice", "{role}-voice"),
]

# Channels the old team must never see, wherever they live. They get an
# explicit deny on top of everything else — a safety net in case the legacy
# role is ever given wider access. The hackathon theme is the point of this.
SECRET_CHANNELS = ["теми"]

# One tag for the whole current team, mentors included — @Екип.
# Colourless on purpose: everyone has it, so if it had a colour it would
# override the subteam colours for every single member.
TEAM_ROLE = "Екип"

# Only this role gives strikes. Its members are not on the strike board.
MENTOR_ROLE = "Ментор"

# Read-only status channel for strikes, inside GENERAL_CATEGORY. The bot makes
# it by itself on startup — the logic is in strikes.py.
STRIKES_CHANNEL = "⚠️│страйкове"

# Roles to create. Every role except LEGACY_ROLE is a team role: it grants
# access to the server and can be tagged. @everyone gets nothing.
# A colour of None means "no colour" — the role below it decides.
roles = {
    MENTOR_ROLE:   "#e67e22",
    "Координатор": "#e74c3c",
    "ПР":          "#9b59b6",
    "Спонсори":    "#f1c40f",
    "Дизайн":      "#e91e63",
    "ИТ":          "#3498db",
    "Логистика":   "#2ecc71",
    "Видео":       "#1abc9c",
    LEGACY_ROLE:   "#95a5a6",
    TEAM_ROLE:     None,
}

# Roles that don't get their own group in the member list. Hoisting a role
# everyone has would put the whole server in one block.
NOT_HOISTED = {TEAM_ROLE}


def server_plan():
    """
    The whole server as data: [(category, [(kind, name), ...], legacy?), ...].
    Built from the lists above — don't edit this, edit those.
    """
    def named(templates, role):
        return [(kind, name.format(role=role.lower())) for kind, name in templates]

    plan = [(GENERAL_CATEGORY, GENERAL_CHANNELS, False)]
    for group in groups:
        plan.append((group, named(SUBTEAM_CHANNELS, group), False))

    legacy = list(LEGACY_CHANNELS)
    for group in groups:
        legacy += named(LEGACY_SUBTEAM_CHANNELS, group)
    plan.append((LEGACY_CATEGORY, legacy, True))

    return plan


def planned_channel_names():
    """Every channel name the finished server is meant to have."""
    return {name for _, channels, _ in server_plan() for _, name in channels}


async def fetch_roles(guild):
    """
    name -> Role for every role in `roles`.
    Read from the API, not guild.roles: right after !create_roles the gateway
    may not have delivered GUILD_ROLE_CREATE yet, so the local cache lags.
    """
    found = {role.name: role for role in await guild.fetch_roles()}
    return {name: found[name] for name in roles if name in found}


def team_overwrites(guild, found):
    """Hidden from @everyone, visible to every team role — but not the old team."""
    overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    for name, role in found.items():
        if name != LEGACY_ROLE:
            overwrites[role] = discord.PermissionOverwrite(view_channel=True)
    return overwrites


def legacy_overwrites(guild, found):
    """The old team's own category — they see it, and so does the current team."""
    overwrites = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    for role in found.values():
        overwrites[role] = discord.PermissionOverwrite(view_channel=True)
    return overwrites


async def strikes_overwrites(guild):
    """Whoever sees the team channels sees this one, but only the bot writes."""
    found = await fetch_roles(guild)
    if TEAM_ROLE not in found or MENTOR_ROLE not in found:
        return None
    read_only = dict(
        send_messages=False, add_reactions=False, send_messages_in_threads=False,
        create_public_threads=False, create_private_threads=False,
    )
    overwrites = team_overwrites(guild, found)
    for overwrite in overwrites.values():
        overwrite.update(**read_only)
    overwrites[guild.me] = discord.PermissionOverwrite(
        view_channel=True, send_messages=True, embed_links=True,
        read_message_history=True, manage_messages=True,
    )
    return overwrites


async def warn_missing_roles(ctx, found):
    """Returns True if every role exists. Warns in the channel if not."""
    missing = [name for name in roles if name not in found]
    if missing:
        await ctx.send(f"⚠️ Липсват роли: `{', '.join(missing)}` — пусни `!create_roles` първо.")
    return not missing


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


@bot.event
async def on_command_error(ctx, error):
    """Tell the user what went wrong instead of failing silently."""
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ Нямаш нужните права за тази команда.")
        return
    if isinstance(error, commands.BotMissingPermissions):
        await ctx.send("❌ Ботът няма нужните права. Дай му `Manage Channels` и `Manage Roles`.")
        return
    if isinstance(error, discord.Forbidden):
        await ctx.send("❌ Discord отказа заявката — най-често ролята на бота е под ролята, която пипа.")
        return
    await ctx.send(f"❌ Грешка: `{error}`")
    raise error


@bot.command()
@commands.has_permissions(manage_roles=True)
async def create_roles(ctx):
    """Create every role in 'roles'. Skips roles that already exist."""
    existing = {role.name for role in await ctx.guild.fetch_roles()}
    created = 0
    for name, colour in roles.items():
        if name in existing:
            print(f"Role already exists: {name}")
            continue
        await ctx.guild.create_role(
            name=name,
            colour=discord.Colour.from_str(colour) if colour else discord.Colour.default(),
            hoist=name not in NOT_HOISTED,  # show as a separate group in the member list
            mentionable=True,               # these roles exist to be tagged
        )
        created += 1
        print(f"Created role: {name}")

    await ctx.send(f"✅ Създадени {created} нови роли ({len(roles) - created} вече съществуваха).")


async def get_or_create_category(guild, name, overwrites):
    """
    Returns (category, created). An existing category keeps any overwrites you
    added by hand — only the entries this bot manages are updated.
    """
    category = discord.utils.get(guild.categories, name=name)
    if category is None:
        return await guild.create_category(name, overwrites=overwrites), True

    merged = dict(category.overwrites)
    merged.update(overwrites)
    # edit() returns a new object rather than mutating this one
    updated = await category.edit(overwrites=merged)
    return updated or category, False


async def get_or_create_channel(guild, category, kind, name, overwrites):
    """Creates the channel only if it's missing. Returns True if it made one."""
    if discord.utils.get(category.channels, name=name):
        return False

    # A channel of this name may have survived !delete_all_channels and be
    # sitting outside any category — adopt it instead of making a duplicate.
    orphan = discord.utils.get(guild.channels, name=name)
    if orphan is not None and orphan.category is None and not isinstance(orphan, discord.CategoryChannel):
        # Not sync_permissions=True — that reads the parent from the local
        # cache, which edit() above left stale. Set them outright.
        await orphan.edit(category=category, overwrites=overwrites)
        print(f"Adopted orphaned channel: {name}")
        return False

    if kind == "voice":
        await guild.create_voice_channel(name, category=category)
    else:
        await guild.create_text_channel(name, category=category)
    print(f"Created {kind} channel: {name}")
    return True


async def protect_secret_channels(guild, category, found):
    """
    Deny the old team on anything in SECRET_CHANNELS.
    set_permissions merges, so nothing else on the channel is disturbed.
    """
    legacy = found.get(LEGACY_ROLE)
    if legacy is None:
        return
    for channel in category.channels:
        if channel.name in SECRET_CHANNELS:
            await channel.set_permissions(legacy, view_channel=False)
            print(f"Hid from {LEGACY_ROLE}: {channel.name}")


async def build(ctx, plan):
    """
    Create everything in `plan` that doesn't exist yet.
    Returns (new_categories, new_channels), or None if roles are missing.
    """
    found = await fetch_roles(ctx.guild)
    # Without the roles we'd deny @everyone and grant nobody — an invisible server
    if not await warn_missing_roles(ctx, found):
        return None

    new_categories = new_channels = 0
    for name, channels, is_legacy in plan:
        overwrites = legacy_overwrites(ctx.guild, found) if is_legacy else team_overwrites(ctx.guild, found)
        category, created = await get_or_create_category(ctx.guild, name, overwrites)
        new_categories += created
        print(f"{'Created' if created else 'Found'} category: {name}")
        for kind, channel_name in channels:
            new_channels += await get_or_create_channel(ctx.guild, category, kind, channel_name, overwrites)
        await protect_secret_channels(ctx.guild, category, found)

    return new_categories, new_channels


async def report(ctx, result):
    if result is None:
        return
    categories, channels = result
    await ctx.send(f"✅ Готово — {categories} нови категории, {channels} нови канала.")


@bot.command(name="init")
@commands.has_permissions(manage_roles=True, manage_channels=True)
async def init_server(ctx):
    """
    Set up the whole server: roles, categories, channels, permissions.
    Safe to re-run — creates only what's missing, never deletes anything.
    """
    await ctx.send("⏳ Създавам роли...")
    await create_roles(ctx)

    await ctx.send("⏳ Създавам категории и канали...")
    result = await build(ctx, server_plan())
    if result is None:
        return

    # Channels sitting outside any category would otherwise stay public
    found = await fetch_roles(ctx.guild)
    for channel in ctx.guild.channels:
        if channel.category is None and not isinstance(channel, discord.CategoryChannel):
            merged = dict(channel.overwrites)
            merged.update(team_overwrites(ctx.guild, found))
            await channel.edit(overwrites=merged)
            print(f"Secured loose channel: {channel.name}")

    # After a full reset the strike channel is gone; the strikes themselves aren't
    await bot.get_cog("Strikes").refresh(ctx.guild)

    await report(ctx, result)


@bot.command()
@commands.has_permissions(manage_channels=True)
async def setup_by_roles(ctx):
    """Just the subteam categories."""
    await report(ctx, await build(ctx, [p for p in server_plan() if p[0] in groups]))


@bot.command()
@commands.has_permissions(manage_channels=True)
async def setup_general(ctx):
    """Just the shared category."""
    await report(ctx, await build(ctx, [p for p in server_plan() if p[0] == GENERAL_CATEGORY]))


@bot.command()
@commands.has_permissions(manage_channels=True)
async def setup_legacy(ctx):
    """Just the previous team's category."""
    await report(ctx, await build(ctx, [p for p in server_plan() if p[2]]))


@bot.command()
@commands.has_permissions(manage_roles=True, manage_channels=True)
async def apply_permissions(ctx):
    """
    Re-apply the permission model to every existing category and channel.
    Overwrites set by hand in the Discord UI are replaced.
    """
    found = await fetch_roles(ctx.guild)
    # Bail out rather than deny @everyone with no role left to grant access
    if not await warn_missing_roles(ctx, found):
        return

    await ctx.send("⏳ Обхождам всички категории и канали, това отнема малко време...")

    # edit(overwrites=...) REPLACES the channel's overwrites, which is what we
    # want here: reset everything to the model. Any overwrite you set by hand
    # in the Discord UI is wiped.
    for category in ctx.guild.categories:
        if category.name == LEGACY_CATEGORY:
            overwrites = legacy_overwrites(ctx.guild, found)
        else:
            overwrites = team_overwrites(ctx.guild, found)
        await category.edit(overwrites=overwrites)
        for channel in category.channels:
            if bot.get_cog("Strikes").is_board_channel(channel):
                continue  # read-only, has its own permissions
            await channel.edit(overwrites=overwrites)
        await protect_secret_channels(ctx.guild, category, found)
        print(f"Applied permissions to: {category.name}")

    # Channels that sit outside any category still need it set directly
    for channel in ctx.guild.channels:
        if channel.category is None and not isinstance(channel, discord.CategoryChannel):
            await channel.edit(overwrites=team_overwrites(ctx.guild, found))
            print(f"Applied permissions to: {channel.name}")

    await ctx.send("🔒 Готово — само хора с роля виждат каналите.")


async def confirm(ctx, prompt):
    """Ask the user to type 'yes'. Returns False on timeout."""
    await ctx.send(f"{prompt}\nНапиши `yes` за потвърждение.")

    def check(m):
        return m.author == ctx.author and m.content.lower() == "yes" and m.channel == ctx.channel

    try:
        await bot.wait_for("message", timeout=30.0, check=check)
    except asyncio.TimeoutError:
        await ctx.send("❌ Отказано — няма потвърждение.")
        return False
    return True


@bot.command()
@commands.has_permissions(manage_channels=True)
async def delete_categories(ctx):
    """Deletes only the subteam categories."""
    if not await confirm(ctx, f"⚠️ Сигурен ли си, че искаш да изтриеш тези категории и каналите в тях?\n`{', '.join(groups)}`"):
        return

    deleted_count = 0
    for category in ctx.guild.categories:
        if category.name in groups:
            # Delete all channels inside the category first
            for channel in category.channels:
                await channel.delete()
            # Now delete the category itself
            await category.delete()
            deleted_count += 1
            print(f"Deleted category: {category.name}")

    await ctx.send(f"✅ Изтрити {deleted_count} категории.")


@bot.command()
@commands.has_permissions(manage_channels=True)
async def delete_all_channels(ctx):
    """
    Deletes every channel and category, including Discord's defaults.
    The only survivor is the channel you're typing in — the bot needs somewhere
    to report back to. !setup cleans that one up at the end.
    """
    if not await confirm(ctx, "⚠️ Това трие **ВСИЧКИ** канали и категории, включително тези по подразбиране. Необратимо е."):
        return False

    deleted = 0
    for channel in ctx.guild.channels:
        if channel.id == ctx.channel.id:
            continue
        await channel.delete()
        deleted += 1
        print(f"Deleted: {channel.name}")

    await ctx.send(f"✅ Изтрити {deleted} канала и категории.")
    return True


@bot.command()
@commands.has_permissions(manage_roles=True, manage_channels=True)
async def setup(ctx):
    """Full reset: wipe everything, then rebuild roles, channels and permissions."""
    if not await delete_all_channels(ctx):
        return

    await init_server(ctx)

    # The channel we ran from survived the wipe. If it isn't part of the
    # finished server, it has no place in it — say goodbye somewhere else first.
    if ctx.channel.name not in planned_channel_names():
        target = discord.utils.get(ctx.guild.text_channels, name=BOT_CHANNEL)
        if target is not None:
            await target.send(f"✅ Сървърът е готов. Изтривам `{ctx.channel.name}` — вече не ти трябва.")
            await ctx.channel.delete()
        else:
            await ctx.send(f"⚠️ Готово. Изтрий `{ctx.channel.name}` на ръка — не е част от структурата.")


if __name__ == "__main__":
    bot.run(discord_token)
