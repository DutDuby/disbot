import os
import threading
import sys
import asyncio
from datetime import timedelta
from pathlib import Path
from flask import Flask, request, jsonify
from flask_socketio import SocketIO, emit
import discord
from discord.ext import commands
from discord.ui import View, Button, Select, Modal, TextInput
from dotenv import load_dotenv

# Load environment variables from .env file
env_path = Path(__file__).parent / '.env'
load_dotenv(env_path)

print(f"Loading .env from: {env_path}")
print(f".env exists: {env_path.exists()}")

# Configuration - USE VARIABLE NAMES, NOT THE VALUES!
TOKEN = os.getenv("DISCORD_TOKEN")           # This reads from DISCORD_TOKEN in .env
API_KEY = os.getenv("BOT_API_KEY")            # This reads from BOT_API_KEY in .env
DEFAULT_GUILD_ID = os.getenv("GUILD_ID")      # Optional default

print("=== BOT STARTING ===")
print(f"Token starts with: {TOKEN[:10] if TOKEN else 'None'}...")
print(f"API_KEY exists: {'Yes' if API_KEY else 'No'}")
print("===================")

if not TOKEN:
    print("❌ ERROR: DISCORD_TOKEN not found in environment variables")
    print("\nPlease check your .env file. It should contain:")
    print("DISCORD_TOKEN=your_discord_bot_token_here")
    print("BOT_API_KEY=your_api_key_here")
    sys.exit(1)

if not API_KEY:
    print("❌ ERROR: BOT_API_KEY not found in environment variables")
    sys.exit(1)

# Discord Bot setup with all intents
intents = discord.Intents.all()
bot = commands.Bot(command_prefix="!", intents=intents)

# Flask app setup
app = Flask(__name__)
app.config['SECRET_KEY'] = API_KEY
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# Store active guild connections
active_guilds = {}

# ==================== DISCORD DASHBOARD CLASSES ====================

class ConfirmView(View):
    """Confirmation view for actions"""
    def __init__(self, interaction, action_func, *args, **kwargs):
        super().__init__(timeout=30)
        self.interaction = interaction
        self.action_func = action_func
        self.args = args
        self.kwargs = kwargs
        self.value = None
        self.followup_interaction = None

    @discord.ui.button(label="✅ Confirm", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = True
        self.followup_interaction = interaction
        self.stop()
        await interaction.response.defer()
        await self.action_func(*self.args, **self.kwargs)

    @discord.ui.button(label="❌ Cancel", style=discord.ButtonStyle.danger)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = False
        self.stop()
        await interaction.response.send_message("❌ Action cancelled.", ephemeral=True)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.message.edit(view=self)
        except:
            pass

class BanModal(Modal, title="⛔ Ban User"):
    user_id = TextInput(label="User ID", placeholder="Enter Discord user ID", required=True)
    reason = TextInput(label="Reason", placeholder="Enter ban reason (optional)", required=False, style=discord.TextStyle.paragraph)

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            user_id = int(self.user_id.value)
            try:
                member = await interaction.guild.fetch_member(user_id)
            except discord.NotFound:
                return await interaction.followup.send("❌ Invalid user ID or user not in this server.", ephemeral=True)
            
            if not interaction.guild.me.guild_permissions.ban_members:
                return await interaction.followup.send("❌ I don't have permission to ban members.", ephemeral=True)
            
            if member.top_role >= interaction.guild.me.top_role:
                return await interaction.followup.send("❌ I cannot ban this user due to role hierarchy.", ephemeral=True)
            
            reason_text = self.reason.value or "No reason provided"
            
            view = ConfirmView(interaction, self.execute_ban, interaction.guild, member, reason_text)
            embed = discord.Embed(
                title="⛔ Ban Confirmation",
                description=f"Are you sure you want to ban **{member.name}** ({member.id})?\nReason: {reason_text}",
                color=discord.Color.red()
            )
            view.message = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            
        except ValueError:
            await interaction.followup.send("❌ User ID must be a number.", ephemeral=True)

    async def execute_ban(self, guild, member, reason):
        try:
            await member.ban(reason=reason)
            embed = discord.Embed(
                title="✅ Ban Successful",
                description=f"**{member.name}** has been banned.\nReason: {reason}",
                color=discord.Color.green()
            )
            await self.followup_interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await self.followup_interaction.followup.send(f"❌ Error: {str(e)}", ephemeral=True)

class KickModal(Modal, title="👢 Kick User"):
    user_id = TextInput(label="User ID", placeholder="Enter Discord user ID", required=True)
    reason = TextInput(label="Reason", placeholder="Enter kick reason (optional)", required=False, style=discord.TextStyle.paragraph)

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            user_id = int(self.user_id.value)
            try:
                member = await interaction.guild.fetch_member(user_id)
            except discord.NotFound:
                return await interaction.followup.send("❌ Invalid user ID or user not in this server.", ephemeral=True)
            
            if not interaction.guild.me.guild_permissions.kick_members:
                return await interaction.followup.send("❌ I don't have permission to kick members.", ephemeral=True)
            
            if member.top_role >= interaction.guild.me.top_role:
                return await interaction.followup.send("❌ I cannot kick this user due to role hierarchy.", ephemeral=True)
            
            reason_text = self.reason.value or "No reason provided"
            
            view = ConfirmView(interaction, self.execute_kick, interaction.guild, member, reason_text)
            embed = discord.Embed(
                title="👢 Kick Confirmation",
                description=f"Are you sure you want to kick **{member.name}** ({member.id})?\nReason: {reason_text}",
                color=discord.Color.orange()
            )
            view.message = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            
        except ValueError:
            await interaction.followup.send("❌ User ID must be a number.", ephemeral=True)

    async def execute_kick(self, guild, member, reason):
        try:
            await member.kick(reason=reason)
            embed = discord.Embed(
                title="✅ Kick Successful",
                description=f"**{member.name}** has been kicked.\nReason: {reason}",
                color=discord.Color.green()
            )
            await self.followup_interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await self.followup_interaction.followup.send(f"❌ Error: {str(e)}", ephemeral=True)

class TimeoutModal(Modal, title="⏰ Timeout User"):
    user_id = TextInput(label="User ID", placeholder="Enter Discord user ID", required=True)
    duration = TextInput(label="Duration (minutes)", placeholder="e.g., 60", required=True)
    reason = TextInput(label="Reason", placeholder="Enter timeout reason (optional)", required=False, style=discord.TextStyle.paragraph)

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            user_id = int(self.user_id.value)
            duration = int(self.duration.value)
            
            if duration <= 0:
                return await interaction.followup.send("❌ Duration must be a positive number.", ephemeral=True)
            if duration > 40320:  # 28 days max
                return await interaction.followup.send("❌ Duration cannot exceed 28 days (40320 minutes).", ephemeral=True)
            
            try:
                member = await interaction.guild.fetch_member(user_id)
            except discord.NotFound:
                return await interaction.followup.send("❌ Invalid user ID or user not in this server.", ephemeral=True)
            
            if not interaction.guild.me.guild_permissions.moderate_members:
                return await interaction.followup.send("❌ I don't have permission to timeout members.", ephemeral=True)
            
            if member.top_role >= interaction.guild.me.top_role:
                return await interaction.followup.send("❌ I cannot timeout this user due to role hierarchy.", ephemeral=True)
            
            reason_text = self.reason.value or "No reason provided"
            
            view = ConfirmView(interaction, self.execute_timeout, interaction.guild, member, duration, reason_text)
            embed = discord.Embed(
                title="⏰ Timeout Confirmation",
                description=f"Are you sure you want to timeout **{member.name}** ({member.id})?\nDuration: {duration} minutes\nReason: {reason_text}",
                color=discord.Color.gold()
            )
            view.message = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            
        except ValueError:
            await interaction.followup.send("❌ User ID and Duration must be numbers.", ephemeral=True)

    async def execute_timeout(self, guild, member, duration, reason):
        try:
            timeout_until = discord.utils.utcnow() + timedelta(minutes=duration)
            await member.timeout(timeout_until, reason=reason)
            embed = discord.Embed(
                title="✅ Timeout Successful",
                description=f"**{member.name}** has been timed out.\nDuration: {duration} minutes\nReason: {reason}",
                color=discord.Color.green()
            )
            await self.followup_interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await self.followup_interaction.followup.send(f"❌ Error: {str(e)}", ephemeral=True)

class NicknameModal(Modal, title="✏️ Change Nickname"):
    user_id = TextInput(label="User ID", placeholder="Enter Discord user ID", required=True)
    nickname = TextInput(label="New Nickname", placeholder="Enter new nickname", required=True)

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        try:
            user_id = int(self.user_id.value)
            nickname = self.nickname.value
            
            if len(nickname) > 32:
                return await interaction.followup.send("❌ Nickname cannot exceed 32 characters.", ephemeral=True)
            
            try:
                member = await interaction.guild.fetch_member(user_id)
            except discord.NotFound:
                return await interaction.followup.send("❌ Invalid user ID or user not in this server.", ephemeral=True)
            
            if member.id == interaction.guild.me.id:
                if not interaction.guild.me.guild_permissions.change_nickname:
                    return await interaction.followup.send("❌ I don't have permission to change my own nickname.", ephemeral=True)
            else:
                if not interaction.guild.me.guild_permissions.manage_nicknames:
                    return await interaction.followup.send("❌ I don't have permission to change other users' nicknames.", ephemeral=True)
            
            if member.top_role >= interaction.guild.me.top_role and member.id != interaction.guild.me.id:
                return await interaction.followup.send("❌ I cannot change this user's nickname due to role hierarchy.", ephemeral=True)
            
            view = ConfirmView(interaction, self.execute_nickname, interaction.guild, member, nickname)
            embed = discord.Embed(
                title="✏️ Nickname Change Confirmation",
                description=f"Are you sure you want to change **{member.name}**'s nickname to **{nickname}**?",
                color=discord.Color.blue()
            )
            view.message = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            
        except ValueError:
            await interaction.followup.send("❌ User ID must be a number.", ephemeral=True)

    async def execute_nickname(self, guild, member, nickname):
        try:
            await member.edit(nick=nickname)
            embed = discord.Embed(
                title="✅ Nickname Changed",
                description=f"**{member.name}**'s nickname has been changed to **{nickname}**.",
                color=discord.Color.green()
            )
            await self.followup_interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await self.followup_interaction.followup.send(f"❌ Error: {str(e)}", ephemeral=True)

class NukeModal(Modal, title="💣 NUKE SERVER"):
    confirmation = TextInput(
        label="Type 'CONFIRM' to proceed", 
        placeholder="Type CONFIRM in uppercase", 
        required=True,
        min_length=7,
        max_length=7
    )
    reason = TextInput(
        label="Reason", 
        placeholder="Why are you nuking the server?", 
        required=False, 
        style=discord.TextStyle.paragraph
    )

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        if self.confirmation.value != "CONFIRM":
            return await interaction.followup.send("❌ You must type CONFIRM exactly to proceed.", ephemeral=True)
        
        if not interaction.guild.me.guild_permissions.administrator:
            return await interaction.followup.send("❌ I need Administrator permission to nuke the server!", ephemeral=True)
        
        # Double confirmation with buttons
        view = ConfirmView(interaction, self.execute_nuke, interaction.guild, self.reason.value or "No reason provided")
        embed = discord.Embed(
            title="💣 NUKE CONFIRMATION",
            description="⚠️ **WARNING: This will delete ALL channels and create a new one!** ⚠️\n\nAre you absolutely sure?",
            color=discord.Color.red()
        )
        view.message = await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    async def execute_nuke(self, guild, reason):
        try:
            # Create a backup channel name with timestamp
            new_channel_name = f"nuked-{discord.utils.utcnow().strftime('%Y%m%d-%H%M%S')}"
            
            # Create new channel first (to have a place to send updates)
            nuke_log = None
            try:
                nuke_log = await guild.create_text_channel(
                    name=new_channel_name, 
                    reason=f"Server nuked: {reason}"
                )
            except Exception as e:
                print(f"Failed to create nuke log channel: {e}")
            
            # Delete all existing channels
            deleted_count = 0
            failed_count = 0
            
            for channel in guild.channels:
                try:
                    await channel.delete(reason=f"Server nuked: {reason}")
                    deleted_count += 1
                    await asyncio.sleep(0.5)  # Small delay to avoid rate limits
                except Exception as e:
                    failed_count += 1
                    print(f"Failed to delete channel {channel.name}: {e}")
            
            # Create a new general channel if nuke_log wasn't created
            if not nuke_log:
                try:
                    nuke_log = await guild.create_text_channel(
                        name="general", 
                        reason=f"Server nuked: {reason}"
                    )
                except Exception as e:
                    print(f"Failed to create general channel: {e}")
                    return await self.followup_interaction.followup.send(
                        "❌ Failed to create new channel after nuke!", 
                        ephemeral=True
                    )
            
            # Send nuke report
            embed = discord.Embed(
                title="💣 NUKE COMPLETE",
                description=f"**{deleted_count}** channels have been deleted.\nFailed to delete: {failed_count}\nNew channel created: {nuke_log.mention}",
                color=discord.Color.red()
            )
            embed.add_field(name="Reason", value=reason or "No reason provided", inline=False)
            embed.set_footer(text="This server has been nuked!")
            
            await nuke_log.send(embed=embed)
            await self.followup_interaction.followup.send("✅ Server nuke completed!", ephemeral=True)
            
        except Exception as e:
            await self.followup_interaction.followup.send(f"❌ Error during nuke: {str(e)}", ephemeral=True)

class DashboardView(View):
    """Main dashboard view with buttons and select menu"""
    def __init__(self, bot):
        super().__init__(timeout=180)
        self.bot = bot

    @discord.ui.select(
        placeholder="📋 Select a moderation action...",
        options=[
            discord.SelectOption(label="Ban User", description="Ban a member from the server", emoji="⛔", value="ban"),
            discord.SelectOption(label="Kick User", description="Kick a member from the server", emoji="👢", value="kick"),
            discord.SelectOption(label="Timeout User", description="Put a member in timeout", emoji="⏰", value="timeout"),
            discord.SelectOption(label="Change Nickname", description="Change a member's nickname", emoji="✏️", value="nickname"),
            discord.SelectOption(label="💣 NUKE SERVER", description="⚠️ DANGER: Delete all channels", emoji="💣", value="nuke"),
        ]
    )
    async def select_callback(self, interaction: discord.Interaction, select: discord.ui.Select):
        action = select.values[0]
        
        if action == "ban":
            await interaction.response.send_modal(BanModal(self.bot))
        elif action == "kick":
            await interaction.response.send_modal(KickModal(self.bot))
        elif action == "timeout":
            await interaction.response.send_modal(TimeoutModal(self.bot))
        elif action == "nickname":
            await interaction.response.send_modal(NicknameModal(self.bot))
        elif action == "nuke":
            await interaction.response.send_modal(NukeModal(self.bot))

    @discord.ui.button(label="🔄 Refresh", style=discord.ButtonStyle.secondary, row=1)
    async def refresh_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🛡️ Moderation Dashboard",
            description="Select an action from the dropdown menu below.\nAll actions are ephemeral (only visible to you).",
            color=discord.Color.blue()
        )
        embed.add_field(name="⛔ Ban", value="Permanently ban a member", inline=True)
        embed.add_field(name="👢 Kick", value="Kick a member from the server", inline=True)
        embed.add_field(name="⏰ Timeout", value="Put a member in timeout", inline=True)
        embed.add_field(name="✏️ Nickname", value="Change a member's nickname", inline=True)
        embed.add_field(name="💣 NUKE", value="⚠️ **DANGER:** Delete ALL channels", inline=True)
        embed.set_footer(text="⚠️ NUKE requires CONFIRMATION - Use with caution!")
        
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="❌ Close", style=discord.ButtonStyle.danger, row=1)
    async def close_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.message.delete()

# ==================== DISCORD COMMANDS ====================

@bot.command(name="dashboard", aliases=["db", "mod"])
@commands.has_permissions(administrator=True)
async def dashboard_command(ctx):
    """Open the moderation dashboard"""
    embed = discord.Embed(
        title="🛡️ Moderation Dashboard",
        description="Select an action from the dropdown menu below.\nAll actions are ephemeral (only visible to you).",
        color=discord.Color.blue()
    )
    embed.add_field(name="⛔ Ban", value="Permanently ban a member", inline=True)
    embed.add_field(name="👢 Kick", value="Kick a member from the server", inline=True)
    embed.add_field(name="⏰ Timeout", value="Put a member in timeout", inline=True)
    embed.add_field(name="✏️ Nickname", value="Change a member's nickname", inline=True)
    embed.add_field(name="💣 NUKE", value="⚠️ **DANGER:** Delete ALL channels", inline=True)
    embed.set_footer(text="⚠️ NUKE requires CONFIRMATION - Use with caution!")
    
    view = DashboardView(bot)
    await ctx.send(embed=embed, view=view)

@bot.tree.command(name="dashboard", description="Open the moderation dashboard")
@discord.app_commands.default_permissions(administrator=True)
async def slash_dashboard(interaction: discord.Interaction):
    """Slash command for the moderation dashboard"""
    embed = discord.Embed(
        title="🛡️ Moderation Dashboard",
        description="Select an action from the dropdown menu below.\nAll actions are ephemeral (only visible to you).",
        color=discord.Color.blue()
    )
    embed.add_field(name="⛔ Ban", value="Permanently ban a member", inline=True)
    embed.add_field(name="👢 Kick", value="Kick a member from the server", inline=True)
    embed.add_field(name="⏰ Timeout", value="Put a member in timeout", inline=True)
    embed.add_field(name="✏️ Nickname", value="Change a member's nickname", inline=True)
    embed.add_field(name="💣 NUKE", value="⚠️ **DANGER:** Delete ALL channels", inline=True)
    embed.set_footer(text="⚠️ NUKE requires CONFIRMATION - Use with caution!")
    
    view = DashboardView(bot)
    await interaction.response.send_message(embed=embed, view=view)

# ==================== HELPER FUNCTIONS ====================

def verify_api_key():
    """Check if the request has the correct API key"""
    received_key = request.headers.get("X-API-Key")
    return received_key == API_KEY

def get_guild_from_request():
    """Get guild ID from request (query param or JSON)"""
    # Try to get from query parameters
    guild_id = request.args.get('guild_id')
    
    # If not in query, try to get from JSON body
    if not guild_id and request.is_json:
        data = request.get_json()
        guild_id = data.get('guild_id') if data else None
    
    if not guild_id:
        return None
    
    try:
        return int(guild_id)
    except (ValueError, TypeError):
        return None

async def get_guild(guild_id):
    """Get guild by ID"""
    if not guild_id:
        return None
    return bot.get_guild(guild_id)

def check_permissions(guild, member, action):
    """Check if bot has required permissions for a member"""
    bot_member = guild.get_member(bot.user.id)
    
    if not bot_member:
        return False, "Bot not found in guild"
    
    permissions = bot_member.guild_permissions
    
    if action == "ban":
        if not permissions.ban_members:
            return False, "Bot lacks BAN_MEMBERS permission"
    elif action == "kick":
        if not permissions.kick_members:
            return False, "Bot lacks KICK_MEMBERS permission"
    elif action == "moderate":
        if not permissions.moderate_members:
            return False, "Bot lacks MODERATE_MEMBERS permission"
    elif action == "change_nickname":
        if not permissions.change_nickname:
            return False, "Bot lacks CHANGE_NICKNAME permission"
    elif action == "manage_nicknames":
        if not permissions.manage_nicknames:
            return False, "Bot lacks MANAGE_NICKNAMES permission"
    elif action == "manage_roles":
        if not permissions.manage_roles:
            return False, "Bot lacks MANAGE_ROLES permission"
    elif action == "manage_channels":
        if not permissions.manage_channels:
            return False, "Bot lacks MANAGE_CHANNELS permission"
    elif action == "manage_messages":
        if not permissions.manage_messages:
            return False, "Bot lacks MANAGE_MESSAGES permission"
    elif action == "send_messages":
        if not permissions.send_messages:
            return False, "Bot lacks SEND_MESSAGES permission"
    
    # Check hierarchy (can't modify members with higher role)
    if hasattr(member, 'top_role') and member.top_role >= bot_member.top_role:
        return False, f"Target user has higher or equal role than bot"
    
    return True, "OK"

# ==================== DISCORD EVENTS ====================

@bot.event
async def on_ready():
    print(f"\n✅✅✅ BOT IS ONLINE! ✅✅✅")
    print(f"Bot user: {bot.user}")
    print(f"Bot ID: {bot.user.id}")
    print(f"Bot is in {len(bot.guilds)} guilds:")
    for guild in bot.guilds:
        print(f"  • {guild.name} (ID: {guild.id})")
    
    # Sync slash commands
    try:
        synced = await bot.tree.sync()
        print(f"✅ Synced {len(synced)} slash commands")
    except Exception as e:
        print(f"❌ Failed to sync slash commands: {e}")
    
    print("\n📌 Bot is ready to connect to any server via web dashboard")
    print("   Use the dashboard to enter Server ID and connect")
    print("   Use /dashboard in Discord for in-app moderation")
    print("   💣 NUKE option available with double confirmation\n")

@bot.event
async def on_guild_join(guild):
    """Called when bot joins a new guild"""
    print(f"✅ Bot joined new guild: {guild.name} (ID: {guild.id})")

@bot.event
async def on_guild_remove(guild):
    """Called when bot leaves a guild"""
    print(f"❌ Bot left guild: {guild.name} (ID: {guild.id})")

# ==================== FLASK API ENDPOINTS ====================

@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint - can check specific guild"""
    guild_id = get_guild_from_request()
    
    if guild_id:
        guild = bot.get_guild(guild_id)
        return jsonify({
            "status": "healthy", 
            "bot_online": bot.is_ready(),
            "guild_connected": bool(guild),
            "guild_id": guild_id,
            "guild_name": guild.name if guild else None
        })
    else:
        return jsonify({
            "status": "healthy", 
            "bot_online": bot.is_ready(),
            "guilds_available": [{"id": str(g.id), "name": g.name} for g in bot.guilds]
        })

@app.route("/validate-guild", methods=["GET"])
def validate_guild():
    """Check if bot is in a specific guild"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    guild_id = get_guild_from_request()
    if not guild_id:
        return jsonify({"error": "No guild ID provided"}), 400
    
    guild = bot.get_guild(guild_id)
    
    if not guild:
        return jsonify({
            "connected": False,
            "error": "Bot not in this server"
        })
    
    # Get bot's member object to check permissions
    bot_member = guild.get_member(bot.user.id)
    permissions = bot_member.guild_permissions if bot_member else None
    
    return jsonify({
        "connected": True,
        "guild_id": str(guild.id),
        "guild_name": guild.name,
        "member_count": guild.member_count,
        "bot_permissions": {
            "administrator": permissions.administrator if permissions else False,
            "ban_members": permissions.ban_members if permissions else False,
            "kick_members": permissions.kick_members if permissions else False,
            "manage_channels": permissions.manage_channels if permissions else False,
            "manage_roles": permissions.manage_roles if permissions else False,
            "manage_messages": permissions.manage_messages if permissions else False
        } if permissions else None
    })

@app.route("/members", methods=["GET"])
def get_members():
    """Get all members in the guild"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    guild_id = get_guild_from_request()
    if not guild_id:
        return jsonify({"error": "No guild ID provided"}), 400
    
    async def get_members_task():
        guild = await get_guild(guild_id)
        if not guild:
            return {"error": "Guild not found"}
        
        members = []
        async for member in guild.fetch_members(limit=None):
            members.append({
                "id": str(member.id),
                "name": member.name,
                "display_name": member.display_name,
                "nick": member.nick,
                "joined_at": member.joined_at.isoformat() if member.joined_at else None,
                "roles": [{"id": str(role.id), "name": role.name} for role in member.roles],
                "top_role": {"id": str(member.top_role.id), "name": member.top_role.name},
                "bot": member.bot,
                "status": str(member.status) if member.status else "offline"
            })
        
        return {"members": members, "count": len(members)}
    
    # Run async function in bot loop
    future = asyncio.run_coroutine_threadsafe(get_members_task(), bot.loop)
    try:
        result = future.result(timeout=30)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 404
    
    return jsonify(result)

@app.route("/member/<int:member_id>", methods=["GET"])
def get_member(member_id):
    """Get specific member details"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    guild_id = get_guild_from_request()
    if not guild_id:
        return jsonify({"error": "No guild ID provided"}), 400
    
    async def get_member_task():
        guild = await get_guild(guild_id)
        if not guild:
            return {"error": "Guild not found"}
        
        try:
            member = await guild.fetch_member(member_id)
            return {
                "id": str(member.id),
                "name": member.name,
                "display_name": member.display_name,
                "nick": member.nick,
                "joined_at": member.joined_at.isoformat() if member.joined_at else None,
                "roles": [{"id": str(role.id), "name": role.name} for role in member.roles],
                "top_role": {"id": str(member.top_role.id), "name": member.top_role.name},
                "permissions": {
                    "administrator": member.guild_permissions.administrator,
                    "kick_members": member.guild_permissions.kick_members,
                    "ban_members": member.guild_permissions.ban_members
                },
                "bot": member.bot,
                "status": str(member.status) if member.status else "offline"
            }
        except discord.NotFound:
            return {"error": "Member not found"}
    
    future = asyncio.run_coroutine_threadsafe(get_member_task(), bot.loop)
    try:
        result = future.result(timeout=10)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 404
    
    return jsonify(result)

@app.route("/member/roles", methods=["POST"])
def manage_member_roles():
    """Add or remove roles from a member"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    user_id = data.get("user_id")
    role_id = data.get("role_id")
    action = data.get("action")  # "add" or "remove"
    
    if not guild_id or not user_id or not role_id:
        return jsonify({"error": "Missing required fields"}), 400
    
    if action not in ["add", "remove"]:
        return jsonify({"error": "Action must be 'add' or 'remove'"}), 400
    
    async def role_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        try:
            member = await guild.fetch_member(int(user_id))
            role = guild.get_role(int(role_id))
            
            if not role:
                return {"error": "Role not found"}
            
            # Check permissions
            has_perm, message = check_permissions(guild, member, "manage_roles")
            if not has_perm:
                return {"error": message}
            
            if action == "add":
                await member.add_roles(role, reason="Added via dashboard")
                print(f"✅ Added role {role.name} to {member.name} in guild {guild_id}")
            else:
                await member.remove_roles(role, reason="Removed via dashboard")
                print(f"✅ Removed role {role.name} from {member.name} in guild {guild_id}")
            
            return {"success": True, "action": action, "role": role.name}
            
        except discord.NotFound:
            return {"error": "Member not found"}
        except discord.Forbidden:
            return {"error": "Bot lacks permission to manage roles"}
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(role_task(), bot.loop)
    try:
        result = future.result(timeout=10)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)

@app.route("/channels", methods=["GET"])
def get_channels():
    """Get all channels in the guild"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    guild_id = get_guild_from_request()
    if not guild_id:
        return jsonify({"error": "No guild ID provided"}), 400
    
    guild = bot.get_guild(guild_id)
    if not guild:
        return jsonify({"error": "Guild not found"}), 404
    
    channels = []
    for channel in guild.channels:
        channel_data = {
            "id": str(channel.id),
            "name": channel.name,
            "type": str(channel.type),
            "position": channel.position,
            "category": channel.category.name if channel.category else None,
            "category_id": str(channel.category.id) if channel.category else None
        }
        
        # Add more details for text channels
        if isinstance(channel, discord.TextChannel):
            channel_data["topic"] = channel.topic
            channel_data["slowmode_delay"] = channel.slowmode_delay
            channel_data["nsfw"] = channel.nsfw
        
        # Add more details for voice channels
        elif isinstance(channel, discord.VoiceChannel):
            channel_data["bitrate"] = channel.bitrate
            channel_data["user_limit"] = channel.user_limit
        
        channels.append(channel_data)
    
    return jsonify({"channels": channels, "count": len(channels)})

@app.route("/channel/<int:channel_id>", methods=["GET"])
def get_channel(channel_id):
    """Get specific channel details"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    guild_id = get_guild_from_request()
    if not guild_id:
        return jsonify({"error": "No guild ID provided"}), 400
    
    guild = bot.get_guild(guild_id)
    if not guild:
        return jsonify({"error": "Guild not found"}), 404
    
    channel = guild.get_channel(channel_id)
    if not channel:
        return jsonify({"error": "Channel not found"}), 404
    
    channel_data = {
        "id": str(channel.id),
        "name": channel.name,
        "type": str(channel.type),
        "position": channel.position,
        "category": channel.category.name if channel.category else None,
        "category_id": str(channel.category.id) if channel.category else None,
        "created_at": channel.created_at.isoformat() if channel.created_at else None
    }
    
    # Add more details for text channels
    if isinstance(channel, discord.TextChannel):
        channel_data["topic"] = channel.topic
        channel_data["slowmode_delay"] = channel.slowmode_delay
        channel_data["nsfw"] = channel.nsfw
    
    # Add more details for voice channels
    elif isinstance(channel, discord.VoiceChannel):
        channel_data["bitrate"] = channel.bitrate
        channel_data["user_limit"] = channel.user_limit
    
    return jsonify(channel_data)

@app.route("/channel/create", methods=["POST"])
def create_channel():
    """Create a new channel"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    name = data.get("name")
    channel_type = data.get("type", "text")  # text, voice, category
    category_id = data.get("category_id")
    topic = data.get("topic", "")
    nsfw = data.get("nsfw", False)
    bitrate = data.get("bitrate", 64000)
    user_limit = data.get("user_limit", 0)
    
    if not guild_id or not name:
        return jsonify({"error": "Missing guild_id or name"}), 400
    
    async def create_channel_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        # Check permissions
        bot_member = guild.get_member(bot.user.id)
        if not bot_member or not bot_member.guild_permissions.manage_channels:
            return {"error": "Bot lacks MANAGE_CHANNELS permission"}
        
        category = None
        if category_id:
            category = guild.get_channel(int(category_id))
            if not category or not isinstance(category, discord.CategoryChannel):
                return {"error": "Invalid category"}
        
        try:
            if channel_type == "text":
                channel = await guild.create_text_channel(
                    name=name,
                    category=category,
                    topic=topic,
                    nsfw=nsfw,
                    reason="Created via dashboard"
                )
            elif channel_type == "voice":
                channel = await guild.create_voice_channel(
                    name=name,
                    category=category,
                    bitrate=bitrate,
                    user_limit=user_limit,
                    reason="Created via dashboard"
                )
            elif channel_type == "category":
                channel = await guild.create_category(
                    name=name,
                    reason="Created via dashboard"
                )
            else:
                return {"error": "Invalid channel type"}
            
            print(f"✅ Created channel: {channel.name} in guild {guild_id}")
            return {"success": True, "channel_id": str(channel.id), "channel_name": channel.name}
            
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(create_channel_task(), bot.loop)
    try:
        result = future.result(timeout=30)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)

@app.route("/channel/<int:channel_id>/edit", methods=["POST"])
def edit_channel(channel_id):
    """Edit an existing channel"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    name = data.get("name")
    category_id = data.get("category_id")
    topic = data.get("topic")
    nsfw = data.get("nsfw")
    bitrate = data.get("bitrate")
    user_limit = data.get("user_limit")
    position = data.get("position")
    
    if not guild_id:
        return jsonify({"error": "Missing guild_id"}), 400
    
    async def edit_channel_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        channel = guild.get_channel(channel_id)
        if not channel:
            return {"error": "Channel not found"}
        
        # Check permissions
        bot_member = guild.get_member(bot.user.id)
        if not bot_member or not bot_member.guild_permissions.manage_channels:
            return {"error": "Bot lacks MANAGE_CHANNELS permission"}
        
        try:
            edit_kwargs = {}
            if name is not None:
                edit_kwargs["name"] = name
            if category_id is not None:
                if category_id:
                    category = guild.get_channel(int(category_id))
                    if category and isinstance(category, discord.CategoryChannel):
                        edit_kwargs["category"] = category
                else:
                    edit_kwargs["category"] = None
            if position is not None:
                edit_kwargs["position"] = position
            
            # Text channel specific edits
            if isinstance(channel, discord.TextChannel):
                if topic is not None:
                    edit_kwargs["topic"] = topic
                if nsfw is not None:
                    edit_kwargs["nsfw"] = nsfw
            
            # Voice channel specific edits
            elif isinstance(channel, discord.VoiceChannel):
                if bitrate is not None:
                    edit_kwargs["bitrate"] = bitrate
                if user_limit is not None:
                    edit_kwargs["user_limit"] = user_limit
            
            await channel.edit(**edit_kwargs, reason="Edited via dashboard")
            print(f"✅ Edited channel: {channel.name} in guild {guild_id}")
            return {"success": True, "channel_name": channel.name}
            
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(edit_channel_task(), bot.loop)
    try:
        result = future.result(timeout=30)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)

@app.route("/channel/<int:channel_id>/delete", methods=["POST"])
def delete_channel(channel_id):
    """Delete a channel"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    
    if not guild_id:
        return jsonify({"error": "Missing guild_id"}), 400
    
    async def delete_channel_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        channel = guild.get_channel(channel_id)
        if not channel:
            return {"error": "Channel not found"}
        
        # Check permissions
        bot_member = guild.get_member(bot.user.id)
        if not bot_member or not bot_member.guild_permissions.manage_channels:
            return {"error": "Bot lacks MANAGE_CHANNELS permission"}
        
        try:
            channel_name = channel.name
            await channel.delete(reason="Deleted via dashboard")
            print(f"✅ Deleted channel: {channel_name} from guild {guild_id}")
            return {"success": True, "channel_name": channel_name}
            
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(delete_channel_task(), bot.loop)
    try:
        result = future.result(timeout=30)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)

@app.route("/ban", methods=["POST"])
def ban_user():
    """Ban a user from the guild"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    user_id = data.get("user_id")
    reason = data.get("reason", "Banned from dashboard")
    
    if not guild_id or not user_id:
        return jsonify({"error": "Missing guild_id or user_id"}), 400
    
    async def ban_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        try:
            member = await guild.fetch_member(int(user_id))
            
            # Check permissions
            has_perm, message = check_permissions(guild, member, "ban")
            if not has_perm:
                return {"error": message}
            
            await member.ban(reason=reason)
            print(f"✅ Banned user {user_id} from guild {guild_id}")
            return {"success": True}
            
        except discord.NotFound:
            return {"error": "User not found"}
        except discord.Forbidden:
            return {"error": "Bot lacks permission"}
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(ban_task(), bot.loop)
    try:
        result = future.result(timeout=10)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify({"status": "ban command accepted"})

@app.route("/kick", methods=["POST"])
def kick_user():
    """Kick a user from the guild"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    user_id = data.get("user_id")
    reason = data.get("reason", "Kicked from dashboard")
    
    if not guild_id or not user_id:
        return jsonify({"error": "Missing guild_id or user_id"}), 400
    
    async def kick_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        try:
            member = await guild.fetch_member(int(user_id))
            
            # Check permissions
            has_perm, message = check_permissions(guild, member, "kick")
            if not has_perm:
                return {"error": message}
            
            await member.kick(reason=reason)
            print(f"✅ Kicked user {user_id} from guild {guild_id}")
            return {"success": True}
            
        except discord.NotFound:
            return {"error": "User not found"}
        except discord.Forbidden:
            return {"error": "Bot lacks permission"}
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(kick_task(), bot.loop)
    try:
        result = future.result(timeout=10)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify({"status": "kick command accepted"})

@app.route("/timeout", methods=["POST"])
def timeout_user():
    """Put a user in timeout (mute)"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    user_id = data.get("user_id")
    duration = data.get("duration", 60)  # minutes
    reason = data.get("reason", "Timed out from dashboard")
    
    if not guild_id or not user_id:
        return jsonify({"error": "Missing guild_id or user_id"}), 400
    
    async def timeout_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        try:
            member = await guild.fetch_member(int(user_id))
            
            # Check permissions
            has_perm, message = check_permissions(guild, member, "moderate")
            if not has_perm:
                return {"error": message}
            
            # Convert minutes to datetime
            timeout_until = discord.utils.utcnow() + timedelta(minutes=duration)
            await member.timeout(timeout_until, reason=reason)
            print(f"✅ Timed out user {user_id} in guild {guild_id} for {duration} minutes")
            return {"success": True}
            
        except discord.NotFound:
            return {"error": "User not found"}
        except discord.Forbidden:
            return {"error": "Bot lacks permission"}
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(timeout_task(), bot.loop)
    try:
        result = future.result(timeout=10)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify({"status": "timeout command accepted"})

# ==================== NUKE ENDPOINT ====================

@app.route("/nuke", methods=["POST"])
def nuke_server():
    """Nuke the server - delete all channels (DANGER: This cannot be undone!)"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    reason = data.get("reason", "Nuked from dashboard")
    
    if not guild_id:
        return jsonify({"error": "Missing guild_id"}), 400
    
    async def nuke_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        # Check permissions
        bot_member = guild.get_member(bot.user.id)
        if not bot_member or not bot_member.guild_permissions.administrator:
            return {"error": "Bot needs Administrator permission to nuke the server!"}
        
        try:
            # Create a backup channel name with timestamp
            new_channel_name = f"nuked-{discord.utils.utcnow().strftime('%Y%m%d-%H%M%S')}"
            
            # Create new channel first (to have a place to send updates)
            nuke_log = None
            try:
                nuke_log = await guild.create_text_channel(
                    name=new_channel_name, 
                    reason=f"Server nuked: {reason}"
                )
            except Exception as e:
                print(f"Failed to create nuke log channel: {e}")
            
            # Delete all existing channels
            deleted_count = 0
            failed_count = 0
            
            for channel in guild.channels:
                # Don't delete the newly created channel
                if nuke_log and channel.id == nuke_log.id:
                    continue
                    
                try:
                    await channel.delete(reason=f"Server nuked: {reason}")
                    deleted_count += 1
                    await asyncio.sleep(0.5)  # Small delay to avoid rate limits
                except Exception as e:
                    failed_count += 1
                    print(f"Failed to delete channel {channel.name}: {e}")
            
            # Create a new general channel if nuke_log wasn't created
            if not nuke_log:
                try:
                    nuke_log = await guild.create_text_channel(
                        name="general", 
                        reason=f"Server nuked: {reason}"
                    )
                except Exception as e:
                    print(f"Failed to create general channel: {e}")
                    return {"error": "Failed to create new channel after nuke", "deleted_count": deleted_count}
            
            # Send nuke report
            embed = discord.Embed(
                title="💣 NUKE COMPLETE",
                description=f"**{deleted_count}** channels have been deleted.\nFailed to delete: {failed_count}\nNew channel created: {nuke_log.mention}",
                color=discord.Color.red()
            )
            embed.add_field(name="Reason", value=reason or "No reason provided", inline=False)
            embed.set_footer(text="This server has been nuked!")
            
            await nuke_log.send(embed=embed)
            
            return {
                "success": True, 
                "deleted_count": deleted_count,
                "failed_count": failed_count,
                "new_channel": nuke_log.name
            }
            
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(nuke_task(), bot.loop)
    try:
        result = future.result(timeout=120)  # 2 minute timeout for nuke
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)

@app.route("/nickname", methods=["POST"])
def change_nickname():
    """Change a member's nickname"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    user_id = data.get("user_id")
    nickname = data.get("nickname")
    
    if not guild_id or not user_id:
        return jsonify({"error": "Missing guild_id or user_id"}), 400
    
    async def nickname_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        try:
            member = await guild.fetch_member(int(user_id))
            
            # Check permissions
            has_perm, message = check_permissions(guild, member, 
                "manage_nicknames" if member.id != bot.user.id else "change_nickname")
            if not has_perm:
                return {"error": message}
            
            await member.edit(nick=nickname)
            print(f"✅ Changed nickname for {user_id} to: {nickname} in guild {guild_id}")
            return {"success": True, "nickname": nickname}
            
        except discord.NotFound:
            return {"error": "User not found"}
        except discord.Forbidden:
            return {"error": "Bot lacks permission"}
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(nickname_task(), bot.loop)
    try:
        result = future.result(timeout=10)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify({"status": "nickname changed"})

@app.route("/roles", methods=["GET"])
def get_roles():
    """Get all roles in the guild"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    guild_id = get_guild_from_request()
    if not guild_id:
        return jsonify({"error": "No guild ID provided"}), 400
    
    guild = bot.get_guild(guild_id)
    if not guild:
        return jsonify({"error": "Guild not found"}), 404
    
    roles = []
    for role in sorted(guild.roles, key=lambda r: r.position, reverse=True):
        if role.name != "@everyone":
            roles.append({
                "id": str(role.id),
                "name": role.name,
                "color": str(role.color) if role.color.value != 0 else None,
                "position": role.position,
                "hoist": role.hoist,
                "mentionable": role.mentionable,
                "managed": role.managed,
                "member_count": len(role.members)
            })
    
    return jsonify({"roles": roles, "count": len(roles)})

@app.route("/roles/create", methods=["POST"])
def create_role():
    """Create a new role"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    name = data.get("name")
    color = data.get("color")
    hoist = data.get("hoist", False)
    mentionable = data.get("mentionable", False)
    permissions = data.get("permissions", 0)
    
    if not guild_id or not name:
        return jsonify({"error": "Missing guild_id or name"}), 400
    
    async def create_role_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        # Check permissions
        bot_member = guild.get_member(bot.user.id)
        if not bot_member or not bot_member.guild_permissions.manage_roles:
            return {"error": "Bot lacks MANAGE_ROLES permission"}
        
        try:
            kwargs = {"name": name, "hoist": hoist, "mentionable": mentionable, "reason": "Created via dashboard"}
            
            if color:
                try:
                    kwargs["color"] = discord.Color(int(color.replace("#", ""), 16))
                except:
                    pass
            
            if permissions:
                kwargs["permissions"] = discord.Permissions(permissions)
            
            role = await guild.create_role(**kwargs)
            print(f"✅ Created role: {role.name} in guild {guild_id}")
            return {"success": True, "role_id": str(role.id), "role_name": role.name}
            
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(create_role_task(), bot.loop)
    try:
        result = future.result(timeout=30)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)

@app.route("/roles/<int:role_id>/edit", methods=["POST"])
def edit_role(role_id):
    """Edit an existing role"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    name = data.get("name")
    color = data.get("color")
    hoist = data.get("hoist")
    mentionable = data.get("mentionable")
    permissions = data.get("permissions")
    
    if not guild_id:
        return jsonify({"error": "Missing guild_id"}), 400
    
    async def edit_role_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        role = guild.get_role(role_id)
        if not role:
            return {"error": "Role not found"}
        
        # Check permissions
        bot_member = guild.get_member(bot.user.id)
        if not bot_member or not bot_member.guild_permissions.manage_roles:
            return {"error": "Bot lacks MANAGE_ROLES permission"}
        
        try:
            kwargs = {"reason": "Edited via dashboard"}
            
            if name is not None:
                kwargs["name"] = name
            if hoist is not None:
                kwargs["hoist"] = hoist
            if mentionable is not None:
                kwargs["mentionable"] = mentionable
            if color is not None:
                try:
                    kwargs["color"] = discord.Color(int(color.replace("#", ""), 16))
                except:
                    pass
            if permissions is not None:
                kwargs["permissions"] = discord.Permissions(permissions)
            
            await role.edit(**kwargs)
            print(f"✅ Edited role: {role.name} in guild {guild_id}")
            return {"success": True, "role_name": role.name}
            
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(edit_role_task(), bot.loop)
    try:
        result = future.result(timeout=30)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)

@app.route("/roles/<int:role_id>/delete", methods=["POST"])
def delete_role(role_id):
    """Delete a role"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    data = request.get_json()
    guild_id = data.get("guild_id")
    
    if not guild_id:
        return jsonify({"error": "Missing guild_id"}), 400
    
    async def delete_role_task():
        guild = await get_guild(int(guild_id))
        if not guild:
            return {"error": "Guild not found"}
        
        role = guild.get_role(role_id)
        if not role:
            return {"error": "Role not found"}
        
        # Check permissions
        bot_member = guild.get_member(bot.user.id)
        if not bot_member or not bot_member.guild_permissions.manage_roles:
            return {"error": "Bot lacks MANAGE_ROLES permission"}
        
        try:
            role_name = role.name
            await role.delete(reason="Deleted via dashboard")
            print(f"✅ Deleted role: {role_name} from guild {guild_id}")
            return {"success": True, "role_name": role_name}
            
        except Exception as e:
            return {"error": str(e)}
    
    future = asyncio.run_coroutine_threadsafe(delete_role_task(), bot.loop)
    try:
        result = future.result(timeout=30)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    if "error" in result:
        return jsonify(result), 400
    
    return jsonify(result)

@app.route("/voice/status", methods=["GET"])
def get_voice_status():
    """Get current voice channel status"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    guild_id = get_guild_from_request()
    if not guild_id:
        return jsonify({"error": "No guild ID provided"}), 400
    
    guild = bot.get_guild(guild_id)
    if not guild:
        return jsonify({"error": "Guild not found"}), 404
    
    voice_channels = []
    total_members = 0
    
    for channel in guild.voice_channels:
        members = []
        for member in channel.members:
            members.append({
                "id": str(member.id),
                "name": member.name,
                "display_name": member.display_name,
                "bot": member.bot,
                "status": str(member.status),
                "voice": {
                    "deaf": member.voice.deaf if member.voice else False,
                    "mute": member.voice.mute if member.voice else False,
                    "self_deaf": member.voice.self_deaf if member.voice else False,
                    "self_mute": member.voice.self_mute if member.voice else False,
                    "self_stream": member.voice.self_stream if member.voice else False,
                    "self_video": member.voice.self_video if member.voice else False
                }
            })
            total_members += 1
        
        voice_channels.append({
            "id": str(channel.id),
            "name": channel.name,
            "bitrate": channel.bitrate,
            "user_limit": channel.user_limit,
            "member_count": len(channel.members),
            "members": members,
            "category": channel.category.name if channel.category else None
        })
    
    return jsonify({
        "guild_id": str(guild_id),
        "voice_channels": voice_channels,
        "total_voice_members": total_members
    })

@app.route("/permissions", methods=["GET"])
def get_permissions():
    """Get bot permissions in a specific guild"""
    if not verify_api_key():
        return jsonify({"error": "Unauthorized"}), 401
    
    guild_id = get_guild_from_request()
    if not guild_id:
        return jsonify({"error": "No guild ID provided"}), 400
    
    guild = bot.get_guild(guild_id)
    if not guild:
        return jsonify({"error": "Guild not found"}), 404
    
    bot_member = guild.get_member(bot.user.id)
    if not bot_member:
        return jsonify({"error": "Bot not in guild"}), 404
    
    perms = bot_member.guild_permissions
    
    return jsonify({
        "guild": guild.name,
        "guild_id": str(guild.id),
        "bot_name": str(bot.user),
        "permissions": {
            "administrator": perms.administrator,
            "view_audit_log": perms.view_audit_log,
            "manage_guild": perms.manage_guild,
            "manage_roles": perms.manage_roles,
            "manage_channels": perms.manage_channels,
            "kick_members": perms.kick_members,
            "ban_members": perms.ban_members,
            "create_instant_invite": perms.create_instant_invite,
            "change_nickname": perms.change_nickname,
            "manage_nicknames": perms.manage_nicknames,
            "manage_emojis": perms.manage_emojis,
            "manage_webhooks": perms.manage_webhooks,
            "view_channel": perms.view_channel,
            "moderate_members": perms.moderate_members,
            "send_messages": perms.send_messages,
            "manage_messages": perms.manage_messages,
            "embed_links": perms.embed_links,
            "attach_files": perms.attach_files,
            "read_message_history": perms.read_message_history,
            "mention_everyone": perms.mention_everyone,
            "use_external_emojis": perms.use_external_emojis,
            "add_reactions": perms.add_reactions,
            "connect": perms.connect,
            "speak": perms.speak,
            "stream": perms.stream,
            "mute_members": perms.mute_members,
            "deafen_members": perms.deafen_members,
            "move_members": perms.move_members
        }
    })

# ==================== VOICE MONITOR WEBSOCKET ====================

@socketio.on('connect')
def handle_connect():
    """Handle client connection for voice monitoring"""
    print('Client connected to voice monitor')

@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection"""
    print('Client disconnected from voice monitor')

@socketio.on('start_voice_monitor')
def start_voice_monitor(data):
    """Start monitoring voice channels"""
    api_key = data.get('api_key')
    if api_key != API_KEY:
        return
    
    guild_id = data.get('guild_id')
    if not guild_id:
        return
    
    room = data.get('room', 'voice_monitor')
    emit('voice_monitor_started', {'status': 'started'}, room=room)
    
    # Start a background task to send voice channel updates
    def voice_monitor_thread():
        import time
        while True:
            try:
                # Get voice data
                guild = bot.get_guild(int(guild_id))
                if guild:
                    voice_data = []
                    for channel in guild.voice_channels:
                        members = []
                        for member in channel.members:
                            members.append({
                                "id": str(member.id),
                                "name": member.name,
                                "display_name": member.display_name,
                                "bot": member.bot,
                                "status": str(member.status),
                                "voice": {
                                    "deaf": member.voice.deaf if member.voice else False,
                                    "mute": member.voice.mute if member.voice else False,
                                    "self_deaf": member.voice.self_deaf if member.voice else False,
                                    "self_mute": member.voice.self_mute if member.voice else False,
                                    "self_stream": member.voice.self_stream if member.voice else False,
                                    "self_video": member.voice.self_video if member.voice else False
                                }
                            })
                        
                        voice_data.append({
                            "id": str(channel.id),
                            "name": channel.name,
                            "member_count": len(channel.members),
                            "members": members
                        })
                    
                    socketio.emit('voice_update', {
                        "voice_channels": voice_data,
                        "total_voice_members": sum(len(vc["members"]) for vc in voice_data)
                    }, room=room)
                
                time.sleep(5)  # Update every 5 seconds
            except Exception as e:
                print(f"Voice monitor error: {e}")
                time.sleep(5)
    
    thread = threading.Thread(target=voice_monitor_thread, daemon=True)
    thread.start()

def run_flask():
    """Run Flask server with SocketIO"""
    print("🚀 Starting Flask with SocketIO on http://127.0.0.1:5001")
    try:
        socketio.run(app, host="127.0.0.1", port=5001, debug=False, use_reloader=False, allow_unsafe_werkzeug=True)
    except Exception as e:
        print(f"❌ Flask error: {e}")

if __name__ == "__main__":
    # Start Flask in a background thread
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    
    # Start Discord bot
    print("🤖 Attempting to connect to Discord...")
    try:
        bot.run(TOKEN)
    except discord.LoginFailure:
        print("❌ Login failed: Invalid token")
    except discord.PrivilegedIntentsRequired:
        print("❌ Privileged intents required - enable them in Developer Portal")
    except Exception as e:
        print(f"❌ Discord error: {e}")