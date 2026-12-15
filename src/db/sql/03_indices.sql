-- ============================================================
-- rutas-cursada · 03 · Índices
-- PostgreSQL 15+ (Supabase). Ejecutar después de 02_claves.sql
--
-- PostgreSQL no indexa solo las claves foráneas (MySQL sí). Sin estos
-- índices, cada JOIN por FK y cada ON DELETE CASCADE recorre la tabla
-- hija entera.
--
-- Solo se indexan las FK que no son ya la primera columna de una PK
-- o de una UK (esas ya tienen índice). Por ejemplo, materia.plan_estudios_id
-- ya está cubierta por uq_materia_plan_nombre (plan_estudios_id, nombre).
-- ============================================================

-- ------------------------------------------------------------
-- 1 · Índices de claves foráneas
-- ------------------------------------------------------------

-- "¿Qué materias habilita aprobar X?" (sentido inverso de la correlativa)
CREATE INDEX ix_correlativa_requerida     ON public.correlativa (correlativa_id);

-- "¿En qué paso del itinerario está esta materia?"
CREATE INDEX ix_itinerario_materia_mat    ON public.itinerario_materia (materia_id);

-- "¿Qué materias cumple esta actividad?"
CREATE INDEX ix_materia_actividad_act     ON public.materia_actividad (actividad_id);

-- "¿Qué comisiones tiene esta actividad?" (en todos los semestres)
CREATE INDEX ix_comision_actividad        ON public.comision (actividad_id);

-- "¿Qué comisiones dicta este docente?"
CREATE INDEX ix_comision_docente_docente  ON public.comision_docente (docente_id);

CREATE INDEX ix_aula_edificio             ON public.aula (edificio_id);

-- Horarios: por comisión (el JOIN más frecuente), por aula (ocupación)
-- y por tipo de clase.
CREATE INDEX ix_horario_comision          ON public.horario (comision_id);
CREATE INDEX ix_horario_aula_dia          ON public.horario (aula_id, dia, hora_inicio);
CREATE INDEX ix_horario_tipo_clase        ON public.horario (tipo_clase_id);

-- ------------------------------------------------------------
-- 2 · Índices de búsqueda por nombre (sin mayúsculas ni acentos)
-- ------------------------------------------------------------
-- Sirven para vincular materia ↔ actividad por nombre
-- (WHERE normalizar(m.nombre) = normalizar(a.nombre)) y para buscar
-- materias desde la app. Usan la función normalizar() de 01_tablas.sql.

CREATE INDEX ix_materia_nombre_norm       ON public.materia   (public.normalizar(nombre));
CREATE INDEX ix_actividad_nombre_norm     ON public.actividad (public.normalizar(nombre));
CREATE INDEX ix_carrera_nombre_norm       ON public.carrera   (public.normalizar(nombre));
