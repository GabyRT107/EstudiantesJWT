-- 1. Crear las 3 vistas requeridas (Actividad 4)
CREATE OR REPLACE VIEW vista_promedio_estudiante AS
SELECT
  e.id AS estudiante_id,
  e.nombre,
  e.email,
  ROUND(AVG(c.calificacion), 2) AS promedio_general,
  COUNT(c.id) AS total_evaluaciones
FROM estudiantes e
JOIN inscripciones i ON i.estudiante_id = e.id
JOIN calificaciones c ON c.inscripcion_id = i.id
GROUP BY e.id, e.nombre, e.email;

CREATE OR REPLACE VIEW vista_cursos_inscritos AS
SELECT
  cu.id AS curso_id,
  cu.nombre AS curso,
  cu.creditos,
  COUNT(DISTINCT i.estudiante_id) AS estudiantes_inscritos
FROM cursos cu
LEFT JOIN inscripciones i ON i.curso_id = cu.id
GROUP BY cu.id, cu.nombre, cu.creditos;

CREATE OR REPLACE VIEW vista_boleta_estudiante AS
SELECT
  e.nombre AS estudiante,
  cu.nombre AS curso,
  c.parcial,
  c.calificacion
FROM calificaciones c
JOIN inscripciones i ON i.id = c.inscripcion_id
JOIN estudiantes e ON e.id = i.estudiante_id
JOIN cursos cu ON cu.id = i.curso_id
ORDER BY e.nombre, cu.nombre, c.parcial;

-- 2. Insertar los datos de prueba (Actividad 6)
INSERT INTO cursos (nombre, creditos) VALUES
('Bases de Datos', 5),
('Programación Python', 6),
('Matemáticas Discretas', 4);

INSERT INTO estudiantes (nombre, email, fecha_nac) VALUES
('Ana López', 'ana@escuela.mx', '2005-03-12'),
('Luis Pérez', 'luis@escuela.mx', '2004-11-25');

INSERT INTO inscripciones (estudiante_id, curso_id) VALUES
(1, 1),
(1, 2),
(2, 1);

INSERT INTO calificaciones (inscripcion_id, parcial, calificacion) VALUES
(1, 1, 9.5),
(1, 2, 8.8),
(2, 1, 7.9),
(3, 1, 10.0);