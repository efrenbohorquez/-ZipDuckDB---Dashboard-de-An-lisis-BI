import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import numpy as np
import sqlite3
import zipfile
import json
import os
import tempfile
import shutil
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

# Configuración de SQLite
DB_PATH = "tickets.db"

@contextmanager
def get_db_connection():
    """Context manager para conexiones SQLite con optimizaciones"""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    
    # Optimizaciones PRAGMA para rendimiento
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=10000")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.execute("PRAGMA mmap_size=30000000000")
    
    try:
        yield conn
    finally:
        conn.close()

def create_table_optimized(conn, table_name):
    """Crear tabla optimizada con índices"""
    create_sql = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        terminal_nit TEXT,
        terminal_nombre TEXT,
        ticket_id INTEGER,
        ticket_tipo TEXT,
        fecha_venta TEXT,
        empresa TEXT,
        vehiculo TEXT,
        puesto INTEGER,
        fecha_salida TEXT,
        cuidad_destino TEXT,
        cliente_identifica INTEGER,
        cliente_edad INTEGER,
        cliente_sexo TEXT,
        cliente_equipaje INTEGER
    )
    """
    
    conn.execute(create_sql)
    
    # Crear índices para acelerar queries
    try:
        conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{table_name}_empresa ON {table_name}(empresa)")
        conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{table_name}_destino ON {table_name}(cuidad_destino)")
        conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{table_name}_fecha ON {table_name}(fecha_salida)")
    except:
        pass

def batch_insert_records(conn, table_name, records, batch_size=5000):
    """Insertar registros en lotes para mejor rendimiento"""
    if not records:
        return 0
    
    columns = list(records[0].keys())
    placeholders = ','.join(['?' for _ in columns])
    insert_sql = f"INSERT INTO {table_name} ({','.join(columns)}) VALUES ({placeholders})"
    
    cursor = conn.cursor()
    total_inserted = 0
    
    # Deshabilitar autocommit para transacciones masivas
    conn.execute("BEGIN TRANSACTION")
    
    try:
        for i in range(0, len(records), batch_size):
            batch = records[i:i+batch_size]
            values = [tuple(record.values()) for record in batch]
            cursor.executemany(insert_sql, values)
            total_inserted += len(batch)
        
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    
    return total_inserted

def load_json_files_batch(json_files):
    """Cargar múltiples archivos JSON en paralelo"""
    records = []
    
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                records.append(data)
        except Exception as e:
            continue
    
    return records

def load_data_to_sqlite(zip_path):
    """Cargar datos del ZIP a SQLite con optimizaciones"""
    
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
        if st.checkbox("🗑️ Limpiar datos anteriores", value=True):
            if os.path.exists(DB_PATH):
                os.remove(DB_PATH)
            st.success("✅ Base de datos limpiada")
        
        # Procesar cada terminal
        progress_bar = st.progress(0)
        status_text = st.empty()
        total_records = 0
        
        with get_db_connection() as conn:
            for idx, (terminal_name, json_files) in enumerate(terminals.items()):
                table_name = terminal_name.lower().replace(' ', '_').replace('-', '_')
                
                status_text.text(f"⚙️ Procesando {terminal_name}: {len(json_files)} archivos...")
                
                # Crear tabla
                create_table_optimized(conn, table_name)
                
                # Procesar archivos en lotes
                batch_size = 1000
                for i in range(0, len(json_files), batch_size):
                    batch_files = json_files[i:i+batch_size]
                    
                    # Cargar JSONs
                    records = load_json_files_batch(batch_files)
                    
                    # Insertar en base de datos
                    if records:
                        inserted = batch_insert_records(conn, table_name, records)
                        total_records += inserted
                    
                    # Actualizar progreso
                    progress = ((idx * len(json_files) + i + len(batch_files)) / 
                              sum(len(files) for files in terminals.values()))
                    progress_bar.progress(min(progress, 1.0))
                
                progress_bar.progress((idx + 1) / len(terminals))
        
        status_text.text("")
        progress_bar.empty()
        
        st.success(f"✅ Carga completada: {total_records:,} registros en {len(terminals)} tablas")
        
        # Mostrar estadísticas
        with st.expander("📈 Estadísticas de carga"):
            stats_data = []
            with get_db_connection() as conn:
                cursor = conn.cursor()
                for terminal_name in terminals.keys():
                    table_name = terminal_name.lower().replace(' ', '_').replace('-', '_')
                    cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
                    count = cursor.fetchone()[0]
                    stats_data.append({
                        "Terminal": terminal_name,
                        "Registros": f"{count:,}"
                    })
            
            st.dataframe(pd.DataFrame(stats_data), use_container_width=True)
        
        return True
        
    except Exception as e:
        st.error(f"❌ Error durante la carga: {str(e)}")
        import traceback
        st.code(traceback.format_exc())
        return False
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

def run_query(query):
    """Ejecutar query SQL y retornar DataFrame"""
    try:
        with get_db_connection() as conn:
            df = pd.read_sql_query(query, conn)
        return df
    except Exception as e:
        st.error(f"Error en consulta: {e}")
        return pd.DataFrame()

def get_all_tables():
    """Obtener lista de todas las tablas"""
    query = "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query)
        return [row[0] for row in cursor.fetchall()]

# Configuración de la página
st.set_page_config(
    page_title="Dashboard BI - SQLite",
    page_icon="📊",
    layout="wide"
)

st.title("📊 Dashboard de Análisis BI - SQLite Optimizado")
st.markdown("### Sistema de Análisis de Tickets de Transporte")

# Sidebar - Carga de datos
with st.sidebar:
    st.header("⚙️ Configuración")
    
    # Verificar base de datos
    if os.path.exists(DB_PATH):
        size_mb = os.path.getsize(DB_PATH) / (1024 * 1024)
        st.success(f"✅ Base de datos: {size_mb:.2f} MB")
    else:
        st.info("ℹ️ No hay base de datos. Carga un archivo ZIP.")
    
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
        
        if st.button("🚀 Cargar Datos a SQLite", type="primary"):
            if load_data_to_sqlite(tmp_path):
                st.rerun()
        
        os.unlink(tmp_path)

# Verificar si hay datos cargados
tables = get_all_tables()

if not tables:
    st.info("👆 Por favor, carga un archivo ZIP desde el panel lateral")
    st.stop()

st.success(f"✅ {len(tables)} tablas disponibles en SQLite")

# Crear vista unificada temporal
@st.cache_data(ttl=3600)
def create_unified_view():
    """Crear vista unificada de todas las tablas"""
    union_parts = []
    tables_to_use = tables[:100]  # Limitar a 100 tablas
    
    for table in tables_to_use:
        union_parts.append(f"SELECT * FROM {table}")
    
    query = ' UNION ALL '.join(union_parts)
    return run_query(query)

with st.spinner("📊 Preparando datos para análisis..."):
    df_all = create_unified_view()

if df_all.empty:
    st.warning("No hay datos para analizar")
    st.stop()

st.info(f"📈 Analizando {len(df_all):,} registros de {len(tables)} terminales")

# Pestañas de análisis
tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs([
    "📊 Resumen General",
    "🏢 Análisis por Empresa",
    "🗺️ Análisis de Destinos",
    "👥 Análisis Demográfico",
    "📅 Análisis Temporal",
    "💰 Análisis de Rentabilidad",
    "🔍 Insights Avanzados"
])

with tab1:
    st.header("📊 Resumen General")
    
    # KPIs principales
    col1, col2, col3, col4, col5 = st.columns(5)
    
    col1.metric("Total Tickets", f"{len(df_all):,}")
    col2.metric("Empresas", f"{df_all['empresa'].nunique():,}")
    col3.metric("Destinos", f"{df_all['cuidad_destino'].nunique():,}")
    col4.metric("Terminales", f"{len(tables):,}")
    col5.metric("Edad Promedio", f"{df_all['cliente_edad'].mean():.1f}")
    
    st.markdown("---")
    
    # Métricas adicionales
    col1, col2, col3, col4 = st.columns(4)
    
    # Equipaje promedio
    avg_equipaje = df_all['cliente_equipaje'].mean()
    col1.metric("Equipaje Promedio", f"{avg_equipaje:.2f}")
    
    # Ocupación promedio por vehículo
    avg_puesto = df_all['puesto'].mean()
    col2.metric("Puesto Promedio", f"{avg_puesto:.1f}")
    
    # Terminal más activo
    terminal_top = df_all['terminal_nombre'].mode()[0] if len(df_all) > 0 else "N/A"
    col3.metric("Terminal Líder", terminal_top[:20] + "..." if len(terminal_top) > 20 else terminal_top)
    
    # Empresa líder
    empresa_top = df_all['empresa'].mode()[0] if len(df_all) > 0 else "N/A"
    col4.metric("Empresa Líder", empresa_top)
    
    st.markdown("---")
    
    # Distribución por tipo de ticket con más detalle
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("🎫 Distribución por Tipo de Ticket")
        tipo_counts = df_all['ticket_tipo'].value_counts().reset_index()
        tipo_counts.columns = ['Tipo', 'Cantidad']
        tipo_counts['Porcentaje'] = (tipo_counts['Cantidad'] / tipo_counts['Cantidad'].sum() * 100).round(2)
        
        fig = px.pie(tipo_counts, values='Cantidad', names='Tipo', 
                    title='Distribución de Tipos de Ticket',
                    hole=0.4)
        fig.update_traces(textposition='inside', textinfo='percent+label')
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        st.subheader("📊 Detalle por Tipo")
        st.dataframe(tipo_counts, use_container_width=True, hide_index=True)
        
        # Ticket más común
        if not tipo_counts.empty:
            tipo_mas_comun = tipo_counts.iloc[0]
            st.metric(
                "Tipo Más Vendido",
                tipo_mas_comun['Tipo'],
                f"{tipo_mas_comun['Porcentaje']}%"
            )
    
    # Distribución por tipo de vehículo - Vista general
    st.subheader("🚌 Distribución Global de Vehículos")
    vehiculo_counts = df_all['vehiculo'].value_counts().head(10).reset_index()
    vehiculo_counts.columns = ['Vehículo', 'Cantidad']
    vehiculo_counts['Porcentaje'] = (vehiculo_counts['Cantidad'] / len(df_all) * 100).round(2)
    
    fig = px.bar(vehiculo_counts, x='Vehículo', y='Cantidad',
                text='Porcentaje',
                title='Top 10 Tipos de Vehículos',
                color='Cantidad',
                color_continuous_scale='Blues')
    fig.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
    st.plotly_chart(fig, use_container_width=True)

with tab2:
    st.header("🏢 Análisis por Empresa")
    
    # Top 15 empresas con métricas mejoradas
    st.subheader("🏆 Top 15 Empresas por Número de Tickets")
    empresas_counts = df_all['empresa'].value_counts().head(15).reset_index()
    empresas_counts.columns = ['Empresa', 'Total Tickets']
    empresas_counts['Porcentaje'] = (empresas_counts['Total Tickets'] / len(df_all) * 100).round(2)
    empresas_counts['Ranking'] = range(1, len(empresas_counts) + 1)
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        fig = px.bar(empresas_counts, x='Empresa', y='Total Tickets',
                    title='Top 15 Empresas',
                    color='Total Tickets',
                    color_continuous_scale='Viridis',
                    text='Total Tickets')
        fig.update_layout(xaxis_tickangle=-45)
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        st.dataframe(
            empresas_counts[['Ranking', 'Empresa', 'Total Tickets', 'Porcentaje']],
            use_container_width=True,
            hide_index=True,
            height=400
        )
    
    # Análisis de concentración del mercado
    st.subheader("📊 Concentración del Mercado")
    col1, col2, col3 = st.columns(3)
    
    top_3_share = empresas_counts.head(3)['Porcentaje'].sum()
    top_5_share = empresas_counts.head(5)['Porcentaje'].sum()
    top_10_share = empresas_counts.head(10)['Porcentaje'].sum()
    
    col1.metric("Top 3 Empresas", f"{top_3_share:.1f}%", "Cuota de mercado")
    col2.metric("Top 5 Empresas", f"{top_5_share:.1f}%", "Cuota de mercado")
    col3.metric("Top 10 Empresas", f"{top_10_share:.1f}%", "Cuota de mercado")
    
    # Distribución de vehículos por empresa (Top 10 empresas)
    st.subheader("🚌 Distribución de Vehículos por Empresa (Top 10)")
    top_10_empresas = empresas_counts.head(10)['Empresa'].tolist()
    df_top_empresas = df_all[df_all['empresa'].isin(top_10_empresas)]
    
    vehiculo_empresa = df_top_empresas.groupby(['empresa', 'vehiculo']).size().reset_index(name='cantidad')
    vehiculo_empresa_pivot = vehiculo_empresa.pivot(index='empresa', columns='vehiculo', values='cantidad').fillna(0)
    
    fig = px.imshow(vehiculo_empresa_pivot,
                    labels=dict(x="Tipo de Vehículo", y="Empresa", color="Cantidad"),
                    title="Mapa de Calor: Empresas vs Vehículos",
                    color_continuous_scale='YlOrRd',
                    aspect='auto')
    st.plotly_chart(fig, use_container_width=True)
    
    # Análisis de clientes por empresa
    st.subheader("👥 Perfil de Clientes por Empresa (Top 10)")
    
    col1, col2 = st.columns(2)
    
    with col1:
        # Edad promedio por empresa
        edad_empresa = df_top_empresas.groupby('empresa')['cliente_edad'].mean().sort_values(ascending=False).reset_index()
        edad_empresa.columns = ['Empresa', 'Edad Promedio']
        edad_empresa['Edad Promedio'] = edad_empresa['Edad Promedio'].round(1)
        
        fig = px.bar(edad_empresa, x='Edad Promedio', y='Empresa',
                    orientation='h',
                    title='Edad Promedio de Clientes por Empresa',
                    color='Edad Promedio',
                    color_continuous_scale='Bluered')
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        # Equipaje promedio por empresa
        equipaje_empresa = df_top_empresas.groupby('empresa')['cliente_equipaje'].mean().sort_values(ascending=False).reset_index()
        equipaje_empresa.columns = ['Empresa', 'Equipaje Promedio']
        equipaje_empresa['Equipaje Promedio'] = equipaje_empresa['Equipaje Promedio'].round(2)
        
        fig = px.bar(equipaje_empresa, x='Equipaje Promedio', y='Empresa',
                    orientation='h',
                    title='Equipaje Promedio por Empresa',
                    color='Equipaje Promedio',
                    color_continuous_scale='Greens')
        st.plotly_chart(fig, use_container_width=True)

with tab3:
    st.header("🗺️ Análisis de Destinos")
    
    # Top 20 destinos con métricas avanzadas
    st.subheader("🌍 Top 20 Destinos Más Populares")
    destinos_counts = df_all['cuidad_destino'].value_counts().head(20).reset_index()
    destinos_counts.columns = ['Destino', 'Total Tickets']
    destinos_counts['Porcentaje'] = (destinos_counts['Total Tickets'] / len(df_all) * 100).round(2)
    destinos_counts['Ranking'] = range(1, len(destinos_counts) + 1)
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        fig = px.bar(destinos_counts, y='Destino', x='Total Tickets',
                    orientation='h',
                    title='Top 20 Destinos',
                    color='Total Tickets',
                    color_continuous_scale='Portland',
                    text='Total Tickets')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        st.dataframe(
            destinos_counts[['Ranking', 'Destino', 'Total Tickets', 'Porcentaje']],
            use_container_width=True,
            hide_index=True,
            height=500
        )
    
    # Matriz origen-destino (Top 10 terminales y destinos)
    st.subheader("🔄 Matriz Terminal-Destino (Top 10)")
    top_10_destinos = destinos_counts.head(10)['Destino'].tolist()
    top_10_terminales = df_all['terminal_nombre'].value_counts().head(10).index.tolist()
    
    df_matriz = df_all[
        (df_all['cuidad_destino'].isin(top_10_destinos)) & 
        (df_all['terminal_nombre'].isin(top_10_terminales))
    ]
    
    matriz_origen_destino = df_matriz.groupby(['terminal_nombre', 'cuidad_destino']).size().reset_index(name='flujo')
    matriz_pivot = matriz_origen_destino.pivot(index='terminal_nombre', columns='cuidad_destino', values='flujo').fillna(0)
    
    fig = px.imshow(matriz_pivot,
                    labels=dict(x="Destino", y="Terminal de Origen", color="Flujo de Pasajeros"),
                    title="Mapa de Flujo: Terminales vs Destinos",
                    color_continuous_scale='Blues',
                    aspect='auto')
    fig.update_xaxes(tickangle=-45)
    st.plotly_chart(fig, use_container_width=True)
    
    # Análisis de rutas más rentables
    st.subheader("🛣️ Análisis de Rutas (Terminal → Destino)")
    
    df_all['ruta'] = df_all['terminal_nombre'].str[:15] + " → " + df_all['cuidad_destino']
    rutas_counts = df_all['ruta'].value_counts().head(15).reset_index()
    rutas_counts.columns = ['Ruta', 'Frecuencia']
    
    fig = px.treemap(rutas_counts, 
                     path=['Ruta'], 
                     values='Frecuencia',
                     title='Top 15 Rutas Más Frecuentes',
                     color='Frecuencia',
                     color_continuous_scale='RdYlGn')
    st.plotly_chart(fig, use_container_width=True)
    
    # Destinos por tipo de vehículo
    st.subheader("🚌 Destinos Principales por Tipo de Vehículo")
    
    top_5_destinos = destinos_counts.head(5)['Destino'].tolist()
    df_destinos_vehiculo = df_all[df_all['cuidad_destino'].isin(top_5_destinos)]
    
    destino_vehiculo = df_destinos_vehiculo.groupby(['cuidad_destino', 'vehiculo']).size().reset_index(name='cantidad')
    
    fig = px.bar(destino_vehiculo, 
                 x='cuidad_destino', 
                 y='cantidad',
                 color='vehiculo',
                 title='Tipo de Vehículo por Destino (Top 5)',
                 barmode='stack')
    fig.update_layout(xaxis_tickangle=-45)
    st.plotly_chart(fig, use_container_width=True)

with tab4:
    st.header("👥 Análisis Demográfico")
    
    col1, col2 = st.columns(2)
    
    with col1:
        # Distribución por sexo
        st.subheader("⚥ Distribución por Sexo")
        sexo_counts = df_all['cliente_sexo'].value_counts().reset_index()
        sexo_counts.columns = ['Sexo', 'Cantidad']
        
        fig = px.pie(sexo_counts, values='Cantidad', names='Sexo',
                    title='Distribución por Sexo')
        st.plotly_chart(fig, use_container_width=True)
        
        st.dataframe(sexo_counts, use_container_width=True, hide_index=True)
    
    with col2:
        # Rangos de edad
        st.subheader("📊 Distribución por Edad")
        df_all['rango_edad'] = pd.cut(df_all['cliente_edad'], 
                                      bins=[0, 18, 30, 45, 60, 100],
                                      labels=['0-17', '18-30', '31-45', '46-60', '60+'])
        edad_counts = df_all['rango_edad'].value_counts().sort_index().reset_index()
        edad_counts.columns = ['Rango', 'Cantidad']
        
        fig = px.bar(edad_counts, x='Rango', y='Cantidad',
                    title='Distribución por Rango de Edad')
        st.plotly_chart(fig, use_container_width=True)
        
        st.dataframe(edad_counts, use_container_width=True, hide_index=True)
    
    # Equipaje por género
    st.subheader("🧳 Promedio de Equipaje por Género")
    equipaje_sexo = df_all.groupby('cliente_sexo')['cliente_equipaje'].agg(['mean', 'sum', 'count']).reset_index()
    equipaje_sexo.columns = ['Sexo', 'Promedio Equipaje', 'Total Equipajes', 'Total Pasajeros']
    equipaje_sexo['Promedio Equipaje'] = equipaje_sexo['Promedio Equipaje'].round(2)
    
    fig = px.bar(equipaje_sexo, x='Sexo', y='Promedio Equipaje',
                title='Promedio de Equipaje por Género')
    st.plotly_chart(fig, use_container_width=True)
    
    st.dataframe(equipaje_sexo, use_container_width=True, hide_index=True)

with tab5:
    st.header("📅 Análisis Temporal")
    
    # Convertir fechas
    df_all['fecha_salida_dt'] = pd.to_datetime(df_all['fecha_salida'], errors='coerce')
    df_all['fecha_venta_dt'] = pd.to_datetime(df_all['fecha_venta'], errors='coerce')
    df_all_fechas = df_all.dropna(subset=['fecha_salida_dt'])
    
    if not df_all_fechas.empty:
        # Análisis de anticipación de compra
        st.subheader("⏰ Análisis de Anticipación de Compra")
        df_all_fechas['dias_anticipacion'] = (df_all_fechas['fecha_salida_dt'] - df_all_fechas['fecha_venta_dt']).dt.days
        
        col1, col2, col3 = st.columns(3)
        
        anticipacion_promedio = df_all_fechas['dias_anticipacion'].mean()
        anticipacion_mediana = df_all_fechas['dias_anticipacion'].median()
        anticipacion_max = df_all_fechas['dias_anticipacion'].max()
        
        col1.metric("Anticipación Promedio", f"{anticipacion_promedio:.1f} días")
        col2.metric("Anticipación Mediana", f"{anticipacion_mediana:.0f} días")
        col3.metric("Anticipación Máxima", f"{anticipacion_max:.0f} días")
        
        # Distribución de anticipación
        col1, col2 = st.columns(2)
        
        with col1:
            anticipacion_dist = df_all_fechas['dias_anticipacion'].value_counts().head(30).sort_index().reset_index()
            anticipacion_dist.columns = ['Días de Anticipación', 'Cantidad']
            
            fig = px.line(anticipacion_dist, x='Días de Anticipación', y='Cantidad',
                         title='Distribución de Días de Anticipación (Top 30)',
                         markers=True)
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            # Rangos de anticipación
            df_all_fechas['rango_anticipacion'] = pd.cut(
                df_all_fechas['dias_anticipacion'],
                bins=[-1, 0, 1, 3, 7, 15, 30, 1000],
                labels=['Mismo día', '1 día', '2-3 días', '4-7 días', '8-15 días', '16-30 días', '+30 días']
            )
            
            rango_anticipacion = df_all_fechas['rango_anticipacion'].value_counts().reset_index()
            rango_anticipacion.columns = ['Rango', 'Cantidad']
            
            fig = px.pie(rango_anticipacion, values='Cantidad', names='Rango',
                        title='Distribución por Rango de Anticipación',
                        hole=0.4)
            st.plotly_chart(fig, use_container_width=True)
        
        # Tendencia mensual
        st.subheader("📈 Tendencia de Ventas por Mes")
        df_all_fechas['mes'] = df_all_fechas['fecha_salida_dt'].dt.to_period('M').astype(str)
        mensual = df_all_fechas.groupby('mes').size().reset_index(name='Total Tickets')
        
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=mensual['mes'], y=mensual['Total Tickets'],
                                mode='lines+markers',
                                name='Ventas Reales',
                                line=dict(color='royalblue', width=3),
                                marker=dict(size=8)))
        
        fig.update_layout(title='Tendencia Mensual de Tickets',
                         xaxis_title='Mes',
                         yaxis_title='Número de Tickets',
                         hovermode='x unified')
        fig.update_xaxes(tickangle=-45)
        st.plotly_chart(fig, use_container_width=True)
        
        # Análisis por día de la semana y hora
        col1, col2 = st.columns(2)
        
        with col1:
            # Distribución por día de la semana
            st.subheader("📆 Distribución por Día de la Semana")
            df_all_fechas['dia_semana'] = df_all_fechas['fecha_salida_dt'].dt.day_name()
            dia_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
            dia_map = {'Monday': 'Lunes', 'Tuesday': 'Martes', 'Wednesday': 'Miércoles', 
                      'Thursday': 'Jueves', 'Friday': 'Viernes', 'Saturday': 'Sábado', 'Sunday': 'Domingo'}
            
            dia_counts = df_all_fechas['dia_semana'].value_counts().reindex(dia_order).reset_index()
            dia_counts.columns = ['Día', 'Cantidad']
            dia_counts['Día'] = dia_counts['Día'].map(dia_map)
            
            fig = px.bar(dia_counts, x='Día', y='Cantidad',
                        title='Tickets por Día de la Semana',
                        color='Cantidad',
                        color_continuous_scale='Sunset')
            fig.update_traces(texttemplate='%{y:,}', textposition='outside')
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            # Distribución por hora
            st.subheader("🕐 Distribución por Hora del Día")
            df_all_fechas['hora'] = df_all_fechas['fecha_salida_dt'].dt.hour
            hora_counts = df_all_fechas['hora'].value_counts().sort_index().reset_index()
            hora_counts.columns = ['Hora', 'Cantidad']
            
            fig = px.bar(hora_counts, x='Hora', y='Cantidad',
                        title='Tickets por Hora del Día',
                        color='Cantidad',
                        color_continuous_scale='Turbo')
            fig.update_traces(texttemplate='%{y:,}', textposition='outside')
            st.plotly_chart(fig, use_container_width=True)
        
        # Mapa de calor día x hora
        st.subheader("🔥 Mapa de Calor: Día de la Semana vs Hora")
        df_all_fechas['dia_num'] = df_all_fechas['fecha_salida_dt'].dt.dayofweek
        
        heatmap_data = df_all_fechas.groupby(['dia_num', 'hora']).size().reset_index(name='cantidad')
        heatmap_pivot = heatmap_data.pivot(index='dia_num', columns='hora', values='cantidad').fillna(0)
        heatmap_pivot.index = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
        
        fig = px.imshow(heatmap_pivot,
                       labels=dict(x="Hora del Día", y="Día de la Semana", color="Tickets"),
                       title="Patrones de Demanda: Día vs Hora",
                       color_continuous_scale='RdYlGn',
                       aspect='auto')
        st.plotly_chart(fig, use_container_width=True)
        
        # Análisis de estacionalidad
        st.subheader("🌡️ Análisis de Estacionalidad")
        df_all_fechas['trimestre'] = df_all_fechas['fecha_salida_dt'].dt.quarter
        df_all_fechas['mes_num'] = df_all_fechas['fecha_salida_dt'].dt.month
        
        col1, col2 = st.columns(2)
        
        with col1:
            trimestre_counts = df_all_fechas.groupby('trimestre').size().reset_index(name='Cantidad')
            trimestre_counts['Trimestre'] = 'Q' + trimestre_counts['trimestre'].astype(str)
            
            fig = px.bar(trimestre_counts, x='Trimestre', y='Cantidad',
                        title='Distribución por Trimestre',
                        color='Cantidad',
                        color_continuous_scale='Viridis')
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            mes_counts = df_all_fechas.groupby('mes_num').size().reset_index(name='Cantidad')
            meses_nombres = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 
                            'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
            mes_counts['Mes'] = mes_counts['mes_num'].apply(lambda x: meses_nombres[x-1])
            
            fig = px.line(mes_counts, x='Mes', y='Cantidad',
                         title='Patrón Mensual Agregado',
                         markers=True,
                         line_shape='spline')
            st.plotly_chart(fig, use_container_width=True)
    else:
        st.warning("No hay datos de fecha válidos para análisis temporal")

with tab6:
    st.header("💰 Análisis de Rentabilidad y Eficiencia")
    
    # KPIs de eficiencia
    st.subheader("📊 Indicadores de Eficiencia Operativa")
    
    col1, col2, col3, col4 = st.columns(4)
    
    # Tasa de ocupación promedio (asumiendo buses con capacidad de 40-50 asientos)
    ocupacion_promedio = (df_all['puesto'].mean() / 45 * 100)
    col1.metric("Tasa de Ocupación", f"{ocupacion_promedio:.1f}%", "Promedio de asientos")
    
    # Tickets por empresa promedio
    tickets_por_empresa = len(df_all) / df_all['empresa'].nunique()
    col2.metric("Tickets/Empresa", f"{tickets_por_empresa:,.0f}", "Promedio")
    
    # Tickets por destino
    tickets_por_destino = len(df_all) / df_all['cuidad_destino'].nunique()
    col3.metric("Tickets/Destino", f"{tickets_por_destino:,.0f}", "Promedio")
    
    # Diversificación de clientes (% clientes únicos)
    clientes_unicos = df_all['cliente_identifica'].nunique()
    diversificacion = (clientes_unicos / len(df_all) * 100)
    col4.metric("Clientes Únicos", f"{diversificacion:.1f}%", f"{clientes_unicos:,} total")
    
    # Análisis de productividad por terminal
    st.subheader("🏢 Productividad por Terminal (Top 15)")
    
    terminal_stats = df_all.groupby('terminal_nombre').agg({
        'ticket_id': 'count',
        'empresa': 'nunique',
        'cuidad_destino': 'nunique',
        'cliente_equipaje': 'sum'
    }).reset_index()
    terminal_stats.columns = ['Terminal', 'Total Tickets', 'Empresas', 'Destinos', 'Total Equipaje']
    terminal_stats = terminal_stats.sort_values('Total Tickets', ascending=False).head(15)
    terminal_stats['Eficiencia'] = (terminal_stats['Total Tickets'] / 
                                     (terminal_stats['Empresas'] + terminal_stats['Destinos'])).round(2)
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        fig = go.Figure()
        fig.add_trace(go.Bar(
            name='Tickets',
            x=terminal_stats['Terminal'],
            y=terminal_stats['Total Tickets'],
            yaxis='y',
            offsetgroup=1
        ))
        fig.add_trace(go.Scatter(
            name='Eficiencia',
            x=terminal_stats['Terminal'],
            y=terminal_stats['Eficiencia'],
            yaxis='y2',
            mode='lines+markers',
            marker=dict(size=10, color='red')
        ))
        
        fig.update_layout(
            title='Productividad y Eficiencia por Terminal',
            xaxis=dict(tickangle=-45),
            yaxis=dict(title='Total Tickets', side='left'),
            yaxis2=dict(title='Índice de Eficiencia', side='right', overlaying='y'),
            hovermode='x unified'
        )
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        st.dataframe(
            terminal_stats[['Terminal', 'Total Tickets', 'Eficiencia']].head(10),
            use_container_width=True,
            hide_index=True,
            height=400
        )
    
    # Análisis de capacidad utilizada
    st.subheader("🚌 Análisis de Capacidad por Tipo de Vehículo")
    
    # Capacidades típicas
    capacidades = {
        'BUS': 45,
        'MICROBUS': 30,
        'BUSETA': 25,
        'VAN': 15,
        'MINIVAN': 12
    }
    
    vehiculo_stats = df_all.groupby('vehiculo').agg({
        'ticket_id': 'count',
        'puesto': 'mean'
    }).reset_index()
    vehiculo_stats.columns = ['Vehículo', 'Total Tickets', 'Puesto Promedio']
    
    # Asignar capacidad estimada
    vehiculo_stats['Capacidad Estimada'] = vehiculo_stats['Vehículo'].apply(
        lambda x: capacidades.get(x.upper(), 40) if pd.notna(x) else 40
    )
    vehiculo_stats['% Ocupación'] = (vehiculo_stats['Puesto Promedio'] / 
                                      vehiculo_stats['Capacidad Estimada'] * 100).round(1)
    vehiculo_stats = vehiculo_stats.sort_values('Total Tickets', ascending=False).head(10)
    
    col1, col2 = st.columns(2)
    
    with col1:
        fig = px.bar(vehiculo_stats, x='Vehículo', y='% Ocupación',
                    title='Porcentaje de Ocupación por Tipo de Vehículo',
                    color='% Ocupación',
                    color_continuous_scale='RdYlGn',
                    text='% Ocupación')
        fig.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
        fig.add_hline(y=70, line_dash="dash", line_color="red", 
                     annotation_text="Meta 70%")
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        st.dataframe(vehiculo_stats, use_container_width=True, hide_index=True)
    
    # Análisis de concentración de clientes
    st.subheader("👥 Análisis de Lealtad de Clientes")
    
    cliente_freq = df_all.groupby('cliente_identifica').size().reset_index(name='Frecuencia')
    
    col1, col2, col3 = st.columns(3)
    
    clientes_frecuentes = (cliente_freq['Frecuencia'] > 1).sum()
    clientes_muy_frecuentes = (cliente_freq['Frecuencia'] > 5).sum()
    cliente_top = cliente_freq['Frecuencia'].max()
    
    col1.metric("Clientes Recurrentes", f"{clientes_frecuentes:,}", ">1 viaje")
    col2.metric("Clientes Leales", f"{clientes_muy_frecuentes:,}", ">5 viajes")
    col3.metric("Cliente Top", f"{cliente_top} viajes", "Más frecuente")
    
    # Distribución de frecuencia
    freq_dist = cliente_freq['Frecuencia'].value_counts().head(20).sort_index().reset_index()
    freq_dist.columns = ['Número de Viajes', 'Cantidad de Clientes']
    
    fig = px.bar(freq_dist, x='Número de Viajes', y='Cantidad de Clientes',
                title='Distribución de Frecuencia de Viajes (Top 20)',
                color='Cantidad de Clientes',
                color_continuous_scale='Blues')
    st.plotly_chart(fig, use_container_width=True)
    
    # Análisis de equipaje como indicador de tipo de viaje
    st.subheader("🧳 Análisis de Equipaje")
    
    col1, col2 = st.columns(2)
    
    with col1:
        equipaje_dist = df_all['cliente_equipaje'].value_counts().sort_index().head(15).reset_index()
        equipaje_dist.columns = ['Piezas de Equipaje', 'Cantidad']
        
        fig = px.bar(equipaje_dist, x='Piezas de Equipaje', y='Cantidad',
                    title='Distribución de Equipaje por Pasajero',
                    color='Cantidad',
                    color_continuous_scale='Oranges')
        st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        # Equipaje por tipo de ticket
        equipaje_tipo = df_all.groupby('ticket_tipo')['cliente_equipaje'].mean().sort_values(ascending=False).reset_index()
        equipaje_tipo.columns = ['Tipo de Ticket', 'Equipaje Promedio']
        equipaje_tipo['Equipaje Promedio'] = equipaje_tipo['Equipaje Promedio'].round(2)
        
        fig = px.bar(equipaje_tipo, x='Tipo de Ticket', y='Equipaje Promedio',
                    title='Equipaje Promedio por Tipo de Ticket',
                    color='Equipaje Promedio',
                    color_continuous_scale='Purples')
        st.plotly_chart(fig, use_container_width=True)

with tab7:
    st.header("🔍 Insights Avanzados y Segmentación")
    
    # Segmentación de clientes por comportamiento
    st.subheader("🎯 Segmentación de Clientes")
    
    # Crear segmentos basados en edad, equipaje y frecuencia
    df_all['segmento_edad'] = pd.cut(df_all['cliente_edad'], 
                                     bins=[0, 25, 40, 60, 100],
                                     labels=['Joven', 'Adulto Joven', 'Adulto', 'Senior'])
    
    df_all['segmento_equipaje'] = pd.cut(df_all['cliente_equipaje'],
                                         bins=[-1, 0, 2, 5, 100],
                                         labels=['Sin equipaje', 'Ligero', 'Normal', 'Pesado'])
    
    segmentacion = df_all.groupby(['segmento_edad', 'cliente_sexo']).size().reset_index(name='cantidad')
    segmentacion_pivot = segmentacion.pivot(index='segmento_edad', columns='cliente_sexo', values='cantidad').fillna(0)
    
    fig = px.bar(segmentacion, x='segmento_edad', y='cantidad', color='cliente_sexo',
                title='Segmentación por Edad y Género',
                barmode='group',
                color_discrete_map={'HOMBRE': '#1f77b4', 'MUJER': '#ff7f0e'})
    st.plotly_chart(fig, use_container_width=True)
    
    # Análisis de correlaciones
    st.subheader("📊 Matriz de Correlaciones")
    
    col1, col2 = st.columns(2)
    
    with col1:
        # Correlación entre variables numéricas
        corr_vars = df_all[['cliente_edad', 'cliente_equipaje', 'puesto']].corr()
        
        fig = px.imshow(corr_vars,
                       text_auto='.2f',
                       title='Correlación entre Variables Numéricas',
                       color_continuous_scale='RdBu_r',
                       aspect='auto')
        st.plotly_chart(fig, use_container_width=True)
        
        st.info("""
        **Interpretación:**
        - Valores cercanos a 1: correlación positiva fuerte
        - Valores cercanos a -1: correlación negativa fuerte
        - Valores cercanos a 0: sin correlación
        """)
    
    with col2:
        # Edad vs Equipaje scatter
        sample_df = df_all.sample(min(5000, len(df_all)))
        
        fig = px.scatter(sample_df, x='cliente_edad', y='cliente_equipaje',
                        color='cliente_sexo',
                        title='Relación: Edad vs Equipaje (Muestra)',
                        opacity=0.5)
        st.plotly_chart(fig, use_container_width=True)
    
    # Análisis de patrones de destino por perfil demográfico
    st.subheader("🗺️ Destinos Preferidos por Segmento")
    
    top_10_dest = df_all['cuidad_destino'].value_counts().head(10).index.tolist()
    df_dest_segmento = df_all[df_all['cuidad_destino'].isin(top_10_dest)]
    
    destino_edad = df_dest_segmento.groupby(['cuidad_destino', 'segmento_edad']).size().reset_index(name='cantidad')
    
    fig = px.bar(destino_edad, x='cuidad_destino', y='cantidad', 
                color='segmento_edad',
                title='Destinos Top 10 por Segmento de Edad',
                barmode='stack')
    fig.update_layout(xaxis_tickangle=-45)
    st.plotly_chart(fig, use_container_width=True)
    
    # Análisis de empresas por segmento
    st.subheader("🏢 Empresas Preferidas por Segmento")
    
    top_10_emp = df_all['empresa'].value_counts().head(10).index.tolist()
    df_emp_segmento = df_all[df_all['empresa'].isin(top_10_emp)]
    
    empresa_segmento = df_emp_segmento.groupby(['empresa', 'segmento_edad']).size().reset_index(name='cantidad')
    empresa_segmento_pivot = empresa_segmento.pivot(index='empresa', columns='segmento_edad', values='cantidad').fillna(0)
    
    # Normalizar por fila para ver porcentajes
    empresa_segmento_pct = empresa_segmento_pivot.div(empresa_segmento_pivot.sum(axis=1), axis=0) * 100
    
    fig = px.imshow(empresa_segmento_pct,
                   labels=dict(x="Segmento de Edad", y="Empresa", color="% de Pasajeros"),
                   title="Composición Demográfica por Empresa (%)",
                   color_continuous_scale='Viridis',
                   text_auto='.1f',
                   aspect='auto')
    st.plotly_chart(fig, use_container_width=True)
    
    # Insights clave con métricas
    st.subheader("💡 Insights Clave")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("### 🎯 Hallazgos Principales")
        
        # Destino más popular por edad
        destino_jovenes = df_all[df_all['segmento_edad'] == 'Joven']['cuidad_destino'].mode()[0] if len(df_all[df_all['segmento_edad'] == 'Joven']) > 0 else 'N/A'
        destino_seniors = df_all[df_all['segmento_edad'] == 'Senior']['cuidad_destino'].mode()[0] if len(df_all[df_all['segmento_edad'] == 'Senior']) > 0 else 'N/A'
        
        st.write(f"🔹 **Destino favorito de jóvenes:** {destino_jovenes}")
        st.write(f"🔹 **Destino favorito de seniors:** {destino_seniors}")
        
        # Empresa con más diversidad de edad
        empresa_stats = df_all.groupby('empresa')['cliente_edad'].std().sort_values(ascending=False)
        empresa_diversa = empresa_stats.index[0] if len(empresa_stats) > 0 else 'N/A'
        
        st.write(f"🔹 **Empresa con más diversidad de edades:** {empresa_diversa}")
        
        # Promedio de equipaje por género
        equipaje_hombre = df_all[df_all['cliente_sexo'] == 'HOMBRE']['cliente_equipaje'].mean()
        equipaje_mujer = df_all[df_all['cliente_sexo'] == 'MUJER']['cliente_equipaje'].mean()
        
        st.write(f"🔹 **Equipaje promedio hombres:** {equipaje_hombre:.2f}")
        st.write(f"🔹 **Equipaje promedio mujeres:** {equipaje_mujer:.2f}")
    
    with col2:
        st.markdown("### 📈 Oportunidades de Negocio")
        
        # Rutas con baja penetración en ciertos segmentos
        st.write("🔹 **Segmentos desatendidos:**")
        
        # Encontrar combinaciones empresa-destino con bajo volumen
        empresa_destino = df_all.groupby(['empresa', 'cuidad_destino']).size().reset_index(name='tickets')
        oportunidades = empresa_destino[empresa_destino['tickets'] < empresa_destino['tickets'].quantile(0.25)]
        
        if len(oportunidades) > 0:
            st.write(f"   → {len(oportunidades)} combinaciones empresa-destino con bajo volumen")
        
        # Horarios con menor demanda
        if 'hora' in df_all.columns:
            hora_baja = df_all['hora'].value_counts().sort_values().head(3)
            st.write("🔹 **Horarios con menor demanda:**")
            for hora, count in hora_baja.items():
                st.write(f"   → {hora}:00 hrs ({count:,} tickets)")
        
        st.write("🔹 **Recomendaciones:**")
        st.write("   → Promociones en horarios de baja demanda")
        st.write("   → Rutas especializadas por segmento")
        st.write("   → Servicios diferenciados por edad")
    
    # Análisis de outliers
    st.subheader("🚨 Detección de Anomalías")
    
    col1, col2, col3 = st.columns(3)
    
    # Pasajeros con equipaje inusual
    equipaje_outliers = df_all[df_all['cliente_equipaje'] > df_all['cliente_equipaje'].quantile(0.95)]
    col1.metric("Equipaje Inusual", f"{len(equipaje_outliers):,}", f">P95 ({df_all['cliente_equipaje'].quantile(0.95):.0f} piezas)")
    
    # Edades extremas
    edad_outliers = df_all[(df_all['cliente_edad'] < 10) | (df_all['cliente_edad'] > 80)]
    col2.metric("Edades Extremas", f"{len(edad_outliers):,}", "<10 o >80 años")
    
    # Clientes super frecuentes
    cliente_freq = df_all.groupby('cliente_identifica').size()
    super_frecuentes = (cliente_freq > cliente_freq.quantile(0.99)).sum()
    col3.metric("Clientes VIP", f"{super_frecuentes:,}", f">P99 ({cliente_freq.quantile(0.99):.0f} viajes)")

# Footer mejorado
st.markdown("---")
col1, col2, col3 = st.columns(3)
with col1:
    st.markdown("💡 **Dashboard BI con SQLite Optimizado**")
with col2:
    st.markdown(f"📊 Analizando **{len(df_all):,}** registros")
with col3:
    st.markdown(f"🗂️ **{len(tables)}** tablas | **7 análisis BI**")
