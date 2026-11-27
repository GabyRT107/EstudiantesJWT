import os
import re
import hashlib
import secrets
import tkinter as tk
from tkinter import ttk, messagebox
from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

VISTAS_PERMITIDAS = {
    "vista_promedio_estudiante",
    "vista_cursos_inscritos",
    "vista_boleta_estudiante",
}

REGEX_MATRICULA = r"^UTP\d{7}$"
REGEX_EMAIL = r"^utp\d{7}@alumno\.utpuebla\.edu\.mx$"

# ==========================================
# CONEXIÓN Y SEGURIDAD (HASHING)
# ==========================================
def conectar():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

def encriptar_password(password: str) -> str:
    salt = secrets.token_hex(16)
    hash_obj = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${hash_obj.hex()}"

def verificar_password(password: str, stored_hash: str) -> bool:
    try:
        salt, hash_hex = stored_hash.split("$")
        hash_obj = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
        return secrets.compare_digest(hash_obj.hex(), hash_hex)
    except Exception:
        return False

# ==========================================
# FUNCIONES DE ACCESO (USUARIOS)
# ==========================================
def registrar_usuario(username, password, rol="docente"):
    matricula = username.strip().upper()
    if not re.match(REGEX_MATRICULA, matricula):
        raise ValueError("La matrícula debe tener el formato UTP + 7 números (ej. UTP1234567).")

    pwd_hash = encriptar_password(password)
    with conectar() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO usuarios (username, password_hash, rol)
                VALUES (%s, %s, %s)
                RETURNING id, username, rol;
                """,
                (matricula, pwd_hash, rol),
            )
            return cur.fetchone()

def autenticar_usuario(username, password):
    matricula = username.strip().upper()
    if not re.match(REGEX_MATRICULA, matricula):
        return None

    with conectar() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, username, password_hash, rol FROM usuarios WHERE username = %s;", (matricula,))
            usuario = cur.fetchone()
            if usuario and verificar_password(password, usuario["password_hash"]):
                return {"id": usuario["id"], "username": usuario["username"], "rol": usuario["rol"]}
            return None

def inicializar_tabla_usuarios():
    with conectar() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS usuarios (
                    id SERIAL PRIMARY KEY,
                    username VARCHAR(50) UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    rol VARCHAR(20) DEFAULT 'docente',
                    creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

# ==========================================
# FUNCIONES DEL SISTEMA ESCOLAR (EXISTENTES)
# ==========================================
def insertar_estudiante(nombre, email, fecha_nac=None):
    correo = email.strip().lower()
    if not re.match(REGEX_EMAIL, correo):
        raise ValueError("El correo debe tener el formato utp + 7 números + @alumno.utpuebla.edu.mx (ej. utp0210871@alumno.utpuebla.edu.mx).")

    with conectar() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO estudiantes (nombre, email, fecha_nac)
                VALUES (%s, %s, %s)
                RETURNING id, nombre, email;
                """,
                (nombre.strip(), correo, fecha_nac),
            )
            return cur.fetchone()

def inscribir(estudiante_id, curso_id):
    with conectar() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO inscripciones (estudiante_id, curso_id)
                VALUES (%s, %s)
                ON CONFLICT (estudiante_id, curso_id) DO NOTHING
                RETURNING id;
                """,
                (estudiante_id, curso_id),
            )
            return cur.fetchone()

def registrar_calificacion(inscripcion_id, parcial, calificacion):
    with conectar() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO calificaciones (inscripcion_id, parcial, calificacion)
                VALUES (%s, %s, %s)
                RETURNING id, parcial, calificacion;
                """,
                (inscripcion_id, parcial, calificacion),
            )
            return cur.fetchone()

def consultar_vista(nombre_vista):
    if nombre_vista not in VISTAS_PERMITIDAS:
        raise ValueError("Vista no permitida")
    with conectar() as conn:
        with conn.cursor() as cur:
            cur.execute(f"SELECT * FROM {nombre_vista};")
            return cur.fetchall()

# ==========================================
# INTERFAZ GRÁFICA: VENTANA DE ACCESO (LOGIN)
# ==========================================
class LoginWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("Acceso - Escuela ITP Conecta")
        self.root.geometry("360x280")
        self.root.resizable(False, False)

        frame = ttk.Frame(root, padding=20)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="ESCUELA ITP CONECTA", font=("Segoe UI", 13, "bold")).pack(pady=(0, 15))

        ttk.Label(frame, text="Matrícula (ej. UTP1234567):").pack(anchor="w")
        self.entry_user = ttk.Entry(frame, width=35)
        self.entry_user.pack(pady=(0, 10))
        self.entry_user.focus()

        ttk.Label(frame, text="Contraseña:").pack(anchor="w")
        self.entry_pass = ttk.Entry(frame, width=35, show="*")
        self.entry_pass.pack(pady=(0, 15))
        self.entry_pass.bind("<Return>", lambda e: self.login())

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill="x", pady=5)

        ttk.Button(btn_frame, text="Iniciar Sesión", command=self.login).pack(side="left", expand=True, fill="x", padx=(0, 5))
        ttk.Button(btn_frame, text="Registrar Usuario", command=self.registrar).pack(side="right", expand=True, fill="x", padx=(5, 0))

    def login(self):
        user = self.entry_user.get().strip().upper()
        pwd = self.entry_pass.get().strip()
        if not user or not pwd:
            messagebox.showwarning("Campos vacíos", "Ingresa matrícula y contraseña.")
            return
        if not re.match(REGEX_MATRICULA, user):
            messagebox.showwarning("Matrícula inválida", "La matrícula debe empezar con 'UTP' seguido de 7 números (ej. UTP1234567).")
            return
        try:
            datos_usuario = autenticar_usuario(user, pwd)
            if datos_usuario:
                self.root.destroy()
                abrir_sistema_principal(datos_usuario)
            else:
                messagebox.showerror("Acceso denegado", "Matrícula o contraseña incorrectos.")
        except Exception as e:
            messagebox.showerror("Error de conexión", str(e))

    def registrar(self):
        user = self.entry_user.get().strip().upper()
        pwd = self.entry_pass.get().strip()
        if not user or not pwd:
            messagebox.showwarning("Campos vacíos", "Escribe una matrícula y contraseña para registrarte.")
            return
        if not re.match(REGEX_MATRICULA, user):
            messagebox.showwarning("Matrícula inválida", "La matrícula debe empezar con 'UTP' seguido de 7 números (ej. UTP1234567).")
            return
        try:
            nuevo = registrar_usuario(user, pwd)
            messagebox.showinfo("Registro exitoso", f"Matrícula '{nuevo['username']}' creada. Ya puedes iniciar sesión.")
        except psycopg2.errors.UniqueViolation:
            messagebox.showerror("Error", "Esa matrícula ya está registrada.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

# ==========================================
# INTERFAZ GRÁFICA: PANEL PRINCIPAL
# ==========================================
def abrir_sistema_principal(usuario):
    app = tk.Tk()
    app.title(f"Escuela ITP Conecta - Sesión: {usuario['username']} ({usuario['rol']})")
    app.geometry("760x480")

    notebook = ttk.Notebook(app)
    notebook.pack(fill="both", expand=True, padx=10, pady=10)

    # --- Pestaña 1: Operaciones ---
    tab_ops = ttk.Frame(notebook, padding=15)
    notebook.add(tab_ops, text="Operaciones")

    # Formulario Estudiante
    lf_est = ttk.LabelFrame(tab_ops, text="1. Registrar Estudiante", padding=10)
    lf_est.pack(fill="x", pady=5)
    ttk.Label(lf_est, text="Nombre:").grid(row=0, column=0, padx=5)
    e_nombre = ttk.Entry(lf_est, width=22)
    e_nombre.grid(row=0, column=1, padx=5)
    ttk.Label(lf_est, text="Email Institucional:").grid(row=0, column=2, padx=5)
    e_email = ttk.Entry(lf_est, width=32)
    e_email.grid(row=0, column=3, padx=5)
    ttk.Label(lf_est, text="Fecha Nac (YYYY-MM-DD):").grid(row=1, column=0, padx=5, pady=5)
    e_fecha = ttk.Entry(lf_est, width=22)
    e_fecha.grid(row=1, column=1, padx=5, pady=5)

    def accion_estudiante():
        nombre = e_nombre.get().strip()
        correo = e_email.get().strip().lower()
        if not nombre or not correo:
            messagebox.showwarning("Campos vacíos", "El nombre y el correo son obligatorios.")
            return
        if not re.match(REGEX_EMAIL, correo):
            messagebox.showwarning(
                "Correo inválido",
                "El correo debe tener el formato:\nutp + 7 números + @alumno.utpuebla.edu.mx\n(ej. utp0210871@alumno.utpuebla.edu.mx)"
            )
            return
        try:
            res = insertar_estudiante(nombre, correo, e_fecha.get().strip() or None)
            messagebox.showinfo("Éxito", f"Estudiante registrado: {dict(res)}")
            e_nombre.delete(0, tk.END)
            e_email.delete(0, tk.END)
            e_fecha.delete(0, tk.END)
        except Exception as err:
            messagebox.showerror("Error", str(err))

    ttk.Button(lf_est, text="Guardar", command=accion_estudiante).grid(row=1, column=3, sticky="e", padx=5)

    # Formulario Inscripción
    lf_ins = ttk.LabelFrame(tab_ops, text="2. Inscribir Estudiante", padding=10)
    lf_ins.pack(fill="x", pady=5)
    ttk.Label(lf_ins, text="ID Estudiante:").grid(row=0, column=0, padx=5)
    i_est = ttk.Entry(lf_ins, width=15)
    i_est.grid(row=0, column=1, padx=5)
    ttk.Label(lf_ins, text="ID Curso:").grid(row=0, column=2, padx=5)
    i_cur = ttk.Entry(lf_ins, width=15)
    i_cur.grid(row=0, column=3, padx=5)

    def accion_inscribir():
        try:
            res = inscribir(int(i_est.get()), int(i_cur.get()))
            messagebox.showinfo("Éxito", f"Inscripción: {dict(res) if res else 'Ya inscrito'}")
        except Exception as err:
            messagebox.showerror("Error", str(err))

    ttk.Button(lf_ins, text="Inscribir", command=accion_inscribir).grid(row=0, column=4, padx=10)

    # Formulario Calificación
    lf_cal = ttk.LabelFrame(tab_ops, text="3. Registrar Calificación", padding=10)
    lf_cal.pack(fill="x", pady=5)
    ttk.Label(lf_cal, text="ID Inscripción:").grid(row=0, column=0, padx=5)
    c_ins = ttk.Entry(lf_cal, width=10)
    c_ins.grid(row=0, column=1, padx=5)
    ttk.Label(lf_cal, text="Parcial:").grid(row=0, column=2, padx=5)
    c_par = ttk.Entry(lf_cal, width=10)
    c_par.grid(row=0, column=3, padx=5)
    ttk.Label(lf_cal, text="Calificación:").grid(row=0, column=4, padx=5)
    c_cal = ttk.Entry(lf_cal, width=10)
    c_cal.grid(row=0, column=5, padx=5)

    def accion_calificacion():
        try:
            res = registrar_calificacion(int(c_ins.get()), int(c_par.get()), float(c_cal.get()))
            messagebox.showinfo("Éxito", f"Calificación guardada: {dict(res)}")
        except Exception as err:
            messagebox.showerror("Error", str(err))

    ttk.Button(lf_cal, text="Registrar", command=accion_calificacion).grid(row=0, column=6, padx=10)

    # --- Pestaña 2: Consultas (Vistas) ---
    tab_vistas = ttk.Frame(notebook, padding=15)
    notebook.add(tab_vistas, text="Consultas y Reportes")

    btn_bar = ttk.Frame(tab_vistas)
    btn_bar.pack(fill="x", pady=(0, 10))

    txt_resultados = tk.Text(tab_vistas, height=18, width=80)
    txt_resultados.pack(fill="both", expand=True)

    def mostrar_vista(nombre_vista):
        txt_resultados.delete("1.0", tk.END)
        try:
            filas = consultar_vista(nombre_vista)
            for fila in filas:
                txt_resultados.insert(tk.END, str(dict(fila)) + "\n")
        except Exception as err:
            messagebox.showerror("Error", str(err))

    ttk.Button(btn_bar, text="Promedio por estudiante", command=lambda: mostrar_vista("vista_promedio_estudiante")).pack(side="left", padx=5)
    ttk.Button(btn_bar, text="Cursos e inscritos", command=lambda: mostrar_vista("vista_cursos_inscritos")).pack(side="left", padx=5)
    ttk.Button(btn_bar, text="Boleta detallada", command=lambda: mostrar_vista("vista_boleta_estudiante")).pack(side="left", padx=5)

    app.mainloop()

if __name__ == "__main__":
    inicializar_tabla_usuarios()
    root = tk.Tk()
    LoginWindow(root)
    root.mainloop()