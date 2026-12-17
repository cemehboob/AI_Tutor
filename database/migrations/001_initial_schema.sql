-- AI Tutor — Migration 001: Normalized PostgreSQL Schema
-- Target: Supabase PostgreSQL 15+
-- Run this migration first in the Supabase SQL Editor or via Supabase CLI.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- 1. USER PROFILES, ROLES, STUDENT PROFILES & PREFERENCES
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT,
    display_name TEXT NOT NULL DEFAULT 'Learner',
    role TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'admin', 'guardian')),
    preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'ur')),
    onboarding_completed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.student_profiles (
    user_id UUID PRIMARY KEY REFERENCES public.profiles(id) ON DELETE CASCADE,
    age_range TEXT CHECK (age_range IN ('6-9', '10-13', '14-17', '18+', 'prefer_not_to_say')),
    education_background TEXT,
    previous_schooling TEXT,
    learning_goals TEXT,
    learning_challenges TEXT,
    current_learning_mode TEXT NOT NULL DEFAULT 'ai_led' CHECK (current_learning_mode IN ('student_led', 'ai_led')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.learning_preferences (
    user_id UUID PRIMARY KEY REFERENCES public.profiles(id) ON DELETE CASCADE,
    preferred_language TEXT NOT NULL DEFAULT 'en' CHECK (preferred_language IN ('en', 'ur')),
    subjects_of_interest TEXT[] NOT NULL DEFAULT '{}',
    daily_study_minutes INTEGER NOT NULL DEFAULT 30 CHECK (daily_study_minutes BETWEEN 10 AND 240),
    study_days_per_week INTEGER NOT NULL DEFAULT 5 CHECK (study_days_per_week BETWEEN 1 AND 7),
    preferred_time_of_day TEXT DEFAULT 'afternoon' CHECK (preferred_time_of_day IN ('morning', 'afternoon', 'evening', 'flexible')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 2. CURRICULUM DOMAIN (SEPARATED FROM PRIVATE STUDENT RECORDS)
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.education_levels (
    id TEXT PRIMARY KEY,
    name_en TEXT NOT NULL,
    name_ur TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS public.subjects (
    id TEXT PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    name_en TEXT NOT NULL,
    name_ur TEXT NOT NULL,
    description_en TEXT NOT NULL DEFAULT '',
    description_ur TEXT NOT NULL DEFAULT '',
    icon TEXT DEFAULT '📘',
    content_readiness TEXT NOT NULL DEFAULT 'structure_only' CHECK (content_readiness IN ('populated', 'partial', 'structure_only')),
    status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('draft', 'in_review', 'published', 'archived')),
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.chapters (
    id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
    education_level_id TEXT NOT NULL REFERENCES public.education_levels(id),
    title_en TEXT NOT NULL,
    title_ur TEXT NOT NULL,
    description_en TEXT NOT NULL DEFAULT '',
    description_ur TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('draft', 'in_review', 'published', 'archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.topics (
    id TEXT PRIMARY KEY,
    chapter_id TEXT NOT NULL REFERENCES public.chapters(id) ON DELETE CASCADE,
    subject_id TEXT NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
    education_level_id TEXT NOT NULL REFERENCES public.education_levels(id),
    title_en TEXT NOT NULL,
    title_ur TEXT NOT NULL,
    difficulty TEXT NOT NULL DEFAULT 'beginner' CHECK (difficulty IN ('beginner', 'intermediate', 'advanced')),
    estimated_minutes INTEGER NOT NULL DEFAULT 20 CHECK (estimated_minutes BETWEEN 5 AND 120),
    curriculum_version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('draft', 'in_review', 'published', 'archived')),
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.topic_prerequisites (
    topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    prerequisite_topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    PRIMARY KEY (topic_id, prerequisite_topic_id),
    CHECK (topic_id <> prerequisite_topic_id)
);

CREATE TABLE IF NOT EXISTS public.learning_objectives (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    objective_en TEXT NOT NULL,
    objective_ur TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS public.curriculum_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft', 'in_review', 'published', 'archived')),
    snapshot_json JSONB NOT NULL,
    change_summary TEXT NOT NULL DEFAULT '',
    authored_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    reviewed_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    published_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (topic_id, version_number)
);

CREATE TABLE IF NOT EXISTS public.learning_materials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    curriculum_version INTEGER NOT NULL DEFAULT 1,
    explanation_en TEXT NOT NULL,
    explanation_ur TEXT NOT NULL,
    examples_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    key_terms_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('draft', 'in_review', 'published', 'archived')),
    search_vector TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(explanation_en, ''))
    ) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 3. PERSONALIZED LEARNING PLANS, ENROLLMENTS & HISTORY
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.subject_enrollments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    subject_id TEXT NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
    learning_mode TEXT NOT NULL DEFAULT 'ai_led' CHECK (learning_mode IN ('student_led', 'ai_led')),
    enrolled_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, subject_id)
);

CREATE TABLE IF NOT EXISTS public.learning_plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    subject_id TEXT NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
    active_version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'approved', 'edited', 'rejected', 'completed', 'archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.learning_plan_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_id UUID NOT NULL REFERENCES public.learning_plans(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('proposed', 'approved', 'edited', 'rejected', 'superseded')),
    rationale_en TEXT NOT NULL DEFAULT '',
    rationale_ur TEXT NOT NULL DEFAULT '',
    plan_snapshot_json JSONB NOT NULL,
    learner_note TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (plan_id, version_number)
);

CREATE TABLE IF NOT EXISTS public.learning_plan_activities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_id UUID NOT NULL REFERENCES public.learning_plans(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES public.topics(id),
    activity_type TEXT NOT NULL CHECK (activity_type IN ('lesson', 'practice', 'quiz', 'revision', 'diagnostic')),
    sequence_order INTEGER NOT NULL DEFAULT 0,
    recommended_date DATE,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'completed', 'skipped', 'revised')),
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.learning_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    subject_id TEXT REFERENCES public.subjects(id),
    topic_id TEXT REFERENCES public.topics(id),
    learning_mode TEXT NOT NULL CHECK (learning_mode IN ('student_led', 'ai_led')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ,
    duration_seconds INTEGER DEFAULT 0 CHECK (duration_seconds >= 0)
);

CREATE TABLE IF NOT EXISTS public.learning_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    subject_id TEXT REFERENCES public.subjects(id),
    topic_id TEXT REFERENCES public.topics(id),
    activity_type TEXT NOT NULL CHECK (activity_type IN ('lesson_viewed', 'practice_completed', 'quiz_completed', 'diagnostic_completed', 'tutor_question', 'plan_updated', 'mode_switched', 'revision_completed')),
    learning_mode TEXT NOT NULL DEFAULT 'student_led' CHECK (learning_mode IN ('student_led', 'ai_led')),
    curriculum_version INTEGER DEFAULT 1,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.bookmarks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    note TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, topic_id)
);

CREATE TABLE IF NOT EXISTS public.achievements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    badge_code TEXT NOT NULL,
    title_en TEXT NOT NULL,
    title_ur TEXT NOT NULL,
    evidence_summary TEXT NOT NULL,
    earned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, badge_code)
);

-- ============================================================================
-- 4. ASSESSMENTS, ATTEMPTS, DETERMINISTIC SCORING & ADVISORY FEEDBACK
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.assessments (
    id TEXT PRIMARY KEY,
    subject_id TEXT NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
    topic_id TEXT REFERENCES public.topics(id) ON DELETE SET NULL,
    assessment_type TEXT NOT NULL CHECK (assessment_type IN ('diagnostic', 'practice', 'quiz', 'test')),
    title_en TEXT NOT NULL,
    title_ur TEXT NOT NULL,
    curriculum_version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('draft', 'in_review', 'published', 'archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.assessment_questions (
    id TEXT PRIMARY KEY,
    assessment_id TEXT NOT NULL REFERENCES public.assessments(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    question_type TEXT NOT NULL CHECK (question_type IN ('mcq', 'true_false', 'short_answer')),
    difficulty TEXT NOT NULL DEFAULT 'beginner' CHECK (difficulty IN ('beginner', 'intermediate', 'advanced')),
    prompt_en TEXT NOT NULL,
    prompt_ur TEXT NOT NULL,
    options_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    correct_answer TEXT,
    explanation_en TEXT NOT NULL DEFAULT '',
    explanation_ur TEXT NOT NULL DEFAULT '',
    rubric_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    points NUMERIC(5,2) NOT NULL DEFAULT 1.0,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS public.student_assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    assessment_id TEXT NOT NULL REFERENCES public.assessments(id),
    subject_id TEXT NOT NULL REFERENCES public.subjects(id),
    topic_id TEXT REFERENCES public.topics(id),
    assessment_type TEXT NOT NULL CHECK (assessment_type IN ('diagnostic', 'practice', 'quiz', 'test')),
    submission_token TEXT NOT NULL,
    curriculum_version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'submitted' CHECK (status IN ('in_progress', 'submitted', 'scored')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, submission_token)
);

CREATE TABLE IF NOT EXISTS public.student_answers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_assessment_id UUID NOT NULL REFERENCES public.student_assessments(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    question_id TEXT NOT NULL REFERENCES public.assessment_questions(id),
    topic_id TEXT NOT NULL REFERENCES public.topics(id),
    question_type TEXT NOT NULL CHECK (question_type IN ('mcq', 'true_false', 'short_answer')),
    submitted_answer TEXT NOT NULL,
    is_correct BOOLEAN,
    objective_score NUMERIC(5,2),
    max_score NUMERIC(5,2) NOT NULL DEFAULT 1.0,
    advisory_feedback_json JSONB,
    is_advisory_only BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.assessment_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_assessment_id UUID NOT NULL UNIQUE REFERENCES public.student_assessments(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    objective_earned NUMERIC(6,2) NOT NULL DEFAULT 0,
    objective_possible NUMERIC(6,2) NOT NULL DEFAULT 0,
    objective_percentage NUMERIC(5,2) NOT NULL DEFAULT 0,
    subjective_count INTEGER NOT NULL DEFAULT 0,
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 5. KNOWLEDGE PROFILE, EVIDENCE-BASED MASTERY & MENTOR
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.student_knowledge_profiles (
    user_id UUID PRIMARY KEY REFERENCES public.profiles(id) ON DELETE CASCADE,
    strengths_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    developing_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    gaps_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.topic_mastery (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    subject_id TEXT NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'not_started' CHECK (status IN ('not_started', 'current', 'developing', 'needs_revision', 'mastered')),
    mastery_score NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (mastery_score BETWEEN 0 AND 100),
    attempts_count INTEGER NOT NULL DEFAULT 0,
    correct_count INTEGER NOT NULL DEFAULT 0,
    total_questions INTEGER NOT NULL DEFAULT 0,
    consistency_score NUMERIC(5,2) NOT NULL DEFAULT 0,
    last_studied_at TIMESTAMPTZ,
    recommended_next_action TEXT DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, topic_id)
);

CREATE TABLE IF NOT EXISTS public.mastery_evidence (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    topic_id TEXT NOT NULL REFERENCES public.topics(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL CHECK (source_type IN ('diagnostic', 'practice', 'quiz', 'test', 'lesson', 'revision')),
    source_id UUID,
    difficulty TEXT NOT NULL DEFAULT 'beginner',
    score_ratio NUMERIC(5,4) NOT NULL CHECK (score_ratio BETWEEN 0 AND 1),
    weight NUMERIC(4,2) NOT NULL DEFAULT 1.0,
    notes TEXT DEFAULT '',
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 6. AI CONVERSATIONS, MENTOR INTERACTIONS, QUOTA LEDGER & AUDIT LOGS
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.ai_conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    subject_id TEXT REFERENCES public.subjects(id),
    topic_id TEXT REFERENCES public.topics(id),
    conversation_type TEXT NOT NULL DEFAULT 'tutor' CHECK (conversation_type IN ('tutor', 'mentor', 'onboarding')),
    language TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en', 'ur')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.ai_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES public.ai_conversations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    sender TEXT NOT NULL CHECK (sender IN ('learner', 'assistant', 'system')),
    content TEXT NOT NULL,
    provider_used TEXT,
    model_used TEXT,
    retrieved_topic_ids TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.mentor_interactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    language TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en', 'ur')),
    evidence_snapshot_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    guidance_text TEXT NOT NULL,
    recommendations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    provider_used TEXT DEFAULT 'deterministic',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.ai_usage_ledger (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    feature TEXT NOT NULL CHECK (feature IN ('tutor', 'subjective_feedback', 'mentor', 'plan_summary')),
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('success', 'quota_exhausted', 'rate_limited', 'timeout', 'error', 'fallback')),
    error_code TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.ai_provider_config (
    provider_name TEXT PRIMARY KEY,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    priority_order INTEGER NOT NULL DEFAULT 1,
    free_model_id TEXT NOT NULL,
    daily_request_limit INTEGER NOT NULL DEFAULT 500,
    per_minute_request_limit INTEGER NOT NULL DEFAULT 15,
    max_tokens_per_request INTEGER NOT NULL DEFAULT 800,
    allow_paid_fallback BOOLEAN NOT NULL DEFAULT FALSE CHECK (allow_paid_fallback = FALSE),
    updated_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.curriculum_audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('create', 'update', 'submit_review', 'publish', 'archive')),
    before_json JSONB,
    after_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.app_audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('allowed', 'denied', 'error')),
    details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.system_config (
    key TEXT PRIMARY KEY,
    value_json JSONB NOT NULL,
    updated_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 7. FUTURE P2 GUARDIAN / PARENT ADVISOR SCHEMA (DENY-BY-DEFAULT IN P0/P1)
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.guardian_profiles (
    user_id UUID PRIMARY KEY REFERENCES public.profiles(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.guardian_relationships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    guardian_user_id UUID NOT NULL REFERENCES public.guardian_profiles(user_id) ON DELETE CASCADE,
    student_user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    relationship_type TEXT NOT NULL DEFAULT 'parent',
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (guardian_user_id, student_user_id)
);

CREATE TABLE IF NOT EXISTS public.guardian_consents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    relationship_id UUID NOT NULL REFERENCES public.guardian_relationships(id) ON DELETE CASCADE,
    consent_status TEXT NOT NULL DEFAULT 'pending' CHECK (consent_status IN ('pending', 'granted', 'revoked')),
    granted_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.parent_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    relationship_id UUID NOT NULL REFERENCES public.guardian_relationships(id) ON DELETE CASCADE,
    summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 8. INDEXES
-- ============================================================================

CREATE INDEX IF NOT EXISTS idx_chapters_subject ON public.chapters(subject_id, sort_order);
CREATE INDEX IF NOT EXISTS idx_topics_chapter ON public.topics(chapter_id, sort_order);
CREATE INDEX IF NOT EXISTS idx_topics_subject_status ON public.topics(subject_id, status);
CREATE INDEX IF NOT EXISTS idx_learning_materials_topic ON public.learning_materials(topic_id, status);
CREATE INDEX IF NOT EXISTS idx_learning_materials_search ON public.learning_materials USING GIN(search_vector);
CREATE INDEX IF NOT EXISTS idx_learning_plans_user ON public.learning_plans(user_id, subject_id);
CREATE INDEX IF NOT EXISTS idx_plan_activities_user ON public.learning_plan_activities(user_id, plan_id, sequence_order);
CREATE INDEX IF NOT EXISTS idx_learning_history_user_time ON public.learning_history(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_student_assessments_user ON public.student_assessments(user_id, submitted_at DESC);
CREATE INDEX IF NOT EXISTS idx_student_answers_assessment ON public.student_answers(student_assessment_id);
CREATE INDEX IF NOT EXISTS idx_topic_mastery_user ON public.topic_mastery(user_id, subject_id);
CREATE INDEX IF NOT EXISTS idx_mastery_evidence_user_topic ON public.mastery_evidence(user_id, topic_id, recorded_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_messages_conv ON public.ai_messages(conversation_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_ai_usage_user_time ON public.ai_usage_ledger(user_id, created_at DESC);

-- ============================================================================
-- 9. AUTH TRIGGERS & ROLE ESCALATION PROTECTION
-- ============================================================================

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO public.profiles (id, email, display_name, role, preferred_language)
    VALUES (
        NEW.id,
        NEW.email,
        COALESCE(NEW.raw_user_meta_data->>'display_name', split_part(COALESCE(NEW.email, 'Learner'), '@', 1)),
        'student',
        CASE WHEN NEW.raw_user_meta_data->>'preferred_language' = 'ur' THEN 'ur' ELSE 'en' END
    )
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO public.student_profiles (user_id)
    VALUES (NEW.id)
    ON CONFLICT (user_id) DO NOTHING;

    INSERT INTO public.learning_preferences (user_id, preferred_language)
    VALUES (
        NEW.id,
        CASE WHEN NEW.raw_user_meta_data->>'preferred_language' = 'ur' THEN 'ur' ELSE 'en' END
    )
    ON CONFLICT (user_id) DO NOTHING;

    INSERT INTO public.student_knowledge_profiles (user_id)
    VALUES (NEW.id)
    ON CONFLICT (user_id) DO NOTHING;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

CREATE OR REPLACE FUNCTION public.prevent_role_self_escalation()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    -- Allow service_role (trusted provisioning script) and postgres/supabase_admin (SQL Editor) to change roles.
    -- Block any authenticated/anon JWT session from changing profiles.role.
    IF NEW.role IS DISTINCT FROM OLD.role THEN
        IF COALESCE(auth.role(), '') <> 'service_role'
           AND current_user NOT IN ('postgres', 'supabase_admin') THEN
            RAISE EXCEPTION 'Role modification is prohibited for non-service sessions.'
                USING ERRCODE = '42501';
        END IF;
    END IF;
    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_prevent_role_self_escalation ON public.profiles;
CREATE TRIGGER trg_prevent_role_self_escalation
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.prevent_role_self_escalation();

-- Seed default free-only provider config
INSERT INTO public.ai_provider_config (provider_name, enabled, priority_order, free_model_id, daily_request_limit, per_minute_request_limit, max_tokens_per_request, allow_paid_fallback)
VALUES
    ('groq', TRUE, 1, 'openai/gpt-oss-20b', 500, 15, 800, FALSE),
    ('gemini', TRUE, 2, 'gemini-3.5-flash-lite', 250, 10, 800, FALSE)
ON CONFLICT (provider_name) DO NOTHING;
