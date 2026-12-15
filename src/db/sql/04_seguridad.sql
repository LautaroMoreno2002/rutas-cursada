-- ============================================================
-- rutas-cursada · 04 · Seguridad (Row Level Security)
-- Solo para Supabase. Ejecutar después de 03_indices.sql
--
-- Supabase publica todas las tablas del esquema public en su API REST.
-- Sin RLS, cualquiera con la clave "anon" (la que va en el frontend)
-- podría modificar o borrar datos.
--
-- Política de este proyecto:
--   · Lectura: pública (anon y authenticated). Son datos públicos
--     de la universidad.
--   · Escritura: nadie por la API. Los scripts de carga se conectan
--     con la cadena de conexión de Postgres o con la clave
--     "service_role", que ignoran RLS.
-- ============================================================

DO $$
DECLARE
    tabla TEXT;
BEGIN
    FOREACH tabla IN ARRAY ARRAY[
        'carrera', 'carrera_ambito', 'plan_estudios', 'materia', 'correlativa',
        'itinerario', 'itinerario_semestre', 'itinerario_materia',
        'actividad', 'materia_actividad', 'semestre', 'comision',
        'docente', 'comision_docente', 'edificio', 'aula', 'tipo_clase', 'horario'
    ]
    LOOP
        -- Supabase ya da estos permisos por defecto; se dejan explícitos
        -- para no depender de esa configuración. RLS decide qué filas.
        EXECUTE format('GRANT SELECT ON public.%I TO anon, authenticated', tabla);
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', tabla);
        EXECUTE format('DROP POLICY IF EXISTS lectura_publica ON public.%I', tabla);
        EXECUTE format(
            'CREATE POLICY lectura_publica ON public.%I FOR SELECT TO anon, authenticated USING (true)',
            tabla
        );
    END LOOP;
END $$;
