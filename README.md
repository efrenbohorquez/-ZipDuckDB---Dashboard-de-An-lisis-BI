# ZipDuckDB - Dashboard de Análisis BI

Proyecto para cargar datos desde archivos ZIP con JSONs y realizar análisis de inteligencia de negocios con **3 tecnologías diferentes**: SQLite, DuckDB y **Neo4j Graph Database**.

## 🚀 Tres Soluciones Disponibles

### 1️⃣ SQLite Optimizado ⭐ (Recomendado para análisis estándar)

**Ventajas:**
- Sin límites de memoria como DuckDB/WASM
- No requiere servidor
- Altamente optimizado con PRAGMA settings
- Perfecto para análisis locales de grandes volúmenes
- Carga rápida con transacciones batch
- **7 pestañas de análisis BI** con 35+ visualizaciones

**Uso:**
```bash
streamlit run main_sqlite.py
```
→ http://localhost:8503

---

### 2️⃣ Neo4j Graph Database 🕸️ (Recomendado para análisis de grafos)

**Ventajas:**
- Análisis de grafos nativos (Cypher queries)
- Detección de comunidades y patrones
- Análisis de centralidad y rutas
- Visualización de relaciones complejas
- **6 pestañas de análisis de grafos** especializados

**Requisitos:**
```bash
# Iniciar Neo4j en Docker
docker-compose -f docker-compose-neo4j.yml up -d

# Acceder a Neo4j Browser
http://localhost:7474
Usuario: neo4j
Password: password123
```

**Uso:**
```bash
streamlit run main_neo4j.py
```
→ http://localhost:8504

**Análisis Neo4j:**
- 🕸️ Vista del Grafo (nodos y relaciones)
- 🎯 Análisis de Centralidad (terminales/empresas importantes)
- 🛣️ Rutas y Flujos de Pasajeros
- 👥 Comunidades de Clientes (VIP, patrones)
- 🏢 Redes Empresariales (competencia)
- 📊 Métricas de Grafo (conectividad, triangles)

---

### 3️⃣ DuckDB Analítico (Legacy)

**Ventajas:**
- Muy rápido para queries analíticas
- Ideal para datasets medianos

**Limitación:**
- Problemas de memoria con archivos >20MB

**Uso:**
```bash
streamlit run main.py
```

## Características

### Análisis SQLite (35+ análisis BI)
- ✅ 7 pestañas de análisis completo
- ✅ Procesamiento optimizado de archivos JSON
- ✅ Almacenamiento en SQLite con índices automáticos
- ✅ Dashboard interactivo con Streamlit
- ✅ Análisis incluidos:
  1. **Resumen General**: 9 KPIs, distribución de tickets y vehículos
  2. **Análisis por Empresa**: Top 15, concentración de mercado, mapas de calor
  3. **Análisis de Destinos**: Top 20, matriz terminal-destino, rutas
  4. **Análisis Demográfico**: Sexo, edad, equipaje
  5. **Análisis Temporal**: Anticipación de compra, tendencias, estacionalidad, mapa día×hora
  6. **Rentabilidad**: Eficiencia operativa, ocupación, lealtad de clientes
  7. **Insights Avanzados**: Segmentación, correlaciones, detección de anomalías

### Análisis Neo4j (Grafos)
- ✅ 6 pestañas de análisis de grafos
- ✅ Modelo de datos como grafo nativo
- ✅ Queries Cypher optimizadas
- ✅ Análisis incluidos:
  1. **Vista del Grafo**: Estadísticas, distribución de nodos y relaciones
  2. **Centralidad**: Terminales/empresas/destinos más importantes
  3. **Rutas y Flujos**: Rutas más transitadas, cobertura de empresas
  4. **Comunidades**: Clientes VIP, patrones por edad, co-visitación
  5. **Redes Empresariales**: Competencia, diversidad de flota
  6. **Métricas de Grafo**: Diámetro, clustering, distribución de grados

- ✅ Visualizaciones con Plotly

## Requisitos

- Python 3.8+
- Archivo ZIP con estructura:
  ```
  ticketes_viajes.zip
  ├── Terminal_Barranquilla/
  │   ├── tiquete_000001.json
  │   ├── tiquete_000002.json
  │   └── ...
  ├── Terminal_Cali/
  ├── Terminal_Cartagena/
  └── ...
  ```

## Instalación

1. Crear entorno virtual:
```bash
python -m venv .venv
source .venv/bin/activate  # En Linux/Mac
# o
.venv\Scripts\activate  # En Windows
```

2. Instalar dependencias:
```bash
pip install -r requirements.txt
```

3. (Opcional) Iniciar Neo4j para análisis de grafos:
```bash
docker-compose -f docker-compose-neo4j.yml up -d
```

## Uso

### Dashboard SQLite (⭐ Recomendado)

1. Ejecutar la aplicación:
```bash
streamlit run main_sqlite.py
```

2. Abrir el navegador en: http://localhost:8503

3. Cargar el archivo ZIP desde el panel lateral

4. Explorar los análisis en las pestañas

### Comparativa de Versiones

| Versión | Base de Datos | Análisis | Ventajas | Limitaciones |
|---------|---------------|----------|----------|--------------|
| **main_sqlite.py** ⭐ | SQLite | 35+ BI estándar | Rápido, sin límites de memoria, 7 pestañas | No tiene análisis de grafos nativos |
| **main_neo4j.py** 🕸️ | Neo4j | 6 análisis de grafos | Relaciones, centralidad, comunidades, rutas óptimas | Requiere Docker |
| main.py | DuckDB | 12 BI básicos | Muy rápido para queries analíticas | Problemas de memoria >20MB |
| index.html | DuckDB-WASM | Básico en browser | 100% navegador, sin backend | Límite ~10MB, Out of Memory |

## Estructura del Proyecto

```
zipduckdb/
├── main_sqlite.py              # Dashboard SQLite (RECOMENDADO)
├── main_neo4j.py              # Dashboard Neo4j Graph DB (GRAFOS)
├── main.py                    # Dashboard DuckDB (legacy)
├── index.html                 # Dashboard WASM (solo archivos pequeños)
├── docker-compose-neo4j.yml   # Configuración Neo4j Docker
├── requirements.txt           # Dependencias Python
├── README.md                  # Documentación
├── ANALISIS_BI_MEJORADO.md   # Documentación detallada de mejoras
├── tickets.db                # Base de datos SQLite (generada)
└── .gitignore                # Archivos ignorados por Git
```

## Análisis Disponibles

### SQLite Dashboard (35+ análisis)

**Pestaña 1: Resumen General**
- Total de tickets, empresas, destinos, terminales
- Edad promedio, equipaje promedio, puesto promedio
- Terminal líder, empresa líder
- Distribución por tipo de ticket (gráfico dona)
- Top 10 vehículos

**Pestaña 2: Análisis por Empresa**
- Top 15 empresas por tickets vendidos
- Concentración de mercado (Top 3, 5, 10)
- Mapa de calor: Empresas × Vehículos
- Edad promedio de clientes por empresa
- Equipaje promedio por empresa

**Pestaña 3: Análisis de Destinos**
- Top 20 destinos más populares
- Matriz Terminal-Destino (flujo de pasajeros)
- Treemap de rutas frecuentes
- Destinos por tipo de vehículo

**Pestaña 4: Análisis Demográfico**
- Distribución por sexo y edad
- Rangos de edad: 0-17, 18-30, 31-45, 46-60, 60+
- Equipaje promedio por género

**Pestaña 5: Análisis Temporal**
- Análisis de anticipación de compra
- Tendencia mensual de ventas
- Mapa de calor: Día de semana × Hora
- Estacionalidad por trimestre
- Patrones horarios (0-23h)

**Pestaña 6: Rentabilidad y Eficiencia**
- Tasa de ocupación por vehículo
- Índice de eficiencia por terminal
- Análisis de lealtad de clientes (VIP, recurrentes)
- Distribución de equipaje

**Pestaña 7: Insights Avanzados**
- Segmentación por edad y equipaje
- Matriz de correlaciones
- Destinos por segmento demográfico
- Detección de anomalías (outliers)
- Insights automáticos y oportunidades

---

### Neo4j Dashboard (Análisis de Grafos)

**Pestaña 1: Vista del Grafo**
- Estadísticas generales (nodos, relaciones, densidad)
- Distribución de tipos de nodos
- Distribución de tipos de relaciones
- Nodos más conectados (Top 15)

**Pestaña 2: Análisis de Centralidad**
- Terminales con mayor centralidad de grado
- Empresas con mayor alcance (destinos)
- Destinos hub (mayor conectividad)

**Pestaña 3: Rutas y Flujos**
- Rutas más transitadas (Top 20)
- Empresas que conectan más terminales
- Análisis de cobertura geográfica

**Pestaña 4: Comunidades de Clientes**
- Clientes VIP (más viajes)
- Destinos preferidos por grupo de edad
- Destinos co-visitados (relaciones)

**Pestaña 5: Redes Empresariales**
- Empresas competidoras (destinos compartidos)
- Diversidad de flota por empresa
- Red de vehículos

**Pestaña 6: Métricas de Grafo**
- Diámetro del grafo
- Distribución de grados (conectividad)
- Análisis de triángulos (relaciones transitivas)
- Componentes conectados

## Tecnologías

### Backend
- **SQLite**: Base de datos ligera con optimizaciones WAL mode
- **Neo4j**: Base de datos de grafos para análisis de relaciones
- **Streamlit**: Framework web para Python
- **Pandas**: Manipulación de datos

### Visualización
- **Plotly**: Visualizaciones interactivas avanzadas
  - Gráficos de barras, líneas, scatter
  - Mapas de calor (heatmaps)
  - Treemaps
  - Gráficos combinados

### Análisis de Grafos (Neo4j)
- **Cypher**: Lenguaje de queries para grafos
- **Neo4j Python Driver**: Conexión Python-Neo4j
- Análisis de centralidad, comunidades, rutas óptimas

## Optimizaciones SQLite

```python
PRAGMA journal_mode=WAL        # Write-Ahead Logging para mejor concurrencia
PRAGMA synchronous=NORMAL      # Balance seguridad/velocidad
PRAGMA cache_size=10000        # Cache de 10MB
PRAGMA temp_store=MEMORY       # Temporales en RAM
PRAGMA mmap_size=30GB          # Memory-mapped I/O
```

## Rendimiento

- **Carga por lotes:** 1000 archivos JSON por batch
- **Inserciones masivas:** 5000 registros por transacción
- **Índices automáticos:** empresa, destino, fecha
- **Vista unificada cached:** Combina hasta 100 tablas

## Modelo de Datos

### Esquema Relacional (SQLite/DuckDB)

Cada tabla de terminal contiene:
```sql
terminal_nit TEXT
terminal_nombre TEXT
ticket_id INTEGER
ticket_tipo TEXT
fecha_venta TEXT
empresa TEXT
vehiculo TEXT
puesto INTEGER
fecha_salida TEXT
cuidad_destino TEXT
cliente_identifica INTEGER
cliente_edad INTEGER
cliente_sexo TEXT
cliente_equipaje INTEGER
```

### Modelo de Grafo (Neo4j)

```cypher
# Nodos
(Terminal {nit, nombre})
(Empresa {nombre})
(Destino {nombre})
(Cliente {identificacion, edad, sexo})
(Ticket {ticket_id, tipo, fecha_venta, fecha_salida, puesto, equipaje})
(Vehiculo {tipo})

# Relaciones
(Terminal)-[:VENDE]->(Ticket)
(Empresa)-[:OPERA]->(Ticket)
(Ticket)-[:DESTINO_A]->(Destino)
(Cliente)-[:COMPRA]->(Ticket)
(Ticket)-[:VIAJA_EN]->(Vehiculo)
(Terminal)-[:TIENE_RUTA]->(Destino)
(Empresa)-[:USA_VEHICULO]->(Vehiculo)
```

**Ventajas del modelo de grafo:**
- Queries de relaciones nativas (Cypher)
- Análisis de caminos más cortos
- Detección de comunidades
- Análisis de centralidad
- Patrones de co-ocurrencia

## Casos de Uso

### Análisis Operativo (SQLite)
- Monitoreo de eficiencia por terminal
- Análisis de capacidad utilizada
- Identificación de rutas rentables
- Optimización de horarios

### Análisis de Red (Neo4j)
- Rutas óptimas entre terminales
- Detección de hubs importantes
- Análisis de competencia entre empresas
- Patrones de viaje de clientes
- Recomendación de rutas

### Marketing y Estrategia
- Segmentación de clientes
- Destinos preferidos por edad
- Patrones de anticipación de compra
- Oportunidades de promociones
- Análisis de lealtad (clientes VIP)

---

## 📚 Documentación Adicional

- Ver [ANALISIS_BI_MEJORADO.md](ANALISIS_BI_MEJORADO.md) para detalles de las 35+ mejoras de BI
- Neo4j Browser: http://localhost:7474 (usuario: neo4j, password: password123)

---

## 🤝 Contribuciones

Las contribuciones son bienvenidas! Por favor:
1. Fork el repositorio
2. Crea una rama para tu feature (`git checkout -b feature/AmazingFeature`)
3. Commit tus cambios (`git commit -m 'Add some AmazingFeature'`)
4. Push a la rama (`git push origin feature/AmazingFeature`)
5. Abre un Pull Request

---

## 📧 Contacto

Efren Bohorquez - [@efrenbohorquez](https://github.com/efrenbohorquez)

Proyecto: [https://github.com/efrenbohorquez/-ZipDuckDB---Dashboard-de-An-lisis-BI](https://github.com/efrenbohorquez/-ZipDuckDB---Dashboard-de-An-lisis-BI)

---

## Licencia

MIT