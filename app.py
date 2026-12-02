from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import os
import json

DATABASE_URL = os.environ.get('DATABASE_URL')

if DATABASE_URL:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    if DATABASE_URL.startswith('postgres://'):
        DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql://', 1)
else:
    import sqlite3

DAYS = ['월', '화', '수', '목', '금', '토']
TIME_SLOTS = [
    '09:00 ~ 09:30', '09:30 ~ 10:00',
    '10:00 ~ 10:30', '10:30 ~ 11:00',
    '11:00 ~ 11:30', '11:30 ~ 12:00',
    '12:00 ~ 12:30', '12:30 ~ 13:00',
    '13:00 ~ 13:30', '13:30 ~ 14:00',
    '14:00 ~ 14:30', '14:30 ~ 15:00',
    '15:00 ~ 15:30', '15:30 ~ 16:00',
    '16:00 ~ 16:30', '16:30 ~ 17:00',
    '17:00 ~ 17:30', '17:30 ~ 18:00',
    '18:00 ~ 18:30', '18:30 ~ 19:00',
    '19:00 ~ 19:30', '19:30 ~ 20:00'
]

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'gwacheon_welfare_2027_secret_key_change_in_prod')

def get_db():
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    else:
        conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), 'welfare.db'))
        conn.row_factory = sqlite3.Row
        return conn

def q(query):
    """Convert ? placeholders to %s for PostgreSQL"""
    if DATABASE_URL:
        return query.replace('?', '%s')
    return query

def init_db():
    conn = get_db()
    c = conn.cursor()
    if DATABASE_URL:
        c.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                plain_password TEXT,
                is_admin INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS rooms (
                id SERIAL PRIMARY KEY,
                name TEXT UNIQUE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        c.execute('''
            CREATE TABLE IF NOT EXISTS entries (
                id SERIAL PRIMARY KEY,
                room_id INTEGER NOT NULL REFERENCES rooms(id),
                user_id INTEGER NOT NULL REFERENCES users(id),
                data TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(room_id, user_id)
            )
        ''')
    else:
        c.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            plain_password TEXT,
            is_admin INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        try:
            c.execute('ALTER TABLE users ADD COLUMN plain_password TEXT')
        except:
            pass
        c.execute('''CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            data TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (room_id) REFERENCES rooms(id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            UNIQUE(room_id, user_id)
        )''')
    
    c.execute(q('SELECT id FROM users WHERE username = ?'), ('admin',))
    if not c.fetchone():
        pw_hash = generate_password_hash('1234')
        c.execute(q('INSERT INTO users (username, password_hash, plain_password, is_admin) VALUES (?, ?, ?, 1)'),
                  ('admin', pw_hash, '1234'))
    conn.commit()
    conn.close()

init_db()

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session or not session.get('is_admin'):
            flash('관리자만 접근할 수 있습니다.', 'error')
            return redirect(url_for('main'))
        return f(*args, **kwargs)
    return decorated

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('main'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT username FROM users ORDER BY username')
    users = c.fetchall()
    usernames = [u['username'] for u in users]
    conn.close()
    
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        conn = get_db()
        c = conn.cursor()
        c.execute(q('SELECT * FROM users WHERE username = ?'), (username,))
        user = c.fetchone()
        conn.close()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['is_admin'] = bool(user['is_admin'])
            flash(f'{username}님, 로그인되었습니다.', 'success')
            return redirect(url_for('main'))
        else:
            flash('아이디 또는 비밀번호가 올바르지 않습니다.', 'error')
    return render_template('login.html', usernames=usernames)

@app.route('/logout')
def logout():
    session.clear()
    flash('로그아웃되었습니다.', 'info')
    return redirect(url_for('login'))

@app.route('/main')
@login_required
def main():
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM rooms ORDER BY name')
    rooms = c.fetchall()
    conn.close()
    return render_template('main.html', rooms=rooms)

@app.route('/room/<int:room_id>', methods=['GET', 'POST'])
@login_required
def room_form(room_id):
    conn = get_db()
    c = conn.cursor()
    c.execute(q('SELECT * FROM rooms WHERE id = ?'), (room_id,))
    room = c.fetchone()
    if not room:
        flash('존재하지 않는 프로그램실입니다.', 'error')
        conn.close()
        return redirect(url_for('main'))
    
    user_id = session['user_id']
    username = session['username']
    
    c.execute(q('''
        SELECT e.*, u.username 
        FROM entries e 
        JOIN users u ON e.user_id = u.id 
        WHERE e.room_id = ?
    '''), (room_id,))
    all_entries = c.fetchall()
    
    combined = {t: {d: [] for d in DAYS} for t in TIME_SLOTS}
    my_data = {t: {d: '' for d in DAYS} for t in TIME_SLOTS}
    my_notes = ''
    all_notes = []
    
    for e in all_entries:
        try:
            data = json.loads(e['data'])
            tt = data.get('timetable', {})
            for t in TIME_SLOTS:
                for d in DAYS:
                    val = tt.get(t, {}).get(d, '').strip()
                    if val:
                        combined[t][d].append({'text': val, 'user': e['username'], 'user_id': e['user_id']})
                        if e['user_id'] == user_id:
                            my_data[t][d] = val
            notes_val = data.get('notes', '').strip()
            if notes_val:
                all_notes.append({'text': notes_val, 'user': e['username'], 'user_id': e['user_id']})
                if e['user_id'] == user_id:
                    my_notes = notes_val
        except:
            pass
    
    if request.method == 'POST':
        timetable = {}
        for time in TIME_SLOTS:
            timetable[time] = {}
            for day in DAYS:
                key = f"slot_{time.replace(' ', '').replace('~', '_')}_{day}"
                raw = request.form.get(key, '').strip()
                if raw.endswith(f' ({username})'):
                    raw = raw[:-len(f' ({username})')].strip()
                timetable[time][day] = raw
        
        notes = request.form.get('notes', '').strip()
        data = {'timetable': timetable, 'notes': notes}
        data_json = json.dumps(data, ensure_ascii=False)
        
        c.execute(q('SELECT id FROM entries WHERE room_id = ? AND user_id = ?'), (room_id, user_id))
        existing = c.fetchone()
        if existing:
            c.execute(q('UPDATE entries SET data = ?, updated_at = CURRENT_TIMESTAMP WHERE room_id = ? AND user_id = ?'),
                      (data_json, room_id, user_id))
        else:
            c.execute(q('INSERT INTO entries (room_id, user_id, data) VALUES (?, ?, ?)'),
                      (room_id, user_id, data_json))
        conn.commit()
        flash('사용 계획이 저장되었습니다.', 'success')
        conn.close()
        return redirect(url_for('room_form', room_id=room_id))
    
    conn.close()
    return render_template('room_form.html', room=room, combined=combined, my_data=my_data,
                           my_notes=my_notes, all_notes=all_notes, days=DAYS, time_slots=TIME_SLOTS, username=username)

@app.route('/admin')
@login_required
@admin_required
def admin():
    conn = get_db()
    c = conn.cursor()
    c.execute('SELECT id, username, is_admin, plain_password, created_at FROM users ORDER BY created_at')
    users = c.fetchall()
    c.execute('SELECT * FROM rooms ORDER BY name')
    rooms = c.fetchall()
    conn.close()
    return render_template('admin.html', users=users, rooms=rooms)

@app.route('/admin/add_user', methods=['POST'])
@login_required
@admin_required
def add_user():
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    if not username or not password:
        flash('아이디와 비밀번호를 입력해주세요.', 'error')
        return redirect(url_for('admin'))
    conn = get_db()
    c = conn.cursor()
    try:
        pw_hash = generate_password_hash(password)
        c.execute(q('INSERT INTO users (username, password_hash, plain_password, is_admin) VALUES (?, ?, ?, 0)'),
                  (username, pw_hash, password))
        conn.commit()
        flash(f'계정 {username}이(가) 생성되었습니다.', 'success')
    except Exception:
        flash('이미 존재하는 아이디입니다.', 'error')
    finally:
        conn.close()
    return redirect(url_for('admin'))

@app.route('/admin/delete_user/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def delete_user(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute(q('SELECT username, is_admin FROM users WHERE id = ?'), (user_id,))
    user = c.fetchone()
    if not user or user['is_admin']:
        flash('관리자 계정은 삭제할 수 없습니다.', 'error')
        conn.close()
        return redirect(url_for('admin'))
    c.execute(q('DELETE FROM entries WHERE user_id = ?'), (user_id,))
    c.execute(q('DELETE FROM users WHERE id = ?'), (user_id,))
    conn.commit()
    conn.close()
    flash(f'계정 {user["username"]}이(가) 삭제되었습니다.', 'info')
    return redirect(url_for('admin'))

@app.route('/admin/add_room', methods=['POST'])
@login_required
@admin_required
def add_room():
    name = request.form.get('name', '').strip()
    if not name:
        flash('프로그램실 이름을 입력해주세요.', 'error')
        return redirect(url_for('admin'))
    conn = get_db()
    c = conn.cursor()
    try:
        c.execute(q('INSERT INTO rooms (name) VALUES (?)'), (name,))
        conn.commit()
        flash(f'프로그램실 "{name}"이(가) 등록되었습니다.', 'success')
    except Exception:
        flash('이미 존재하는 프로그램실 이름입니다.', 'error')
    finally:
        conn.close()
    return redirect(url_for('admin'))

@app.route('/admin/edit_room/<int:room_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_room(room_id):
    conn = get_db()
    c = conn.cursor()
    c.execute(q('SELECT * FROM rooms WHERE id = ?'), (room_id,))
    room = c.fetchone()
    if not room:
        flash('존재하지 않는 프로그램실입니다.', 'error')
        conn.close()
        return redirect(url_for('admin'))
    
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('프로그램실 이름을 입력해주세요.', 'error')
            conn.close()
            return redirect(url_for('edit_room', room_id=room_id))
        try:
            c.execute(q('UPDATE rooms SET name = ? WHERE id = ?'), (name, room_id))
            conn.commit()
            flash(f'프로그램실 이름이 "{name}"(으)로 수정되었습니다.', 'success')
        except Exception:
            flash('이미 존재하는 프로그램실 이름입니다.', 'error')
        finally:
            conn.close()
        return redirect(url_for('admin'))
    
    conn.close()
    return render_template('edit_room.html', room=room)

@app.route('/admin/edit_user/<int:user_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_user(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute(q('SELECT * FROM users WHERE id = ?'), (user_id,))
    user = c.fetchone()
    if not user:
        flash('존재하지 않는 계정입니다.', 'error')
        conn.close()
        return redirect(url_for('admin'))
    
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        is_admin = 1 if request.form.get('is_admin') else 0
        
        if not username:
            flash('아이디를 입력해주세요.', 'error')
            conn.close()
            return redirect(url_for('edit_user', user_id=user_id))
        
        # Prevent removing admin status from the last admin
        if user['is_admin'] and not is_admin:
            c.execute('SELECT COUNT(*) as cnt FROM users WHERE is_admin = 1')
            admin_count = c.fetchone()['cnt']
            if admin_count <= 1:
                flash('마지막 관리자 계정의 권한은 변경할 수 없습니다.', 'error')
                conn.close()
                return redirect(url_for('edit_user', user_id=user_id))
        
        try:
            if password:
                pw_hash = generate_password_hash(password)
                c.execute(q('UPDATE users SET username = ?, password_hash = ?, plain_password = ?, is_admin = ? WHERE id = ?'),
                          (username, pw_hash, password, is_admin, user_id))
            else:
                c.execute(q('UPDATE users SET username = ?, is_admin = ? WHERE id = ?'),
                          (username, is_admin, user_id))
            conn.commit()
            flash(f'계정 "{username}"이(가) 수정되었습니다.', 'success')
        except Exception:
            flash('이미 존재하는 아이디입니다.', 'error')
        finally:
            conn.close()
        return redirect(url_for('admin'))
    
    conn.close()
    return render_template('edit_user.html', user=user)

@app.route('/admin/delete_room/<int:room_id>', methods=['POST'])
@login_required
@admin_required
def delete_room(room_id):
    conn = get_db()
    c = conn.cursor()
    c.execute(q('DELETE FROM entries WHERE room_id = ?'), (room_id,))
    c.execute(q('DELETE FROM rooms WHERE id = ?'), (room_id,))
    conn.commit()
    conn.close()
    flash('프로그램실이 삭제되었습니다.', 'info')
    return redirect(url_for('admin'))

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)
