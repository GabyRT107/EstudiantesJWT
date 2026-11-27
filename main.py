import os
import re
from datetime import datetime, timedelta, date
from typing import Optional
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, field_validator
from jose import JWTError, jwt
from passlib.context import CryptContext
from prisma import Prisma

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "clave_secreta_control_estudiantes_2026")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 480

app = FastAPI(title="Control de Estudiantes - Prisma ORM & JWT")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = Prisma()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

VISTAS_PERMITIDAS = {
    "vista_promedio_estudiante",
    "vista_cursos_inscritos",
    "vista_boleta_estudiante",
}

@app.on_event("startup")
async def startup():
    await db.connect()

@app.on_event("shutdown")
async def shutdown():
    await db.disconnect()

# ==========================================
# MODELOS PYDANTIC
# ==========================================
class UsuarioRegistro(BaseModel):
    username: str
    password: str
    rol: str  # 'estudiante' o 'administrador'

    @field_validator("username")
    @classmethod
    def validar_matricula(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.match(r"^UTP\d{7}$", v):
            raise ValueError("La matrícula debe iniciar con 'UTP' seguido de 7 números (ej. UTP1234567)")
        return v

class EstudianteCreate(BaseModel):
    nombre: str
    email: str
    fecha_nac: Optional[date] = None

    @field_validator("email")
    @classmethod
    def validar_email_institucional(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.match(r"^utp\d{7}@alumno\.utpuebla\.edu\.mx$", v):
            raise ValueError("El correo debe tener el formato utp + 7 números + @alumno.utpuebla.edu.mx (ej. utp0210871@alumno.utpuebla.edu.mx)")
        return v

class EstudianteUpdate(BaseModel):
    nombre: str
    email: str
    fecha_nac: Optional[date] = None

    @field_validator("email")
    @classmethod
    def validar_email_institucional(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.match(r"^utp\d{7}@alumno\.utpuebla\.edu\.mx$", v):
            raise ValueError("El correo debe tener el formato utp + 7 números + @alumno.utpuebla.edu.mx (ej. utp0210871@alumno.utpuebla.edu.mx)")
        return v

class CursoCreate(BaseModel):
    nombre: str
    creditos: int = 5

class CursoUpdate(BaseModel):
    nombre: str
    creditos: int = 5

class InscripcionCreate(BaseModel):
    estudiante_id: int
    curso_id: int

class CalificacionCreate(BaseModel):
    inscripcion_id: int
    parcial: int
    calificacion: float

# ==========================================
# SEGURIDAD JWT Y ROLES
# ==========================================
def crear_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def obtener_usuario_actual(token: str = Depends(oauth2_scheme)):
    credenciales_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        rol: str = payload.get("rol")
        if not username or not rol:
            raise credenciales_exc
        return {"username": username, "rol": rol}
    except JWTError:
        raise credenciales_exc

def solo_administrador(usuario: dict = Depends(obtener_usuario_actual)):
    if usuario["rol"] != "administrador":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acceso denegado: se requiere rol administrador",
        )
    return usuario

# ==========================================
# ENDPOINTS DE AUTENTICACIÓN
# ==========================================
@app.post("/auth/registro")
async def registrar_usuario(user: UsuarioRegistro):
    if user.rol not in ["estudiante", "administrador"]:
        raise HTTPException(status_code=400, detail="Rol inválido. Usa 'estudiante' o 'administrador'")
    
    existente = await db.usuario.find_unique(where={"username": user.username})
    if existente:
        raise HTTPException(status_code=400, detail="La matrícula ya está registrada")

    hashed = pwd_context.hash(user.password)
    nuevo = await db.usuario.create(
        data={
            "username": user.username,
            "password_hash": hashed,
            "rol": user.rol,
        }
    )
    return {"mensaje": "Usuario registrado", "usuario": {"id": nuevo.id, "username": nuevo.username, "rol": nuevo.rol}}

@app.post("/auth/login")
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    matricula = form_data.username.strip().upper()
    if not re.match(r"^UTP\d{7}$", matricula):
        raise HTTPException(status_code=400, detail="Formato de matrícula inválido. Debe ser UTP + 7 números")

    db_user = await db.usuario.find_unique(where={"username": matricula})
    if not db_user or not pwd_context.verify(form_data.password, db_user.password_hash):
        raise HTTPException(status_code=401, detail="Matrícula o contraseña incorrectos")

    token = crear_token({"sub": db_user.username, "rol": db_user.rol})
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": db_user.username,
        "rol": db_user.rol,
    }

# ==========================================
# ENDPOINTS CONTROL DE ESTUDIANTES (PRISMA ORM)
# ==========================================
@app.get("/estudiantes")
async def listar_estudiantes(usuario: dict = Depends(obtener_usuario_actual)):
    estudiantes = await db.estudiante.find_many(order={"id": "asc"})
    return {"estudiantes": estudiantes}

@app.post("/estudiantes")
async def crear_estudiante(est: EstudianteCreate, admin: dict = Depends(solo_administrador)):
    try:
        fecha_dt = datetime.combine(est.fecha_nac, datetime.min.time()) if est.fecha_nac else None
        nuevo = await db.estudiante.create(
            data={
                "nombre": est.nombre,
                "email": est.email,
                "fecha_nac": fecha_dt,
            }
        )
        return {"mensaje": "Estudiante registrado", "estudiante": nuevo}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al registrar estudiante: {str(e)}")

@app.put("/estudiantes/{estudiante_id}")
async def actualizar_estudiante(
    estudiante_id: int,
    est: EstudianteUpdate,
    admin: dict = Depends(solo_administrador),
):
    existente = await db.estudiante.find_unique(where={"id": estudiante_id})
    if not existente:
        raise HTTPException(status_code=404, detail="Estudiante no encontrado")

    try:
        fecha_dt = datetime.combine(est.fecha_nac, datetime.min.time()) if est.fecha_nac else None
        actualizado = await db.estudiante.update(
            where={"id": estudiante_id},
            data={
                "nombre": est.nombre,
                "email": est.email,
                "fecha_nac": fecha_dt,
            },
        )
        return {"mensaje": "Estudiante actualizado correctamente", "estudiante": actualizado}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al actualizar estudiante: {str(e)}")

@app.delete("/estudiantes/{estudiante_id}")
async def eliminar_estudiante(estudiante_id: int, admin: dict = Depends(solo_administrador)):
    estudiante = await db.estudiante.find_unique(where={"id": estudiante_id})
    if not estudiante:
        raise HTTPException(status_code=404, detail="Estudiante no encontrado")

    try:
        # 1. Buscar inscripciones del estudiante para borrar sus calificaciones primero
        inscripciones = await db.inscripcion.find_many(where={"estudiante_id": estudiante_id})
        ids_inscripciones = [ins.id for ins in inscripciones]

        if ids_inscripciones:
            await db.calificacion.delete_many(where={"inscripcion_id": {"in": ids_inscripciones}})
            await db.inscripcion.delete_many(where={"estudiante_id": estudiante_id})

        # 2. Eliminar al estudiante
        await db.estudiante.delete(where={"id": estudiante_id})
        return {"mensaje": f"Estudiante '{estudiante.nombre}' dado de baja correctamente"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al dar de baja al estudiante: {str(e)}")

@app.get("/cursos")
async def listar_cursos(usuario: dict = Depends(obtener_usuario_actual)):
    cursos = await db.curso.find_many(order={"id": "asc"})
    return {"cursos": cursos}

@app.post("/cursos")
async def crear_curso(curso: CursoCreate, admin: dict = Depends(solo_administrador)):
    nuevo = await db.curso.create(
        data={"nombre": curso.nombre, "creditos": curso.creditos}
    )
    return {"mensaje": "Curso creado", "curso": nuevo}

@app.put("/cursos/{curso_id}")
async def actualizar_curso(
    curso_id: int,
    curso: CursoUpdate,
    admin: dict = Depends(solo_administrador),
):
    existente = await db.curso.find_unique(where={"id": curso_id})
    if not existente:
        raise HTTPException(status_code=404, detail="Curso no encontrado")

    try:
        actualizado = await db.curso.update(
            where={"id": curso_id},
            data={
                "nombre": curso.nombre,
                "creditos": curso.creditos,
            },
        )
        return {"mensaje": "Curso actualizado correctamente", "curso": actualizado}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al actualizar curso: {str(e)}")

@app.get("/inscripciones")
async def listar_inscripciones(usuario: dict = Depends(obtener_usuario_actual)):
    inscripciones = await db.inscripcion.find_many(
        include={"estudiante": True, "curso": True},
        order={"id": "asc"},
    )
    return {"inscripciones": inscripciones}

@app.post("/inscripciones")
async def inscribir_estudiante(ins: InscripcionCreate, admin: dict = Depends(solo_administrador)):
    try:
        nueva = await db.inscripcion.create(
            data={
                "estudiante_id": ins.estudiante_id,
                "curso_id": ins.curso_id,
            }
        )
        return {"mensaje": "Inscripción realizada", "inscripcion": nueva}
    except Exception:
        raise HTTPException(status_code=400, detail="El estudiante ya está inscrito en ese curso o los IDs no existen")

@app.post("/calificaciones")
async def registrar_calificacion(cal: CalificacionCreate, admin: dict = Depends(solo_administrador)):
    try:
        nueva = await db.calificacion.create(
            data={
                "inscripcion_id": cal.inscripcion_id,
                "parcial": cal.parcial,
                "calificacion": cal.calificacion,
            }
        )
        return {"mensaje": "Calificación registrada", "calificacion": nueva}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al guardar calificación: {str(e)}")

# ==========================================
# CONSULTA DE VISTAS SQL DE NEON
# ==========================================
@app.get("/reportes/{nombre_vista}")
async def consultar_vista(nombre_vista: str, usuario: dict = Depends(obtener_usuario_actual)):
    if nombre_vista not in VISTAS_PERMITIDAS:
        raise HTTPException(status_code=400, detail="Vista no permitida")
    try:
        resultados = await db.query_raw(f"SELECT * FROM {nombre_vista};")
        return {"vista": nombre_vista, "datos": resultados}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error consultando vista (verifica que exista en Neon): {str(e)}")

# Servir interfaz web
os.makedirs("static", exist_ok=True)
app.mount("/app", StaticFiles(directory="static", html=True), name="static")