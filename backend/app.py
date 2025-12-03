from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import sqlite3
import os
import hashlib
import datetime

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'

# 初始化数据库
def init_db():
    conn = sqlite3.connect('intelligence_system.db')
    cursor = conn.cursor()
    
    # 创建用户表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )
    ''')
    
    # 创建原始数据表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS raw_data (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        content TEXT,
        source TEXT,
        url TEXT,
        fetch_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        keywords TEXT
    )
    ''')
    
    # 创建报告表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        content TEXT NOT NULL,
        generate_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        raw_data_ids TEXT
    )
    ''')
    
    # 插入默认管理员用户（密码：admin888）
    cursor.execute("SELECT * FROM users WHERE username='admin'")
    if not cursor.fetchone():
        hashed_password = hashlib.sha256('admin888'.encode()).hexdigest()
        cursor.execute("INSERT INTO users (username, password) VALUES (?, ?)", ('admin', hashed_password))
    
    conn.commit()
    conn.close()

# 验证密码
def verify_password(username, password):
    conn = sqlite3.connect('intelligence_system.db')
    cursor = conn.cursor()
    cursor.execute("SELECT password FROM users WHERE username=?", (username,))
    result = cursor.fetchone()
    conn.close()
    
    if result:
        return hashlib.sha256(password.encode()).hexdigest() == result[0]
    return False

# 登录路由
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        if verify_password(username, password):
            session['username'] = username
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html', error='用户名或密码错误')
    
    return render_template('login.html')

# 登出路由
@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

# 检查登录装饰器
def login_required(f):
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    decorated_function.__name__ = f.__name__
    return decorated_function

# 仪表盘路由
@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

# 数据抓取路由
@app.route('/fetch_data', methods=['POST'])
@login_required
def fetch_data():
    keywords = request.form['keywords']
    # 这里模拟百度爬虫响应数据
    # 实际应用中需要对接真实的百度爬虫API
    mock_results = [
        {'title': f'关于{keywords}的搜索结果1', 'content': '这是第一条搜索结果的内容摘要...', 'source': '百度', 'url': f'https://www.baidu.com/s?wd={keywords}'},
        {'title': f'关于{keywords}的搜索结果2', 'content': '这是第二条搜索结果的内容摘要...', 'source': '百度', 'url': f'https://www.baidu.com/s?wd={keywords}+更多信息'},
        {'title': f'关于{keywords}的搜索结果3', 'content': '这是第三条搜索结果的内容摘要...', 'source': '百度', 'url': f'https://www.baidu.com/s?wd={keywords}+最新动态'}
    ]
    
    # 将结果存储在session中，以便批量保存
    session['temp_search_results'] = mock_results
    
    return render_template('search_results.html', results=mock_results, keywords=keywords)

# 保存搜索结果到数据库
@app.route('/save_results', methods=['POST'])
@login_required
def save_results():
    selected_ids = request.form.getlist('selected_items')
    temp_results = session.get('temp_search_results', [])
    
    conn = sqlite3.connect('intelligence_system.db')
    cursor = conn.cursor()
    
    for idx in selected_ids:
        try:
            result = temp_results[int(idx)]
            # 确保保存的是完整的外部URL，而不是内部路由
            url = result['url']
            # 如果是内部路由（以防万一），将其转换为外部URL
            if url.startswith('/'):
                # 提取关键词并构建百度搜索URL
                keywords = result.get('keywords', '')
                url = f'https://www.baidu.com/s?wd={keywords}'
            
            cursor.execute('''
            INSERT INTO raw_data (title, content, source, url, keywords)
            VALUES (?, ?, ?, ?, ?)
            ''', (result['title'], result['content'], result['source'], url, result.get('keywords', '')))
        except (IndexError, ValueError):
            continue
    
    conn.commit()
    conn.close()
    
    return redirect(url_for('data_repository'))

# 数据仓库路由
@app.route('/data_repository')
@login_required
def data_repository():
    conn = sqlite3.connect('intelligence_system.db')
    cursor = conn.cursor()
    
    # 获取按日期分组的数据
    cursor.execute('''
    SELECT id, title, content, source, url, fetch_time, keywords
    FROM raw_data
    ORDER BY fetch_time DESC
    ''')
    
    raw_data = cursor.fetchall()
    conn.close()
    
    # 格式化日期
    formatted_data = []
    for item in raw_data:
        fetch_time = datetime.datetime.strptime(item[5], '%Y-%m-%d %H:%M:%S')
        formatted_item = {
            'id': item[0],
            'title': item[1],
            'content': item[2],
            'source': item[3],
            'url': item[4],
            'fetch_time': fetch_time.strftime('%Y-%m-%d %H:%M:%S'),
            'date': fetch_time.strftime('%Y-%m-%d'),
            'keywords': item[6]
        }
        formatted_data.append(formatted_item)
    
    return render_template('data_repository.html', data=formatted_data)

# 搜索数据路由
@app.route('/search_data', methods=['POST'])
@login_required
def search_data():
    keyword = request.form['search_keyword']
    date_filter = request.form.get('date_filter', '')
    
    conn = sqlite3.connect('intelligence_system.db')
    cursor = conn.cursor()
    
    query = '''
    SELECT id, title, content, source, url, fetch_time, keywords
    FROM raw_data
    WHERE (title LIKE ? OR content LIKE ? OR keywords LIKE ?)
    '''
    params = [f'%{keyword}%', f'%{keyword}%', f'%{keyword}%']
    
    if date_filter:
        query += ' AND date(fetch_time) = ?'
        params.append(date_filter)
    
    query += ' ORDER BY fetch_time DESC'
    
    cursor.execute(query, params)
    raw_data = cursor.fetchall()
    conn.close()
    
    # 格式化数据
    formatted_data = []
    for item in raw_data:
        fetch_time = datetime.datetime.strptime(item[5], '%Y-%m-%d %H:%M:%S')
        formatted_item = {
            'id': item[0],
            'title': item[1],
            'content': item[2],
            'source': item[3],
            'url': item[4],
            'fetch_time': fetch_time.strftime('%Y-%m-%d %H:%M:%S'),
            'date': fetch_time.strftime('%Y-%m-%d'),
            'keywords': item[6]
        }
        formatted_data.append(formatted_item)
    
    return render_template('data_repository.html', data=formatted_data, search_keyword=keyword, date_filter=date_filter)

# 原文查看路由
@app.route('/view_original/<int:result_id>')
@login_required
def view_original(result_id):
    keywords = request.args.get('keywords', '搜索关键词')
    # 模拟原文内容
    original_contents = {
        1: f"<h1>关于{keywords}的详细报道</h1><p>这是关于{keywords}的完整原文内容。在这里您可以看到更多详细信息，包括最新的研究进展、重要发现以及相关背景知识。</p><p>根据最新数据显示，{keywords}在多个领域都有显著的发展。专家表示，这一趋势将持续影响未来的发展方向。</p>",
        2: f"<h1>{keywords}深度分析</h1><p>本文将深入分析{keywords}的各个方面，包括历史背景、现状以及未来展望。</p><p>通过大量的案例研究和数据分析，我们发现{keywords}在实际应用中展现出了巨大的潜力。多个权威机构也对此给予了高度评价。</p>",
        3: f"<h1>{keywords}最新动态</h1><p>最新消息：{keywords}领域近日取得了突破性进展。研究团队成功实现了一项关键技术的创新，这将为整个行业带来重大变革。</p><p>业内人士普遍认为，这一突破将加速相关技术的商业化进程，并在未来几年内创造巨大的经济价值。</p>"
    }
    
    content = original_contents.get(result_id, f"<h1>无法找到关于{keywords}的原文</h1><p>抱歉，我们暂时无法找到相关内容。</p>")
    
    return render_template('original_content.html', content=content, keywords=keywords, title=f"原文内容 - {keywords}")

# 主页重定向
@app.route('/')
def index():
    return redirect(url_for('login'))

if __name__ == '__main__':
    # 初始化数据库
    init_db()
    # 启动应用
    app.run(debug=True, host='127.0.0.1', port=5000)