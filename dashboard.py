import os
import requests
from flask import Flask, render_template, request, redirect, session, flash, jsonify
from functools import wraps
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "your_random_secret_key_here_make_it_long_32_chars")
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "1234")
BOT_API_URL = os.getenv("BOT_API_URL", "http://127.0.0.1:5001")
BOT_API_KEY = os.getenv("BOT_API_KEY", "your_bot_api_key_here")

print("=== DASHBOARD STARTING ===")
print(f"BOT_API_URL: {BOT_API_URL}")
print(f"BOT_API_KEY: {BOT_API_KEY[:10] if BOT_API_KEY else 'None'}...")
print("==========================")

# Flask app setup
app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = 3600  # 1 hour

# Login decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "admin" not in session:
            flash("Please login first.", "warning")
            return redirect("/")
        return f(*args, **kwargs)
    return decorated_function

# Routes
@app.route("/", methods=["GET", "POST"])
def login():
    """Admin login page"""
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session["admin"] = True
            session.permanent = True
            session["guild_id"] = None  # Initialize guild_id in session
            flash("✅ Logged in successfully!", "success")
            return redirect("/dashboard")
        else:
            flash("❌ Invalid username or password.", "danger")
    
    return render_template("login.html")

@app.route("/dashboard")
@login_required
def dashboard():
    """Main dashboard page"""
    # Get guild_id from session
    guild_id = session.get("guild_id")
    connected = False
    bot_status = "unknown"
    bot_info = None
    
    if guild_id:
        try:
            # Check if bot is connected to this guild
            response = requests.get(
                f"{BOT_API_URL}/validate-guild?guild_id={guild_id}",
                headers={"X-API-Key": BOT_API_KEY},
                timeout=5
            )
            if response.status_code == 200:
                data = response.json()
                connected = data.get("connected", False)
                bot_status = "online"
                bot_info = data
            else:
                bot_status = "offline"
        except requests.exceptions.ConnectionError:
            bot_status = "offline"
            print("Cannot connect to bot API")
        except Exception as e:
            bot_status = "offline"
            print(f"Error checking guild: {e}")
    else:
        bot_status = "no_guild"
    
    return render_template("dashboard.html", 
                         bot_status=bot_status, 
                         bot_info=bot_info,
                         guild_id=guild_id,
                         connected=connected)

@app.route("/set-guild", methods=["POST"])
@login_required
def set_guild():
    """Set the Discord Server ID in session and validate"""
    guild_id = request.form.get("guild_id", "").strip()
    
    if not guild_id:
        flash("❌ Please enter a Server ID.", "danger")
        return redirect("/dashboard")
    
    if not guild_id.isdigit() or len(guild_id) < 17:
        flash("❌ Invalid Server ID. Must be a 17-20 digit number.", "danger")
        return redirect("/dashboard")
    
    # Validate with bot
    try:
        response = requests.get(
            f"{BOT_API_URL}/validate-guild?guild_id={guild_id}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=5
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get("connected"):
                session["guild_id"] = guild_id
                flash(f"✅ Connected to server: {data.get('guild_name', 'Unknown')}", "success")
            else:
                flash("❌ Bot is not in this server. Make sure the bot is invited.", "danger")
        else:
            flash("❌ Bot API error. Is the bot running?", "danger")
            
    except requests.exceptions.ConnectionError:
        flash("❌ Cannot connect to bot API. Is the bot running?", "danger")
    except Exception as e:
        flash(f"❌ Error: {str(e)}", "danger")
    
    return redirect("/dashboard")

@app.route("/disconnect-guild", methods=["POST"])
@login_required
def disconnect_guild():
    """Clear the Discord Server ID from session"""
    session["guild_id"] = None
    flash("✅ Disconnected from server. You can now connect to a new server.", "success")
    return redirect("/dashboard")

@app.route("/api/status")
@login_required
def api_status():
    """API endpoint for status checks"""
    guild_id = session.get("guild_id")
    
    if not guild_id:
        return jsonify({"status": "no_guild"})
    
    try:
        response = requests.get(
            f"{BOT_API_URL}/validate-guild?guild_id={guild_id}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=2
        )
        if response.status_code == 200:
            data = response.json()
            return jsonify({
                "status": "online" if data.get("connected") else "offline",
                "data": data
            })
        else:
            return jsonify({"status": "offline"})
    except:
        return jsonify({"status": "offline"})

# ==================== MEMBER PAGES ====================

@app.route("/members")
@login_required
def members():
    """View all members page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("members.html", guild_id=guild_id)

@app.route("/members/<int:member_id>")
@login_required
def member_detail(member_id):
    """View member details page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("member_detail.html", member_id=member_id, guild_id=guild_id)

# ==================== CHANNEL PAGES ====================

@app.route("/channels")
@login_required
def channels():
    """View all channels page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("channels.html", guild_id=guild_id)

# FIXED: Changed from <int:channel_id> to <channel_id> to handle large numbers as strings
@app.route("/channels/<channel_id>")
@login_required
def channel_detail(channel_id):
    """View channel details page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("channel_detail.html", channel_id=channel_id, guild_id=guild_id)

@app.route("/channels/create")
@login_required
def create_channel_page():
    """Create channel page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("channel_create.html", guild_id=guild_id)

# ==================== MESSAGE PAGES ====================

# FIXED: Changed from <int:channel_id> to <channel_id> to handle large numbers as strings
@app.route("/channels/<channel_id>/messages")
@login_required
def channel_messages(channel_id):
    """View channel messages page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("messages.html", channel_id=channel_id, guild_id=guild_id)

# ==================== VOICE MONITOR PAGE ====================

@app.route("/voice-monitor")
@login_required
def voice_monitor():
    """Voice channel live monitor page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("voice_monitor.html", guild_id=guild_id)

# ==================== ROLE PAGES ====================

@app.route("/roles")
@login_required
def roles():
    """View all roles page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("roles.html", guild_id=guild_id)

@app.route("/roles/create")
@login_required
def create_role_page():
    """Create role page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("role_create.html", guild_id=guild_id)

@app.route("/roles/<int:role_id>")
@login_required
def role_detail(role_id):
    """View role details page"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    return render_template("role_detail.html", role_id=role_id, guild_id=guild_id)

# ==================== PERMISSIONS PAGE ====================

@app.route("/permissions")
@login_required
def permissions():
    """View bot permissions"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    
    permissions_data = None
    error = None
    
    try:
        response = requests.get(
            f"{BOT_API_URL}/permissions?guild_id={guild_id}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=5
        )
        
        if response.status_code == 200:
            permissions_data = response.json()
        else:
            error = f"Error: {response.status_code}"
    except Exception as e:
        error = str(e)
    
    return render_template("permissions.html", permissions=permissions_data, error=error, guild_id=guild_id)

# ==================== API PROXY ROUTES ====================

@app.route("/api/members")
@login_required
def api_members():
    """API endpoint to get all members"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    try:
        response = requests.get(
            f"{BOT_API_URL}/members?guild_id={guild_id}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/member/<int:member_id>")
@login_required
def api_member(member_id):
    """API endpoint to get specific member"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    try:
        response = requests.get(
            f"{BOT_API_URL}/member/{member_id}?guild_id={guild_id}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/member/roles", methods=["POST"])
@login_required
def api_member_roles():
    """API endpoint to manage member roles"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = request.json
    data["guild_id"] = guild_id
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/member/roles",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/channels")
@login_required
def api_channels():
    """API endpoint to get all channels"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    try:
        response = requests.get(
            f"{BOT_API_URL}/channels?guild_id={guild_id}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# FIXED: Changed from <int:channel_id> to <channel_id> to handle large numbers as strings
@app.route("/api/channel/<channel_id>")
@login_required
def api_channel(channel_id):
    """API endpoint to get specific channel"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    try:
        response = requests.get(
            f"{BOT_API_URL}/channel/{channel_id}?guild_id={guild_id}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/channel/create", methods=["POST"])
@login_required
def api_channel_create():
    """API endpoint to create channel"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = request.json
    data["guild_id"] = guild_id
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/channel/create",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=30
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# FIXED: Changed from <int:channel_id> to <channel_id> to handle large numbers as strings
@app.route("/api/channel/<channel_id>/edit", methods=["POST"])
@login_required
def api_channel_edit(channel_id):
    """API endpoint to edit channel"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = request.json
    data["guild_id"] = guild_id
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/channel/{channel_id}/edit",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=30
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# FIXED: Changed from <int:channel_id> to <channel_id> to handle large numbers as strings
@app.route("/api/channel/<channel_id>/delete", methods=["POST"])
@login_required
def api_channel_delete(channel_id):
    """API endpoint to delete channel"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = {"guild_id": guild_id}
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/channel/{channel_id}/delete",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=30
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# FIXED: Changed from <int:channel_id> to <channel_id> to handle large numbers as strings
@app.route("/api/channels/<channel_id>/messages")
@login_required
def api_channel_messages(channel_id):
    """API endpoint to get channel messages"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    limit = request.args.get("limit", 50)
    try:
        response = requests.get(
            f"{BOT_API_URL}/channels/{channel_id}/messages?guild_id={guild_id}&limit={limit}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# FIXED: Changed from <int:channel_id> to <channel_id> to handle large numbers as strings
@app.route("/api/channels/<channel_id>/messages", methods=["POST"])
@login_required
def api_send_message(channel_id):
    """API endpoint to send message"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = request.json
    data["guild_id"] = guild_id
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/channels/{channel_id}/messages",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/messages/<int:message_id>", methods=["PUT"])
@login_required
def api_edit_message(message_id):
    """API endpoint to edit message"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = request.json
    data["guild_id"] = guild_id
    
    try:
        response = requests.put(
            f"{BOT_API_URL}/messages/{message_id}",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/messages/<int:message_id>", methods=["DELETE"])
@login_required
def api_delete_message(message_id):
    """API endpoint to delete message"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = request.json
    data["guild_id"] = guild_id
    
    try:
        response = requests.delete(
            f"{BOT_API_URL}/messages/{message_id}",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# FIXED: Changed from <int:channel_id> to <channel_id> to handle large numbers as strings
@app.route("/api/channels/<channel_id>/purge", methods=["POST"])
@login_required
def api_purge_messages(channel_id):
    """API endpoint to purge messages"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = request.json
    data["guild_id"] = guild_id
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/channels/{channel_id}/purge",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=30
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/roles")
@login_required
def api_roles():
    """API endpoint to get all roles"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    try:
        response = requests.get(
            f"{BOT_API_URL}/roles?guild_id={guild_id}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/roles/create", methods=["POST"])
@login_required
def api_role_create():
    """API endpoint to create role"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = request.json
    data["guild_id"] = guild_id
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/roles/create",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=30
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/roles/<int:role_id>/edit", methods=["POST"])
@login_required
def api_role_edit(role_id):
    """API endpoint to edit role"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = request.json
    data["guild_id"] = guild_id
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/roles/{role_id}/edit",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=30
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/roles/<int:role_id>/delete", methods=["POST"])
@login_required
def api_role_delete(role_id):
    """API endpoint to delete role"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    data = {"guild_id": guild_id}
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/roles/{role_id}/delete",
            json=data,
            headers={"X-API-Key": BOT_API_KEY},
            timeout=30
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/voice/status")
@login_required
def api_voice_status():
    """API endpoint to get voice status"""
    guild_id = session.get("guild_id")
    if not guild_id:
        return jsonify({"error": "No guild ID set"}), 400
    
    try:
        response = requests.get(
            f"{BOT_API_URL}/voice/status?guild_id={guild_id}",
            headers={"X-API-Key": BOT_API_KEY},
            timeout=5
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ==================== ACTION ROUTES ====================

@app.route("/nickname", methods=["POST"])
@login_required
def change_nickname():
    """Change a member's nickname"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    
    user_id = request.form.get("user_id", "").strip()
    nickname = request.form.get("nickname", "").strip()
    
    if not user_id:
        flash("❌ Please enter a user ID.", "danger")
        return redirect(request.referrer or "/dashboard")
    
    if not user_id.isdigit():
        flash("❌ User ID must be a numeric Discord ID.", "danger")
        return redirect(request.referrer or "/dashboard")
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/nickname",
            json={"guild_id": guild_id, "user_id": user_id, "nickname": nickname if nickname else None},
            headers={"X-API-Key": BOT_API_KEY},
            timeout=5
        )
        
        if response.status_code == 200:
            if nickname:
                flash(f"✅ Changed nickname for user {user_id} to: {nickname}", "success")
            else:
                flash(f"✅ Reset nickname for user {user_id}", "success")
        else:
            error_msg = response.json().get("error", "Unknown error")
            flash(f"❌ Error: {error_msg}", "danger")
            
    except requests.exceptions.ConnectionError:
        flash("❌ Cannot connect to bot API. Is the bot running?", "danger")
    except Exception as e:
        flash(f"❌ Error: {str(e)}", "danger")
    
    return redirect(request.referrer or "/dashboard")

@app.route("/ban", methods=["POST"])
@login_required
def ban():
    """Handle ban form submission"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    
    user_id = request.form.get("user_id", "").strip()
    
    if not user_id:
        flash("❌ Please enter a user ID.", "danger")
        return redirect(request.referrer or "/dashboard")
    
    if not user_id.isdigit():
        flash("❌ User ID must be a numeric Discord ID.", "danger")
        return redirect(request.referrer or "/dashboard")
    
    reason = request.form.get("reason", "Banned from dashboard").strip()
    if not reason:
        reason = "Banned from dashboard"
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/ban",
            json={"guild_id": guild_id, "user_id": user_id, "reason": reason},
            headers={"X-API-Key": BOT_API_KEY},
            timeout=5
        )
        
        if response.status_code == 200:
            flash(f"✅ Ban command sent for user {user_id}", "success")
        else:
            error_msg = response.json().get("error", "Unknown error")
            flash(f"❌ Bot API error: {error_msg}", "danger")
            
    except requests.exceptions.ConnectionError:
        flash("❌ Cannot connect to bot API. Is the bot running?", "danger")
    except requests.exceptions.Timeout:
        flash("❌ Bot API timeout. The bot might be busy.", "danger")
    except Exception as e:
        flash(f"❌ Error: {str(e)}", "danger")
    
    return redirect(request.referrer or "/dashboard")

@app.route("/kick", methods=["POST"])
@login_required
def kick():
    """Handle kick form submission"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    
    user_id = request.form.get("user_id", "").strip()
    
    if not user_id:
        flash("❌ Please enter a user ID.", "danger")
        return redirect(request.referrer or "/dashboard")
    
    if not user_id.isdigit():
        flash("❌ User ID must be a numeric Discord ID.", "danger")
        return redirect(request.referrer or "/dashboard")
    
    reason = request.form.get("reason", "Kicked from dashboard").strip()
    if not reason:
        reason = "Kicked from dashboard"
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/kick",
            json={"guild_id": guild_id, "user_id": user_id, "reason": reason},
            headers={"X-API-Key": BOT_API_KEY},
            timeout=5
        )
        
        if response.status_code == 200:
            flash(f"✅ Kick command sent for user {user_id}", "success")
        else:
            error_msg = response.json().get("error", "Unknown error")
            flash(f"❌ Bot API error: {error_msg}", "danger")
            
    except requests.exceptions.ConnectionError:
        flash("❌ Cannot connect to bot API. Is the bot running?", "danger")
    except requests.exceptions.Timeout:
        flash("❌ Bot API timeout. The bot might be busy.", "danger")
    except Exception as e:
        flash(f"❌ Error: {str(e)}", "danger")
    
    return redirect(request.referrer or "/dashboard")

@app.route("/timeout", methods=["POST"])
@login_required
def timeout():
    """Handle timeout form submission"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    
    user_id = request.form.get("user_id", "").strip()
    
    if not user_id:
        flash("❌ Please enter a user ID.", "danger")
        return redirect(request.referrer or "/dashboard")
    
    if not user_id.isdigit():
        flash("❌ User ID must be a numeric Discord ID.", "danger")
        return redirect(request.referrer or "/dashboard")
    
    duration = request.form.get("duration", "60").strip()
    try:
        duration = int(duration)
        if duration < 1:
            duration = 60
    except:
        duration = 60
    
    reason = request.form.get("reason", "Timed out from dashboard").strip()
    if not reason:
        reason = "Timed out from dashboard"
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/timeout",
            json={"guild_id": guild_id, "user_id": user_id, "duration": duration, "reason": reason},
            headers={"X-API-Key": BOT_API_KEY},
            timeout=5
        )
        
        if response.status_code == 200:
            flash(f"✅ Timeout command sent for user {user_id} ({duration} minutes)", "success")
        else:
            error_msg = response.json().get("error", "Unknown error")
            flash(f"❌ Bot API error: {error_msg}", "danger")
            
    except requests.exceptions.ConnectionError:
        flash("❌ Cannot connect to bot API. Is the bot running?", "danger")
    except requests.exceptions.Timeout:
        flash("❌ Bot API timeout. The bot might be busy.", "danger")
    except Exception as e:
        flash(f"❌ Error: {str(e)}", "danger")
    
    return redirect(request.referrer or "/dashboard")

# ==================== NUKE ROUTE (NEW) ====================

@app.route("/nuke", methods=["POST"])
@login_required
def nuke_server():
    """Nuke the server - delete all channels (DANGER: This cannot be undone!)"""
    guild_id = session.get("guild_id")
    if not guild_id:
        flash("❌ Please connect to a server first.", "warning")
        return redirect("/dashboard")
    
    confirmation = request.form.get("confirmation", "").strip()
    reason = request.form.get("reason", "Nuked from web dashboard").strip()
    
    if confirmation != "CONFIRM":
        flash("❌ You must type CONFIRM to nuke the server.", "danger")
        return redirect("/dashboard")
    
    try:
        response = requests.post(
            f"{BOT_API_URL}/nuke",
            json={"guild_id": guild_id, "reason": reason},
            headers={"X-API-Key": BOT_API_KEY},
            timeout=60  # Longer timeout for nuke operation
        )
        
        if response.status_code == 200:
            data = response.json()
            flash(f"✅ Server nuked successfully! Deleted {data.get('deleted_count', 0)} channels.", "success")
        else:
            error_msg = response.json().get("error", "Unknown error")
            flash(f"❌ Error: {error_msg}", "danger")
            
    except requests.exceptions.ConnectionError:
        flash("❌ Cannot connect to bot API. Is the bot running?", "danger")
    except Exception as e:
        flash(f"❌ Error: {str(e)}", "danger")
    
    return redirect("/dashboard")

@app.route("/logout")
def logout():
    """Logout user"""
    session.clear()
    flash("👋 Logged out successfully.", "info")
    return redirect("/")

if __name__ == "__main__":
    print("\n🚀 Dashboard running on http://127.0.0.1:5000")
    print(f"📝 Login with username: {ADMIN_USERNAME} and password: {ADMIN_PASSWORD}")
    print("\n📌 Features:")
    print("   • 🔌 Dynamic Server ID - Enter after login")
    print("   • 👥 Member Management")
    print("   • 📺 Channel Management")
    print("   • 💬 Message Management")
    print("   • 🎤 Voice Channel Monitor")
    print("   • 📋 Role Management")
    print("   • 💣 NUKE Server (DANGER: Deletes ALL channels)")
    app.run(host="127.0.0.1", port=5000, debug=False)