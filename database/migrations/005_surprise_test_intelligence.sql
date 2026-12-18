-- =============================================================================
-- Migration 005: AI-Generated Surprise Tests & Student Engagement Intelligence
-- Adds versioned configuration, student-owned assignments with 48h default
-- expiry, status transition history, strict PostgreSQL RLS, and aggregate
-- admin analytics RPC (zero private student response exposure).
-- =============================================================================

CREATE TABLE IF NOT EXISTS public.surprise_test_config (
    id TEXT PRIMARY KEY DEFAULT 'default',
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    eligible_age_ranges JSONB NOT NULL DEFAULT '["6-9","10-13","14-17","18+","prefer_not_to_say"]'::jsonb,
    eligible_subjects JSONB NOT NULL DEFAULT '[]'::jsonb,
    min_learning_activities INTEGER NOT NULL DEFAULT 1 CHECK (min_learning_activities >= 1),
    questions_per_test INTEGER NOT NULL DEFAULT 5 CHECK (questions_per_test BETWEEN 3 AND 15),
    test_duration_minutes INTEGER NOT NULL DEFAULT 15 CHECK (test_duration_minutes BETWEEN 5 AND 60),
    availability_hours INTEGER NOT NULL DEFAULT 48 CHECK (availability_hours BETWEEN 1 AND 336),
    max_pending_tests INTEGER NOT NULL DEFAULT 2 CHECK (max_pending_tests BETWEEN 1 AND 10),
    min_interval_hours INTEGER NOT NULL DEFAULT 48 CHECK (min_interval_hours >= 1),
    first_reminder_hours INTEGER NOT NULL DEFAULT 24 CHECK (first_reminder_hours >= 1),
    final_reminder_hours_before_expiry INTEGER NOT NULL DEFAULT 6 CHECK (final_reminder_hours_before_expiry >= 1),
    difficulty_mode TEXT NOT NULL DEFAULT 'adaptive' CHECK (difficulty_mode IN ('adaptive', 'beginner', 'intermediate', 'advanced')),
    ai_token_limit_generation INTEGER NOT NULL DEFAULT 1500 CHECK (ai_token_limit_generation >= 200),
    ai_token_limit_evaluation INTEGER NOT NULL DEFAULT 600 CHECK (ai_token_limit_evaluation >= 100),
    max_generation_retries INTEGER NOT NULL DEFAULT 2 CHECK (max_generation_retries BETWEEN 0 AND 5),
    allow_reassignment BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by UUID REFERENCES public.profiles(id),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO public.surprise_test_config (id)
VALUES ('default')
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS public.surprise_test_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    subject_id TEXT NOT NULL REFERENCES public.subjects(id),
    topic_ids_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    test_format TEXT NOT NULL DEFAULT 'mcq' CHECK (test_format IN ('mcq', 'quiz', 'reading', 'written')),
    difficulty TEXT NOT NULL DEFAULT 'adaptive',
    language TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en', 'ur')),
    age_range TEXT NOT NULL DEFAULT '10-13',
    duration_minutes INTEGER NOT NULL DEFAULT 15,
    questions_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    reading_passage_json JSONB,
    draft_answers_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (
        status IN ('pending', 'in_progress', 'attempted', 'skipped', 'expired', 'cancelled', 'interrupted')
    ),
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    available_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    started_at TIMESTAMPTZ,
    submitted_at TIMESTAMPTZ,
    expiry_reason TEXT,
    status_history_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    marks_obtained NUMERIC(6,2),
    max_marks NUMERIC(6,2),
    percentage_score NUMERIC(5,2),
    correct_count INTEGER,
    incorrect_count INTEGER,
    unanswered_count INTEGER,
    result_summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    submission_token TEXT UNIQUE,
    generated_by_ai BOOLEAN NOT NULL DEFAULT FALSE,
    curriculum_version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_surprise_assignments_user_status
    ON public.surprise_test_assignments (user_id, status, assigned_at DESC);

CREATE INDEX IF NOT EXISTS idx_surprise_assignments_expiry
    ON public.surprise_test_assignments (status, expires_at);

-- =============================================================================
-- Row-Level Security (RLS)
-- =============================================================================
ALTER TABLE public.surprise_test_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.surprise_test_assignments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "surprise_config_read_authenticated" ON public.surprise_test_config;
CREATE POLICY "surprise_config_read_authenticated"
    ON public.surprise_test_config
    FOR SELECT
    TO authenticated
    USING (TRUE);

DROP POLICY IF EXISTS "surprise_config_admin_manage" ON public.surprise_test_config;
CREATE POLICY "surprise_config_admin_manage"
    ON public.surprise_test_config
    FOR ALL
    TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "surprise_assignments_student_select_own" ON public.surprise_test_assignments;
CREATE POLICY "surprise_assignments_student_select_own"
    ON public.surprise_test_assignments
    FOR SELECT
    TO authenticated
    USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "surprise_assignments_student_insert_own" ON public.surprise_test_assignments;
CREATE POLICY "surprise_assignments_student_insert_own"
    ON public.surprise_test_assignments
    FOR INSERT
    TO authenticated
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "surprise_assignments_student_update_own" ON public.surprise_test_assignments;
CREATE POLICY "surprise_assignments_student_update_own"
    ON public.surprise_test_assignments
    FOR UPDATE
    TO authenticated
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "surprise_assignments_admin_manage" ON public.surprise_test_assignments;
CREATE POLICY "surprise_assignments_admin_manage"
    ON public.surprise_test_assignments
    FOR ALL
    TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

-- =============================================================================
-- Admin Aggregate Analytics RPC (No private student responses exposed)
-- =============================================================================
CREATE OR REPLACE FUNCTION public.get_admin_surprise_test_analytics()
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    result JSONB;
BEGIN
    IF NOT public.is_admin() THEN
        RAISE EXCEPTION '403 Forbidden: Administrator privileges required.';
    END IF;

    SELECT jsonb_build_object(
        'total_assigned', COUNT(*),
        'total_attempted', COUNT(*) FILTER (WHERE status = 'attempted'),
        'total_skipped', COUNT(*) FILTER (WHERE status = 'skipped'),
        'total_pending', COUNT(*) FILTER (WHERE status = 'pending'),
        'total_in_progress', COUNT(*) FILTER (WHERE status = 'in_progress'),
        'total_expired', COUNT(*) FILTER (WHERE status = 'expired'),
        'total_cancelled', COUNT(*) FILTER (WHERE status = 'cancelled'),
        'total_interrupted', COUNT(*) FILTER (WHERE status = 'interrupted'),
        'ai_generated_count', COUNT(*) FILTER (WHERE generated_by_ai = TRUE),
        'avg_score_pct', ROUND(COALESCE(AVG(percentage_score) FILTER (WHERE status = 'attempted' AND max_marks > 0), 0)::numeric, 1),
        'subject_breakdown', COALESCE((
            SELECT jsonb_agg(jsonb_build_object(
                'subject_id', s.subject_id,
                'attempted_count', s.attempted_cnt,
                'avg_pct', s.avg_pct
            ))
            FROM (
                SELECT
                    subject_id,
                    COUNT(*) FILTER (WHERE status = 'attempted') AS attempted_cnt,
                    ROUND(
                        CASE WHEN COALESCE(SUM(max_marks) FILTER (WHERE status = 'attempted' AND max_marks > 0), 0) > 0
                        THEN (SUM(marks_obtained) FILTER (WHERE status = 'attempted' AND max_marks > 0) / SUM(max_marks) FILTER (WHERE status = 'attempted' AND max_marks > 0)) * 100
                        ELSE 0 END::numeric, 1
                    ) AS avg_pct
                FROM public.surprise_test_assignments
                GROUP BY subject_id
            ) s
        ), '[]'::jsonb)
    ) INTO result
    FROM public.surprise_test_assignments;

    RETURN COALESCE(result, '{}'::jsonb);
END;
$$;
