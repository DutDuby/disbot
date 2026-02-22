import discord
from discord.ext import commands
from discord.ui import View, Button, Select, Modal, TextInput
from datetime import timedelta
import asyncio

class ConfirmView(View):
    """Confirmation view for actions"""
    def __init__(self, ctx, action_func, *args, **kwargs):
        super().__init__(timeout=30)
        self.ctx = ctx
        self.action_func = action_func
        self.args = args
        self.kwargs = kwargs
        self.value = None
        self.interaction = None

    @discord.ui.button(label="✅ Confirm", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = True
        self.interaction = interaction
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
        await self.message.edit(view=self)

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
            await self.interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await self.interaction.followup.send(f"❌ Error: {str(e)}", ephemeral=True)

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
            await self.interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await self.interaction.followup.send(f"❌ Error: {str(e)}", ephemeral=True)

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
            await self.interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await self.interaction.followup.send(f"❌ Error: {str(e)}", ephemeral=True)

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
            await self.interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await self.interaction.followup.send(f"❌ Error: {str(e)}", ephemeral=True)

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
        embed.set_footer(text="All actions require proper permissions")
        
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="❌ Close", style=discord.ButtonStyle.danger, row=1)
    async def close_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.message.delete()

class ModerationDashboard(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="dashboard", aliases=["db", "mod"])
    @commands.has_permissions(administrator=True)
    async def dashboard_command(self, ctx):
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
        embed.set_footer(text="All actions require proper permissions")
        
        view = DashboardView(self.bot)
        await ctx.send(embed=embed, view=view)

    @discord.app_commands.command(name="dashboard", description="Open the moderation dashboard")
    @discord.app_commands.default_permissions(administrator=True)
    async def slash_dashboard(self, interaction: discord.Interaction):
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
        embed.set_footer(text="All actions require proper permissions")
        
        view = DashboardView(self.bot)
        await interaction.response.send_message(embed=embed, view=view)

async def setup(bot):
    await bot.add_cog(ModerationDashboard(bot))