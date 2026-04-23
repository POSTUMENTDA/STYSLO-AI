import tkinter as tk
from tkinter import filedialog
import sqlite3
import threading
import re
from collections import Counter
import requests
from docx import Document

from reportlab.platypus import SimpleDocTemplate, Paragraph
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from deep_translator import GoogleTranslator

# ---------- БД ----------
conn = sqlite3.connect("styslo.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT,
    summary TEXT,
    mode TEXT,
    lang TEXT,
    length INTEGER
)
""")
conn.commit()

last_summary = ""
current_file = ""

# ---------- ЛОКАЛЬНИЙ ----------
def local_summary(text, n):
    sentences = re.split(r'[.!?\n]', text)
    sentences = [s.strip() for s in sentences if len(s) > 30]

    words = re.findall(r'\w+', text.lower())
    freq = Counter(words)

    scores = {s: sum(freq.get(w,0) for w in re.findall(r'\w+', s.lower())) for s in sentences}
    best = sorted(scores, key=scores.get, reverse=True)[:n]

    return '. '.join(best)

# ---------- AI ----------
def ollama_summary(text, n, lang):
    try:
        prompt = f"Summarize in {n} sentences:\n{text[:1500]}" if lang=="en" else f"Стислий виклад ({n} речень):\n{text[:1500]}"

        r = requests.post(
            "http://127.0.0.1:11434/api/generate",
            json={
                "model": "llama3:latest",
                "prompt": prompt,
                "stream": False
            },
            timeout=600
        )

        data = r.json()
        result = data.get("response","").strip()

        result = result.replace("Here is a summary:", "")
        result = result.replace("Here is a 2-sentence summary:", "")

        return result.strip()

    except Exception as e:
        return f"❌ {e}"

# ---------- ПЕРЕКЛАД ----------
def translate(text, lang):
    try:
        if lang == "en":
            return GoogleTranslator(source='auto', target='en').translate(text)
        return text
    except:
        return text

# ---------- DOCX ----------
def read_docx(path):
    doc = Document(path)
    return "\n".join(p.text for p in doc.paragraphs)

# ---------- ОБРОБКА ----------
def process(text):
    global last_summary

    n = int(length_var.get())
    lang = lang_var.get()
    mode = mode_var.get()

    if mode == "ai":
        result = ollama_summary(text, n, lang)
        status = ("🤖 AI (Ollama)", "#22c55e")
    else:
        result = translate(local_summary(text, n), lang)
        status = ("🧠 Локально", "#f59e0b")

    last_summary = result

    cursor.execute(
        "INSERT INTO history (filename, summary, mode, lang, length) VALUES (?,?,?,?,?)",
        (current_file, result, mode, lang, n)
    )
    conn.commit()

    root.after(0, lambda: update_ui(result, status))

def update_ui(result, status):
    label_status.config(text=status[0], fg=status[1])
    output.delete(1.0, tk.END)
    output.insert(tk.END, result)

# ---------- ВІДКРИТИ ----------
def open_file():
    global current_file

    path = filedialog.askopenfilename(filetypes=[("Files","*.txt *.docx")])
    if not path:
        return

    current_file = path.split("/")[-1]

    if path.endswith(".docx"):
        text = read_docx(path)
    else:
        text = open(path, encoding="utf-8").read()

    output.delete(1.0, tk.END)
    output.insert(tk.END, "⏳ Обробка...")

    threading.Thread(target=process, args=(text,), daemon=True).start()

# ---------- ІСТОРІЯ ----------
def show_history():
    win = tk.Toplevel(root)
    win.title("Історія")
    win.geometry("600x400")

    listbox = tk.Listbox(win, font=("Segoe UI", 12))
    listbox.pack(fill="both", expand=True)

    cursor.execute("SELECT filename, summary FROM history ORDER BY id DESC")
    data = cursor.fetchall()

    for row in data:
        listbox.insert(tk.END, row[0])

    def select(e):
        i = listbox.curselection()
        if not i:
            return
        output.delete(1.0, tk.END)
        output.insert(tk.END, data[i[0]][1])

    listbox.bind("<<ListboxSelect>>", select)

# ---------- ЗБЕРЕЖЕННЯ ----------
def save_txt():
    if last_summary:
        f = filedialog.asksaveasfilename(defaultextension=".txt")
        if f:
            open(f,"w",encoding="utf-8").write(last_summary)

def save_docx():
    if last_summary:
        f = filedialog.asksaveasfilename(defaultextension=".docx")
        if f:
            doc = Document()
            doc.add_paragraph(last_summary)
            doc.save(f)

def save_pdf():
    if last_summary:
        f = filedialog.asksaveasfilename(defaultextension=".pdf")
        if f:
            pdfmetrics.registerFont(TTFont('Arial','C:/Windows/Fonts/arial.ttf'))
            doc = SimpleDocTemplate(f)
            style = getSampleStyleSheet()["Normal"]
            style.fontName = 'Arial'
            doc.build([Paragraph(last_summary,style)])

def clear():
    output.delete(1.0, tk.END)

# ---------- UI ----------
def make_group(frame, options, var):
    buttons = []
    def select(v):
        var.set(v)
        for b,val in buttons:
            b.config(bg="#3b82f6" if val==v else "#334155")

    for text,val in options:
        b = tk.Button(frame, text=text,
                      bg="#334155", fg="white",
                      padx=12, pady=6, relief="flat",
                      command=lambda v=val:select(v))
        b.pack(side="left", padx=5)
        buttons.append((b,val))

    select(var.get())

# ---------- GUI ----------
root = tk.Tk()
root.title("STYSLO AI")
root.geometry("1000x700")
root.configure(bg="#0f172a")

tk.Label(root, text="STYSLO AI",
         font=("Segoe UI", 28, "bold"),
         bg="#0f172a", fg="white").pack(pady=10)

# ДОДАНИЙ НАПИС
tk.Label(root, text="ПЗ для автоматичного створення текстових документів",
         font=("Segoe UI", 14),
         bg="#0f172a", fg="#94a3b8").pack()

label_status = tk.Label(root, text="", font=("Segoe UI", 12), bg="#0f172a")
label_status.pack()

panel = tk.Frame(root, bg="#1e293b")
panel.pack(pady=15)

mode_var = tk.StringVar(value="local")
lang_var = tk.StringVar(value="ua")
length_var = tk.StringVar(value="3")

f1 = tk.Frame(panel, bg="#1e293b"); f1.pack(pady=5)
make_group(f1, [("🧠 Локально","local"),("🤖 AI","ai")], mode_var)

f2 = tk.Frame(panel, bg="#1e293b"); f2.pack(pady=5)
make_group(f2, [("🇺🇦 UA","ua"),("🇬🇧 EN","en")], lang_var)

f3 = tk.Frame(panel, bg="#1e293b"); f3.pack(pady=5)
make_group(f3, [("Коротке","2"),("Середнє","3"),("Довге","5")], length_var)

btn_frame = tk.Frame(root, bg="#0f172a")
btn_frame.pack(pady=10)

def btn(text, color, cmd, col):
    tk.Button(btn_frame, text=text, bg=color, fg="white",
              padx=14, pady=6, relief="flat",
              command=cmd).grid(row=0,column=col,padx=5)

btn("📂 Відкрити файл", "#3b82f6", open_file, 0)
btn("💾 TXT", "#10b981", save_txt, 1)
btn("📄 DOCX", "#6366f1", save_docx, 2)
btn("🖨 PDF", "#f59e0b", save_pdf, 3)
btn("📚 Історія", "#8b5cf6", show_history, 4)
btn("🧹 Очистити", "#ef4444", clear, 5)

output = tk.Text(root, font=("Segoe UI", 13),
                 bg="#020617", fg="white")
output.pack(expand=True, fill="both", padx=20, pady=15)

root.mainloop()