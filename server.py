from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory, jsonify
from functools import wraps
import sqlite3
import os
import hashlib
from werkzeug.utils import secure_filename
from datetime import datetime
import uuid

app = Flask(__name__)
app.secret_key = 'секретныйключнтуб123'

# Папки для загрузок
UPLOAD_FOLDER = 'static/uploads'
VIDEO_FOLDER = os.path.join(UPLOAD_FOLDER, 'videos')
AVATAR_FOLDER = os.path.join(UPLOAD_FOLDER, 'avatars')
os.makedirs(VIDEO_FOLDER, exist_ok=True)
os.makedirs(AVATAR_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 80 * 1024 * 1024

# Функция для подключения к базе данных
def get_db():
    conn = sqlite3.connect('нтуб.db')
    conn.row_factory = sqlite3.Row
    return conn

# Функция для хеширования пароля
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

# Декоратор для проверки авторизации
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Инициализация базы данных
def init_db():
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        channel_name TEXT,
        channel_description TEXT,
        avatar TEXT DEFAULT 'default.jpg',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS videos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        video_file TEXT NOT NULL,
        thumbnail TEXT DEFAULT 'default.jpg',
        user_id INTEGER NOT NULL,
        views INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id)
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS video_likes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        video_id INTEGER NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id),
        FOREIGN KEY (video_id) REFERENCES videos (id),
        UNIQUE(user_id, video_id)
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS video_dislikes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        video_id INTEGER NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id),
        FOREIGN KEY (video_id) REFERENCES videos (id),
        UNIQUE(user_id, video_id)
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS subscriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subscriber_id INTEGER NOT NULL,
        channel_id INTEGER NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (subscriber_id) REFERENCES users (id),
        FOREIGN KEY (channel_id) REFERENCES users (id),
        UNIQUE(subscriber_id, channel_id)
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        video_id INTEGER NOT NULL,
        text TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id),
        FOREIGN KEY (video_id) REFERENCES videos (id)
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS views (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        video_id INTEGER NOT NULL,
        ip_address TEXT,
        viewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (video_id) REFERENCES videos (id)
    )''')
    
    conn.commit()
    conn.close()

@app.route('/')
def index():
    conn = get_db()
    videos = conn.execute('''SELECT v.*, u.username, u.channel_name, u.avatar,
                              (SELECT COUNT(*) FROM video_likes WHERE video_id = v.id) as likes_count,
                              (SELECT COUNT(*) FROM comments WHERE video_id = v.id) as comments_count
                              FROM videos v 
                              JOIN users u ON v.user_id = u.id 
                              ORDER BY v.created_at DESC''').fetchall()
    
    recommended = conn.execute('''SELECT v.*, u.username, u.channel_name, u.avatar,
                                   (SELECT COUNT(*) FROM video_likes WHERE video_id = v.id) as likes_count
                                   FROM videos v 
                                   JOIN users u ON v.user_id = u.id 
                                   ORDER BY v.views DESC LIMIT 6''').fetchall()
    conn.close()
    return render_template('index.html', videos=videos, recommended=recommended)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = hash_password(request.form['password'])
        
        conn = get_db()
        try:
            conn.execute('INSERT INTO users (username, email, password, channel_name) VALUES (?, ?, ?, ?)',
                         (username, email, password, username))
            conn.commit()
            user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
            session['user_id'] = user['id']
            session['username'] = user['username']
            conn.close()
            return redirect(url_for('index'))
        except sqlite3.IntegrityError:
            conn.close()
            return 'Пользователь уже существует'
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = hash_password(request.form['password'])
        
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE username = ? AND password = ?', (username, password)).fetchone()
        conn.close()
        
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('index'))
        else:
            return 'Неверное имя пользователя или пароль'
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload_video():
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        
        if 'video' not in request.files:
            return 'Нет файла'
        
        video = request.files['video']
        if video.filename == '':
            return 'Нет выбранного файла'
        
        if video:
            filename = str(uuid.uuid4()) + '_' + secure_filename(video.filename)
            video.save(os.path.join(VIDEO_FOLDER, filename))
            
            conn = get_db()
            conn.execute('INSERT INTO videos (title, description, video_file, user_id) VALUES (?, ?, ?, ?)',
                        (title, description, filename, session['user_id']))
            conn.commit()
            conn.close()
            return redirect(url_for('index'))
    return render_template('upload.html')

@app.route('/video/<int:video_id>')
def video_page(video_id):
    conn = get_db()
    
    user_ip = request.remote_addr
    user_id = session.get('user_id')
    
    if user_id:
        existing_view = conn.execute('SELECT * FROM views WHERE user_id = ? AND video_id = ?', 
                                     (user_id, video_id)).fetchone()
    else:
        existing_view = conn.execute('SELECT * FROM views WHERE ip_address = ? AND video_id = ?', 
                                     (user_ip, video_id)).fetchone()
    
    if not existing_view:
        if user_id:
            conn.execute('INSERT INTO views (user_id, video_id, ip_address) VALUES (?, ?, ?)', 
                        (user_id, video_id, user_ip))
        else:
            conn.execute('INSERT INTO views (video_id, ip_address) VALUES (?, ?)', 
                        (video_id, user_ip))
        conn.execute('UPDATE videos SET views = views + 1 WHERE id = ?', (video_id,))
        conn.commit()
    
    video = conn.execute('''SELECT v.*, u.username, u.channel_name, u.avatar, u.id as channel_id
                           FROM videos v 
                           JOIN users u ON v.user_id = u.id 
                           WHERE v.id = ?''', (video_id,)).fetchone()
    
    if not video:
        conn.close()
        return 'Видео не найдено', 404
    
    user_liked = False
    user_disliked = False
    if session.get('user_id'):
        liked = conn.execute('SELECT * FROM video_likes WHERE user_id = ? AND video_id = ?', 
                           (session['user_id'], video_id)).fetchone()
        disliked = conn.execute('SELECT * FROM video_dislikes WHERE user_id = ? AND video_id = ?', 
                              (session['user_id'], video_id)).fetchone()
        user_liked = liked is not None
        user_disliked = disliked is not None
    
    likes_count = conn.execute('SELECT COUNT(*) as count FROM video_likes WHERE video_id = ?', (video_id,)).fetchone()['count']
    dislikes_count = conn.execute('SELECT COUNT(*) as count FROM video_dislikes WHERE video_id = ?', (video_id,)).fetchone()['count']
    
    comments = conn.execute('''SELECT c.*, u.username, u.avatar
                              FROM comments c 
                              JOIN users u ON c.user_id = u.id 
                              WHERE c.video_id = ? 
                              ORDER BY c.created_at DESC''', (video_id,)).fetchall()
    
    is_subscribed = False
    if session.get('user_id') and session['user_id'] != video['channel_id']:
        sub = conn.execute('SELECT * FROM subscriptions WHERE subscriber_id = ? AND channel_id = ?',
                         (session['user_id'], video['channel_id'])).fetchone()
        is_subscribed = sub is not None
    
    subscribers_count = conn.execute('SELECT COUNT(*) as count FROM subscriptions WHERE channel_id = ?', 
                                   (video['channel_id'],)).fetchone()['count']
    
    recommended = conn.execute('''SELECT v.*, u.username, u.channel_name, u.avatar,
                                 (SELECT COUNT(*) FROM video_likes WHERE video_id = v.id) as likes_count
                                 FROM videos v 
                                 JOIN users u ON v.user_id = u.id 
                                 WHERE v.id != ? 
                                 ORDER BY v.views DESC LIMIT 10''', (video_id,)).fetchall()
    conn.close()
    
    return render_template('video.html', 
                         video=video, 
                         comments=comments, 
                         user_liked=user_liked, 
                         user_disliked=user_disliked, 
                         likes_count=likes_count, 
                         dislikes_count=dislikes_count,
                         recommended=recommended, 
                         is_subscribed=is_subscribed, 
                         subscribers_count=subscribers_count)

@app.route('/like/<int:video_id>', methods=['POST'])
@login_required
def like_video(video_id):
    conn = get_db()
    
    video = conn.execute('SELECT user_id FROM videos WHERE id = ?', (video_id,)).fetchone()
    if video and video['user_id'] == session['user_id']:
        conn.close()
        return jsonify({'likes': 0, 'dislikes': 0})
    
    conn.execute('DELETE FROM video_dislikes WHERE user_id = ? AND video_id = ?', (session['user_id'], video_id))
    
    existing = conn.execute('SELECT * FROM video_likes WHERE user_id = ? AND video_id = ?', 
                          (session['user_id'], video_id)).fetchone()
    
    if existing:
        conn.execute('DELETE FROM video_likes WHERE user_id = ? AND video_id = ?', (session['user_id'], video_id))
    else:
        conn.execute('INSERT INTO video_likes (user_id, video_id) VALUES (?, ?)', (session['user_id'], video_id))
    
    conn.commit()
    likes = conn.execute('SELECT COUNT(*) as count FROM video_likes WHERE video_id = ?', (video_id,)).fetchone()['count']
    dislikes = conn.execute('SELECT COUNT(*) as count FROM video_dislikes WHERE video_id = ?', (video_id,)).fetchone()['count']
    conn.close()
    
    return jsonify({'likes': likes, 'dislikes': dislikes})

@app.route('/dislike/<int:video_id>', methods=['POST'])
@login_required
def dislike_video(video_id):
    conn = get_db()
    
    video = conn.execute('SELECT user_id FROM videos WHERE id = ?', (video_id,)).fetchone()
    if video and video['user_id'] == session['user_id']:
        conn.close()
        return jsonify({'likes': 0, 'dislikes': 0})
    
    conn.execute('DELETE FROM video_likes WHERE user_id = ? AND video_id = ?', (session['user_id'], video_id))
    
    existing = conn.execute('SELECT * FROM video_dislikes WHERE user_id = ? AND video_id = ?', 
                          (session['user_id'], video_id)).fetchone()
    
    if existing:
        conn.execute('DELETE FROM video_dislikes WHERE user_id = ? AND video_id = ?', (session['user_id'], video_id))
    else:
        conn.execute('INSERT INTO video_dislikes (user_id, video_id) VALUES (?, ?)', (session['user_id'], video_id))
    
    conn.commit()
    likes = conn.execute('SELECT COUNT(*) as count FROM video_likes WHERE video_id = ?', (video_id,)).fetchone()['count']
    dislikes = conn.execute('SELECT COUNT(*) as count FROM video_dislikes WHERE video_id = ?', (video_id,)).fetchone()['count']
    conn.close()
    
    return jsonify({'likes': likes, 'dislikes': dislikes})

@app.route('/comment/<int:video_id>', methods=['POST'])
@login_required
def add_comment(video_id):
    text = request.form.get('text', '').strip()
    if text:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('INSERT INTO comments (user_id, video_id, text) VALUES (?, ?, ?)',
                    (session['user_id'], video_id, text))
        conn.commit()
        
        # Получаем добавленный комментарий
        comment = conn.execute('''SELECT c.*, u.username, u.avatar
                                  FROM comments c 
                                  JOIN users u ON c.user_id = u.id 
                                  WHERE c.id = last_insert_rowid()''').fetchone()
        conn.close()
        
        return jsonify({
            'success': True,
            'comment': {
                'id': comment['id'],
                'username': comment['username'],
                'avatar': comment['avatar'],
                'text': comment['text'],
                'created_at': comment['created_at'][:16]
            }
        })
    return jsonify({'success': False, 'error': 'Комментарий не может быть пустым'})

@app.route('/subscribe/<int:channel_id>', methods=['POST'])
@login_required
def subscribe(channel_id):
    if channel_id == session['user_id']:
        return jsonify({'subscribed': False, 'count': 0})
    
    conn = get_db()
    
    existing = conn.execute('SELECT * FROM subscriptions WHERE subscriber_id = ? AND channel_id = ?',
                          (session['user_id'], channel_id)).fetchone()
    
    if existing:
        conn.execute('DELETE FROM subscriptions WHERE subscriber_id = ? AND channel_id = ?',
                    (session['user_id'], channel_id))
        subscribed = False
    else:
        conn.execute('INSERT INTO subscriptions (subscriber_id, channel_id) VALUES (?, ?)',
                    (session['user_id'], channel_id))
        subscribed = True
    
    conn.commit()
    count = conn.execute('SELECT COUNT(*) as count FROM subscriptions WHERE channel_id = ?', (channel_id,)).fetchone()['count']
    conn.close()
    
    return jsonify({'subscribed': subscribed, 'count': count})

@app.route('/channel/<int:user_id>')
def channel(user_id):
    conn = get_db()
    
    channel = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    videos = conn.execute('''SELECT v.*, 
                            (SELECT COUNT(*) FROM video_likes WHERE video_id = v.id) as likes_count,
                            (SELECT COUNT(*) FROM comments WHERE video_id = v.id) as comments_count
                            FROM videos v WHERE v.user_id = ? ORDER BY v.created_at DESC''', (user_id,)).fetchall()
    
    subscribers_count = conn.execute('SELECT COUNT(*) as count FROM subscriptions WHERE channel_id = ?', (user_id,)).fetchone()['count']
    
    is_subscribed = False
    if session.get('user_id') and session['user_id'] != user_id:
        sub = conn.execute('SELECT * FROM subscriptions WHERE subscriber_id = ? AND channel_id = ?',
                         (session['user_id'], user_id)).fetchone()
        is_subscribed = sub is not None
    
    conn.close()
    
    return render_template('channel.html', channel=channel, videos=videos, 
                         subscribers_count=subscribers_count, is_subscribed=is_subscribed)

@app.route('/my_channel')
@login_required
def my_channel():
    return redirect(url_for('channel', user_id=session['user_id']))

@app.route('/edit_channel', methods=['GET', 'POST'])
@login_required
def edit_channel():
    conn = get_db()
    
    if request.method == 'POST':
        channel_name = request.form['channel_name']
        channel_description = request.form['channel_description']
        
        if 'avatar' in request.files and request.files['avatar'].filename:
            avatar_file = request.files['avatar']
            filename = str(uuid.uuid4()) + '_' + secure_filename(avatar_file.filename)
            avatar_file.save(os.path.join(AVATAR_FOLDER, filename))
            conn.execute('UPDATE users SET avatar = ? WHERE id = ?', (filename, session['user_id']))
        
        conn.execute('UPDATE users SET channel_name = ?, channel_description = ? WHERE id = ?',
                    (channel_name, channel_description, session['user_id']))
        conn.commit()
        conn.close()
        
        return redirect(url_for('my_channel'))
    
    user = conn.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    conn.close()
    
    return render_template('edit_channel.html', user=user)

@app.route('/my_videos')
@login_required
def my_videos():
    conn = get_db()
    videos = conn.execute('''SELECT v.*, 
                            (SELECT COUNT(*) FROM video_likes WHERE video_id = v.id) as likes_count,
                            (SELECT COUNT(*) FROM comments WHERE video_id = v.id) as comments_count
                            FROM videos v 
                            WHERE v.user_id = ? 
                            ORDER BY v.created_at DESC''', (session['user_id'],)).fetchall()
    conn.close()
    return render_template('my_videos.html', videos=videos)

@app.route('/edit_video/<int:video_id>', methods=['GET', 'POST'])
@login_required
def edit_video(video_id):
    conn = get_db()
    
    video = conn.execute('SELECT * FROM videos WHERE id = ? AND user_id = ?', 
                        (video_id, session['user_id'])).fetchone()
    
    if not video:
        conn.close()
        return 'Видео не найдено или у вас нет прав', 404
    
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        
        conn.execute('UPDATE videos SET title = ?, description = ? WHERE id = ?',
                    (title, description, video_id))
        conn.commit()
        conn.close()
        
        return redirect(url_for('video_page', video_id=video_id))
    
    conn.close()
    return render_template('edit_video.html', video=video)

@app.route('/delete_video/<int:video_id>', methods=['POST'])
@login_required
def delete_video(video_id):
    conn = get_db()
    
    video = conn.execute('SELECT video_file FROM videos WHERE id = ? AND user_id = ?', 
                        (video_id, session['user_id'])).fetchone()
    
    if not video:
        conn.close()
        return 'Видео не найдено или у вас нет прав', 404
    
    video_path = os.path.join(VIDEO_FOLDER, video['video_file'])
    if os.path.exists(video_path):
        os.remove(video_path)
    
    conn.execute('DELETE FROM video_likes WHERE video_id = ?', (video_id,))
    conn.execute('DELETE FROM video_dislikes WHERE video_id = ?', (video_id,))
    conn.execute('DELETE FROM comments WHERE video_id = ?', (video_id,))
    conn.execute('DELETE FROM views WHERE video_id = ?', (video_id,))
    conn.execute('DELETE FROM videos WHERE id = ?', (video_id,))
    conn.commit()
    conn.close()
    
    return redirect(url_for('my_videos'))

@app.route('/static/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory('static/uploads', filename)

@app.route('/search')
def search():
    query = request.args.get('q', '')
    conn = get_db()
    
    videos = conn.execute('''SELECT v.*, u.username, u.channel_name, u.avatar,
                            (SELECT COUNT(*) FROM video_likes WHERE video_id = v.id) as likes_count
                            FROM videos v 
                            JOIN users u ON v.user_id = u.id 
                            WHERE v.title LIKE ? OR v.description LIKE ? 
                            ORDER BY v.created_at DESC''', 
                         (f'%{query}%', f'%{query}%')).fetchall()
    conn.close()
    
    return render_template('search.html', videos=videos, query=query)

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)