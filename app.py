
from flask import Flask, render_template, request, jsonify, session, send_from_directory, redirect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_socketio import SocketIO, join_room, leave_room
import sqlite3
import os
import uuid
from datetime import datetime

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "unimekan-fix-" + os.urandom(12).hex())
socketio = SocketIO(app, cors_allowed_origins="*")

DB = "unimekan.db"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads", "avatars")
DM_UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads", "dm")
AUDIO_UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads", "audio")
for f in [UPLOAD_FOLDER, DM_UPLOAD_FOLDER, AUDIO_UPLOAD_FOLDER]:
    os.makedirs(f, exist_ok=True)

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
ALLOWED_AUDIO_EXTENSIONS = {"webm", "ogg", "mp3", "wav", "m4a"}

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL COLLATE NOCASE, password_hash TEXT NOT NULL, bio TEXT DEFAULT '', avatar TEXT DEFAULT '', university TEXT DEFAULT '', faculty TEXT DEFAULT '', major TEXT DEFAULT '', course TEXT DEFAULT '', city TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        con.execute("""CREATE TABLE IF NOT EXISTS communities (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, description TEXT DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        con.execute("""CREATE TABLE IF NOT EXISTS community_members (community_id INTEGER NOT NULL, user_id INTEGER NOT NULL, joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (community_id, user_id))""")
        con.execute("""CREATE TABLE IF NOT EXISTS channels (id INTEGER PRIMARY KEY AUTOINCREMENT, community_id INTEGER NOT NULL, name TEXT NOT NULL, icon TEXT DEFAULT '💬', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(community_id, name))""")
        con.execute("""CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, community_id INTEGER NOT NULL, channel_id INTEGER NOT NULL, username TEXT NOT NULL, message TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        con.execute("""CREATE TABLE IF NOT EXISTS conversations (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        con.execute("""CREATE TABLE IF NOT EXISTS conversation_members (conversation_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY (conversation_id, user_id))""")
        con.execute("""CREATE TABLE IF NOT EXISTS direct_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER NOT NULL, sender_id INTEGER NOT NULL, message TEXT NOT NULL, reply_to_id INTEGER DEFAULT NULL, read_at TIMESTAMP DEFAULT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        communities = con.execute("SELECT id FROM communities").fetchall()
        for community in communities:
            for name, icon in [("Söhbət", "💬"), ("Oyun", "🎮"), ("Testlər", "📝"), ("Elanlar", "📢")]:
                con.execute("INSERT OR IGNORE INTO channels (community_id, name, icon) VALUES (?,?,?)", (community["id"], name, icon))
        con.commit()
init_db()

@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")
    if len(username) < 3: return jsonify({"error": "İstifadəçi adı ən azı 3 simvol olmalıdır."}), 400
    if len(username) > 30: return jsonify({"error": "İstifadəçi adı maksimum 30 simvol ola bilər."}), 400
    if len(password) < 6: return jsonify({"error": "Şifrə ən azı 6 simvol olmalıdır."}), 400
    password_hash = generate_password_hash(password)
    try:
        with db() as con:
            cur = con.execute("INSERT INTO users (username, password_hash) VALUES (?,?)", (username, password_hash))
            con.commit()
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "Bu istifadəçi adı artıq mövcuddur."}), 409
    session["user_id"] = user_id
    session["username"] = username
    return jsonify({"success": True, "id": user_id, "username": username})

@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")
    with db() as con:
        user = con.execute("SELECT id, username, password_hash FROM users WHERE username =? COLLATE NOCASE", (username,)).fetchone()
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "İstifadəçi adı və ya şifrə yanlışdır."}), 401
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    return jsonify({"success": True, "id": user["id"], "username": user["username"]})

@app.route("/api/profile")
def profile():
    if "user_id" not in session: return jsonify({"logged_in": False}), 401
    with db() as con:
        user = con.execute("SELECT id, username, created_at, bio, avatar, university, faculty, major, course, city FROM users WHERE id =?", (session["user_id"],)).fetchone()
        if not user:
            session.clear()
            return jsonify({"error": "İstifadəçi tapılmadı."}), 404
        communities = con.execute("SELECT COUNT(*) FROM community_members WHERE user_id =?", (session["user_id"],)).fetchone()[0]
    return jsonify({"logged_in": True, "id": user["id"], "username": user["username"], "created_at": user["created_at"], "bio": user["bio"] or "", "avatar": user["avatar"] or "", "university": user["university"] or "", "faculty": user["faculty"] or "", "major": user["major"] or "", "course": user["course"] or "", "city": user["city"] or "", "community_count": communities})

@app.route("/api/me")
def me():
    if "user_id" not in session: return jsonify({"logged_in": False})
    return jsonify({"logged_in": True, "id": session["user_id"], "username": session["username"]})

@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True})

@app.route("/uploads/avatars/<path:filename>")
def uploaded_avatar(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

@app.route("/uploads/dm/<path:filename>")
def uploaded_dm_image(filename):
    return send_from_directory(DM_UPLOAD_FOLDER, filename)

@app.route("/uploads/audio/<path:filename>")
def uploaded_dm_audio(filename):
    return send_from_directory(AUDIO_UPLOAD_FOLDER, filename)

@app.route("/api/dm/<int:conversation_id>/send", methods=["POST"])
def send_dm(conversation_id):
    if "user_id" not in session: return jsonify({"error": "Giriş tələb olunur."}), 401
    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()[:1000]
    reply_to_id = data.get("reply_to_id")
    if not message: return jsonify({"error": "Mesaj boş ola bilməz."}), 400
    current_user = session["user_id"]
    with db() as con:
        member = con.execute("SELECT 1 FROM conversation_members WHERE conversation_id =? AND user_id =?", (conversation_id, current_user)).fetchone()
        if not member: return jsonify({"error": "Bu söhbətə giriş icazən yoxdur."}), 403
        cur = con.execute("INSERT INTO direct_messages (conversation_id, sender_id, message, reply_to_id) VALUES (?,?,?,?)", (conversation_id, current_user, message, reply_to_id))
        con.commit()
        message_id = cur.lastrowid
        user = con.execute("SELECT username FROM users WHERE id =?", (current_user,)).fetchone()
        created_at = con.execute("SELECT created_at FROM direct_messages WHERE id =?", (message_id,)).fetchone()["created_at"]
    return jsonify({"success": True, "id": message_id, "conversation_id": conversation_id, "sender_id": current_user, "username": user["username"], "message": message, "created_at": created_at})

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/dm/<int:conversation_id>")
def dm_page(conversation_id):
    if "user_id" not in session: return redirect("/")
    return render_template("dm.html", conversation_id=conversation_id)

@app.route("/version")
def version():
    return str(os.path.getmtime("templates/index.html"))

if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000, debug=True)
PYEOF

# --- COMMUNITIES ---
@app.route("/api/communities")
def get_communities():
    with db() as con:
        rows = con.execute("SELECT id, name, description FROM communities ORDER BY id DESC").fetchall()
    return jsonify([dict(row) for row in rows])

@app.route("/api/communities", methods=["POST"])
def create_community():
    data = request.get_json(silent=True) or {}
    name = data.get("name", "").strip()
    description = data.get("description", "").strip()
    if not name: return jsonify({"error": "İcmanın adı boş ola bilməz."}), 400
    with db() as con:
        cur = con.execute("INSERT INTO communities (name, description) VALUES (?,?)", (name, description))
        community_id = cur.lastrowid
        for channel_name, icon in [("Söhbət", "💬"), ("Oyun", "🎮"), ("Testlər", "📝"), ("Elanlar", "📢")]:
            con.execute("INSERT INTO channels (community_id, name, icon) VALUES (?,?,?)", (community_id, channel_name, icon))
        con.commit()
    return jsonify({"success": True, "id": community_id, "name": name})

@app.route("/api/communities/<int:community_id>/join", methods=["POST"])
def join_community(community_id):
    if "user_id" not in session: return jsonify({"error": "Əvvəlcə giriş etməlisən."}), 401
    with db() as con:
        try:
            con.execute("INSERT INTO community_members (community_id, user_id) VALUES (?,?)", (community_id, session["user_id"]))
            con.commit()
        except sqlite3.IntegrityError:
            return jsonify({"success": True, "message": "Artıq üzvsən"})
    return jsonify({"success": True})

@app.route("/api/dm")
def dm_list():
    if "user_id" not in session: return jsonify({"error": "Giriş tələb olunur."}), 401
    current_user = session["user_id"]
    with db() as con:
        rows = con.execute("""
            SELECT c.id AS conversation_id, u.id AS user_id, u.username, u.avatar,
            dm.message AS last_message, dm.created_at AS last_message_at
            FROM conversations c
            JOIN conversation_members cm ON cm.conversation_id = c.id
            JOIN conversation_members other_cm ON other_cm.conversation_id = c.id AND other_cm.user_id != ?
            JOIN users u ON u.id = other_cm.user_id
            LEFT JOIN direct_messages dm ON dm.id = (SELECT MAX(dm2.id) FROM direct_messages dm2 WHERE dm2.conversation_id = c.id)
            WHERE cm.user_id = ? ORDER BY COALESCE(dm.created_at, c.created_at) DESC
        """, (current_user, current_user)).fetchall()
    return jsonify([dict(row) for row in rows])

@app.route("/api/profile/username", methods=["POST"])
def change_username():
    if "user_id" not in session: return jsonify({"error": "Giriş etməlisən."}), 401
    username = request.get_json(silent=True).get("username","").strip()
    if len(username) < 3 or len(username) > 30: return jsonify({"error": "3-30 simvol arası"}), 400
    with db() as con:
        exists = con.execute("SELECT id FROM users WHERE username =? AND id !=?", (username, session["user_id"])).fetchone()
        if exists: return jsonify({"error": "Bu username artıq istifadə olunur."}), 409
        con.execute("UPDATE users SET username =? WHERE id =?", (username, session["user_id"]))
        con.commit()
    session["username"] = username
    return jsonify({"success": True, "username": username})

@app.route("/api/profile/edit", methods=["POST"])
def edit_profile():
    if "user_id" not in session: return jsonify({"error": "Giriş tələb olunur."}), 401
    bio = request.form.get("bio","").strip()[:160]
    university = request.form.get("university","").strip()[:100]
    city = request.form.get("city","").strip()[:80]
    avatar_url = None
    avatar_file = request.files.get("avatar")
    if avatar_file and avatar_file.filename:
        ext = avatar_file.filename.rsplit(".",1)[-1].lower()
        if ext not in ALLOWED_EXTENSIONS: return jsonify({"error": "Yalnız JPG/PNG/WEBP"}), 400
        filename = uuid.uuid4().hex + "." + ext
        avatar_file.save(os.path.join(UPLOAD_FOLDER, filename))
        avatar_url = "/uploads/avatars/" + filename
    with db() as con:
        if avatar_url:
            con.execute("UPDATE users SET bio=?, avatar=?, university=?, city=? WHERE id=?", (bio, avatar_url, university, city, session["user_id"]))
        else:
            con.execute("UPDATE users SET bio=?, university=?, city=? WHERE id=?", (bio, university, city, session["user_id"]))
        con.commit()
    return jsonify({"success": True, "bio": bio, "avatar": avatar_url})

@app.route("/api/users/<username>")
def public_profile(username):
    with db() as con:
        user = con.execute("SELECT id, username, created_at, bio, avatar, university, city FROM users WHERE username =? COLLATE NOCASE", (username,)).fetchone()
        if not user: return jsonify({"error": "İstifadəçi tapılmadı."}), 404
    return jsonify(dict(user))

@app.route("/api/dm/start/<int:user_id>", methods=["POST"])
def start_dm(user_id):
    if "user_id" not in session: return jsonify({"error": "Giriş tələb olunur."}), 401
    if session["user_id"] == user_id: return jsonify({"error": "Özünə mesaj olmaz"}), 400
    with db() as con:
        conv = con.execute("SELECT c.id FROM conversations c JOIN conversation_members cm1 ON cm1.conversation_id=c.id JOIN conversation_members cm2 ON cm2.conversation_id=c.id WHERE cm1.user_id=? AND cm2.user_id=?", (session["user_id"], user_id)).fetchone()
        if conv: return jsonify({"success": True, "conversation_id": conv["id"]})
        cur = con.execute("INSERT INTO conversations DEFAULT VALUES")
        cid = cur.lastrowid
        con.execute("INSERT INTO conversation_members VALUES (?,?)", (cid, session["user_id"]))
        con.execute("INSERT INTO conversation_members VALUES (?,?)", (cid, user_id))
        con.commit()
    return jsonify({"success": True, "conversation_id": cid})

@app.route("/api/dm/<int:conversation_id>/messages")
def dm_messages(conversation_id):
    if "user_id" not in session: return jsonify({"error": "Giriş tələb olunur."}), 401
    with db() as con:
        member = con.execute("SELECT 1 FROM conversation_members WHERE conversation_id=? AND user_id=?", (conversation_id, session["user_id"])).fetchone()
        if not member: return jsonify({"error": "İcazən yoxdur"}), 403
        rows = con.execute("SELECT dm.id, dm.sender_id, u.username, u.avatar, dm.message, dm.created_at FROM direct_messages dm JOIN users u ON u.id=dm.sender_id WHERE dm.conversation_id=? ORDER BY dm.id ASC LIMIT 200", (conversation_id,)).fetchall()
    return jsonify([dict(r) for r in rows])
