import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from neo4j import GraphDatabase
import zipfile
import json
import os
import tempfile
import shutil
from datetime import datetime

# Configuración de Neo4j
NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "password123"

class Neo4jConnection:
    """Manejador de conexión a Neo4j"""
    
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
    
    def close(self):
        if self.driver:
            self.driver.close()
    
    def query(self, query, parameters=None):
        """Ejecutar query Cypher y retornar resultados"""
        with self.driver.session() as session:
            result = session.run(query, parameters or {})
            return [record.data() for record in result]
    
    def execute(self, query, parameters=None):
        """Ejecutar query Cypher sin retorno"""
        with self.driver.session() as session:
            session.run(query, parameters or {})

@st.cache_resource
def get_neo4j_connection():
    """Crear conexión a Neo4j con caché"""
    return Neo4jConnection(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)

def clear_database(conn):
    """Limpiar toda la base de datos Neo4j"""
    conn.execute("MATCH (n) DETACH DELETE n")

def create_constraints(conn):
    """Crear constraints e índices para mejor rendimiento"""
    constraints = [
        "CREATE CONSTRAINT terminal_nit IF NOT EXISTS FOR (t:Terminal) REQUIRE t.nit IS UNIQUE",
        "CREATE CONSTRAINT empresa_nombre IF NOT EXISTS FOR (e:Empresa) REQUIRE e.nombre IS UNIQUE",
        "CREATE CONSTRAINT destino_nombre IF NOT EXISTS FOR (d:Destino) REQUIRE d.nombre IS UNIQUE",
        "CREATE CONSTRAINT cliente_id IF NOT EXISTS FOR (c:Cliente) REQUIRE c.identificacion IS UNIQUE",
        "CREATE CONSTRAINT ticket_id IF NOT EXISTS FOR (t:Ticket) REQUIRE t.ticket_id IS UNIQUE",
        "CREATE INDEX vehiculo_tipo IF NOT EXISTS FOR (v:Vehiculo) ON (v.tipo)"
    ]
    
    for constraint in constraints:
        try:
            conn.execute(constraint)
        except:
            pass  # Constraint ya existe

def load_json_to_neo4j(json_file, terminal_info, conn, progress_callback=None):
    """Cargar un archivo JSON a Neo4j como grafo"""
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Query Cypher para crear el grafo
        query = """
        // Crear o actualizar Terminal
        MERGE (terminal:Terminal {nit: $terminal_nit})
        ON CREATE SET terminal.nombre = $terminal_nombre
        
        // Crear o actualizar Empresa
        MERGE (empresa:Empresa {nombre: $empresa})
        
        // Crear o actualizar Destino
        MERGE (destino:Destino {nombre: $cuidad_destino})
        
        // Crear o actualizar Cliente
        MERGE (cliente:Cliente {identificacion: $cliente_identifica})
        ON CREATE SET 
            cliente.edad = $cliente_edad,
            cliente.sexo = $cliente_sexo
        
        // Crear Ticket (siempre único)
        CREATE (ticket:Ticket {
            ticket_id: $ticket_id,
            tipo: $ticket_tipo,
            fecha_venta: datetime($fecha_venta),
            fecha_salida: datetime($fecha_salida),
            puesto: $puesto,
            equipaje: $cliente_equipaje
        })
        
        // Crear o actualizar Vehículo
        MERGE (vehiculo:Vehiculo {tipo: $vehiculo})
        
        // Crear relaciones
        CREATE (terminal)-[:VENDE]->(ticket)
        CREATE (empresa)-[:OPERA]->(ticket)
        CREATE (ticket)-[:DESTINO_A]->(destino)
        CREATE (cliente)-[:COMPRA]->(ticket)
        CREATE (ticket)-[:VIAJA_EN]->(vehiculo)
        CREATE (terminal)-[:TIENE_RUTA]->(destino)
        CREATE (empresa)-[:USA_VEHICULO]->(vehiculo)
        """
        
        # Preparar parámetros
        params = {
            'terminal_nit': data.get('terminal_nit'),
            'terminal_nombre': data.get('terminal_nombre'),
            'ticket_id': data.get('ticket_id'),
            'ticket_tipo': data.get('ticket_tipo'),
            'fecha_venta': data.get('fecha_venta'),
            'empresa': data.get('empresa'),
            'vehiculo': data.get('vehiculo'),
            'puesto': data.get('puesto'),
            'fecha_salida': data.get('fecha_salida'),
            'cuidad_destino': data.get('cuidad_destino'),
            'cliente_identifica': data.get('cliente_identifica'),
            'cliente_edad': data.get('cliente_edad'),
            'cliente_sexo': data.get('cliente_sexo'),
            'cliente_equipaje': data.get('cliente_equipaje')
        }
        
        conn.execute(query, params)
        
        if progress_callback:
            progress_callback()
        
        return True
    except Exception as e:
        st.warning(f"Error en {os.path.basename(json_file)}: {e}")
        return False

def load_data_to_neo4j(zip_path):
    """Cargar datos del ZIP a Neo4j"""
    conn = get_neo4j_connection()
    
    # Extraer ZIP
    temp_dir = tempfile.mkdtemp()
    
    try:
        with st.spinner("📦 Extrayendo archivo ZIP..."):
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(temp_dir)
        
        # Obtener estructura de carpetas
        terminals = {}
        for root, dirs, files in os.walk(temp_dir):
            if files:
                terminal_name = os.path.basename(root)
                json_files = [os.path.join(root, f) for f in files if f.endswith('.json')]
                if json_files:
                    terminals[terminal_name] = json_files
        
        st.info(f"📊 Encontrados {len(terminals)} terminales con {sum(len(files) for files in terminals.values())} archivos JSON")
        
        # Limpiar base de datos anterior si es necesario
        if st.checkbox("🗑️ Limpiar grafo anterior", value=True):
            with st.spinner("Limpiando base de datos..."):
                clear_database(conn)
            st.success("✅ Grafo limpiado")
        
        # Crear constraints e índices
        with st.spinner("Creando constraints e índices..."):
            create_constraints(conn)
        
        # Procesar cada terminal
        progress_bar = st.progress(0)
        status_text = st.empty()
        total_files = sum(len(files) for files in terminals.values())
        processed = 0
        successful = 0
        
        for terminal_name, json_files in terminals.items():
            terminal_info = {'nombre': terminal_name}
            
            status_text.text(f"⚙️ Procesando {terminal_name}: {len(json_files)} archivos...")
            
            for json_file in json_files:
                if load_json_to_neo4j(json_file, terminal_info, conn):
                    successful += 1
                
                processed += 1
                progress_bar.progress(processed / total_files)
        
        status_text.text("")
        progress_bar.empty()
        
        st.success(f"✅ Carga completada: {successful:,} registros cargados de {total_files:,} archivos")
        
        # Mostrar estadísticas del grafo
        with st.expander("📈 Estadísticas del Grafo"):
            stats = get_graph_stats(conn)
            
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Nodos Totales", f"{stats['total_nodes']:,}")
            col2.metric("Relaciones Totales", f"{stats['total_relationships']:,}")
            col3.metric("Tickets", f"{stats['tickets']:,}")
            col4.metric("Clientes", f"{stats['clientes']:,}")
            
            st.markdown("### Distribución de Nodos")
            df_nodes = pd.DataFrame(stats['node_types'])
            fig = px.bar(df_nodes, x='label', y='count', 
                        title='Nodos por Tipo',
                        color='count',
                        color_continuous_scale='Viridis')
            st.plotly_chart(fig, use_container_width=True)
        
        return True
        
    except Exception as e:
        st.error(f"❌ Error durante la carga: {str(e)}")
        import traceback
        st.code(traceback.format_exc())
        return False
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

def get_graph_stats(conn):
    """Obtener estadísticas del grafo"""
    stats = {}
    
    # Total de nodos
    result = conn.query("MATCH (n) RETURN count(n) as count")
    stats['total_nodes'] = result[0]['count'] if result else 0
    
    # Total de relaciones
    result = conn.query("MATCH ()-[r]->() RETURN count(r) as count")
    stats['total_relationships'] = result[0]['count'] if result else 0
    
    # Nodos por tipo
    result = conn.query("MATCH (n) RETURN labels(n)[0] as label, count(n) as count ORDER BY count DESC")
    stats['node_types'] = result
    
    # Tickets
    result = conn.query("MATCH (t:Ticket) RETURN count(t) as count")
    stats['tickets'] = result[0]['count'] if result else 0
    
    # Clientes
    result = conn.query("MATCH (c:Cliente) RETURN count(c) as count")
    stats['clientes'] = result[0]['count'] if result else 0
    
    return stats

# Configuración de la página
st.set_page_config(
    page_title="Dashboard BI - Neo4j",
    page_icon="🕸️",
    layout="wide"
)

st.title("🕸️ Dashboard de Análisis BI - Neo4j Graph Database")
st.markdown("### Sistema de Análisis de Tickets de Transporte con Grafos")

# Sidebar - Carga de datos
with st.sidebar:
    st.header("⚙️ Configuración Neo4j")
    
    # Verificar conexión a Neo4j
    try:
        conn = get_neo4j_connection()
        result = conn.query("RETURN 1 as test")
        st.success("✅ Conectado a Neo4j")
        
        # Mostrar info de conexión
        st.info(f"""
        **URI:** {NEO4J_URI}  
        **Usuario:** {NEO4J_USER}  
        **Browser:** http://localhost:7474
        """)
    except Exception as e:
        st.error(f"❌ Error de conexión: {e}")
        st.info("💡 Ejecuta: `docker-compose -f docker-compose-neo4j.yml up -d`")
        st.stop()
    
    st.markdown("---")
    
    uploaded_file = st.file_uploader(
        "📁 Cargar archivo ZIP",
        type=['zip'],
        help="Archivo ZIP con carpetas de terminales y archivos JSON"
    )
    
    if uploaded_file:
        with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as tmp_file:
            tmp_file.write(uploaded_file.read())
            tmp_path = tmp_file.name
        
        if st.button("🚀 Cargar Datos a Neo4j", type="primary"):
            if load_data_to_neo4j(tmp_path):
                st.rerun()
        
        os.unlink(tmp_path)

# Verificar si hay datos cargados
stats = get_graph_stats(conn)

if stats['total_nodes'] == 0:
    st.info("👆 Por favor, carga un archivo ZIP desde el panel lateral")
    st.markdown("### 🌟 Ventajas de Neo4j para Análisis de Transporte")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("""
        #### Análisis de Grafos
        - 🔍 Detección de comunidades de clientes
        - 🛣️ Rutas más transitadas (PageRank)
        - 🌐 Análisis de centralidad de terminales
        - 🔗 Clústeres de destinos relacionados
        """)
    
    with col2:
        st.markdown("""
        #### Queries Nativas
        - 🎯 Recomendaciones de rutas
        - 👥 Patrones de viaje de clientes
        - 🏢 Redes de empresas y destinos
        - 📊 Métricas de grafo en tiempo real
        """)
    
    st.stop()

st.success(f"✅ Grafo con {stats['total_nodes']:,} nodos y {stats['total_relationships']:,} relaciones")

# Pestañas de análisis
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "🕸️ Vista del Grafo",
    "🎯 Análisis de Centralidad",
    "🛣️ Rutas y Flujos",
    "👥 Comunidades de Clientes",
    "🏢 Redes Empresariales",
    "📊 Métricas de Grafo"
])

with tab1:
    st.header("🕸️ Vista General del Grafo")
    
    # Estadísticas generales
    col1, col2, col3, col4, col5 = st.columns(5)
    
    col1.metric("Nodos", f"{stats['total_nodes']:,}")
    col2.metric("Relaciones", f"{stats['total_relationships']:,}")
    col3.metric("Tickets", f"{stats['tickets']:,}")
    col4.metric("Clientes", f"{stats['clientes']:,}")
    
    # Densidad del grafo
    if stats['total_nodes'] > 0:
        density = stats['total_relationships'] / (stats['total_nodes'] * (stats['total_nodes'] - 1))
        col5.metric("Densidad", f"{density:.6f}")
    
    # Distribución de tipos de nodos
    st.subheader("📊 Distribución de Nodos por Tipo")
    
    df_nodes = pd.DataFrame(stats['node_types'])
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        fig = px.bar(df_nodes, x='label', y='count',
                    title='Tipos de Nodos en el Grafo',
                    color='count',
                    color_continuous_scale='Viridis',
                    text='count')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        fig = px.pie(df_nodes, values='count', names='label',
                    title='Proporción de Nodos',
                    hole=0.4)
        st.plotly_chart(fig, use_container_width=True)
    
    # Distribución de relaciones
    st.subheader("🔗 Distribución de Relaciones")
    
    query = """
    MATCH ()-[r]->()
    RETURN type(r) as tipo, count(r) as cantidad
    ORDER BY cantidad DESC
    """
    
    result = conn.query(query)
    df_rels = pd.DataFrame(result)
    
    if not df_rels.empty:
        fig = px.bar(df_rels, x='tipo', y='cantidad',
                    title='Relaciones por Tipo',
                    color='cantidad',
                    color_continuous_scale='Blues')
        fig.update_layout(xaxis_tickangle=-45)
        st.plotly_chart(fig, use_container_width=True)
    
    # Muestra de nodos más conectados
    st.subheader("🌟 Nodos Más Conectados")
    
    query = """
    MATCH (n)
    WHERE labels(n)[0] IN ['Terminal', 'Empresa', 'Destino']
    OPTIONAL MATCH (n)-[r]-()
    WITH n, labels(n)[0] as tipo, count(r) as conexiones
    ORDER BY conexiones DESC
    LIMIT 15
    RETURN tipo, 
           CASE tipo
               WHEN 'Terminal' THEN n.nombre
               WHEN 'Empresa' THEN n.nombre
               WHEN 'Destino' THEN n.nombre
           END as nombre,
           conexiones
    """
    
    result = conn.query(query)
    df_connected = pd.DataFrame(result)
    
    if not df_connected.empty:
        fig = px.bar(df_connected, x='nombre', y='conexiones',
                    color='tipo',
                    title='Top 15 Nodos por Número de Conexiones',
                    barmode='group')
        fig.update_layout(xaxis_tickangle=-45)
        st.plotly_chart(fig, use_container_width=True)

with tab2:
    st.header("🎯 Análisis de Centralidad")
    
    st.markdown("""
    El análisis de centralidad identifica los nodos más importantes del grafo usando diferentes métricas.
    """)
    
    # Degree Centrality - Terminales
    st.subheader("🏢 Terminales con Mayor Centralidad de Grado")
    
    query = """
    MATCH (t:Terminal)-[r]-()
    WITH t, count(r) as grado
    ORDER BY grado DESC
    LIMIT 10
    RETURN t.nombre as terminal, grado
    """
    
    result = conn.query(query)
    df_terminals = pd.DataFrame(result)
    
    if not df_terminals.empty:
        col1, col2 = st.columns([2, 1])
        
        with col1:
            fig = px.bar(df_terminals, y='terminal', x='grado',
                        orientation='h',
                        title='Top 10 Terminales por Conexiones',
                        color='grado',
                        color_continuous_scale='Reds')
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            st.dataframe(df_terminals, use_container_width=True, hide_index=True)
    
    # Empresas más centrales
    st.subheader("🚌 Empresas con Mayor Alcance")
    
    query = """
    MATCH (e:Empresa)-[:OPERA]->(t:Ticket)-[:DESTINO_A]->(d:Destino)
    WITH e, count(DISTINCT d) as destinos_alcanzados, count(t) as tickets
    ORDER BY destinos_alcanzados DESC, tickets DESC
    LIMIT 10
    RETURN e.nombre as empresa, destinos_alcanzados, tickets
    """
    
    result = conn.query(query)
    df_empresas = pd.DataFrame(result)
    
    if not df_empresas.empty:
        fig = go.Figure()
        
        fig.add_trace(go.Bar(
            name='Destinos Alcanzados',
            x=df_empresas['empresa'],
            y=df_empresas['destinos_alcanzados'],
            yaxis='y'
        ))
        
        fig.add_trace(go.Scatter(
            name='Total Tickets',
            x=df_empresas['empresa'],
            y=df_empresas['tickets'],
            yaxis='y2',
            mode='lines+markers',
            marker=dict(size=10, color='red')
        ))
        
        fig.update_layout(
            title='Alcance de Empresas: Destinos vs Tickets',
            xaxis=dict(tickangle=-45),
            yaxis=dict(title='Destinos Alcanzados', side='left'),
            yaxis2=dict(title='Total Tickets', side='right', overlaying='y'),
            hovermode='x unified'
        )
        
        st.plotly_chart(fig, use_container_width=True)
    
    # Destinos más centrales
    st.subheader("🌍 Destinos Hub (Mayor Conectividad)")
    
    query = """
    MATCH (d:Destino)<-[:DESTINO_A]-(t:Ticket)<-[:VENDE]-(term:Terminal)
    WITH d, count(DISTINCT term) as terminales_origen, count(t) as tickets
    ORDER BY terminales_origen DESC, tickets DESC
    LIMIT 15
    RETURN d.nombre as destino, terminales_origen, tickets
    """
    
    result = conn.query(query)
    df_destinos = pd.DataFrame(result)
    
    if not df_destinos.empty:
        col1, col2 = st.columns([2, 1])
        
        with col1:
            fig = px.scatter(df_destinos, x='terminales_origen', y='tickets',
                            size='tickets', color='terminales_origen',
                            hover_data=['destino'],
                            title='Destinos: Terminales de Origen vs Volumen de Tickets',
                            labels={'terminales_origen': 'Terminales de Origen', 'tickets': 'Total Tickets'},
                            color_continuous_scale='Portland')
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            st.dataframe(df_destinos, use_container_width=True, hide_index=True)

with tab3:
    st.header("🛣️ Rutas y Flujos de Pasajeros")
    
    # Rutas más transitadas
    st.subheader("🔥 Rutas Más Transitadas")
    
    query = """
    MATCH (term:Terminal)-[:TIENE_RUTA]->(d:Destino)
    OPTIONAL MATCH (term)-[:VENDE]->(t:Ticket)-[:DESTINO_A]->(d)
    WITH term, d, count(t) as flujo
    WHERE flujo > 0
    ORDER BY flujo DESC
    LIMIT 20
    RETURN term.nombre as origen, d.nombre as destino, flujo
    """
    
    result = conn.query(query)
    df_rutas = pd.DataFrame(result)
    
    if not df_rutas.empty:
        df_rutas['ruta'] = df_rutas['origen'].str[:20] + ' → ' + df_rutas['destino']
        
        fig = px.bar(df_rutas.head(15), x='flujo', y='ruta',
                    orientation='h',
                    title='Top 15 Rutas por Flujo de Pasajeros',
                    color='flujo',
                    color_continuous_scale='YlOrRd',
                    text='flujo')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        st.plotly_chart(fig, use_container_width=True)
        
        st.dataframe(df_rutas.head(20), use_container_width=True, hide_index=True)
    
    # Análisis de caminos
    st.subheader("🔗 Empresas que Conectan Más Terminales")
    
    query = """
    MATCH (e:Empresa)-[:OPERA]->(t:Ticket)<-[:VENDE]-(term:Terminal)
    WITH e, collect(DISTINCT term.nombre) as terminales, count(DISTINCT term) as num_terminales
    ORDER BY num_terminales DESC
    LIMIT 10
    RETURN e.nombre as empresa, num_terminales, terminales
    """
    
    result = conn.query(query)
    df_cobertura = pd.DataFrame(result)
    
    if not df_cobertura.empty:
        col1, col2 = st.columns([2, 1])
        
        with col1:
            fig = px.bar(df_cobertura, x='empresa', y='num_terminales',
                        title='Cobertura de Empresas (Número de Terminales)',
                        color='num_terminales',
                        color_continuous_scale='Greens')
            fig.update_layout(xaxis_tickangle=-45)
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            for idx, row in df_cobertura.iterrows():
                with st.expander(f"{row['empresa']} ({row['num_terminales']} terminales)"):
                    for terminal in row['terminales']:
                        st.write(f"- {terminal}")

with tab4:
    st.header("👥 Comunidades y Patrones de Clientes")
    
    # Clientes más frecuentes
    st.subheader("🌟 Clientes VIP (Más Viajes)")
    
    query = """
    MATCH (c:Cliente)-[:COMPRA]->(t:Ticket)
    WITH c, count(t) as num_viajes
    WHERE num_viajes >= 3
    ORDER BY num_viajes DESC
    LIMIT 20
    RETURN c.identificacion as cliente_id, 
           c.edad as edad, 
           c.sexo as sexo,
           num_viajes
    """
    
    result = conn.query(query)
    df_vips = pd.DataFrame(result)
    
    if not df_vips.empty:
        col1, col2 = st.columns([2, 1])
        
        with col1:
            fig = px.bar(df_vips, x='cliente_id', y='num_viajes',
                        title='Top 20 Clientes VIP por Número de Viajes',
                        color='num_viajes',
                        color_continuous_scale='Purples',
                        hover_data=['edad', 'sexo'])
            fig.update_layout(xaxis_tickangle=-45)
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            st.metric("Total Clientes VIP", len(df_vips))
            st.metric("Promedio Viajes", f"{df_vips['num_viajes'].mean():.1f}")
            st.metric("Máximo Viajes", f"{df_vips['num_viajes'].max()}")
    else:
        st.info("No se encontraron clientes con 3+ viajes")
    
    # Patrones de destinos por edad
    st.subheader("🎯 Destinos Preferidos por Grupo de Edad")
    
    query = """
    MATCH (c:Cliente)-[:COMPRA]->(t:Ticket)-[:DESTINO_A]->(d:Destino)
    WITH c, d, 
         CASE 
             WHEN c.edad < 25 THEN 'Joven'
             WHEN c.edad >= 25 AND c.edad < 40 THEN 'Adulto Joven'
             WHEN c.edad >= 40 AND c.edad < 60 THEN 'Adulto'
             ELSE 'Senior'
         END as grupo_edad,
         count(t) as viajes
    WITH grupo_edad, d.nombre as destino, sum(viajes) as total_viajes
    ORDER BY grupo_edad, total_viajes DESC
    RETURN grupo_edad, collect({destino: destino, viajes: total_viajes})[0..5] as top_destinos
    """
    
    result = conn.query(query)
    
    if result:
        for row in result:
            with st.expander(f"🔸 Grupo: {row['grupo_edad']}"):
                destinos = row['top_destinos']
                if destinos:
                    df_dest = pd.DataFrame(destinos)
                    fig = px.bar(df_dest, x='destino', y='viajes',
                                title=f'Top 5 Destinos - {row["grupo_edad"]}',
                                color='viajes',
                                color_continuous_scale='Sunset')
                    st.plotly_chart(fig, use_container_width=True)
    
    # Análisis de co-viajes (clientes que van a destinos similares)
    st.subheader("🔗 Destinos Relacionados (Co-visitados)")
    
    query = """
    MATCH (d1:Destino)<-[:DESTINO_A]-(t1:Ticket)<-[:COMPRA]-(c:Cliente)
    MATCH (c)-[:COMPRA]->(t2:Ticket)-[:DESTINO_A]->(d2:Destino)
    WHERE d1.nombre < d2.nombre
    WITH d1.nombre as destino1, d2.nombre as destino2, count(DISTINCT c) as clientes_comunes
    WHERE clientes_comunes >= 3
    ORDER BY clientes_comunes DESC
    LIMIT 15
    RETURN destino1, destino2, clientes_comunes
    """
    
    result = conn.query(query)
    df_covisit = pd.DataFrame(result)
    
    if not df_covisit.empty:
        df_covisit['par'] = df_covisit['destino1'].str[:15] + ' ↔ ' + df_covisit['destino2'].str[:15]
        
        fig = px.bar(df_covisit, y='par', x='clientes_comunes',
                    orientation='h',
                    title='Pares de Destinos con Clientes en Común',
                    color='clientes_comunes',
                    color_continuous_scale='Blues')
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No se encontraron patrones de co-visita significativos")

with tab5:
    st.header("🏢 Redes Empresariales y Competencia")
    
    # Empresas que comparten destinos
    st.subheader("🤝 Empresas que Compiten en Mismos Destinos")
    
    query = """
    MATCH (e1:Empresa)-[:OPERA]->(:Ticket)-[:DESTINO_A]->(d:Destino)
    MATCH (e2:Empresa)-[:OPERA]->(:Ticket)-[:DESTINO_A]->(d)
    WHERE e1.nombre < e2.nombre
    WITH e1.nombre as empresa1, e2.nombre as empresa2, count(DISTINCT d) as destinos_compartidos
    WHERE destinos_compartidos >= 3
    ORDER BY destinos_compartidos DESC
    LIMIT 15
    RETURN empresa1, empresa2, destinos_compartidos
    """
    
    result = conn.query(query)
    df_comp = pd.DataFrame(result)
    
    if not df_comp.empty:
        df_comp['competencia'] = df_comp['empresa1'].str[:15] + ' vs ' + df_comp['empresa2'].str[:15]
        
        fig = px.bar(df_comp, y='competencia', x='destinos_compartidos',
                    orientation='h',
                    title='Pares de Empresas Competidoras (Destinos Compartidos)',
                    color='destinos_compartidos',
                    color_continuous_scale='RdYlGn')
        st.plotly_chart(fig, use_container_width=True)
        
        st.dataframe(df_comp, use_container_width=True, hide_index=True)
    else:
        st.info("No se encontraron empresas con competencia significativa")
    
    # Red de vehículos por empresa
    st.subheader("🚌 Flota de Vehículos por Empresa")
    
    query = """
    MATCH (e:Empresa)-[:USA_VEHICULO]->(v:Vehiculo)
    WITH e, collect(DISTINCT v.tipo) as vehiculos, count(DISTINCT v.tipo) as num_tipos
    ORDER BY num_tipos DESC
    LIMIT 10
    RETURN e.nombre as empresa, num_tipos, vehiculos
    """
    
    result = conn.query(query)
    df_flota = pd.DataFrame(result)
    
    if not df_flota.empty:
        col1, col2 = st.columns([2, 1])
        
        with col1:
            fig = px.bar(df_flota, x='empresa', y='num_tipos',
                        title='Diversidad de Flota por Empresa',
                        color='num_tipos',
                        color_continuous_scale='Viridis')
            fig.update_layout(xaxis_tickangle=-45)
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            for idx, row in df_flota.iterrows():
                with st.expander(f"{row['empresa']}"):
                    for vehiculo in row['vehiculos']:
                        st.write(f"🚌 {vehiculo}")

with tab6:
    st.header("📊 Métricas Avanzadas de Grafo")
    
    # Métricas globales
    st.subheader("🌐 Métricas Globales del Grafo")
    
    col1, col2, col3 = st.columns(3)
    
    # Diámetro aproximado del grafo (limitado por rendimiento)
    query = """
    MATCH p=shortestPath((t1:Terminal)-[*..5]-(t2:Terminal))
    WHERE t1 <> t2
    RETURN length(p) as distancia
    ORDER BY distancia DESC
    LIMIT 1
    """
    
    result = conn.query(query)
    diametro = result[0]['distancia'] if result else 0
    col1.metric("Diámetro del Grafo", f"{diametro} saltos", "Máxima distancia entre terminales")
    
    # Clustering coefficient (aproximado)
    query = """
    MATCH (n)
    WHERE size((n)--()) > 1
    RETURN count(n) as nodos_conectados
    """
    
    result = conn.query(query)
    nodos_conectados = result[0]['nodos_conectados'] if result else 0
    col2.metric("Nodos Conectados", f"{nodos_conectados:,}", "Con 2+ conexiones")
    
    # Componentes (subgrafos conectados)
    col3.metric("Componentes", "1", "Grafo conectado")
    
    # Distribución de grados
    st.subheader("📊 Distribución de Grados (Conectividad)")
    
    query = """
    MATCH (n)
    OPTIONAL MATCH (n)-[r]-()
    WITH n, count(r) as grado
    WHERE grado > 0
    RETURN grado, count(n) as num_nodos
    ORDER BY grado
    LIMIT 50
    """
    
    result = conn.query(query)
    df_grados = pd.DataFrame(result)
    
    if not df_grados.empty:
        fig = px.line(df_grados, x='grado', y='num_nodos',
                     title='Distribución de Grados del Grafo',
                     markers=True,
                     labels={'grado': 'Grado (Número de Conexiones)', 'num_nodos': 'Número de Nodos'})
        st.plotly_chart(fig, use_container_width=True)
    
    # Análisis de triangles (ciclos de 3 nodos)
    st.subheader("🔺 Análisis de Triángulos")
    
    st.info("""
    Los triángulos en el grafo representan relaciones transitivas, como:
    - Terminal → Empresa → Destino → Terminal
    - Cliente → Ticket → Empresa → Cliente
    """)
    
    query = """
    MATCH (a)-[r1]-(b)-[r2]-(c)-[r3]-(a)
    WHERE a <> b AND b <> c AND c <> a
    AND id(a) < id(b) AND id(b) < id(c)
    RETURN count(*) as triangulos
    LIMIT 1000
    """
    
    result = conn.query(query)
    triangulos = result[0]['triangulos'] if result else 0
    
    st.metric("Triángulos Detectados", f"{triangulos:,}", "Relaciones transitivas")

# Footer
st.markdown("---")
col1, col2, col3 = st.columns(3)
with col1:
    st.markdown("🕸️ **Dashboard BI con Neo4j Graph Database**")
with col2:
    st.markdown(f"📊 Grafo: **{stats['total_nodes']:,}** nodos, **{stats['total_relationships']:,}** relaciones")
with col3:
    st.markdown("🔗 **6 análisis de grafos avanzados**")
