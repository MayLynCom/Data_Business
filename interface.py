import os
import re
import sys
import subprocess
import unicodedata

from flask import Flask, abort, render_template_string, request, send_file

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "5000"))
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

TEMPLATE = """<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Busca CNPJ</title>
  <style>
    :root {
      --bg1: #f6f3ea;
      --bg2: #dde8de;
      --ink: #1a1d1a;
      --muted: #5a5f57;
      --card: #ffffff;
      --accent: #0f6d52;
      --accent-2: #f2a34c;
      --ring: rgba(15, 109, 82, 0.25);
      --shadow: 0 18px 50px rgba(0, 0, 0, 0.14);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Sora", "Trebuchet MS", "Verdana", sans-serif;
      color: var(--ink);
      background:
        radial-gradient(680px 420px at 12% 15%, #fff7e3 0%, rgba(255, 247, 227, 0) 60%),
        radial-gradient(680px 420px at 88% 12%, #e2efe9 0%, rgba(226, 239, 233, 0) 55%),
        linear-gradient(160deg, var(--bg1), var(--bg2));
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 28px;
    }
    body::before,
    body::after {
      content: "";
      position: fixed;
      width: 260px;
      height: 260px;
      border-radius: 50%;
      z-index: 0;
      filter: blur(0);
      opacity: 0.12;
      pointer-events: none;
    }
    body::before {
      top: -60px;
      left: -40px;
      background: #0f6d52;
    }
    body::after {
      bottom: -80px;
      right: -40px;
      background: #f2a34c;
    }
    .panel {
      width: min(560px, 92vw);
      background: var(--card);
      border-radius: 18px;
      padding: 26px;
      box-shadow: var(--shadow);
      border: 1px solid #e4e6dc;
      position: relative;
      z-index: 1;
      animation: rise 0.55s ease-out both;
    }
    .panel::before {
      content: "";
      position: absolute;
      inset: 10px;
      border-radius: 14px;
      border: 1px dashed rgba(15, 109, 82, 0.25);
      pointer-events: none;
    }
    h1 {
      margin: 6px 0 6px;
      font-family: "Cormorant Garamond", "Georgia", serif;
      font-size: 30px;
      letter-spacing: 0.6px;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      background: rgba(15, 109, 82, 0.1);
      color: var(--accent);
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 1.2px;
    }
    .subtitle {
      margin: 0 0 18px;
      color: var(--muted);
      font-size: 14px;
      line-height: 1.5;
    }
    form {
      display: grid;
      gap: 14px;
    }
    label {
      display: block;
      margin: 0 0 6px;
      font-size: 13px;
      color: var(--muted);
    }
    input {
      width: 100%;
      padding: 12px 14px;
      border: 1px solid #cfd6cf;
      border-radius: 12px;
      font-size: 14px;
      background: #fbfbf8;
      transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }
    input:focus {
      outline: none;
      border-color: var(--accent);
      box-shadow: 0 0 0 3px var(--ring);
    }
    button {
      margin-top: 8px;
      width: 100%;
      padding: 12px 14px;
      border: 0;
      border-radius: 12px;
      background: linear-gradient(135deg, var(--accent), #15906b);
      color: #fff;
      font-size: 15px;
      cursor: pointer;
      letter-spacing: 0.4px;
      transition: transform 0.15s ease, box-shadow 0.2s ease;
      box-shadow: 0 10px 24px rgba(15, 109, 82, 0.22);
    }
    button:hover {
      transform: translateY(-1px);
      box-shadow: 0 12px 26px rgba(15, 109, 82, 0.28);
    }
    .alert {
      margin-top: 14px;
      padding: 10px 12px;
      border-radius: 12px;
      font-size: 13px;
      border: 1px solid transparent;
      animation: fadeIn 0.35s ease-out both;
    }
    .alert.ok { background: #e7f4ef; color: #1e5b44; border-color: #cfe6dc; }
    .alert.err { background: #fdecea; color: #8a1f1f; border-color: #f6c8c6; }
    .small { margin-top: 10px; font-size: 12px; color: var(--muted); }
    .small a { color: var(--accent); text-decoration: none; }
    .small a:hover { text-decoration: underline; }
    @keyframes rise {
      from { opacity: 0; transform: translateY(12px); }
      to { opacity: 1; transform: translateY(0); }
    }
    @keyframes fadeIn {
      from { opacity: 0; transform: translateY(6px); }
      to { opacity: 1; transform: translateY(0); }
    }
    @media (max-width: 520px) {
      body { padding: 18px; }
      .panel { padding: 20px; }
      h1 { font-size: 26px; }
    }
    @media (prefers-reduced-motion: reduce) {
      * { animation: none !important; transition: none !important; }
    }
  </style>
</head>
<body>
  <div class="panel">
    <span class="badge">Data Business</span>
    <h1>Busca CNPJ</h1>
    <p class="subtitle">Preencha tipo e cidade para gerar o arquivo automaticamente.</p>
    <form method="post">
      <div class="field">
        <label for="tipo">Tipo (ex: restaurante)</label>
        <input id="tipo" name="tipo" value="{{ tipo|e }}" required placeholder="restaurante">
      </div>

      <div class="field">
        <label for="cidade">Cidade (ex: santos)</label>
        <input id="cidade" name="cidade" value="{{ cidade|e }}" required placeholder="santos">
      </div>

      <button type="submit">Gerar arquivo</button>
    </form>

    {% if error %}
      <div class="alert err">{{ error }}</div>
    {% endif %}
    {% if message %}
      <div class="alert ok">{{ message }}</div>
    {% endif %}
    {% if filename %}
      <div class="small"><a href="/download/{{ filename }}">Baixar novamente</a></div>
      <script>
        setTimeout(function () {
          window.location.href = "/download/{{ filename }}";
        }, 300);
      </script>
    {% endif %}
  </div>
</body>
</html>
"""

app = Flask(__name__)


def slugify_filename(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    ascii_text = ascii_text.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_text).strip("_")
    return slug or "resultado"


def build_excel_filename(tipo: str, cidade: str) -> str:
    base = f"{tipo}_{cidade}"
    return f"{slugify_filename(base)}.xlsx"


def run_google(tipo: str, cidade: str) -> str:
    input_data = f"{tipo}\n{cidade}\n"
    result = subprocess.run(
        [sys.executable, "GOOGLE.py"],
        input=input_data,
        text=True,
        capture_output=True,
        cwd=SCRIPT_DIR,
    )
    if result.returncode != 0:
        return (result.stderr or result.stdout or "Falha ao executar o GOOGLE.py.").strip()
    return ""


def safe_filename(filename: str) -> str:
    if filename != os.path.basename(filename):
        return ""
    return filename


@app.route("/", methods=["GET", "POST"])
def index():
    error = ""
    message = ""
    filename = ""
    tipo = ""
    cidade = ""

    if request.method == "POST":
        tipo = (request.form.get("tipo") or "").strip()
        cidade = (request.form.get("cidade") or "").strip()

        if not tipo or not cidade:
            error = "Preencha tipo e cidade."
        else:
            err = run_google(tipo, cidade)
            if err:
                error = err
            else:
                filename = build_excel_filename(tipo, cidade)
                filepath = os.path.join(SCRIPT_DIR, filename)
                if os.path.exists(filepath):
                    message = f"Arquivo pronto: {filename}"
                else:
                    error = "Arquivo nao encontrado. Verifique o console."

    return render_template_string(
        TEMPLATE,
        error=error,
        message=message,
        filename=filename,
        tipo=tipo,
        cidade=cidade,
    )


@app.route("/download/<path:filename>")
def download(filename: str):
    safe = safe_filename(filename)
    if not safe:
        abort(400)
    filepath = os.path.join(SCRIPT_DIR, safe)
    if not os.path.exists(filepath):
        abort(404)
    return send_file(filepath, as_attachment=True)


if __name__ == "__main__":
    app.run(host=HOST, port=PORT, debug=False, use_reloader=False)
