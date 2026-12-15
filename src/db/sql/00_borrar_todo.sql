-- ============================================================
-- rutas-cursada · 00 · Borrar todo
-- ⚠️ Borra TODAS las tablas del proyecto y sus datos. No se puede deshacer.
--
-- Usalo solo para empezar de cero; después correr 01 → 04.
-- No borra el esquema public ni la extensión unaccent (Supabase
-- la puede estar usando para otra cosa).
-- ============================================================

DROP TABLE IF EXISTS
    public.alumno_materia,
    public.alumno,
    public.horario,
    public.comision_docente,
    public.comision,
    public.semestre,
    public.materia_actividad,
    public.actividad,
    public.itinerario_materia,
    public.itinerario_semestre,
    public.itinerario,
    public.correlativa,
    public.materia,
    public.plan_estudios,
    public.carrera_ambito,
    public.carrera,
    public.aula,
    public.edificio,
    public.tipo_clase,
    public.docente
CASCADE;

DROP TYPE IF EXISTS public.dia_semana;
DROP FUNCTION IF EXISTS public.normalizar(TEXT);
