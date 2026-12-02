-- UniSync: FINAL 22 November 2026 routine
-- HARD REPLACEMENT: all previous routine rows and all previous mappings are deleted.
-- No old routine is retained as a fallback.

BEGIN;

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS program text DEFAULT 'ALL';

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS course_year int;

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS course_semester int;

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS effective_from date;

DELETE FROM public.routines;
DELETE FROM public.mappings;

INSERT INTO public.mappings (code, full_name, type) VALUES
('HR','Habibur Rahaman','teacher'),
('MK','Malina Khatun','teacher'),
('PKP','Proshanta Kumar Podder','teacher'),
('TI','Md. Tarequl Islam','teacher'),
('AH','Alamgir Hossain','teacher'),
('KHR','Md. Kazi Hafizur Rahman','teacher'),
('THT','Tamima Hasan Taishi','teacher'),
('MGT-1101','Principles of Management','course'),
('MGT-1102','Introduction to Business','course'),
('MGT-1103','Principles and Practices of Accounting','course'),
('MGT-1104','Principles of Marketing','course'),
('MGT-1105','History of Liberation War and Emergence of Bangladesh','course'),
('MGT-2101','Organization Behavior','course'),
('GED-2102','Statistics-I','course'),
('GED-2103','Commercial Law','course'),
('GED-2104','Macroeconomics','course'),
('MGT-2105','Financial Management','course'),
('MGT-3101','Bank Management','course'),
('MGT-3102','Industrial Law','course'),
('MGT-3103','Insurance and Risk Management','course'),
('MGT-3104','Taxation and Auditing','course'),
('MGT-3105','Innovation and Change Management','course'),
('MGT-4101','International Business','course'),
('MGT-4102','E-Business','course'),
('MGT-4103','Cost and Management Accounting','course'),
('MGT-4104','Supply Chain Management','course'),
('MGT-4105','Operations Management','course'),
('MGT-4201','Management Thoughts','course'),
('MGT-4202','Strategic Management','course'),
('MGT-4203','Total Quality Management','course'),
('MGT-4204','Project Management','course'),
('MGT-4205','Research Methodology','course'),
('HRM-5201','International Human Resource Management','course'),
('HRM-5202','Human Resource Information System','course'),
('HRM-5203','Career Planning and Development','course'),
('HRM-5204','Performance Management','course'),
('HRM-5205','Contemporary Issues in HRM','course')
);

INSERT INTO public.routines
(day, room_no, time_slot, time_start, time_end, course_code, teacher_code,
 program, course_year, course_semester, session, effective_from)
VALUES
('Sunday','101','9.00-10.10','09:00','10:10','MGT-4105','KHR','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Sunday','101','10.15-11.25','10:15','11:25','MGT-4104','AH','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Sunday','101','11.30-12.40','11:30','12:40','MGT-4103','THT','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Sunday','101','1.35-2.45','13:35','14:45','MGT-4204','THT','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Sunday','101','2.50-4.00','14:50','16:00','MGT-4202','MK','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Sunday','201','9.00-10.10','09:00','10:10','MGT-2102','PKP','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Sunday','201','10.15-11.25','10:15','11:25','GED-2103','KHR','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Sunday','201','11.30-12.40','11:30','12:40','GED-2104','AH','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Sunday','201','1.35-2.45','13:35','14:45','MGT-3102','MK','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Sunday','201','2.50-4.00','14:50','16:00','MGT-3104','HR','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Sunday','1001','10.15-11.25','10:15','11:25','MGT-1103','THT','BBA',1,1,'2025-26',DATE '2026-11-22'),
('Sunday','1001','11.30-12.40','11:30','12:40','MGT-1102','MK','BBA',1,1,'2025-26',DATE '2026-11-22'),
('Monday','101','9.00-10.10','09:00','10:10','MGT-4203','HR','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Monday','101','10.15-11.25','10:15','11:25','MGT-4201','PKP','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Monday','101','11.30-12.40','11:30','12:40','MGT-4205','KHR','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Monday','101','1.35-2.45','13:35','14:45','HRM-5102','KHR','MBA',1,1,NULL,DATE '2026-11-22'),
('Monday','101','2.50-4.00','14:50','16:00','HRM-5102','KHR','MBA',1,1,NULL,DATE '2026-11-22'),
('Monday','201','9.00-10.10','09:00','10:10','MGT-4101','PKP','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Monday','201','10.15-11.25','10:15','11:25','MGT-4102','HR','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Monday','201','11.30-12.40','11:30','12:40','MGT-4104','AH','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Monday','201','1.35-2.45','13:35','14:45','GED-2104','AH','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Monday','201','2.50-4.00','14:50','16:00','MGT-2105','THT','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Tuesday','101','9.00-10.10','09:00','10:10','GED-2102','PKP','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Tuesday','101','10.15-11.25','10:15','11:25','GED-2103','KHR','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Tuesday','101','11.30-12.40','11:30','12:40','MGT-2101','HR','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Tuesday','101','1.35-2.45','13:35','14:45','MGT-4102','HR','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Tuesday','101','2.50-4.00','14:50','16:00','MGT-4101','PKP','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Tuesday','201','9.00-10.10','09:00','10:10','MGT-3101','THT','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Tuesday','201','10.15-11.25','10:15','11:25','MGT-3102','MK','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Tuesday','201','11.30-12.40','11:30','12:40','MGT-3103','KHR','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Tuesday','201','1.35-2.45','13:35','14:45','HRM-5205','AH','MBA',2,2,'2024-25',DATE '2026-11-22'),
('Tuesday','201','2.50-4.00','14:50','16:00','MGT-1103','THT','BBA',1,1,'2025-26',DATE '2026-11-22'),
('Tuesday','1001','11.30-12.40','11:30','12:40','MGT-1105','AH','BBA',1,1,'2025-26',DATE '2026-11-22'),
('Wednesday','101','9.00-10.10','09:00','10:10','MGT-3105','AH','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Wednesday','101','10.15-11.25','10:15','11:25','MGT-3103','KHR','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Wednesday','101','11.30-12.40','11:30','12:40','MGT-3104','HR','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Wednesday','101','1.35-2.45','13:35','14:45','MGT-2101','HR','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Wednesday','101','2.50-4.00','14:50','16:00','HRM-5205','AH','MBA',2,2,'2024-25',DATE '2026-11-22'),
('Wednesday','201','9.00-10.10','09:00','10:10','MGT-4204','THT','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Wednesday','201','10.15-11.25','10:15','11:25','MGT-4201','PKP','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Wednesday','201','11.30-12.40','11:30','12:40','MGT-2105','THT','BBA',2,1,'2024-25',DATE '2026-11-22'),
('Wednesday','201','1.35-2.45','13:35','14:45','MGT-1105','AH','BBA',1,1,'2025-26',DATE '2026-11-22'),
('Wednesday','201','2.50-4.00','14:50','16:00','MGT-1102','MK','BBA',1,1,'2025-26',DATE '2026-11-22'),
('Thursday','101','9.00-10.10','09:00','10:10','MGT-4203','HR','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Thursday','101','10.15-11.25','10:15','11:25','MGT-4205','KHR','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Thursday','101','11.30-12.40','11:30','12:40','MGT-4202','MK','BBA',4,2,'2021-22',DATE '2026-11-22'),
('Thursday','101','1.35-2.45','13:35','14:45','MGT-4103','THT','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Thursday','101','2.50-4.00','14:50','16:00','MGT-4105','KHR','BBA',4,1,'2022-23',DATE '2026-11-22'),
('Thursday','201','9.00-10.10','09:00','10:10','MGT-3105','AH','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Thursday','201','10.15-11.25','10:15','11:25','MGT-3104','HR','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Thursday','201','11.30-12.40','11:30','12:40','MGT-3101','THT','BBA',3,1,'2023-24',DATE '2026-11-22'),
('Thursday','201','1.35-2.45','13:35','14:45','HRM-5201','MK','MBA',2,2,'2024-25',DATE '2026-11-22'),
('Thursday','201','2.50-4.00','14:50','16:00','HRM-5201','MK','MBA',2,2,'2024-25',DATE '2026-11-22'),
('Monday','Computer Lab','11.30-12.40','11:30','12:40','GED-1202','TI','BBA',1,1,'2025-26',DATE '2026-11-22'),
('Wednesday','Computer Lab','11.30-12.40','11:30','12:40','GED-1202','TI','BBA',1,1,'2025-26',DATE '2026-11-22');

CREATE INDEX IF NOT EXISTS idx_routines_batch
    ON public.routines(program, course_year, course_semester);

CREATE INDEX IF NOT EXISTS idx_routines_effective
    ON public.routines(effective_from);

COMMIT;

SELECT COUNT(*) AS routine_count FROM public.routines;
SELECT COUNT(*) AS mapping_count FROM public.mappings;
SELECT
    program,
    course_year,
    course_semester,
    session,
    effective_from,
    COUNT(*) AS class_count
FROM public.routines
GROUP BY program, course_year, course_semester, session, effective_from
ORDER BY program, course_year, course_semester;

SELECT day, COUNT(*) AS classes
FROM public.routines
GROUP BY day
ORDER BY CASE day
    WHEN 'Sunday' THEN 1
    WHEN 'Monday' THEN 2
    WHEN 'Tuesday' THEN 3
    WHEN 'Wednesday' THEN 4
    WHEN 'Thursday' THEN 5
END;
