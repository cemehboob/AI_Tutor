-- AI Tutor — Migration 003: Admin User Token Controls, Subject Approval Policies & Nightly Quiz Jobs
-- Run in Supabase SQL Editor after 001_initial_schema.sql and 002_rls_policies.sql.

-- 1. Per-User AI Request & Token Quota Overrides
CREATE TABLE IF NOT EXISTS public.user_ai_quotas (
    user_id UUID PRIMARY KEY REFERENCES public.profiles(id) ON DELETE CASCADE,
    ai_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    daily_request_limit INTEGER NOT NULL DEFAULT 30 CHECK (daily_request_limit BETWEEN 0 AND 500),
    daily_token_limit INTEGER NOT NULL DEFAULT 15000 CHECK (daily_token_limit BETWEEN 0 AND 200000),
    updated_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Per-Subject Quiz Approval & Auto-Publish Policies
CREATE TABLE IF NOT EXISTS public.subject_generation_policies (
    subject_id TEXT PRIMARY KEY REFERENCES public.subjects(id) ON DELETE CASCADE,
    auto_generate_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    require_admin_approval BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Generated Quizzes & Practice Tests Queue (respects approval workflow)
CREATE TABLE IF NOT EXISTS public.generated_quiz_batches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_id TEXT NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    batch_type TEXT NOT NULL CHECK (batch_type IN ('quiz', 'practice')),
    trigger_mode TEXT NOT NULL CHECK (trigger_mode IN ('automatic_00h', 'manual')),
    status TEXT NOT NULL CHECK (status IN ('in_review', 'published', 'rejected')),
    questions_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    generated_by TEXT NOT NULL DEFAULT 'nightly_job',
    reviewed_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed default nightly job, diagnostic retake policy, and plan regeneration policy in system_config
INSERT INTO public.system_config (key, value_json)
VALUES
    ('nightly_quiz_job', '{"mode": "automatic", "run_hour_utc": 0, "questions_per_subject": 2, "last_run_at": null}'::jsonb),
    ('diagnostic_policy', '{"max_attempts": 2, "window_days": 7}'::jsonb),
    ('plan_regeneration_policy', '{"max_attempts": 2, "window_days": 7}'::jsonb)
ON CONFLICT (key) DO NOTHING;

DROP POLICY IF EXISTS "system_config_read_diagnostic_policy" ON public.system_config;
CREATE POLICY "system_config_read_diagnostic_policy" ON public.system_config
    FOR SELECT TO authenticated
    USING (key IN ('diagnostic_policy', 'plan_regeneration_policy') OR public.is_admin());

-- Enable RLS
ALTER TABLE public.user_ai_quotas ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subject_generation_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.generated_quiz_batches ENABLE ROW LEVEL SECURITY;

-- RLS Policies
DROP POLICY IF EXISTS "user_ai_quotas_own_read" ON public.user_ai_quotas;
CREATE POLICY "user_ai_quotas_own_read" ON public.user_ai_quotas
    FOR SELECT TO authenticated
    USING (user_id = auth.uid() OR public.is_admin());

DROP POLICY IF EXISTS "user_ai_quotas_admin_write" ON public.user_ai_quotas;
CREATE POLICY "user_ai_quotas_admin_write" ON public.user_ai_quotas
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "subject_gen_policies_read" ON public.subject_generation_policies;
CREATE POLICY "subject_gen_policies_read" ON public.subject_generation_policies
    FOR SELECT TO authenticated USING (TRUE);

DROP POLICY IF EXISTS "subject_gen_policies_admin_write" ON public.subject_generation_policies;
CREATE POLICY "subject_gen_policies_admin_write" ON public.subject_generation_policies
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "generated_quiz_batches_read" ON public.generated_quiz_batches;
CREATE POLICY "generated_quiz_batches_read" ON public.generated_quiz_batches
    FOR SELECT TO authenticated
    USING (status = 'published' OR public.is_admin());

DROP POLICY IF EXISTS "generated_quiz_batches_admin_write" ON public.generated_quiz_batches;
CREATE POLICY "generated_quiz_batches_admin_write" ON public.generated_quiz_batches
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

-- Admin RPC: List users with academic activity counts & AI token usage (no private chat transcripts)
CREATE OR REPLACE FUNCTION public.get_admin_users_overview()
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    result JSONB;
BEGIN
    IF NOT public.is_admin() THEN
        RAISE EXCEPTION 'Administrator access required.' USING ERRCODE = '42501';
    END IF;

    SELECT COALESCE(jsonb_agg(row_to_json(t)), '[]'::jsonb)
    INTO result
    FROM (
        SELECT
            p.id,
            p.email,
            p.display_name,
            p.role,
            p.preferred_language,
            p.onboarding_completed,
            p.created_at,
            sp.age_range,
            sp.current_learning_mode,
            COALESCE(q.ai_enabled, TRUE) AS ai_enabled,
            COALESCE(q.daily_request_limit, 30) AS daily_request_limit,
            COALESCE(q.daily_token_limit, 15000) AS daily_token_limit,
            (SELECT COUNT(*) FROM public.student_assessments sa WHERE sa.user_id = p.id) AS assessments_count,
            (SELECT COALESCE(SUM(total_tokens), 0) FROM public.ai_usage_ledger u WHERE u.user_id = p.id AND u.created_at >= NOW() - INTERVAL '24 hours') AS tokens_used_24h,
            (SELECT COUNT(*) FROM public.ai_usage_ledger u WHERE u.user_id = p.id AND u.status = 'success' AND u.created_at >= NOW() - INTERVAL '24 hours') AS requests_used_24h
        FROM public.profiles p
        LEFT JOIN public.student_profiles sp ON sp.user_id = p.id
        LEFT JOIN public.user_ai_quotas q ON q.user_id = p.id
        ORDER BY p.created_at DESC
    ) t;

    RETURN result;
END;
$$;

REVOKE ALL ON FUNCTION public.get_admin_users_overview() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.get_admin_users_overview() TO authenticated;

-- Admin RPC: Recent platform learning activity summary (non-chat)
CREATE OR REPLACE FUNCTION public.get_admin_recent_activities(max_rows INTEGER DEFAULT 50)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    result JSONB;
BEGIN
    IF NOT public.is_admin() THEN
        RAISE EXCEPTION 'Administrator access required.' USING ERRCODE = '42501';
    END IF;

    SELECT COALESCE(jsonb_agg(row_to_json(t)), '[]'::jsonb)
    INTO result
    FROM (
        SELECT
            h.id,
            p.display_name,
            p.email,
            h.subject_id,
            h.topic_id,
            h.activity_type,
            h.learning_mode,
            h.created_at
        FROM public.learning_history h
        LEFT JOIN public.profiles p ON p.id = h.user_id
        ORDER BY h.created_at DESC
        LIMIT max_rows
    ) t;

    RETURN result;
END;
$$;

REVOKE ALL ON FUNCTION public.get_admin_recent_activities(INTEGER) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.get_admin_recent_activities(INTEGER) TO authenticated;

-- Allow unauthenticated/authenticated auth lifecycle logging (e.g. password reset errors) into app_audit_logs
CREATE OR REPLACE FUNCTION public.log_auth_event(
    p_action TEXT,
    p_resource TEXT,
    p_outcome TEXT,
    p_details JSONB DEFAULT '{}'::jsonb
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    IF p_action NOT IN (
        'password_reset_requested',
        'password_reset_failed',
        'password_reset_completed',
        'login_failed'
    ) THEN
        RAISE EXCEPTION 'Unsupported auth audit action.' USING ERRCODE = '42501';
    END IF;

    INSERT INTO public.app_audit_logs (actor_id, action, resource, outcome, details_json)
    VALUES (auth.uid(), p_action, left(COALESCE(p_resource, 'auth'), 120), p_outcome, COALESCE(p_details, '{}'::jsonb));
END;
$$;

REVOKE ALL ON FUNCTION public.log_auth_event(TEXT, TEXT, TEXT, JSONB) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.log_auth_event(TEXT, TEXT, TEXT, JSONB) TO anon, authenticated;
