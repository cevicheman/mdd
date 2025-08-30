from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from .core_system import SistemaRutasEmergenciaGuayaquil, ServicioEmergencia

app = FastAPI(title="Emergency Routes Guayaquil - Web API", version="1.0")

# Allow frontends hosted elsewhere too (adjust if you want to restrict origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Singleton system instance
SYSTEM = SistemaRutasEmergenciaGuayaquil()

class InitRequest(BaseModel):
    solo_ceibos: bool = Field(default=True, description="Usar bbox Ceibos+ESPOL")

class SearchRequest(BaseModel):
    origin_name: Optional[str] = Field(default=None, description="Nombre de ubicacion (referencia)")
    origin_lat: Optional[float] = None
    origin_lon: Optional[float] = None
    tipo_servicio: str
    k: int = 3

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/tipos_servicio")
def tipos_servicio():
    return list(SYSTEM.servicios_emergencia.keys())

@app.get("/api/ubicaciones")
def ubicaciones():
    return list(SYSTEM.ubicaciones_referencia.keys())

@app.post("/api/init")
def init(req: InitRequest):
    ok = SYSTEM.cargar_red_vial(solo_ceibos=req.solo_ceibos)
    if not ok:
        raise HTTPException(status_code=500, detail="No se pudo cargar la red vial")
    fw = SYSTEM.preparar_floyd_warshall()
    if not fw:
        raise HTTPException(status_code=500, detail="No se pudo preparar Floyd-Warshall")
    return {
        "message": "Red cargada y Floyd–Warshall preparado",
        "num_nodos": len(SYSTEM.red_vial["nodos"]),
        "num_aristas": len(SYSTEM.red_vial["aristas"])
    }

@app.post("/api/buscar")
def buscar(req: SearchRequest):
    if not SYSTEM.fw_preparado:
        raise HTTPException(status_code=400, detail="Inicialice primero con /api/init")

    # Determine origin coords
    coords = None
    if req.origin_name:
        coords = SYSTEM.buscar_ubicacion(req.origin_name)
        if not coords:
            raise HTTPException(status_code=404, detail="Ubicacion no encontrada")
    elif req.origin_lat is not None and req.origin_lon is not None:
        coords = (req.origin_lat, req.origin_lon)
    else:
        raise HTTPException(status_code=400, detail="Proporcione origin_name o (origin_lat, origin_lon)")

    results = SYSTEM.encontrar_servicios_cercanos(coords, req.tipo_servicio, req.k)
    out = []
    for r in results:
        serv = r["servicio"]
        out.append({
            "servicio": {
                "nombre": serv.nombre,
                "tipo": serv.tipo,
                "coordenadas": serv.coordenadas,
                "telefono": serv.telefono,
                "especialidad": getattr(serv, "especialidad", ""),
                "zona": getattr(serv, "zona", ""),
            },
            "distancia_km": r["distancia_km"],
            "tiempo_min": r["tiempo_min"],
            "ruta_coordenadas": r["ruta_coordenadas"],
            "ruta_nodos": r["ruta_nodos"],
        })
    return {"origen": coords, "tipo_servicio": req.tipo_servicio, "resultados": out}

# Serve frontend
app.mount("/", StaticFiles(directory=str((__file__[:__file__.rfind('/')] if '/' in __file__ else __file__[:__file__.rfind('\\')]) + "/../frontend"), html=True), name="static")
