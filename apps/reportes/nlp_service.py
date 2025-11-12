import spacy
from spacy.matcher import Matcher
from spacy.pipeline import EntityRuler
import traceback
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta


nlp = None
matcher = None

def _convertir_entidad_fecha(entidad_texto: str) -> dict:
    """Convierte entidades de fecha relativa a fechas ISO"""
    hoy = datetime.now().date()
    fecha_inicio = None
    fecha_fin = hoy

    MESES = {
        "ENERO": 1, "FEBRERO": 2, "MARZO": 3, "ABRIL": 4, "MAYO": 5, "JUNIO": 6,
        "JULIO": 7, "AGOSTO": 8, "SEPTIEMBRE": 9, "OCTUBRE": 10, "NOVIEMBRE": 11, "DICIEMBRE": 12
    }

    try:
        if entidad_texto == "HOY":
            fecha_inicio = hoy
        elif entidad_texto == "AYER":
            fecha_inicio = hoy - timedelta(days=1)
            fecha_fin = fecha_inicio
        elif entidad_texto == "ULTIMA_SEMANA":
            fecha_inicio = hoy - timedelta(days=7)
        elif entidad_texto == "ULTIMO_MES":
            fecha_inicio = hoy - relativedelta(months=1)
        elif entidad_texto in MESES:
            mes_num = MESES[entidad_texto]
            año_actual = hoy.year
            fecha_inicio = datetime(año_actual, mes_num, 1).date()
            fecha_fin = (fecha_inicio + relativedelta(months=1)) - timedelta(days=1)
        
        if fecha_inicio:
            return {
                "fecha_inicio": fecha_inicio.isoformat(),
                "fecha_fin": fecha_fin.isoformat()
            }
    except Exception as e:
        print(f"No se pudo convertir la fecha para '{entidad_texto}': {e}")
    
    return {}

def _cargar_categorias_dinamicas(nlp_pipe):
    """Carga categorías desde la BD como entidades NLP"""
    print("[NLP] Cargando categorías desde la BD...")
    try:
        from apps.productos.models import Categoria
        
        categorias = Categoria.objects.all()
        if not categorias.exists():
            print("[NLP] No se encontraron categorías en la BD.")
            return []

        nuevos_patrones = []
        for cat in categorias:
            pattern = {"label": "CATEGORIA", "pattern": cat.nombre.lower(), "id": str(cat.id)}
            nuevos_patrones.append(pattern)
        
        ruler = nlp_pipe.get_pipe("entity_ruler")
        ruler.add_patterns(nuevos_patrones)
        print(f"[NLP] {len(nuevos_patrones)} categorías añadidas al NLP.")
        
    except Exception as e:
        print(f"[NLP ERROR] al cargar categorías: {e}")
        traceback.print_exc()

# Cargar modelo de spaCy
try:
    print("[NLP] Cargando 'es_core_news_sm'...")
    nlp = spacy.load("es_core_news_sm")
    print("[NLP] Modelo cargado.")
except IOError:
    try:
        import es_core_news_sm
        nlp = es_core_news_sm.load()
        print("[NLP] Modelo cargado (método alternativo).")
    except Exception:
        print("[NLP ERROR CRÍTICO] No se pudo cargar el modelo spaCy.")
        traceback.print_exc()
        nlp = None

# Configurar patrones solo para reportes
if nlp:
    if "entity_ruler" in nlp.pipe_names:
        nlp.remove_pipe("entity_ruler")

    ruler = nlp.add_pipe("entity_ruler", before="ner")
    patterns = [
        # Fechas relativas
        {"label": "FECHA_RELATIVA", "pattern": "hoy", "id": "HOY"},
        {"label": "FECHA_RELATIVA", "pattern": "ayer", "id": "AYER"},
        {"label": "FECHA_RELATIVA", "pattern": [{"LOWER": "última"}, {"LOWER": "semana"}], "id": "ULTIMA_SEMANA"},
        {"label": "FECHA_RELATIVA", "pattern": [{"LOWER": "último"}, {"LOWER": "mes"}], "id": "ULTIMO_MES"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"enero"}],"id":"ENERO"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"febrero"}],"id":"FEBRERO"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"marzo"}],"id":"MARZO"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"abril"}],"id":"ABRIL"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"mayo"}],"id":"MAYO"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"junio"}],"id":"JUNIO"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"julio"}],"id":"JULIO"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"agosto"}],"id":"AGOSTO"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"septiembre"}],"id":"SEPTIEMBRE"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"octubre"}],"id":"OCTUBRE"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"noviembre"}],"id":"NOVIEMBRE"},
        {"label":"FECHA_RELATIVA","pattern":[{"LOWER":"diciembre"}],"id":"DICIEMBRE"},

        # Formatos de reporte
        {"label": "FORMATO", "pattern": "pdf", "id": "PDF"},
        {"label": "FORMATO", "pattern": "en pdf", "id": "PDF"},
        {"label": "FORMATO", "pattern": "excel", "id": "EXCEL"},
        {"label": "FORMATO", "pattern": "en excel", "id": "EXCEL"},
        {"label": "FORMATO", "pattern": "xlsx", "id": "EXCEL"},
    ]
    ruler.add_patterns(patterns)
    
    # Matcher para intenciones de reportes
    matcher = Matcher(nlp.vocab)
    _cargar_categorias_dinamicas(nlp)
    
    # Patrones de reportes
    pattern_ventas = [{"LOWER": {"IN": ["reporte", "listado", "descargar"]}}, {"LOWER": "de", "OP": "?"}, {"LOWER": "ventas"}]
    pattern_clientes = [{"LOWER": {"IN": ["reporte", "listado", "descargar"]}}, {"LOWER": "de", "OP": "?"}, {"LOWER": "clientes"}]
    pattern_dash_clientes = [{"LOWER": "dashboard"}, {"LOWER": "de", "OP": "?"}, {"LOWER": "clientes"}]
    pattern_dash_ventas = [{"LOWER": "dashboard"}, {"LOWER": "de", "OP": "?"}, {"LOWER": "ventas"}]
    pattern_mas_vendido = [{"LOWER": "producto"}, {"LOWER": "más"}, {"LOWER": "vendido"}]
    pattern_mas_vendidos = [{"LOWER": "productos"}, {"LOWER": "más"}, {"LOWER": "vendidos"}]
    pattern_top_productos = [{"LOWER": "top"}, {"LOWER": "productos"}]

    matcher.add("REPORTE_VENTAS", [pattern_ventas]) 
    matcher.add("REPORTE_CLIENTES", [pattern_clientes])
    matcher.add("REPORTE_DASH_CLIENTES", [pattern_dash_clientes])
    matcher.add("REPORTE_DASH_VENTAS", [pattern_dash_ventas])
    matcher.add("REPORTE_MAS_VENDIDO", [pattern_mas_vendido, pattern_mas_vendidos, pattern_top_productos])
    
    print("[NLP] Patrones de reportes cargados.")
else:
    print("[NLP] ADVERTENCIA: NLP deshabilitado (modelo no cargado).")


def procesar_comando_voz(texto: str) -> dict:
    """Procesa comandos de voz SOLO para reportes"""
    if not nlp or not matcher:
        return {"error": "Servicio NLP no inicializado."}
        
    doc = nlp(texto.lower()) 
    params = {}
    entidades_encontradas = {} 
    formato_reporte = "PDF"

    fechas_encontradas = []
    
    # Extraer entidades
    for ent in doc.ents:
        if ent.label_ == "FECHA_RELATIVA" and 'fecha' not in entidades_encontradas:
            entidad_id = ent.ent_id_
            print(f"[NLP] Entidad fecha encontrada: {ent.text} (ID: {entidad_id})")
            params.update(_convertir_entidad_fecha(entidad_id))
            fechas_encontradas.append(entidad_id) 
            
        if ent.label_ == "CATEGORIA" and 'categoria' not in entidades_encontradas:
            entidad_id = ent.ent_id_
            print(f"[NLP] Entidad categoría encontrada: {ent.text} (ID: {entidad_id})")
            params['categoria'] = entidad_id
            entidades_encontradas['categoria'] = True
        
        if ent.label_ == "FORMATO":
            formato_reporte = ent.ent_id_ 
            entidades_encontradas['formato'] = True
            print(f"[NLP] Entidad formato encontrada: {formato_reporte}")
        
    # Procesar fechas 
    if len(fechas_encontradas) > 0:
        entidades_encontradas['fecha'] = True
        
        if len(fechas_encontradas) >= 2:
            mes_inicio_id = fechas_encontradas[0]
            mes_fin_id = fechas_encontradas[-1]
            
            rango_inicio = _convertir_entidad_fecha(mes_inicio_id)
            rango_fin = _convertir_entidad_fecha(mes_fin_id)
            
            if "fecha_inicio" in rango_inicio and "fecha_fin" in rango_fin:
                params["fecha_inicio"] = rango_inicio["fecha_inicio"]
                params["fecha_fin"] = rango_fin["fecha_fin"]
                print(f"[NLP] Rango de fechas detectado: {params['fecha_inicio']} a {params['fecha_fin']}")
        elif len(fechas_encontradas) == 1:
            params.update(_convertir_entidad_fecha(fechas_encontradas[0]))

    # Buscar intenciones
    matches = matcher(doc)
    intent_string = None
    
    if matches:
        matches.sort(key=lambda x: x[2] - x[1], reverse=True)
        match_id, start, end = matches[0]
        intent_string = nlp.vocab.strings[match_id]
        print(f"[NLP] Intención encontrada: {intent_string}")
        
    # Procesar solo intenciones de reportes
    if intent_string and intent_string.startswith("REPORTE_"):
        if intent_string == "REPORTE_VENTAS":
            if formato_reporte == "EXCEL":
                return {"accion": "descargar", "reporte_id": "ventas", "url": "/api/reportes/ventas/excel/", "fileName": "listado_ventas.xlsx", "params": params}
            else:
                return {"accion": "descargar", "reporte_id": "ventas", "url": "/api/reportes/ventas/pdf/", "fileName": "listado_ventas.pdf", "params": params}

        elif intent_string == "REPORTE_CLIENTES":
            if formato_reporte == "EXCEL":
                return {"accion": "descargar", "reporte_id": "clientes", "url": "/api/reportes/clientes/excel/", "fileName": "listado_clientes.xlsx", "params": params}
            else:
                return {"accion": "descargar", "reporte_id": "clientes", "url": "/api/reportes/clientes/pdf/", "fileName": "listado_clientes.pdf", "params": params}
        
        elif intent_string == "REPORTE_DASH_CLIENTES":
            return {"accion": "navegar", "reporte_id": "clientes", "url": "/dashboard/reportes/dash/clientes", "params": params}
        
        elif intent_string == "REPORTE_DASH_VENTAS":
            return {"accion": "navegar", "reporte_id": "ventas", "url": "/dashboard/reportes/dash/ventas", "params": params}
        
        elif intent_string == "REPORTE_MAS_VENDIDO":
            if formato_reporte == "EXCEL":
                return {"accion": "descargar", "reporte_id": "mas_vendidos", "url": "/api/reportes/mas_vendidos/excel/", "fileName": "reporte_mas_vendidos.xlsx", "params": params}
            else:
                return {"accion": "descargar", "reporte_id": "mas_vendidos", "url": "/api/reportes/mas_vendidos/pdf/", "fileName": "reporte_mas_vendidos.pdf", "params": params}
    
    return {"error": "Comando no reconocido. Intente 'reporte de ventas' o 'dashboard de clientes'."}