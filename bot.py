import discord
from discord.ext import commands
from dotenv import load_dotenv
import os

# Load environment variables from .env file
load_dotenv()

# Access variables
discord_token = os.getenv("BOT_TOKEN")

# Set up the bot with appropriate intents
intents = discord.Intents.default()
intents.message_content = True  # Needed for !commands
intents.members = True          # Required if you ever manage roles
bot = commands.Bot(command_prefix="!", intents=intents)

# Your list of group names
groups = ["Координатор", "ПР", "Спонсори", "Дизайн", "ИТ", "Логистика", "Видеа"]

@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")

@bot.command()
@commands.has_permissions(manage_channels=True)
async def setup_by_roles(ctx):
    """Create channel categories and general channels for each group."""
    for group in groups:
        # Create category
        category = await ctx.guild.create_category(group)
        print(f"Created category: {group}")

        # Create text and voice channels inside category
        await ctx.guild.create_text_channel(f"💬│{group.lower()}-general", category=category)
        await ctx.guild.create_text_channel(f"🗑️│{group.lower()}-spam", category=category)
        await ctx.guild.create_text_channel(f"✅│to-do", category=category)
        await ctx.guild.create_text_channel(f"📧│имейли", category=category)
        await ctx.guild.create_text_channel(f"📝│notes", category=category)
        await ctx.guild.create_voice_channel(f"{group.lower()}-voice", category=category)


@bot.command()
@commands.has_permissions(manage_channels=True)
async def delete_categories(ctx):
    """Deletes only the categories listed in 'groups'."""
    
    # List of categories to delete
    groups_to_delete = ["Координатор", "ПР", "Спонсори", "Дизайн", "ИТ", "Логистика"]

    confirm_msg = await ctx.send(
        f"⚠️ Are you sure you want to delete these categories and their channels?\n`{', '.join(groups_to_delete)}`\nType `yes` to confirm."
    )

    def check(m):
        return m.author == ctx.author and m.content.lower() == "yes" and m.channel == ctx.channel

    try:
        await bot.wait_for("message", timeout=30.0, check=check)
    except asyncio.TimeoutError:
        await ctx.send("❌ Deletion cancelled — no confirmation received.")
        return

    deleted_count = 0
    for category in ctx.guild.categories:
        if category.name in groups_to_delete:
            # Delete all channels inside the category first
            for channel in category.channels:
                await channel.delete()
            # Now delete the category itself
            await category.delete()
            deleted_count += 1
            print(f"Deleted category: {category.name}")

    await ctx.send(f"✅ Deleted {deleted_count} specified categories successfully.")

@bot.command()
@commands.has_permissions(manage_channels=True)
async def delete_all_channels(ctx):
    """Deletes every text and voice channel in the server."""
    
    confirm_msg = await ctx.send(
        "⚠️ Are you sure you want to delete **ALL channels** in this server? This cannot be undone.\nType `yes` to confirm."
    )

    def check(m):
        return m.author == ctx.author and m.content.lower() == "yes" and m.channel == ctx.channel

    try:
        await bot.wait_for("message", timeout=30.0, check=check)
    except asyncio.TimeoutError:
        await ctx.send("❌ Deletion cancelled — no confirmation received.")
        return

    deleted_count = 0
    for channel in ctx.guild.channels:
        if channel.name != "general" and channel.name != "bot-commands" and (channel.category is None or channel.category.name.lower() != "Text channels"):
            await channel.delete()
            deleted_count += 1
            print(f"Deleted channel: {channel.name}")

    await ctx.send(f"✅ Deleted {deleted_count} channels successfully.")

@bot.command()
@commands.has_permissions(manage_channels=True)
async def hacktues_11_channels(ctx):
    category = await ctx.guild.create_category("HackTUES 11")
    print("Created category: HackTUES 11")
    for group in groups:
        # Create text and voice channels inside category
        await ctx.guild.create_text_channel(f"💬│{group.lower()}-chat", category=category)
        await ctx.guild.create_voice_channel(f"{group.lower()}-voice", category=category)


@bot.command()
@commands.has_permissions(manage_channels=True)
async def setup_general(ctx):
    """Create channel categories and general channels for each group."""
    # Create category
    category = await ctx.guild.create_category("Общи")
    print(f"Created category: Общи")

    # Create text and voice channels inside category
    await ctx.guild.create_text_channel("links", category=category)
    await ctx.guild.create_text_channel("announcements", category=category)
    await ctx.guild.create_text_channel("info", category=category)
    await ctx.guild.create_text_channel("ideas", category=category)
    await ctx.guild.create_text_channel("spam", category=category)
    await ctx.guild.create_text_channel("emergency", category=category)
    await ctx.guild.create_text_channel("off-topic", category=category)
    await ctx.guild.create_text_channel("срещи", category=category)
    await ctx.guild.create_text_channel("notes", category=category)
    await ctx.guild.create_text_channel("презентации", category=category)
    await ctx.guild.create_text_channel("теми", category=category)
    await ctx.guild.create_text_channel("credentials", category=category)
    await ctx.guild.create_text_channel("дати", category=category)
    await ctx.guild.create_text_channel("видеа", category=category)
    await ctx.guild.create_voice_channel("General", category=category)

@bot.command()
@commands.has_permissions(manage_roles=True, manage_channels=True)
async def restrict_role_to_category(ctx, role_name: str, category_name: str):
    """
    Deny a role access to all channels except those in a specific category.
    Usage: !restrict_role_to_category "Alpha Team" "Alpha"
    """
    guild = ctx.guild

    # 1️⃣ Get the role
    role = discord.utils.get(guild.roles, name=role_name)
    if not role:
        await ctx.send(f"❌ Role `{role_name}` not found.")
        return

    # 2️⃣ Get the category
    category = discord.utils.get(guild.categories, name=category_name)
    if not category:
        await ctx.send(f"❌ Category `{category_name}` not found.")
        return

    # 3️⃣ Loop through all channels
    for channel in guild.channels:
        if channel.category == category:
            # Allow role to see channels in the specified category
            await channel.set_permissions(role, view_channel=True)
        else:
            # Deny role from all other channels
            await channel.set_permissions(role, view_channel=False)

    await ctx.send(f"🔒 Role `{role_name}` now sees only channels in `{category_name}`.")


@bot.command()
@commands.has_permissions(manage_channels=True)
async def setup(ctx):
    await delete_all_channels(ctx)
    await setup_by_roles(ctx)
    await hacktues_11_channels(ctx)

    await ctx.send("✅ Setup complete!")

bot.run(discord_token)
