"""Summit Games | Official community bot (Python 3.10+, discord.py 2.x).
Install: pip install -U discord.py
Set DISCORD_TOKEN in your host's environment (never paste a token into this file).
Optional: GUILD_ID for quick command registration in one Discord server.
Enable Server Members Intent in the Discord Developer Portal for welcome messages.
"""
import os
import sqlite3
from pathlib import Path
from datetime import timedelta
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

TOKEN = os.getenv("DISCORD_TOKEN") or os.getenv("BOT_TOKEN")
GUILD_ID = os.getenv("GUILD_ID", "").strip()
COLOUR = 0x9DBBEA
FOOTER = "SUMMIT GAMES | Adventure Awaits."
DB_PATH = os.getenv("DATABASE_PATH", str(Path(__file__).with_name("summit.db")))

RULES = [
    ("01. Respect Everyone", "Treat all members with respect. Harassment, discrimination, bullying and unnecessary arguments will not be tolerated."),
    ("02. Appropriate Content", "Keep all content suitable for the community. NSFW, offensive or disturbing material is prohibited."),
    ("03. No Spam or Advertising", "Spamming, excessive mentions and unauthorised advertising are prohibited."),
    ("04. Use Channels Correctly", "Keep discussions relevant to their designated channels and maintain an organised community."),
    ("05. Respect Development", "Provide constructive feedback and do not distribute confidential development content without permission."),
    ("06. Privacy & Security", "Do not share personal information, malicious links, scams or harmful files."),
    ("07. Staff Decisions", "Respect the decisions and instructions of the Summit Games staff team. Raise concerns respectfully."),
    ("08. Discord Guidelines", "All members must follow Discord's Terms of Service and Community Guidelines."),
]

# Only server configuration and acknowledgement timestamps are stored locally.
with sqlite3.connect(DB_PATH) as db:
    db.execute("CREATE TABLE IF NOT EXISTS settings (guild_id INTEGER, key TEXT, value INTEGER, PRIMARY KEY (guild_id, key))")
    db.execute("CREATE TABLE IF NOT EXISTS acknowledgements (guild_id INTEGER, user_id INTEGER, accepted_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (guild_id, user_id))")


def get_setting(guild_id: int, key: str) -> Optional[int]:
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute("SELECT value FROM settings WHERE guild_id=? AND key=?", (guild_id, key)).fetchone()
    return int(row[0]) if row else None


def set_settings(guild_id: int, **values: Optional[int]) -> None:
    with sqlite3.connect(DB_PATH) as db:
        db.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?, ?)",
                       [(guild_id, k, v) for k, v in values.items() if v is not None])


def branded(title: str, description: str = "") -> discord.Embed:
    embed = discord.Embed(title=title, description=description, colour=COLOUR,
                          timestamp=discord.utils.utcnow())
    embed.set_footer(text=FOOTER)
    return embed


def rules_embed() -> discord.Embed:
    embed = branded("Welcome to Summit Games", "Adventure Awaits.\n\nWelcome to the official Summit Games community! We are an independent game development studio dedicated to crafting extraordinary worlds and unforgettable adventures.\n\nThis is your hub for development updates, announcements, sneak peeks and playtesting opportunities.")
    for name, value in RULES:
        embed.add_field(name=name, value=value, inline=False)
    embed.add_field(name="Enforcement", value="Violations may result in warnings, timeouts, kicks or bans, depending on severity.", inline=False)
    embed.add_field(name="Member Acknowledgement", value="By clicking **Accept Rules**, you confirm that you have read, understood and agreed to follow all community rules. You understand that violations may result in moderation action.", inline=False)
    return embed


def role_is_safe(guild: discord.Guild, role: Optional[discord.Role]) -> bool:
    if not role or role.is_default() or role.managed or not guild.me:
        return False
    # Do not use a privileged staff role as the public self-assignable role.
    p = role.permissions
    privileged = (p.administrator or p.manage_guild or p.manage_roles or p.manage_channels
                  or p.manage_webhooks or p.manage_messages or p.kick_members
                  or p.ban_members or p.moderate_members or p.mention_everyone)
    # Also reject explicit channel-level grants of sensitive permissions.
    for channel in guild.channels:
        allow, _ = channel.overwrites_for(role).pair()
        privileged = privileged or any((allow.manage_roles, allow.manage_channels,
            allow.manage_messages, allow.manage_webhooks, allow.mention_everyone))
    return bool(not privileged and guild.me.guild_permissions.manage_roles and role < guild.me.top_role)


class RulesView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Accept Rules", emoji="✅", style=discord.ButtonStyle.success,
                       custom_id="summit:accept_rules:v1")
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        member = interaction.user
        if not guild or not isinstance(member, discord.Member):
            await interaction.response.send_message("Use this button inside the server.", ephemeral=True)
            return
        role_id = get_setting(guild.id, "member_role")
        role = guild.get_role(role_id) if role_id else None
        if not role_is_safe(guild, role):
            await interaction.response.send_message("The Member role is not configured safely. Please contact staff.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            if role not in member.roles:
                await member.add_roles(role, reason="Accepted Summit Games community rules")
            with sqlite3.connect(DB_PATH) as db:
                db.execute("INSERT OR IGNORE INTO acknowledgements (guild_id, user_id) VALUES (?, ?)", (guild.id, member.id))
            await interaction.followup.send("Thank you for accepting the rules! You have the Member role. Welcome to Summit Games.", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("I cannot assign the Member role. Please contact staff.", ephemeral=True)


class SummitBot(commands.Bot):
    async def setup_hook(self):
        self.add_view(RulesView())
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
        else:
            synced = await self.tree.sync()
        print(f"Synced {len(synced)} slash commands.")


intents = discord.Intents.default()
intents.members = True
bot = SummitBot(command_prefix=commands.when_mentioned, intents=intents,
                allowed_mentions=discord.AllowedMentions.none())


@bot.event
async def on_ready():
    print(f"Online as {bot.user} ({bot.user.id})")
    await bot.change_presence(activity=discord.Game(name="Waybound | Adventure Awaits."))


@bot.event
async def on_member_join(member: discord.Member):
    channel_id = get_setting(member.guild.id, "welcome_channel")
    channel = member.guild.get_channel(channel_id) if channel_id else None
    if isinstance(channel, discord.TextChannel):
        embed = branded("Welcome to Summit Games!", f"Welcome, {member.mention}!\nRead our community rules and click **Accept Rules** to get started.")
        embed.set_thumbnail(url=member.display_avatar.url)
        try:
            await channel.send(embed=embed)
        except discord.HTTPException as exc:
            print(f"Welcome message failed in guild {member.guild.id}: {exc}")


@bot.tree.command(name="setup", description="Configure Summit Games community channels.")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.checks.has_permissions(manage_guild=True)
async def setup(interaction: discord.Interaction,
                welcome_channel: Optional[discord.TextChannel] = None,
                suggestions_channel: Optional[discord.TextChannel] = None,
                applications_channel: Optional[discord.TextChannel] = None,
                ticket_category: Optional[discord.CategoryChannel] = None,
                support_role: Optional[discord.Role] = None):
    if support_role and (support_role.is_default() or support_role.managed):
        await interaction.response.send_message("Choose a dedicated staff support role, not @everyone or a managed role.", ephemeral=True)
        return
    if applications_channel and applications_channel.permissions_for(interaction.guild.default_role).view_channel:
        await interaction.response.send_message("Applications must use a private staff-only channel. Restrict its permissions first.", ephemeral=True)
        return
    set_settings(interaction.guild_id,
                 welcome_channel=welcome_channel.id if welcome_channel else None,
                 suggestions_channel=suggestions_channel.id if suggestions_channel else None,
                 applications_channel=applications_channel.id if applications_channel else None,
                 ticket_category=ticket_category.id if ticket_category else None,
                 support_role=support_role.id if support_role else None)
    await interaction.response.send_message("Configuration saved. Unspecified settings were left unchanged. Use `/rules-setup` to publish the rules.", ephemeral=True)


@bot.tree.command(name="rules-setup", description="Post the rules and persistent Accept Rules button.")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.checks.has_permissions(manage_guild=True)
async def rules_setup(interaction: discord.Interaction, channel: discord.TextChannel, member_role: discord.Role):
    if not role_is_safe(interaction.guild, member_role):
        await interaction.response.send_message("Use a non-staff Member role below my bot role. I need Manage Roles.", ephemeral=True)
        return
    if not channel.permissions_for(interaction.guild.me).send_messages or not channel.permissions_for(interaction.guild.me).embed_links:
        await interaction.response.send_message("I need Send Messages and Embed Links in the selected channel.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    previous_role = get_setting(interaction.guild_id, "member_role")
    if previous_role and previous_role != member_role.id:
        await interaction.followup.send("A Member role is already configured. Reuse that role so old rules buttons cannot grant a different role.", ephemeral=True)
        return
    set_settings(interaction.guild_id, member_role=member_role.id, rules_channel=channel.id)
    message = await channel.send(embed=rules_embed(), view=RulesView())
    await interaction.followup.send(f"Rules published: {message.jump_url}\nChannel permissions are unchanged. To gate access, hide community categories from @everyone and allow View Channel for the Member role. Keep the rules channel visible.", ephemeral=True)


@bot.tree.command(name="announce", description="Send a branded announcement.")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.checks.has_permissions(manage_guild=True)
async def announce(interaction: discord.Interaction, channel: discord.TextChannel,
                   title: app_commands.Range[str, 1, 256], message: app_commands.Range[str, 1, 4000]):
    await interaction.response.defer(ephemeral=True, thinking=True)
    await channel.send(embed=branded(title, message))
    await interaction.followup.send("Announcement published.", ephemeral=True)


@bot.tree.command(name="dev-update", description="Publish a game development update.")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.checks.has_permissions(manage_guild=True)
async def dev_update(interaction: discord.Interaction, channel: discord.TextChannel,
                     update: app_commands.Range[str, 1, 3500], game: app_commands.Range[str, 1, 100] = "Waybound"):
    await interaction.response.defer(ephemeral=True, thinking=True)
    await channel.send(embed=branded(f"{game} | Development Update", update))
    await interaction.followup.send("Development update published.", ephemeral=True)


@bot.tree.command(name="suggest", description="Submit an idea for Summit Games.")
@app_commands.guild_only()
@app_commands.checks.cooldown(1, 60.0, key=lambda i: (i.guild_id, i.user.id))
async def suggest(interaction: discord.Interaction, idea: app_commands.Range[str, 5, 1500]):
    cid = get_setting(interaction.guild_id, "suggestions_channel")
    channel = interaction.guild.get_channel(cid) if cid else None
    if not isinstance(channel, discord.TextChannel):
        await interaction.response.send_message("The suggestions channel has not been configured.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    embed = branded("Community Suggestion", idea)
    embed.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url)
    msg = await channel.send(embed=embed)
    try:
        await msg.add_reaction("👍")
        await msg.add_reaction("👎")
    except discord.HTTPException:
        pass
    await interaction.followup.send("Your suggestion has been submitted.", ephemeral=True)


class PlaytestModal(discord.ui.Modal, title="Summit Games | Playtester Application"):
    motivation = discord.ui.TextInput(label="Why would you like to playtest?", style=discord.TextStyle.paragraph, max_length=1000)
    experience = discord.ui.TextInput(label="Relevant gaming or testing experience", style=discord.TextStyle.paragraph, max_length=1000, required=False)
    platform = discord.ui.TextInput(label="Gaming platform (e.g. Windows, Linux)", max_length=100)

    async def on_submit(self, interaction: discord.Interaction):
        guild = interaction.guild
        cid = get_setting(guild.id, "applications_channel") if guild else None
        channel = guild.get_channel(cid) if cid else None
        if not isinstance(channel, discord.TextChannel) or channel.permissions_for(guild.default_role).view_channel:
            await interaction.response.send_message("A private applications channel must be configured by staff.", ephemeral=True)
            return
        member_role_id = get_setting(guild.id, "member_role")
        member_role = guild.get_role(member_role_id) if member_role_id else None
        if (channel.permissions_for(interaction.user).view_channel or
                (member_role and channel.permissions_for(member_role).view_channel)):
            await interaction.response.send_message("Applications are not available until staff secure the review channel.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        embed = branded("Playtester Application", f"Applicant: {interaction.user.mention}")
        embed.add_field(name="Motivation", value=self.motivation.value, inline=False)
        embed.add_field(name="Experience", value=self.experience.value or "Not provided", inline=False)
        embed.add_field(name="Platform", value=self.platform.value, inline=False)
        await channel.send(embed=embed)
        await interaction.followup.send("Application submitted to the staff team. Please do not include personal contact or account details in applications.", ephemeral=True)


@bot.tree.command(name="playtest", description="Apply to help test Summit Games projects.")
@app_commands.guild_only()
@app_commands.checks.cooldown(1, 300.0, key=lambda i: (i.guild_id, i.user.id))
async def playtest(interaction: discord.Interaction):
    await interaction.response.send_modal(PlaytestModal())


@bot.tree.command(name="ticket", description="Open a private support ticket.")
@app_commands.guild_only()
@app_commands.checks.cooldown(1, 120.0, key=lambda i: (i.guild_id, i.user.id))
async def ticket(interaction: discord.Interaction, reason: app_commands.Range[str, 3, 500]):
    guild = interaction.guild
    category_id = get_setting(guild.id, "ticket_category")
    category = guild.get_channel(category_id) if category_id else None
    support_id = get_setting(guild.id, "support_role")
    support = guild.get_role(support_id) if support_id else None
    if not isinstance(category, discord.CategoryChannel) or not support or support.is_default():
        await interaction.response.send_message("Staff must configure a ticket category and support role first.", ephemeral=True)
        return
    marker = f"summit-ticket:{interaction.user.id}"
    if any(c.topic == marker for c in category.text_channels):
        await interaction.response.send_message("You already have an open ticket.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        support: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_channels=True),
    }
    channel = await guild.create_text_channel(name=f"ticket-{interaction.user.id}", category=category,
                                              topic=marker, overwrites=overwrites, reason="Summit support ticket")
    await channel.send(embed=branded("Summit Games Support", f"Opened by {interaction.user.mention}\n\n{reason}\n\nUse `/ticket-close` when finished. Server administrators can also access tickets."))
    await interaction.followup.send(f"Your ticket is ready: {channel.mention}", ephemeral=True)


@bot.tree.command(name="ticket-close", description="Close your current support ticket without deleting it.")
@app_commands.guild_only()
async def ticket_close(interaction: discord.Interaction):
    channel = interaction.channel
    guild = interaction.guild
    if not isinstance(channel, discord.TextChannel) or not channel.topic or not channel.topic.startswith("summit-ticket:") or channel.category_id != get_setting(guild.id, "ticket_category"):
        await interaction.response.send_message("Use this command inside an open Summit ticket.", ephemeral=True)
        return
    owner_id = int(channel.topic.split(":", 1)[1])
    support_id = get_setting(guild.id, "support_role")
    is_staff = interaction.user.guild_permissions.manage_channels or any(r.id == support_id for r in interaction.user.roles)
    if interaction.user.id != owner_id and not is_staff:
        await interaction.response.send_message("Only the ticket owner or support staff can close this ticket.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    owner = guild.get_member(owner_id)
    if owner:
        overwrite = channel.overwrites_for(owner)
        overwrite.send_messages = False
        await channel.set_permissions(owner, overwrite=overwrite, reason="Support ticket closed")
    await channel.edit(name=f"closed-{owner_id}", topic=f"summit-closed:{owner_id}", reason="Support ticket closed")
    await channel.send(embed=branded("Ticket Closed", "This ticket has been closed. Staff may archive or delete it when appropriate."))
    await interaction.followup.send("Ticket closed. Its history was preserved.", ephemeral=True)


async def moderation_target_ok(interaction: discord.Interaction, member: discord.Member) -> bool:
    guild = interaction.guild
    if (member.id in (interaction.user.id, guild.owner_id, bot.user.id) or
            (interaction.user.id != guild.owner_id and interaction.user.top_role <= member.top_role) or
            guild.me.top_role <= member.top_role):
        await interaction.response.send_message("You cannot moderate this member because of the role hierarchy.", ephemeral=True)
        return False
    return True


@bot.tree.command(name="timeout", description="Temporarily restrict a member for a rule violation.")
@app_commands.guild_only()
@app_commands.default_permissions(moderate_members=True)
@app_commands.checks.has_permissions(moderate_members=True)
@app_commands.checks.bot_has_permissions(moderate_members=True)
async def timeout(interaction: discord.Interaction, member: discord.Member,
                  minutes: app_commands.Range[int, 1, 10080], reason: app_commands.Range[str, 3, 300]):
    if not await moderation_target_ok(interaction, member):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    await member.timeout(timedelta(minutes=minutes), reason=f"{interaction.user} | {reason}")
    await interaction.followup.send(f"Timeout applied for {minutes} minute(s).", ephemeral=True)


@bot.tree.command(name="kick", description="Remove a member for a rule violation.")
@app_commands.guild_only()
@app_commands.default_permissions(kick_members=True)
@app_commands.checks.has_permissions(kick_members=True)
@app_commands.checks.bot_has_permissions(kick_members=True)
async def kick(interaction: discord.Interaction, member: discord.Member, reason: app_commands.Range[str, 3, 300]):
    if not await moderation_target_ok(interaction, member):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    await member.kick(reason=f"{interaction.user} | {reason}")
    await interaction.followup.send("Member kicked.", ephemeral=True)


@bot.tree.command(name="ban", description="Ban a member for a serious rule violation.")
@app_commands.guild_only()
@app_commands.default_permissions(ban_members=True)
@app_commands.checks.has_permissions(ban_members=True)
@app_commands.checks.bot_has_permissions(ban_members=True)
async def ban(interaction: discord.Interaction, member: discord.Member, reason: app_commands.Range[str, 3, 300]):
    if not await moderation_target_ok(interaction, member):
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    await member.ban(reason=f"{interaction.user} | {reason}", delete_message_seconds=0)
    await interaction.followup.send("Member banned. Existing messages were preserved.", ephemeral=True)


@bot.tree.command(name="server-info", description="View Summit Games server statistics.")
@app_commands.guild_only()
async def server_info(interaction: discord.Interaction):
    guild = interaction.guild
    embed = branded(guild.name, "Community information")
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.add_field(name="Members", value=str(guild.member_count or len(guild.members)))
    embed.add_field(name="Channels", value=str(len(guild.channels)))
    embed.add_field(name="Created", value=discord.utils.format_dt(guild.created_at, style="D"))
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="help", description="View available Summit Games bot commands.")
async def help_command(interaction: discord.Interaction):
    embed = branded("Summit Games | Commands", "**Community**\n`/server-info` · `/suggest` · `/playtest` · `/ticket` · `/ticket-close`\n\n**Staff**\n`/setup` · `/rules-setup` · `/announce` · `/dev-update` · `/timeout` · `/kick` · `/ban`\n\nStaff commands require the appropriate Discord permissions.")
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.error
async def command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CommandOnCooldown):
        message = f"Please try again in {error.retry_after:.0f} seconds."
    elif isinstance(error, (app_commands.MissingPermissions, app_commands.BotMissingPermissions)):
        message = "You or the bot do not have the permissions required for this command."
    elif isinstance(error, app_commands.NoPrivateMessage):
        message = "This command must be used in a server."
    elif isinstance(error, app_commands.CheckFailure):
        message = "You cannot use this command here."
    else:
        print(f"Command error: {error!r}")
        message = "The command could not be completed. Check bot permissions and the host console."
    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except discord.HTTPException:
        pass


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("Missing DISCORD_TOKEN. Add your bot token as an environment variable on your host.")
    if GUILD_ID and not GUILD_ID.isdigit():
        raise SystemExit("GUILD_ID must be a numeric Discord server ID.")
    bot.run(TOKEN)
