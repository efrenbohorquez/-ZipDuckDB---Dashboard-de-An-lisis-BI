import streamlit as st
import duckdb
import pandas as pd
import zipfile
import os
import concurrent.futures
import tempfile
import shutil
import json

# Worker function for parallel JSON to CSV conversion
def convert_json_to_csv(args):
    """Convert JSON file to CSV in a separate process"""
    json_path, csv_path = args
    try:
        # Read JSON and convert to CSV
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Handle both single object and array of objects
        if isinstance(data, list):
            df = pd.DataFrame(data)
        else:
            df = pd.DataFrame([data])
        
        # Save as CSV
        df.to_csv(csv_path, index=False)
        return (True, json_path, csv_path, None)
    except Exception as e:
        return (False, json_path, None, str(e))

# Function to load data from zip into DuckDB
def load_data_to_duckdb(zip_path, progress_bar=None, status_text=None):
    temp_dir = tempfile.mkdtemp()
    csv_dir = os.path.join(temp_dir, 'csv_files')
    os.makedirs(csv_dir, exist_ok=True)
    
    try:
        # Extract ZIP
        if status_text:
            status_text.text("📦 Extrayendo archivo ZIP...")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(temp_dir)
        
        # Collect all JSON files
        json_files = []
        for root, dirs, files in os.walk(temp_dir):
            if 'csv_files' in root:
                continue
            for file in files:
                if file.endswith('.json'):
                    json_path = os.path.join(root, file)
                    # Create table name from file path
                    relative_path = os.path.relpath(root, temp_dir)
                    table_name = f"{relative_path}_{file}".replace('.json', '').replace('/', '_').replace(' ', '_').replace('-', '_').replace('.', '_')
                    csv_path = os.path.join(csv_dir, f"{table_name}.csv")
                    json_files.append((json_path, csv_path, table_name))
        
        total_files = len(json_files)
        if status_text:
            status_text.text(f"📋 Encontrados {total_files} archivos JSON")
        
        # Convert JSON to CSV in parallel
        if json_files:
            conversion_args = [(jp, cp) for jp, cp, _ in json_files]
            converted_files = []
            
            if status_text:
                status_text.text(f"⚡ Convirtiendo {total_files} archivos en paralelo...")
            
            # Use ProcessPoolExecutor for CPU-bound JSON parsing
            with concurrent.futures.ProcessPoolExecutor(max_workers=4) as executor:
                futures = [executor.submit(convert_json_to_csv, args) for args in conversion_args]
                
                for idx, future in enumerate(concurrent.futures.as_completed(futures), 1):
                    success, json_path, csv_path, error = future.result()
                    
                    if progress_bar:
                        progress_bar.progress(idx / total_files)
                    
                    if success:
                        # Find corresponding table name
                        for jp, cp, tn in json_files:
                            if jp == json_path:
                                converted_files.append((cp, tn))
                                break
                        if status_text:
                            status_text.text(f"✓ Convertido {idx}/{total_files}")
                    else:
                        if status_text:
                            status_text.text(f"⚠ Error en archivo {idx}: {error[:30]}")
        
        # Connect to DuckDB and load CSV files (fast sequential load)
        if status_text:
            status_text.text("💾 Cargando datos en DuckDB...")
        
        con = duckdb.connect(':memory:')
        
        for idx, (csv_path, table_name) in enumerate(converted_files, 1):
            try:
                con.execute(f"CREATE TABLE {table_name} AS SELECT * FROM read_csv_auto('{csv_path}')")
            except Exception as e:
                if status_text:
                    status_text.text(f"⚠ Error cargando {table_name}: {str(e)[:30]}")
        
        if status_text:
            status_text.text(f"✅ Carga completada: {len(converted_files)} tablas")
        
        return con
    finally:
        # Clean up temp directory
        shutil.rmtree(temp_dir, ignore_errors=True)

# Streamlit app
st.title("DuckDB Data Dashboard")

zip_file = st.file_uploader("Upload ZIP file with JSON files", type="zip")
if zip_file:
    # Save uploaded file temporarily
    with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as tmp_file:
        tmp_file.write(zip_file.getbuffer())
        tmp_path = tmp_file.name
    
    try:
        # Create progress indicators
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        con = load_data_to_duckdb(tmp_path, progress_bar, status_text)
        
        # Clear progress indicators
        progress_bar.empty()
        status_text.empty()
        
        # List tables
        tables = con.execute("SHOW TABLES").fetchall()
        st.success(f"✅ {len(tables)} tablas cargadas")
        
        # Show detailed load status
        if tables:
            with st.expander("📋 Estado de Carga de Datos", expanded=True):
                st.write("### Tablas Creadas:")
                
                table_info = []
                total_rows = 0
                
                for table in tables:
                    table_name = table[0]
                    try:
                        # Get row count for each table
                        count_result = con.execute(f"SELECT COUNT(*) as count FROM {table_name}").fetchdf()
                        row_count = int(count_result['count'].iloc[0])
                        total_rows += row_count
                        
                        # Get column info
                        cols_result = con.execute(f"DESCRIBE {table_name}").fetchdf()
                        num_cols = len(cols_result)
                        
                        table_info.append({
                            'Tabla': table_name,
                            'Filas': f"{row_count:,}",
                            'Columnas': num_cols
                        })
                    except Exception as e:
                        table_info.append({
                            'Tabla': table_name,
                            'Filas': 'Error',
                            'Columnas': 'Error'
                        })
                
                # Display summary metrics
                col1, col2, col3 = st.columns(3)
                col1.metric("Total de Tablas", len(tables))
                col2.metric("Total de Filas", f"{total_rows:,}")
                col3.metric("Promedio Filas/Tabla", f"{total_rows // max(len(tables), 1):,}")
                
                # Display table details
                st.dataframe(
                    pd.DataFrame(table_info),
                    use_container_width=True,
                    hide_index=True
                )
        
        # Combine all tables for aggregated BI
        if tables:
            # Create a union of all tables (assuming same schema)
            all_table_names = [t[0] for t in tables]
            
            # Show individual tables with sampling
            selected_table = st.selectbox("Selecciona tabla para ver detalles:", all_table_names)
            
            if selected_table:
                df = con.execute(f"SELECT * FROM {selected_table} LIMIT 100").fetchdf()
                st.subheader(f"Tabla: {selected_table}")
                st.dataframe(df, use_container_width=True)
                
                # Basic BI for selected table
                if not df.empty:
                    st.write("**Resumen BI:**")
                    total_tickets = len(df)
                    avg_age = df['cliente_edad'].mean() if 'cliente_edad' in df.columns else 'N/A'
                    total_luggage = df['cliente_equipaje'].sum() if 'cliente_equipaje' in df.columns else 'N/A'
                    
                    col1, col2, col3 = st.columns(3)
                    col1.metric("Total Tickets", total_tickets)
                    col2.metric("Edad Promedio", f"{avg_age:.1f}" if avg_age != 'N/A' else 'N/A')
                    col3.metric("Equipaje Total", total_luggage)
                    
                    # Charts
                    col1, col2 = st.columns(2)
                    with col1:
                        if 'empresa' in df.columns:
                            st.write("Tickets por Empresa")
                            empresa_counts = df['empresa'].value_counts()
                            st.bar_chart(empresa_counts)
                    with col2:
                        if 'cliente_sexo' in df.columns:
                            st.write("Distribución por Sexo")
                            sexo_counts = df['cliente_sexo'].value_counts()
                            st.bar_chart(sexo_counts)
            
            # Aggregated BI across all tables
            st.subheader("📊 Análisis de Inteligencia de Negocio")
            
            # Create tabs for different BI analyses
            tab1, tab2, tab3, tab4, tab5 = st.tabs([
                "📈 Resumen General", 
                "🏢 Análisis por Empresa", 
                "📍 Análisis de Destinos",
                "👥 Análisis Demográfico",
                "📅 Análisis Temporal"
            ])
            
            with tab1:
                st.write("### Métricas Generales")
                try:
                    # Limit to first 10 tables to avoid huge UNION queries
                    sample_tables = all_table_names[:min(10, len(all_table_names))]
                    if len(all_table_names) > 10:
                        st.info(f"Mostrando análisis de las primeras 10 tablas de {len(all_table_names)} totales")
                    
                    union_query = " UNION ALL ".join([f"SELECT * FROM {t}" for t in sample_tables])
                    
                    with st.spinner('Calculando métricas generales...'):
                        # 1. Resumen global
                        global_stats = con.execute(f"""
                            SELECT 
                                COUNT(*) as total_tickets,
                                AVG(cliente_edad) as avg_edad,
                                SUM(cliente_equipaje) as total_equipaje,
                                COUNT(DISTINCT empresa) as total_empresas,
                                COUNT(DISTINCT cuidad_destino) as total_destinos
                            FROM ({union_query}) AS all_data
                        """).fetchdf()
                    
                    col1, col2, col3, col4, col5 = st.columns(5)
                    col1.metric("Total Tickets", f"{int(global_stats['total_tickets'].iloc[0]):,}")
                    col2.metric("Edad Promedio", f"{global_stats['avg_edad'].iloc[0]:.1f} años")
                    col3.metric("Total Equipaje", f"{int(global_stats['total_equipaje'].iloc[0]):,}")
                    col4.metric("Empresas Activas", int(global_stats['total_empresas'].iloc[0]))
                    col5.metric("Destinos", int(global_stats['total_destinos'].iloc[0]))
                    
                    # 2. Distribución por tipo de ticket
                    st.write("### Distribución por Tipo de Ticket")
                    with st.spinner('Analizando tipos de ticket...'):
                        tipo_dist = con.execute(f"""
                            SELECT ticket_tipo, COUNT(*) as cantidad, 
                                   ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) as porcentaje
                            FROM ({union_query}) AS all_data
                            GROUP BY ticket_tipo
                            ORDER BY cantidad DESC
                        """).fetchdf()
                    
                    col1, col2 = st.columns([2, 1])
                    with col1:
                        st.bar_chart(tipo_dist.set_index('ticket_tipo')['cantidad'])
                    with col2:
                        st.dataframe(tipo_dist, use_container_width=True)
                    
                except Exception as e:
                    st.error(f"Error en análisis general: {e}")
            
            with tab2:
                st.write("### Análisis por Empresa de Transporte")
                try:
                    sample_tables = all_table_names[:min(10, len(all_table_names))]
                    union_query = " UNION ALL ".join([f"SELECT * FROM {t}" for t in sample_tables])
                    
                    # 3. Top empresas por ventas
                    st.write("#### Top 10 Empresas por Ventas")
                    with st.spinner('Analizando empresas...'):
                        top_empresas = con.execute(f"""
                            SELECT empresa, COUNT(*) as total_tickets,
                                   AVG(cliente_edad) as edad_promedio,
                                   SUM(cliente_equipaje) as total_equipaje
                            FROM ({union_query}) AS all_data
                            GROUP BY empresa
                            ORDER BY total_tickets DESC
                            LIMIT 10
                        """).fetchdf()
                    
                    col1, col2 = st.columns([2, 1])
                    with col1:
                        st.bar_chart(top_empresas.set_index('empresa')['total_tickets'])
                    with col2:
                        st.dataframe(top_empresas, use_container_width=True)
                    
                    # 4. Empresas por tipo de vehículo
                    st.write("#### Distribución de Vehículos por Empresa")
                    empresa_vehiculo = con.execute(f"""
                        SELECT empresa, vehiculo, COUNT(*) as cantidad
                        FROM ({union_query}) AS all_data
                        GROUP BY empresa, vehiculo
                        ORDER BY empresa, cantidad DESC
                    """).fetchdf()
                    
                    st.dataframe(empresa_vehiculo, use_container_width=True)
                    
                except Exception as e:
                    st.error(f"Error en análisis por empresa: {e}")
            
            with tab3:
                st.write("### Análisis de Destinos")
                try:
                    sample_tables = all_table_names[:min(10, len(all_table_names))]
                    union_query = " UNION ALL ".join([f"SELECT * FROM {t}" for t in sample_tables])
                    
                    # 5. Top destinos
                    st.write("#### Top 15 Destinos más Populares")
                    with st.spinner('Analizando destinos...'):
                        top_destinos = con.execute(f"""
                            SELECT cuidad_destino, COUNT(*) as total_tickets,
                                   AVG(cliente_edad) as edad_promedio
                            FROM ({union_query}) AS all_data
                            GROUP BY cuidad_destino
                            ORDER BY total_tickets DESC
                            LIMIT 15
                        """).fetchdf()
                    
                    col1, col2 = st.columns([2, 1])
                    with col1:
                        st.bar_chart(top_destinos.set_index('cuidad_destino')['total_tickets'])
                    with col2:
                        st.dataframe(top_destinos, use_container_width=True)
                    
                    # 6. Ruta más popular (Terminal -> Destino)
                    st.write("#### Rutas más Comunes")
                    rutas = con.execute(f"""
                        SELECT terminal_nombre, cuidad_destino, COUNT(*) as viajes
                        FROM ({union_query}) AS all_data
                        GROUP BY terminal_nombre, cuidad_destino
                        ORDER BY viajes DESC
                        LIMIT 10
                    """).fetchdf()
                    
                    st.dataframe(rutas, use_container_width=True)
                    
                except Exception as e:
                    st.error(f"Error en análisis de destinos: {e}")
            
            with tab4:
                st.write("### Análisis Demográfico")
                try:
                    sample_tables = all_table_names[:min(10, len(all_table_names))]
                    union_query = " UNION ALL ".join([f"SELECT * FROM {t}" for t in sample_tables])
                    
                    # 7. Distribución por sexo
                    st.write("#### Distribución por Sexo")
                    with st.spinner('Analizando demografía...'):
                        sexo_dist = con.execute(f"""
                            SELECT cliente_sexo, COUNT(*) as cantidad,
                                   ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) as porcentaje
                            FROM ({union_query}) AS all_data
                            GROUP BY cliente_sexo
                        """).fetchdf()
                    
                    col1, col2 = st.columns([2, 1])
                    with col1:
                        st.bar_chart(sexo_dist.set_index('cliente_sexo')['cantidad'])
                    with col2:
                        st.dataframe(sexo_dist, use_container_width=True)
                    
                    # 8. Distribución por rangos de edad
                    st.write("#### Distribución por Rangos de Edad")
                    edad_rangos = con.execute(f"""
                        SELECT 
                            CASE 
                                WHEN cliente_edad < 18 THEN 'Menor de 18'
                                WHEN cliente_edad BETWEEN 18 AND 25 THEN '18-25'
                                WHEN cliente_edad BETWEEN 26 AND 35 THEN '26-35'
                                WHEN cliente_edad BETWEEN 36 AND 45 THEN '36-45'
                                WHEN cliente_edad BETWEEN 46 AND 60 THEN '46-60'
                                ELSE 'Mayor de 60'
                            END as rango_edad,
                            COUNT(*) as cantidad
                        FROM ({union_query}) AS all_data
                        GROUP BY rango_edad
                        ORDER BY 
                            CASE rango_edad
                                WHEN 'Menor de 18' THEN 1
                                WHEN '18-25' THEN 2
                                WHEN '26-35' THEN 3
                                WHEN '36-45' THEN 4
                                WHEN '46-60' THEN 5
                                ELSE 6
                            END
                    """).fetchdf()
                    
                    col1, col2 = st.columns([2, 1])
                    with col1:
                        st.bar_chart(edad_rangos.set_index('rango_edad')['cantidad'])
                    with col2:
                        st.dataframe(edad_rangos, use_container_width=True)
                    
                    # 9. Equipaje promedio por grupo demográfico
                    st.write("#### Equipaje Promedio por Demografía")
                    equipaje_demo = con.execute(f"""
                        SELECT cliente_sexo, 
                               AVG(cliente_equipaje) as equipaje_promedio,
                               MIN(cliente_equipaje) as equipaje_min,
                               MAX(cliente_equipaje) as equipaje_max
                        FROM ({union_query}) AS all_data
                        GROUP BY cliente_sexo
                    """).fetchdf()
                    
                    st.dataframe(equipaje_demo, use_container_width=True)
                    
                except Exception as e:
                    st.error(f"Error en análisis demográfico: {e}")
            
            with tab5:
                st.write("### Análisis Temporal")
                try:
                    sample_tables = all_table_names[:min(10, len(all_table_names))]
                    union_query = " UNION ALL ".join([f"SELECT * FROM {t}" for t in sample_tables])
                    
                    # 10. Ventas por mes de salida
                    st.write("#### Tickets por Mes de Salida")
                    with st.spinner('Analizando tendencias temporales...'):
                        ventas_mes = con.execute(f"""
                            SELECT 
                                strftime(CAST(fecha_salida AS TIMESTAMP), '%Y-%m') as mes,
                                COUNT(*) as tickets
                            FROM ({union_query}) AS all_data
                            GROUP BY mes
                            ORDER BY mes
                        """).fetchdf()
                    
                    if not ventas_mes.empty:
                        col1, col2 = st.columns([2, 1])
                        with col1:
                            st.line_chart(ventas_mes.set_index('mes')['tickets'])
                        with col2:
                            st.dataframe(ventas_mes, use_container_width=True)
                    
                    # 11. Días de la semana con más ventas
                    st.write("#### Preferencia de Día de Salida")
                    dias_semana = con.execute(f"""
                        SELECT 
                            CASE strftime(CAST(fecha_salida AS TIMESTAMP), '%w')
                                WHEN '0' THEN 'Domingo'
                                WHEN '1' THEN 'Lunes'
                                WHEN '2' THEN 'Martes'
                                WHEN '3' THEN 'Miércoles'
                                WHEN '4' THEN 'Jueves'
                                WHEN '5' THEN 'Viernes'
                                WHEN '6' THEN 'Sábado'
                            END as dia_semana,
                            COUNT(*) as tickets
                        FROM ({union_query}) AS all_data
                        GROUP BY dia_semana
                        ORDER BY tickets DESC
                    """).fetchdf()
                    
                    if not dias_semana.empty:
                        col1, col2 = st.columns([2, 1])
                        with col1:
                            st.bar_chart(dias_semana.set_index('dia_semana')['tickets'])
                        with col2:
                            st.dataframe(dias_semana, use_container_width=True)
                    
                    # 12. Hora preferida de salida
                    st.write("#### Horarios de Salida Preferidos")
                    horarios = con.execute(f"""
                        SELECT 
                            strftime(CAST(fecha_salida AS TIMESTAMP), '%H') as hora,
                            COUNT(*) as tickets
                        FROM ({union_query}) AS all_data
                        GROUP BY hora
                        ORDER BY hora
                    """).fetchdf()
                    
                    if not horarios.empty:
                        st.line_chart(horarios.set_index('hora')['tickets'])
                    
                except Exception as e:
                    st.error(f"Error en análisis temporal: {e}")
    
    finally:
        # Clean up temp file
        os.unlink(tmp_path)