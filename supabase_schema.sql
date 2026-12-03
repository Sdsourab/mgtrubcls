-- ============================================================
-- UniSync — Complete Database Schema (Fixed Version)
-- Run this in: Supabase Dashboard > SQL Editor
-- ============================================================

-- ============================================================
-- 1. PROFILES TABLE
-- ============================================================
create table if not exists public.profiles (
    id          uuid primary key references auth.users(id) on delete cascade,
    email       text,
    full_name   text,
    student_id  text,
    role        text default 'student' check (role in ('admin','teacher','student')),
    dept        text default 'Management',
    batch       text,
    program     text default 'BBA',
    year        int  default 1,
    semester    int  default 1,
    created_at  timestamptz default now()
);

-- Add missing columns if table already exists
alter table public.profiles add column if not exists program  text default 'BBA';
alter table public.profiles add column if not exists year     int  default 1;
alter table public.profiles add column if not exists semester int  default 1;

-- RLS
alter table public.profiles enable row level security;

drop policy if exists "Users can read own profile" on public.profiles;
create policy "Users can read own profile"
    on public.profiles for select
    using (auth.uid() = id);

drop policy if exists "Users can update own profile" on public.profiles;
create policy "Users can update own profile"
    on public.profiles for update
    using (auth.uid() = id);

drop policy if exists "Admins can read all profiles" on public.profiles;
create policy "Admins can read all profiles"
    on public.profiles for select
    using (
        exists (
            select 1 from public.profiles p
            where p.id = auth.uid() and p.role = 'admin'
        )
    );

drop policy if exists "Service role full access profiles" on public.profiles;
create policy "Service role full access profiles"
    on public.profiles for all
    using (true);

-- Auto-create profile on signup
create or replace function public.handle_new_user()
returns trigger language plpgsql security definer as $$
begin
    insert into public.profiles (id, email, full_name)
    values (
        new.id,
        new.email,
        coalesce(new.raw_user_meta_data->>'full_name', '')
    )
    on conflict (id) do nothing;
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute procedure public.handle_new_user();


-- ============================================================
-- 2. MAPPINGS TABLE
-- ============================================================
create table if not exists public.mappings (
    code        text primary key,
    full_name   text not null,
    type        text default 'course' check (type in ('course','teacher')),
    created_at  timestamptz default now()
);

alter table public.mappings enable row level security;

drop policy if exists "Anyone can read mappings" on public.mappings;
create policy "Anyone can read mappings"
    on public.mappings for select
    using (true);

drop policy if exists "Service role can manage mappings" on public.mappings;
create policy "Service role can manage mappings"
    on public.mappings for all
    using (true);


-- ============================================================
-- 3. ROUTINES TABLE
-- ============================================================
create table if not exists public.routines (
    id           uuid primary key default gen_random_uuid(),
    day          text not null check (day in ('Sunday','Monday','Tuesday','Wednesday','Thursday')),
    room_no      text not null,
    time_slot    text not null,
    time_start   text not null,
    time_end     text not null,
    course_code     text,
    teacher_code    text,
    session         text,
    program         text,
    course_year     int,
    course_semester int,
    effective_from  date,
    created_at      timestamptz default now()
);

alter table public.routines enable row level security;

drop policy if exists "Anyone can read routines" on public.routines;
create policy "Anyone can read routines"
    on public.routines for select
    using (true);

drop policy if exists "Service role can manage routines" on public.routines;
create policy "Service role can manage routines"
    on public.routines for all
    using (true);

create index if not exists idx_routines_day  on public.routines(day);
create index if not exists idx_routines_time on public.routines(time_start, time_end);


-- ============================================================
-- 4. TASKS TABLE
-- ============================================================
create table if not exists public.tasks (
    id           uuid primary key default gen_random_uuid(),
    user_id      uuid references public.profiles(id) on delete cascade,
    title        text not null,
    description  text,
    deadline     timestamptz,
    priority     text default 'medium' check (priority in ('low','medium','high')),
    status       text default 'pending' check (status in ('pending','in_progress','done')),
    course_code  text,
    created_at   timestamptz default now(),
    updated_at   timestamptz default now()
);

alter table public.tasks enable row level security;

drop policy if exists "Users can manage own tasks" on public.tasks;
create policy "Users can manage own tasks"
    on public.tasks for all
    using (auth.uid() = user_id);

create index if not exists idx_tasks_user_id on public.tasks(user_id);
create index if not exists idx_tasks_deadline on public.tasks(deadline);


-- ============================================================
-- 5. RESOURCES TABLE
-- ============================================================
create table if not exists public.resources (
    id           uuid primary key default gen_random_uuid(),
    dept         text default 'Management',
    subject      text,
    title        text,
    file_url     text,
    uploaded_by  text,
    created_at   timestamptz default now()
);

alter table public.resources enable row level security;

drop policy if exists "Anyone can read resources" on public.resources;
create policy "Anyone can read resources"
    on public.resources for select
    using (true);

drop policy if exists "Authenticated users can insert resources" on public.resources;
create policy "Authenticated users can insert resources"
    on public.resources for insert
    with check (auth.role() = 'authenticated');

create index if not exists idx_resources_dept on public.resources(dept);

-- ============================================================
-- DONE!
-- ============================================================
-- ── Personal Plans Table ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.plans (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid REFERENCES public.profiles(id) ON DELETE CASCADE,
    title       text NOT NULL,
    type        text DEFAULT 'personal'
                CHECK (type IN ('personal','tuition','work','other')),
    date        date NOT NULL,
    start_time  text NOT NULL,   -- HH:MM
    end_time    text NOT NULL,   -- HH:MM
    note        text,
    created_at  timestamptz DEFAULT now()
);

ALTER TABLE public.plans ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users manage own plans"
    ON public.plans FOR ALL
    USING (auth.uid() = user_id);

CREATE INDEX IF NOT EXISTS idx_plans_user_date
    ON public.plans(user_id, date);

-- ── Final routine metadata columns / compatibility ───────────
-- The actual 22 Nov 2026 data is loaded by:
-- supabase_migrations/2026-11-22_FINAL_ROUTINE_REPLACE.sql
ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS program text;

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS course_year int;

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS course_semester int;

ALTER TABLE public.routines
    ADD COLUMN IF NOT EXISTS effective_from date;

CREATE INDEX IF NOT EXISTS idx_routines_batch
    ON public.routines(program, course_year, course_semester);

-- ============================================================
-- sent_alerts TABLE  (Vercel Cron dedup — prevents double-sending)
-- Run this once in Supabase SQL Editor
-- ============================================================
create table if not exists public.sent_alerts (
    id         uuid primary key default gen_random_uuid(),
    alert_key  text unique not null,   -- "YYYY-MM-DD_classid_HH:MM_userid"
    user_id    uuid references public.profiles(id) on delete cascade,
    sent_at    timestamptz default now()
);

-- Auto-delete old records after 7 days to keep table small
create index if not exists idx_sent_alerts_key     on public.sent_alerts(alert_key);
create index if not exists idx_sent_alerts_sent_at on public.sent_alerts(sent_at);

-- Service role can manage (Cron jobs use service key)
alter table public.sent_alerts enable row level security;

drop policy if exists "Service role manages sent_alerts" on public.sent_alerts;
create policy "Service role manages sent_alerts"
    on public.sent_alerts for all
    using (true);


-- ============================================================
-- push_subscriptions TABLE  (Web Push — browser notification)
-- ============================================================
create table if not exists public.push_subscriptions (
    id                uuid primary key default gen_random_uuid(),
    user_id           uuid references public.profiles(id) on delete cascade,
    endpoint          text not null,
    subscription_json text not null,   -- full JSON from browser PushSubscription
    created_at        timestamptz default now(),
    unique(user_id, endpoint)
);

alter table public.push_subscriptions enable row level security;

create policy "Service role manages push_subscriptions"
    on public.push_subscriptions for all using (true);

create index if not exists idx_push_subs_user on public.push_subscriptions(user_id);

-- ============================================================
-- sent_push_alerts TABLE  (dedup — never double-send push)
-- ============================================================
create table if not exists public.sent_push_alerts (
    id        uuid primary key default gen_random_uuid(),
    alert_key text unique not null,
    user_id   uuid references public.profiles(id) on delete cascade,
    sent_at   timestamptz default now()
);

alter table public.sent_push_alerts enable row level security;

create policy "Service role manages sent_push_alerts"
    on public.sent_push_alerts for all using (true);

create index if not exists idx_sent_push_key on public.sent_push_alerts(alert_key);

-- ── Faculty Management Center ─────────────────────────────────
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.profiles'::regclass
      AND conname = 'profiles_role_check'
  ) THEN
    ALTER TABLE public.profiles DROP CONSTRAINT profiles_role_check;
  END IF;
EXCEPTION WHEN undefined_table THEN
  NULL;
END $$;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.profiles'::regclass
      AND conname = 'profiles_role_check'
  ) THEN
    ALTER TABLE public.profiles
      ADD CONSTRAINT profiles_role_check
      CHECK (role IN ('admin','teacher','cr','student'));
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS public.room_bookings (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_date    date NOT NULL,
    room_no         text NOT NULL,
    time_start      text NOT NULL,
    time_end        text NOT NULL,
    purpose         text NOT NULL,
    course_code     text,
    program         text,
    target_year     int,
    target_semester int,
    session         text,
    created_by      uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
    created_by_name  text NOT NULL,
    status          text NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active','cancelled')),
    created_at      timestamptz DEFAULT now(),
    cancelled_at    timestamptz
);

ALTER TABLE public.room_bookings ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Service role manages room_bookings" ON public.room_bookings;
CREATE POLICY "Service role manages room_bookings"
    ON public.room_bookings FOR ALL
    USING (true);

CREATE INDEX IF NOT EXISTS idx_room_bookings_date_room
    ON public.room_bookings(booking_date, room_no);

CREATE INDEX IF NOT EXISTS idx_room_bookings_status
    ON public.room_bookings(status);

CREATE INDEX IF NOT EXISTS idx_room_bookings_creator
    ON public.room_bookings(created_by);

CREATE INDEX IF NOT EXISTS idx_routines_batch_day_slot
    ON public.routines(program, course_year, course_semester, session, day, time_start);


-- ── Faculty class-change targeting ───────────────────────────
-- Existing class_changes table: link each cancellation/extra record to one routine slot.
ALTER TABLE public.class_changes
    ADD COLUMN IF NOT EXISTS routine_id uuid REFERENCES public.routines(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_class_changes_routine_date
    ON public.class_changes(routine_id, change_date);


-- ── Faculty routine integrity ─────────────────────────────────
CREATE OR REPLACE FUNCTION public.fn_unisync_validate_routine_conflict()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM public.routines r
    WHERE r.id <> NEW.id
      AND r.day = NEW.day
      AND r.time_start < NEW.time_end
      AND r.time_end > NEW.time_start
      AND (
        r.room_no = NEW.room_no
        OR (
          r.program = NEW.program
          AND r.course_year = NEW.course_year
          AND r.course_semester = NEW.course_semester
        )
        OR (
          r.teacher_code IS NOT NULL
          AND NEW.teacher_code IS NOT NULL
          AND r.teacher_code = NEW.teacher_code
        )
      )
  ) THEN
    RAISE EXCEPTION 'Routine conflict: room, batch, or teacher already has an overlapping class';
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_unisync_routine_conflict ON public.routines;
CREATE TRIGGER trg_unisync_routine_conflict
BEFORE INSERT OR UPDATE ON public.routines
FOR EACH ROW
EXECUTE FUNCTION public.fn_unisync_validate_routine_conflict();
