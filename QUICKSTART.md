# 🚀 Guía Rápida de Inicio

## ✅ Proyecto Implementado con Éxito

El proyecto ahora cuenta con **3 dashboards completos**:

1. **SQLite Dashboard** ⭐ - 35+ análisis BI
2. **Neo4j Dashboard** 🕸️ - 20+ análisis de grafos (NUEVO)
3. **DuckDB Dashboard** - 12 análisis legacy

---

## 📋 Inicio Rápido

### Opción 1: Dashboard SQLite (Recomendado)

```bash
cd /home/efren/zipduckdb
source .venv/bin/activate
streamlit run main_sqlite.py
```

→ **http://localhost:8503**

**Características:**
- ✅ 7 pestañas de análisis
- ✅ 35+ visualizaciones
- ✅ Sin dependencias externas
- ✅ Rápido y eficiente

---

### Opción 2: Dashboard Neo4j (Análisis de Grafos)

**Paso 1: Iniciar Neo4j**

```bash
cd /home/efren/zipduckdb
docker-compose -f docker-compose-neo4j.yml up -d
```

**Paso 2: Verificar Neo4j**

```bash
docker ps | grep neo4j
```

Debería mostrar: `zipduckdb_neo4j`

**Paso 3: Acceder a Neo4j Browser**

→ **http://localhost:7474**

```
Usuario: neo4j
Password: password123
```

**Paso 4: Ejecutar Dashboard**

```bash
source .venv/bin/activate
streamlit run main_neo4j.py
```

→ **http://localhost:8504**

**Características:**
- ✅ 6 pestañas de análisis de grafos
- ✅ Queries Cypher nativas
- ✅ Análisis de centralidad
- ✅ Detección de comunidades
- ✅ Rutas óptimas

---

### Opción 3: Dashboard DuckDB (Legacy)

```bash
streamlit run main.py
```

→ **http://localhost:8501**

---

## 📊 Cargar Datos

### En todos los dashboards:

1. **Panel lateral** → Click en "Browse files"
2. **Seleccionar** tu archivo ZIP con JSONs
3. **Click** en botón de carga (varía por dashboard)
4. **Esperar** la carga (barra de progreso)
5. **Explorar** las pestañas de análisis

---

## 🕸️ Comandos Neo4j Útiles

### Gestión del Contenedor

```bash
# Iniciar Neo4j
docker-compose -f docker-compose-neo4j.yml up -d

# Detener Neo4j
docker-compose -f docker-compose-neo4j.yml down

# Ver logs
docker logs zipduckdb_neo4j

# Reiniciar
docker restart zipduckdb_neo4j
```

### Queries Cypher de Ejemplo

Ejecutar en Neo4j Browser (http://localhost:7474):

```cypher
// Ver todos los tipos de nodos
MATCH (n)
RETURN labels(n)[0] as tipo, count(n) as cantidad
ORDER BY cantidad DESC

// Top 10 terminales por tickets
MATCH (t:Terminal)-[:VENDE]->(ticket:Ticket)
RETURN t.nombre, count(ticket) as tickets
ORDER BY tickets DESC
LIMIT 10

// Ruta más corta entre dos terminales
MATCH (t1:Terminal {nombre: 'TERMINAL DE TRANSPORTE DE BARRANQUILLA'})
MATCH (t2:Terminal {nombre: 'TERMINAL DE TRANSPORTE DE MEDELLIN'})
MATCH p=shortestPath((t1)-[*]-(t2))
RETURN p

// Empresas que compiten en los mismos destinos
MATCH (e1:Empresa)-[:OPERA]->(:Ticket)-[:DESTINO_A]->(d:Destino)
MATCH (e2:Empresa)-[:OPERA]->(:Ticket)-[:DESTINO_A]->(d)
WHERE e1.nombre < e2.nombre
RETURN e1.nombre, e2.nombre, count(DISTINCT d) as destinos_compartidos
ORDER BY destinos_compartidos DESC
LIMIT 10
```

---

## 🔧 Solución de Problemas

### Neo4j no inicia

```bash
# Verificar que Docker está corriendo
docker --version

# Ver logs de error
docker logs zipduckdb_neo4j

# Limpiar y reiniciar
docker-compose -f docker-compose-neo4j.yml down -v
docker-compose -f docker-compose-neo4j.yml up -d
```

### Error de conexión en Streamlit

```bash
# Verificar que Neo4j está corriendo
docker ps | grep neo4j

# Verificar puerto
curl http://localhost:7474

# Reinstalar drivers Python
pip install --upgrade neo4j py2neo
```

### Dashboard SQLite lento

```bash
# Limpiar base de datos anterior
rm tickets.db tickets.db-wal tickets.db-shm

# Volver a cargar datos
```

---

## 📚 Recursos

### Documentación del Proyecto

- **README.md** - Documentación completa
- **ANALISIS_BI_MEJORADO.md** - Detalles de las 35+ mejoras BI
- **IMPLEMENTACION_NEO4J.md** - Guía completa de Neo4j

### Enlaces Externos

- **Neo4j Docs**: https://neo4j.com/docs/
- **Cypher Manual**: https://neo4j.com/docs/cypher-manual/
- **Streamlit Docs**: https://docs.streamlit.io/
- **Plotly Docs**: https://plotly.com/python/

### Repositorio GitHub

https://github.com/efrenbohorquez/-ZipDuckDB---Dashboard-de-An-lisis-BI

---

## 🎯 Comparativa Rápida

| Feature | SQLite | Neo4j | DuckDB |
|---------|--------|-------|--------|
| **Análisis BI** | 35+ | 20+ | 12 |
| **Pestañas** | 7 | 6 | 5 |
| **Grafos Nativos** | ❌ | ✅ | ❌ |
| **Requiere Docker** | ❌ | ✅ | ❌ |
| **Velocidad Carga** | ⚡⚡⚡ | ⚡⚡ | ⚡⚡⚡ |
| **Memoria** | Baja | Media | Alta* |
| **Ideal Para** | BI estándar | Redes/Grafos | Analítica |

*Problemas con archivos >20MB

---

## ✨ Características Destacadas por Dashboard

### SQLite Dashboard
- 📊 **Rentabilidad**: Eficiencia operativa, ocupación
- 👥 **Segmentación**: Análisis demográfico avanzado
- 📅 **Temporal**: Anticipación de compra, estacionalidad
- 🔍 **Insights**: Detección automática de anomalías

### Neo4j Dashboard
- 🎯 **Centralidad**: Identificar hubs importantes
- 🛣️ **Rutas**: Análisis de flujos de pasajeros
- 👥 **Comunidades**: Clientes VIP, patrones de viaje
- 🏢 **Competencia**: Empresas que comparten destinos

---

## 📧 Soporte

Para preguntas o problemas:
- **GitHub Issues**: https://github.com/efrenbohorquez/-ZipDuckDB---Dashboard-de-An-lisis-BI/issues
- **Email**: efrenbohorquez@example.com

---

¡Listo para analizar datos de transporte con tecnología de grafos! 🚀🕸️
