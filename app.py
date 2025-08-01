from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
import pandas as pd
import os

app = Flask(__name__)
app.secret_key = 'sua_chave_secreta_aqui'
DB = 'equipamentos.db'

def init_db():
    db_exists = os.path.exists(DB)
    with sqlite3.connect(DB) as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario TEXT UNIQUE,
                senha TEXT,
                tipo TEXT
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS equipamentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patrimonio TEXT,
                ip TEXT,
                sn_interno TEXT,
                sn_externo TEXT,
                login TEXT,
                senha TEXT
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS clientes_voip (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT,
                usuario TEXT,
                senha TEXT,
                numero TEXT,
                provedor TEXT,
                status TEXT
            )
        ''')

        if not conn.execute("SELECT * FROM usuarios WHERE usuario = 'admin'").fetchone():
            conn.execute("INSERT INTO usuarios (usuario, senha, tipo) VALUES ('admin', '1234', 'admin')")
        if not conn.execute("SELECT * FROM usuarios WHERE usuario = 'High'").fetchone():
            conn.execute("INSERT INTO usuarios (usuario, senha, tipo) VALUES ('High', '1234', 'usuario')")

        if not db_exists:
            print("Banco de dados inicializado.")

init_db()

@app.route('/reset_db')
def reset_db():
    init_db()
    flash("Banco de dados verificado e usuários padrão criados (se necessário).", "info")
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        usuario = request.form.get('usuario')
        senha = request.form.get('senha')

        try:
            with sqlite3.connect(DB) as conn:
                cur = conn.execute("SELECT usuario, senha, tipo FROM usuarios WHERE usuario = ?", (usuario,))
                user = cur.fetchone()

                if user and user[1] == senha:
                    session['logado'] = True
                    session['usuario'] = user[0]
                    session['tipo'] = user[2]
                    flash('Login realizado com sucesso.', 'success')
                    return redirect(url_for('index'))
                else:
                    flash('Usuário ou senha inválidos.', 'danger')
        except Exception as e:
            flash(f'Erro ao acessar banco de dados: {e}', 'danger')

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Você saiu da sessão.', 'info')
    return redirect(url_for('login'))

@app.route('/')
def index():
    if not session.get('logado'):
        return redirect(url_for('login'))

    busca = request.args.get('busca', '').strip()
    filtro_por = request.args.get('filtro_por', 'patrimonio')

    with sqlite3.connect(DB) as conn:
        if busca:
            if filtro_por not in ['patrimonio', 'sn_interno']:
                filtro_por = 'patrimonio'
            sql = f"SELECT * FROM equipamentos WHERE {filtro_por} = ? ORDER BY id DESC LIMIT 20"
            equipamentos = conn.execute(sql, (busca,)).fetchall()
        else:
            equipamentos = conn.execute("SELECT * FROM equipamentos ORDER BY id DESC LIMIT 20").fetchall()

    return render_template('index.html', equipamentos=equipamentos, filtro=busca, filtro_por=filtro_por, admin=(session.get('tipo') == 'admin'))

@app.route('/cadastro', methods=['GET', 'POST'])
def cadastro():
    if not session.get('logado') or session.get('tipo') != 'admin':
        flash('Apenas administradores podem cadastrar.', 'danger')
        return redirect(url_for('index'))

    if request.method == 'POST':
        dados = (
            request.form.get('patrimonio', '').strip(),
            request.form.get('ip', '').strip(),
            request.form.get('sn_interno', '').strip(),
            request.form.get('sn_externo', '').strip(),
            request.form.get('login', '').strip(),
            request.form.get('senha', '').strip()
        )
        if not dados[0] or not dados[1]:
            flash('Patrimônio e IP são obrigatórios.', 'warning')
            return redirect(url_for('cadastro'))

        with sqlite3.connect(DB) as conn:
            conn.execute('''
                INSERT INTO equipamentos (patrimonio, ip, sn_interno, sn_externo, login, senha)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', dados)
            flash('Equipamento cadastrado com sucesso!', 'success')
        return redirect(url_for('cadastro'))

    return render_template('cadastro.html')

@app.route('/editar/<int:id>', methods=['GET', 'POST'])
def editar(id):
    if not session.get('logado'):
        flash('Você precisa estar logado.', 'danger')
        return redirect(url_for('login'))

    with sqlite3.connect(DB) as conn:
        if request.method == 'POST':
            dados = (
                request.form.get('patrimonio'),
                request.form.get('ip'),
                request.form.get('sn_interno'),
                request.form.get('sn_externo'),
                request.form.get('login'),
                request.form.get('senha'),
                id
            )
            conn.execute('''
                UPDATE equipamentos
                SET patrimonio = ?, ip = ?, sn_interno = ?, sn_externo = ?, login = ?, senha = ?
                WHERE id = ?
            ''', dados)
            flash('Equipamento atualizado!', 'success')
            return redirect(url_for('index'))

        equipamento = conn.execute("SELECT * FROM equipamentos WHERE id = ?", (id,)).fetchone()

    return render_template('editar_equipamento.html', equipamento=equipamento)

@app.route('/excluir/<int:id>', methods=['POST'])
def excluir(id):
    if not session.get('logado') or session.get('tipo') != 'admin':
        flash('Apenas administradores podem excluir.', 'danger')
        return redirect(url_for('index'))

    with sqlite3.connect(DB) as conn:
        conn.execute("DELETE FROM equipamentos WHERE id = ?", (id,))
    flash('Equipamento excluído.', 'info')
    return redirect(url_for('index'))

@app.route('/importar_excel', methods=['POST'])
def importar_excel():
    if not session.get('logado') or session.get('tipo') != 'admin':
        flash('Apenas administradores podem importar.', 'danger')
        return redirect(url_for('cadastro'))

    arquivo = request.files.get('arquivo')
    if not arquivo or not arquivo.filename.endswith(('.xls', '.xlsx')):
        flash('Arquivo inválido. Use .xls ou .xlsx.', 'danger')
        return redirect(url_for('cadastro'))

    try:
        df = pd.read_excel(arquivo)
        colunas = ['patrimonio', 'ip', 'sn_interno', 'sn_externo', 'login', 'senha']
        if not all(col in df.columns for col in colunas):
            flash('Colunas inválidas no Excel.', 'danger')
            return redirect(url_for('cadastro'))

        with sqlite3.connect(DB) as conn:
            for _, row in df.iterrows():
                conn.execute('''
                    INSERT INTO equipamentos (patrimonio, ip, sn_interno, sn_externo, login, senha)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    str(row['patrimonio']),
                    str(row['ip']),
                    str(row.get('sn_interno', '')),
                    str(row.get('sn_externo', '')),
                    str(row.get('login', '')),
                    str(row.get('senha', ''))
                ))
        flash('Importação concluída com sucesso.', 'success')
    except Exception as e:
        flash(f'Erro ao importar: {e}', 'danger')

    return redirect(url_for('cadastro'))

@app.route('/excluir_em_lote', methods=['POST'])
def excluir_em_lote():
    if not session.get('logado') or session.get('tipo') != 'admin':
        flash('Ação não permitida.', 'danger')
        return redirect(url_for('index'))

    ids = request.form.getlist('ids')
    if not ids:
        flash('Nenhum item selecionado.', 'warning')
        return redirect(url_for('index'))

    with sqlite3.connect(DB) as conn:
        conn.execute(f"DELETE FROM equipamentos WHERE id IN ({','.join('?'*len(ids))})", ids)

    flash(f'{len(ids)} equipamento(s) excluído(s).', 'info')
    return redirect(url_for('index'))

@app.route('/clientes_voip')
def clientes_voip():
    if not session.get('logado'):
        return redirect(url_for('login'))

    busca = request.args.get('busca', '').strip()
    filtro_por = request.args.get('filtro_por', 'nome')

    with sqlite3.connect(DB) as conn:
        if busca:
            if filtro_por not in ['nome', 'usuario', 'numero', 'provedor', 'status']:
                filtro_por = 'nome'
            sql = f"SELECT * FROM clientes_voip WHERE {filtro_por} LIKE ? ORDER BY id DESC"
            clientes = conn.execute(sql, (f'%{busca}%',)).fetchall()
        else:
            clientes = conn.execute("SELECT * FROM clientes_voip ORDER BY id DESC LIMIT 20").fetchall()

    return render_template("clientes_voip.html", clientes=clientes, filtro_por=filtro_por, busca=busca, admin=(session.get('tipo') == 'admin'))

@app.route('/importar_clientes_voip', methods=['POST'])
def importar_clientes_voip():
    if not session.get('logado') or session.get('tipo') != 'admin':
        flash('Ação não permitida.', 'danger')
        return redirect(url_for('clientes_voip'))

    arquivo = request.files.get('arquivo')
    if not arquivo or not arquivo.filename.endswith(('.xls', '.xlsx')):
        flash('Arquivo inválido.', 'danger')
        return redirect(url_for('clientes_voip'))

    try:
        df = pd.read_excel(arquivo)
        colunas = ['nome', 'usuario', 'senha', 'numero', 'provedor', 'status']
        if not all(col in df.columns for col in colunas):
            flash('Colunas inválidas no arquivo.', 'danger')
            return redirect(url_for('clientes_voip'))

        with sqlite3.connect(DB) as conn:
            for _, row in df.iterrows():
                conn.execute('''
                    INSERT INTO clientes_voip (nome, usuario, senha, numero, provedor, status)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    str(row['nome']),
                    str(row['usuario']),
                    str(row['senha']),
                    str(row['numero']),
                    str(row.get('provedor', '')),
                    str(row.get('status', ''))
                ))

        flash('Importação de clientes realizada com sucesso.', 'success')
    except Exception as e:
        flash(f'Erro: {e}', 'danger')

    return redirect(url_for('clientes_voip'))

@app.route('/cadastrar_cliente_voip', methods=['POST'])
def cadastrar_cliente_voip():
    if not session.get('logado') or session.get('tipo') != 'admin':
        flash('Apenas administradores podem cadastrar.', 'danger')
        return redirect(url_for('clientes_voip'))

    nome = request.form['nome']
    usuario = request.form['usuario']
    senha = request.form['senha']
    numero = request.form['numero']
    provedor = request.form.get('provedor', '')
    status = request.form.get('status', '')

    with sqlite3.connect(DB) as conn:
        conn.execute('''
            INSERT INTO clientes_voip (nome, usuario, senha, numero, provedor, status)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (nome, usuario, senha, numero, provedor, status))

    flash('Cliente cadastrado com sucesso.', 'success')
    return redirect(url_for('clientes_voip'))

@app.route('/editar_cliente_voip/<int:id>', methods=['GET', 'POST'])
def editar_cliente_voip(id):
    if not session.get('logado'):
        flash('Você precisa estar logado.', 'danger')
        return redirect(url_for('login'))

    with sqlite3.connect(DB) as conn:
        if request.method == 'POST':
            dados = (
                request.form.get('nome'),
                request.form.get('usuario'),
                request.form.get('senha'),
                request.form.get('numero'),
                request.form.get('provedor'),
                request.form.get('status'),
                id
            )
            conn.execute('''
                UPDATE clientes_voip
                SET nome = ?, usuario = ?, senha = ?, numero = ?, provedor = ?, status = ?
                WHERE id = ?
            ''', dados)
            flash('Cliente atualizado com sucesso.', 'success')
            return redirect(url_for('clientes_voip'))

        cliente = conn.execute("SELECT * FROM clientes_voip WHERE id = ?", (id,)).fetchone()

    return render_template('editar_cliente_voip.html', cliente=cliente)

@app.route('/excluir_cliente_voip/<int:id>', methods=['POST'])
def excluir_cliente_voip(id):
    if not session.get('logado') or session.get('tipo') != 'admin':
        flash('Ação não permitida.', 'danger')
        return redirect(url_for('clientes_voip'))

    with sqlite3.connect(DB) as conn:
        conn.execute("DELETE FROM clientes_voip WHERE id = ?", (id,))
    flash('Cliente excluído com sucesso.', 'info')
    return redirect(url_for('clientes_voip'))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
