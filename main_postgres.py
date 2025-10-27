import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from sqlalchemy import create_engine, text
import zipfile
import json
import os
from io import StringIO
from concurrent.futures import ProcessPoolExecutor
import tempfile
import shutil

# Configuración de PostgreSQL
DB_CONFIG = {
    'host': 'localhost',
    'port': 5432,
    'database': 'tickets_db',
    'user': 'tickets_user',
    'password': 'tickets_pass'
}

# Crear conexión a PostgreSQL
@st.cache_resource
def get_db_engine():
    """Crear engine de SQLAlchemy para PostgreSQL"""
    connection_string = f"postgresql://{DB_CONFIG['user']}:{DB_CONFIG['password']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}"
    return create_engine(connection_string, pool_size=10, max_overflow=20)

def create_table_if_not_exists(engine, table_name):
    """Crear tabla si no existe en PostgreSQL"""
    create_table_sql = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        terminal_nit VARCHAR(50),
        terminal_nombre VARCHAR(200),
        ticket_id BIGINT,
        ticket_tipo VARCHAR(50),
        fecha_venta TIMESTAMP,
        empresa VARCHAR(100),
        vehiculo VARCHAR(50),
        puesto INTEGER,
        fecha_salida TIMESTAMP,
        cuidad_destino VARCHAR(100),
        cliente_identifica BIGINT,
        cliente_edad INTEGER,
        cliente_sexo VARCHAR(20),
        cliente_equipaje INTEGER
    );
    
    CREATE INDEX IF NOT EXISTS idx_{table_name}_empresa ON {table_name}(empresa);
    CREATE INDEX IF NOT EXISTS idx_{table_name}_destino ON {table_name}(cuidad_destino);
    CREATE INDEX IF NOT EXISTS idx_{table_name}_fecha ON {table_name}(fecha_salida);
    """
    
    with engine.connect() as conn:
        for statement in create_table_sql.split(';'):
            if statement.strip():
                conn.execute(text(statement))
        conn.commit()

def load_json_batch_to_postgres(json_files, table_name, engine):
    """Cargar lote de archivos JSON a PostgreSQL usando COPY FROM"""
    records = []
    
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                records.append(data)
        except Exception as e:
            st.warning(f"Error en {os.path.basename(json_file)}: {e}")
            continue
    
    if records:
        df = pd.DataFrame(records)
        # Convertir fechas
        df['fecha_venta'] = pd.to_datetime(df['fecha_venta'], errors='coerce')
        df['fecha_salida'] = pd.to_datetime(df['fecha_salida'], errors='coerce')
        
        # Insertar por lotes usando to_sql (más eficiente en PostgreSQL)
        df.to_sql(table_name, engine, if_exists='append', index=False, method='multi', chunksize=1000)
    
    return len(records)

def load_data_to_postgres(zip_path):
    """Cargar datos del ZIP a PostgreSQL"""
    engine = get_db_engine()
    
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
        
        st.info(f"📊 Encontrados {len(terminals)} terminales con datos")
        
        # Limpiar tablas existentes si es necesario
        if st.checkbox("🗑️ Limpiar datos anteriores", value=False):
            with engine.connect() as conn:
                for terminal_name in terminals.keys():
                    table_name = terminal_name.lower().replace(' ', '_').replace('-', '_')
                    conn.execute(text(f"DROP TABLE IF EXISTS {table_name} CASCADE"))
                conn.commit()
            st.success("✅ Datos anteriores eliminados")
        
        # Procesar cada terminal
        progress_bar = st.progress(0)
        status_text = st.empty()
        total_records = 0
        
        for idx, (terminal_name, json_files) in enumerate(terminals.items()):
            table_name = terminal_name.lower().replace(' ', '_').replace('-', '_')
            
            status_text.text(f"⚙️ Procesando {terminal_name} ({len(json_files)} archivos)...")
            
            # Crear tabla
            create_table_if_not_exists(engine, table_name)
            
            # Procesar en lotes de 500 archivos
            batch_size = 500
            for i in range(0, len(json_files), batch_size):
                batch = json_files[i:i+batch_size]
                records_loaded = load_json_batch_to_postgres(batch, table_name, engine)
                total_records += records_loaded
            
            progress_bar.progress((idx + 1) / len(terminals))
        
        status_text.text("")
        progress_bar.empty()
        
        st.success(f"✅ Carga completada: {total_records:,} registros en {len(terminals)} tablas")
        
        # Mostrar estadísticas
        with st.expander("📈 Estadísticas de carga"):
            stats_data = []
            with engine.connect() as conn:
                for terminal_name in terminals.keys():
                    table_name = terminal_name.lower().replace(' ', '_').replace('-', '_')
                    result = conn.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
                    count = result.scalar()
                    stats_data.append({
                        "Terminal": terminal_name,
                        "Registros": f"{count:,}"
                    })
            
            st.dataframe(pd.DataFrame(stats_data), use_container_width=True)
        
        return True
        
    except Exception as e:
        st.error(f"❌ Error durante la carga: {str(e)}")
        return False
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

def run_query(query):
    """Ejecutar query SQL en PostgreSQL"""
    engine = get_db_engine()
    try:
        df = pd.read_sql_query(query, engine)
        return df
    except Exception as e:
        st.error(f"Error en consulta: {e}")
        return pd.DataFrame()

def get_all_tables():
    """Obtener lista de todas las tablas"""
    engine = get_db_engine()
    query = """
    SELECT table_name 
    FROM information_schema.tables 
    WHERE table_schema = 'public' 
    AND table_type = 'BASE TABLE'
    ORDER BY table_name
    """
    with engine.connect() as conn:
        result = conn.execute(text(query))
        return [row[0] for row in result]

# Configuración de la página
st.set_page_config(
    page_title="Dashboard BI - PostgreSQL",
    page_icon="📊",
    layout="wide"
)

st.title("📊 Dashboard de Análisis BI - PostgreSQL")
st.markdown("### Sistema de Análisis de Tickets de Transporte")

# Sidebar - Carga de datos
with st.sidebar:
    st.header("⚙️ Configuración")
    
    # Verificar conexión a PostgreSQL
    try:
        engine = get_db_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        st.success("✅ Conectado a PostgreSQL")
    except Exception as e:
        st.error(f"❌ Error de conexión: {e}")
        st.info("💡 Asegúrate de ejecutar: docker-compose up -d")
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
        
        if st.button("🚀 Cargar Datos a PostgreSQL", type="primary"):
            if load_data_to_postgres(tmp_path):
                st.rerun()
        
        os.unlink(tmp_path)

# Verificar si hay datos cargados
tables = get_all_tables()

if not tables:
    st.info("👆 Por favor, carga un archivo ZIP desde el panel lateral")
    st.stop()

st.success(f"✅ {len(tables)} tablas disponibles en PostgreSQL")

# Crear vista unificada para análisis
with st.spinner("Preparando vistas de análisis..."):
    engine = get_db_engine()
    union_parts = []
    for table in tables[:50]:  # Limitar a 50 tablas para evitar queries muy largas
        union_parts.append(f"SELECT * FROM {table}")
    
    if union_parts:
        create_view_sql = f"""
        CREATE OR REPLACE VIEW vw_all_tickets AS
        {' UNION ALL '.join(union_parts)}
        """
        try:
            with engine.connect() as conn:
                conn.execute(text(create_view_sql))
                conn.commit()
        except Exception as e:
            st.warning(f"Vista no creada: {e}")

# Pestañas de análisis
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📊 Resumen General",
    "🏢 Análisis por Empresa",
    "🗺️ Análisis de Destinos",
    "👥 Análisis Demográfico",
    "📅 Análisis Temporal"
])

with tab1:
    st.header("📊 Resumen General")
    
    col1, col2, col3, col4 = st.columns(4)
    
    # Métricas principales
    query_metrics = """
    SELECT 
        COUNT(*) as total_tickets,
        COUNT(DISTINCT empresa) as total_empresas,
        COUNT(DISTINCT cuidad_destino) as total_destinos,
        ROUND(AVG(cliente_edad), 1) as edad_promedio
    FROM vw_all_tickets
    """
    
    df_metrics = run_query(query_metrics)
    
    if not df_metrics.empty:
        col1.metric("Total Tickets", f"{df_metrics['total_tickets'].iloc[0]:,}")
        col2.metric("Empresas", f"{df_metrics['total_empresas'].iloc[0]:,}")
        col3.metric("Destinos", f"{df_metrics['total_destinos'].iloc[0]:,}")
        col4.metric("Edad Promedio", f"{df_metrics['edad_promedio'].iloc[0]}")
    
    # Distribución por tipo de ticket
    st.subheader("🎫 Distribución por Tipo de Ticket")
    query_tipo = """
    SELECT 
        ticket_tipo,
        COUNT(*) as cantidad,
        ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) as porcentaje
    FROM vw_all_tickets
    GROUP BY ticket_tipo
    ORDER BY cantidad DESC
    """
    
    df_tipo = run_query(query_tipo)
    
    if not df_tipo.empty:
        col1, col2 = st.columns(2)
        with col1:
            fig = px.pie(df_tipo, values='cantidad', names='ticket_tipo', 
                        title='Distribución de Tipos de Ticket')
            st.plotly_chart(fig, use_container_width=True)
        with col2:
            st.dataframe(df_tipo, use_container_width=True, hide_index=True)

with tab2:
    st.header("🏢 Análisis por Empresa")
    
    # Top 10 empresas
    st.subheader("🏆 Top 10 Empresas por Número de Tickets")
    query_empresas = """
    SELECT 
        empresa,
        COUNT(*) as total_tickets,
        ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) as porcentaje
    FROM vw_all_tickets
    GROUP BY empresa
    ORDER BY total_tickets DESC
    LIMIT 10
    """
    
    df_empresas = run_query(query_empresas)
    
    if not df_empresas.empty:
        fig = px.bar(df_empresas, x='empresa', y='total_tickets',
                    title='Top 10 Empresas',
                    labels={'total_tickets': 'Número de Tickets', 'empresa': 'Empresa'})
        fig.update_layout(xaxis_tickangle=-45)
        st.plotly_chart(fig, use_container_width=True)
        
        st.dataframe(df_empresas, use_container_width=True, hide_index=True)

with tab3:
    st.header("🗺️ Análisis de Destinos")
    
    # Top 15 destinos
    st.subheader("🌍 Top 15 Destinos Más Populares")
    query_destinos = """
    SELECT 
        cuidad_destino,
        COUNT(*) as total_tickets,
        ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) as porcentaje
    FROM vw_all_tickets
    WHERE cuidad_destino IS NOT NULL
    GROUP BY cuidad_destino
    ORDER BY total_tickets DESC
    LIMIT 15
    """
    
    df_destinos = run_query(query_destinos)
    
    if not df_destinos.empty:
        fig = px.bar(df_destinos, y='cuidad_destino', x='total_tickets',
                    orientation='h',
                    title='Destinos Más Populares',
                    labels={'total_tickets': 'Número de Tickets', 'cuidad_destino': 'Destino'})
        st.plotly_chart(fig, use_container_width=True)

with tab4:
    st.header("👥 Análisis Demográfico")
    
    col1, col2 = st.columns(2)
    
    with col1:
        # Distribución por sexo
        st.subheader("⚥ Distribución por Sexo")
        query_sexo = """
        SELECT 
            cliente_sexo,
            COUNT(*) as cantidad
        FROM vw_all_tickets
        WHERE cliente_sexo IS NOT NULL
        GROUP BY cliente_sexo
        ORDER BY cantidad DESC
        """
        
        df_sexo = run_query(query_sexo)
        
        if not df_sexo.empty:
            fig = px.pie(df_sexo, values='cantidad', names='cliente_sexo',
                        title='Distribución por Sexo')
            st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        # Rangos de edad
        st.subheader("📊 Distribución por Edad")
        query_edad = """
        SELECT 
            CASE 
                WHEN cliente_edad < 18 THEN '0-17'
                WHEN cliente_edad BETWEEN 18 AND 30 THEN '18-30'
                WHEN cliente_edad BETWEEN 31 AND 45 THEN '31-45'
                WHEN cliente_edad BETWEEN 46 AND 60 THEN '46-60'
                ELSE '60+'
            END as rango_edad,
            COUNT(*) as cantidad
        FROM vw_all_tickets
        WHERE cliente_edad IS NOT NULL
        GROUP BY rango_edad
        ORDER BY rango_edad
        """
        
        df_edad = run_query(query_edad)
        
        if not df_edad.empty:
            fig = px.bar(df_edad, x='rango_edad', y='cantidad',
                        title='Distribución por Rango de Edad')
            st.plotly_chart(fig, use_container_width=True)

with tab5:
    st.header("📅 Análisis Temporal")
    
    # Tendencia mensual
    st.subheader("📈 Tendencia de Ventas por Mes")
    query_mensual = """
    SELECT 
        TO_CHAR(fecha_salida, 'YYYY-MM') as mes,
        COUNT(*) as total_tickets
    FROM vw_all_tickets
    WHERE fecha_salida IS NOT NULL
    GROUP BY mes
    ORDER BY mes
    """
    
    df_mensual = run_query(query_mensual)
    
    if not df_mensual.empty:
        fig = px.line(df_mensual, x='mes', y='total_tickets',
                     title='Tendencia de Tickets por Mes',
                     markers=True)
        st.plotly_chart(fig, use_container_width=True)
    
    # Distribución por día de la semana
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("📆 Distribución por Día de la Semana")
        query_dia = """
        SELECT 
            TO_CHAR(fecha_salida, 'Day') as dia_semana,
            EXTRACT(DOW FROM fecha_salida) as dia_num,
            COUNT(*) as cantidad
        FROM vw_all_tickets
        WHERE fecha_salida IS NOT NULL
        GROUP BY dia_semana, dia_num
        ORDER BY dia_num
        """
        
        df_dia = run_query(query_dia)
        
        if not df_dia.empty:
            fig = px.bar(df_dia, x='dia_semana', y='cantidad',
                        title='Tickets por Día de la Semana')
            st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        st.subheader("🕐 Distribución por Hora del Día")
        query_hora = """
        SELECT 
            EXTRACT(HOUR FROM fecha_salida) as hora,
            COUNT(*) as cantidad
        FROM vw_all_tickets
        WHERE fecha_salida IS NOT NULL
        GROUP BY hora
        ORDER BY hora
        """
        
        df_hora = run_query(query_hora)
        
        if not df_hora.empty:
            fig = px.bar(df_hora, x='hora', y='cantidad',
                        title='Tickets por Hora del Día')
            st.plotly_chart(fig, use_container_width=True)

# Footer
st.markdown("---")
st.markdown("💡 **Dashboard BI con PostgreSQL** - Sistema optimizado para grandes volúmenes de datos")
