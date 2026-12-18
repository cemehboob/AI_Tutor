-- ============================================================================
-- Migration 006: AI-Led Personalized Learning & Next-Step Decision Engine
-- ============================================================================
-- Extends existing AI Tutor schema with:
--   1. public.ai_learning_policies (DB-driven admin policies across 6 areas)
--   2. public.ai_learning_policy_versions (versioned policy audit trail)
--   3. public.learning_recommendations (validated AI / fallback recommendations)
--   4. public.learning_activity_completions (idempotent completion & evaluation)
--   5. public.learning_decision_logs (transparent decision evidence & audit)
--   6. PostgreSQL RLS enforcing auth.uid() = user_id & admin-only policy writes
--   7. Aggregate-only RPC get_admin_ai_led_analytics() (zero private chat exposure)
--
-- Rollback considerations:
--   DROP FUNCTION IF EXISTS public.get_admin_ai_led_analytics();
--   DROP TABLE IF EXISTS public.learning_decision_logs;
--   DROP TABLE IF EXISTS public.learning_activity_completions;
--   DROP TABLE IF EXISTS public.learning_recommendations;
--   DROP TABLE IF EXISTS public.ai_learning_policy_versions;
--   DROP TABLE IF EXISTS public.ai_learning_policies;
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.ai_learning_policies (
    id TEXT PRIMARY KEY DEFAULT 'default',
    name TEXT NOT NULL DEFAULT 'AI-Led Learning Policies',
    description TEXT NOT NULL DEFAULT 'Administrator-controlled educational boundaries for the Next-Step Decision Engine.',
    version INTEGER NOT NULL DEFAULT 1,
    -- 6.1 Progression thresholds
    min_progression_score NUMERIC(5,2) NOT NULL DEFAULT 70.0 CHECK (min_progression_score BETWEEN 30 AND 100),
    min_progression_evidence INTEGER NOT NULL DEFAULT 2 CHECK (min_progression_evidence BETWEEN 1 AND 10),
    require_prerequisites BOOLEAN NOT NULL DEFAULT TRUE,
    max_difficulty_increase INTEGER NOT NULL DEFAULT 1 CHECK (max_difficulty_increase BETWEEN 0 AND 2),
    require_mastery_confirmation BOOLEAN NOT NULL DEFAULT TRUE,
    -- 6.2 Mastery evidence
    min_mastery_activities INTEGER NOT NULL DEFAULT 2 CHECK (min_mastery_activities BETWEEN 2 AND 10),
    require_assessment_evidence BOOLEAN NOT NULL DEFAULT TRUE,
    require_multiple_activity_types BOOLEAN NOT NULL DEFAULT TRUE,
    revision_trigger_score NUMERIC(5,2) NOT NULL DEFAULT 55.0 CHECK (revision_trigger_score BETWEEN 10 AND 90),
    -- 6.3 Recommendation frequency
    primary_recommendations_count INTEGER NOT NULL DEFAULT 1 CHECK (primary_recommendations_count BETWEEN 1 AND 3),
    min_study_duration_min INTEGER NOT NULL DEFAULT 10 CHECK (min_study_duration_min BETWEEN 5 AND 60),
    max_study_duration_min INTEGER NOT NULL DEFAULT 30 CHECK (max_study_duration_min BETWEEN 10 AND 120),
    daily_suggested_minutes INTEGER NOT NULL DEFAULT 30 CHECK (daily_suggested_minutes BETWEEN 10 AND 240),
    max_consecutive_before_break INTEGER NOT NULL DEFAULT 3 CHECK (max_consecutive_before_break BETWEEN 1 AND 10),
    max_repeated_recommendations INTEGER NOT NULL DEFAULT 2 CHECK (max_repeated_recommendations BETWEEN 1 AND 5),
    allow_postponed_re_recommendation BOOLEAN NOT NULL DEFAULT TRUE,
    -- 6.4 Revision behaviour
    revision_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    revision_interval_days INTEGER NOT NULL DEFAULT 7 CHECK (revision_interval_days BETWEEN 1 AND 90),
    recurring_mistakes_trigger_revision BOOLEAN NOT NULL DEFAULT TRUE,
    prioritize_weak_prerequisites BOOLEAN NOT NULL DEFAULT TRUE,
    revision_before_major_assessment BOOLEAN NOT NULL DEFAULT TRUE,
    -- 6.5 Decision authority
    decision_authority TEXT NOT NULL DEFAULT 'ai_led_standard'
        CHECK (decision_authority IN ('guided', 'ai_led_standard', 'ai_led_strict')),
    -- 6.6 AI usage limits & performance bands
    daily_ai_recommendation_limit INTEGER NOT NULL DEFAULT 20 CHECK (daily_ai_recommendation_limit BETWEEN 1 AND 500),
    daily_ai_evaluation_limit INTEGER NOT NULL DEFAULT 20 CHECK (daily_ai_evaluation_limit BETWEEN 1 AND 500),
    max_ai_retries INTEGER NOT NULL DEFAULT 1 CHECK (max_ai_retries BETWEEN 0 AND 3),
    performance_bands_json JSONB NOT NULL DEFAULT '{"gap_below":40,"developing_below":60,"progressing_below":80,"strong_below":90}'::jsonb,
    updated_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO public.ai_learning_policies (id)
VALUES ('default')
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS public.ai_learning_policy_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    policy_id TEXT NOT NULL REFERENCES public.ai_learning_policies(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    snapshot_json JSONB NOT NULL,
    updated_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    change_note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (policy_id, version)
);

CREATE TABLE IF NOT EXISTS public.learning_recommendations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    plan_id UUID REFERENCES public.learning_plans(id) ON DELETE SET NULL,
    plan_version INTEGER DEFAULT 1,
    subject_id TEXT NOT NULL,
    chapter_id TEXT,
    topic_id TEXT NOT NULL,
    activity_type TEXT NOT NULL CHECK (activity_type IN (
        'start_lesson', 'continue_lesson', 'simpler_explanation', 'different_examples',
        'guided_worked_example', 'interactive_simulation', 'graphical_demonstration',
        'basic_practice', 'targeted_practice', 'short_quiz', 'formal_assessment',
        'review_earlier_topic', 'review_prerequisite', 'remedial_learning',
        'challenge', 'mastery_confirmation', 'next_topic', 'short_break', 'diagnostic'
    )),
    target_page TEXT NOT NULL DEFAULT 'subjects',
    difficulty TEXT NOT NULL DEFAULT 'beginner',
    estimated_minutes INTEGER NOT NULL DEFAULT 15,
    learning_objective_en TEXT NOT NULL DEFAULT '',
    learning_objective_ur TEXT NOT NULL DEFAULT '',
    reason_en TEXT NOT NULL DEFAULT '',
    reason_ur TEXT NOT NULL DEFAULT '',
    guidance_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    evidence_summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    policy_version INTEGER NOT NULL DEFAULT 1,
    validation_outcome TEXT NOT NULL DEFAULT 'valid'
        CHECK (validation_outcome IN ('valid', 'corrected_by_validator', 'fallback_used')),
    validation_notes TEXT NOT NULL DEFAULT '',
    decision_source TEXT NOT NULL DEFAULT 'deterministic_fallback'
        CHECK (decision_source IN ('ai', 'deterministic_fallback')),
    provider_used TEXT NOT NULL DEFAULT 'deterministic',
    model_used TEXT NOT NULL DEFAULT 'rule_engine',
    status TEXT NOT NULL DEFAULT 'pending_approval'
        CHECK (status IN ('pending_approval', 'accepted', 'postponed', 'rejected', 'alternative_requested', 'completed', 'superseded')),
    student_action_note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_lr_user_status ON public.learning_recommendations (user_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS public.learning_activity_completions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id TEXT UNIQUE NOT NULL,
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    recommendation_id UUID REFERENCES public.learning_recommendations(id) ON DELETE SET NULL,
    subject_id TEXT NOT NULL,
    topic_id TEXT NOT NULL,
    activity_type TEXT NOT NULL,
    objective_earned NUMERIC(6,2),
    objective_possible NUMERIC(6,2),
    percentage_score NUMERIC(5,2),
    performance_band TEXT NOT NULL DEFAULT 'insufficient_data',
    strengths_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    mistakes_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    evaluation_summary_en TEXT NOT NULL DEFAULT '',
    evaluation_summary_ur TEXT NOT NULL DEFAULT '',
    next_recommendation_id UUID REFERENCES public.learning_recommendations(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_lac_user_created ON public.learning_activity_completions (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS public.learning_decision_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    recommendation_id UUID REFERENCES public.learning_recommendations(id) ON DELETE SET NULL,
    completion_event_id TEXT,
    plan_id UUID,
    plan_version INTEGER DEFAULT 1,
    subject_id TEXT,
    topic_id TEXT,
    activity_type TEXT NOT NULL,
    decision_source TEXT NOT NULL,
    provider_used TEXT NOT NULL DEFAULT 'deterministic',
    model_used TEXT NOT NULL DEFAULT 'rule_engine',
    policy_version INTEGER NOT NULL DEFAULT 1,
    validation_outcome TEXT NOT NULL DEFAULT 'valid',
    evidence_refs_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    explanation TEXT NOT NULL DEFAULT '',
    student_action TEXT NOT NULL DEFAULT 'pending_approval',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ldl_user_created ON public.learning_decision_logs (user_id, created_at DESC);

-- ============================================================================
-- Row-Level Security (RLS)
-- ============================================================================
ALTER TABLE public.ai_learning_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_learning_policy_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_recommendations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_activity_completions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_decision_logs ENABLE ROW LEVEL SECURITY;

-- Policies table: readable by authenticated users, writable ONLY by admins
DROP POLICY IF EXISTS ai_policies_read ON public.ai_learning_policies;
CREATE POLICY ai_policies_read ON public.ai_learning_policies
    FOR SELECT USING (auth.role() = 'authenticated');

DROP POLICY IF EXISTS ai_policies_admin_write ON public.ai_learning_policies;
CREATE POLICY ai_policies_admin_write ON public.ai_learning_policies
    FOR ALL USING (public.is_admin()) WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS ai_policy_versions_admin_all ON public.ai_learning_policy_versions;
CREATE POLICY ai_policy_versions_admin_all ON public.ai_learning_policy_versions
    FOR ALL USING (public.is_admin()) WITH CHECK (public.is_admin());

-- Learner-owned tables: strict auth.uid() = user_id isolation
DROP POLICY IF EXISTS lr_owner_all ON public.learning_recommendations;
CREATE POLICY lr_owner_all ON public.learning_recommendations
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS lac_owner_all ON public.learning_activity_completions;
CREATE POLICY lac_owner_all ON public.learning_activity_completions
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS ldl_owner_all ON public.learning_decision_logs;
CREATE POLICY ldl_owner_all ON public.learning_decision_logs
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- ============================================================================
-- Aggregate-Only Admin Monitoring RPC (Zero Private Student Content Exposed)
-- ============================================================================
CREATE OR REPLACE FUNCTION public.get_admin_ai_led_analytics()
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_ai_led_students INTEGER;
    v_active_plans INTEGER;
    v_total_recs INTEGER;
    v_accepted INTEGER;
    v_postponed INTEGER;
    v_completed INTEGER;
    v_ai_source INTEGER;
    v_fallback_source INTEGER;
    v_total_completions INTEGER;
BEGIN
    IF NOT public.is_admin() THEN
        RAISE EXCEPTION '403 Forbidden: Administrator privileges required.';
    END IF;

    SELECT COUNT(*) INTO v_ai_led_students FROM public.student_profiles WHERE current_learning_mode = 'ai_led';
    SELECT COUNT(*) INTO v_active_plans FROM public.learning_plans WHERE status IN ('approved', 'proposed');
    SELECT COUNT(*) INTO v_total_recs FROM public.learning_recommendations;
    SELECT COUNT(*) INTO v_accepted FROM public.learning_recommendations WHERE status IN ('accepted', 'completed');
    SELECT COUNT(*) INTO v_postponed FROM public.learning_recommendations WHERE status = 'postponed';
    SELECT COUNT(*) INTO v_completed FROM public.learning_recommendations WHERE status = 'completed';
    SELECT COUNT(*) INTO v_ai_source FROM public.learning_recommendations WHERE decision_source = 'ai';
    SELECT COUNT(*) INTO v_fallback_source FROM public.learning_recommendations WHERE decision_source = 'deterministic_fallback';
    SELECT COUNT(*) INTO v_total_completions FROM public.learning_activity_completions;

    RETURN jsonb_build_object(
        'ai_led_students', COALESCE(v_ai_led_students, 0),
        'active_plans', COALESCE(v_active_plans, 0),
        'total_recommendations', COALESCE(v_total_recs, 0),
        'accepted_recommendations', COALESCE(v_accepted, 0),
        'postponed_recommendations', COALESCE(v_postponed, 0),
        'completed_recommendations', COALESCE(v_completed, 0),
        'ai_decisions', COALESCE(v_ai_source, 0),
        'fallback_decisions', COALESCE(v_fallback_source, 0),
        'total_completions', COALESCE(v_total_completions, 0)
    );
END;
$$;
