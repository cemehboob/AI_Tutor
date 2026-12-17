-- AI Tutor — Migration 002: Row Level Security (RLS), Grants & Aggregate Views
-- Target: Supabase PostgreSQL 15+
-- Run this migration immediately after 001_initial_schema.sql.

-- ============================================================================
-- 1. HELPER FUNCTION FOR ADMIN CHECKS (NO RECURSION, SECURITY DEFINER)
-- ============================================================================

CREATE OR REPLACE FUNCTION public.is_admin()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.profiles
        WHERE id = auth.uid()
          AND role = 'admin'
    );
$$;

REVOKE ALL ON FUNCTION public.is_admin() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.is_admin() TO authenticated, anon;

-- ============================================================================
-- 2. ENABLE RLS ON ALL TABLES
-- ============================================================================

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.education_levels ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subjects ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chapters ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.topics ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.topic_prerequisites ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_objectives ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.curriculum_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_materials ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subject_enrollments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_plan_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_plan_activities ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.learning_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.bookmarks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.achievements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.assessments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.assessment_questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_assessments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.assessment_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_knowledge_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.topic_mastery ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mastery_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mentor_interactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_usage_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_provider_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.curriculum_audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.app_audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.guardian_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.guardian_relationships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.guardian_consents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.parent_reports ENABLE ROW LEVEL SECURITY;

-- ============================================================================
-- 3. PROFILES & LEARNER OWN-RECORD POLICIES
-- ============================================================================

DROP POLICY IF EXISTS "profiles_select_own" ON public.profiles;
CREATE POLICY "profiles_select_own" ON public.profiles
    FOR SELECT TO authenticated
    USING (id = auth.uid());

DROP POLICY IF EXISTS "profiles_update_own" ON public.profiles;
CREATE POLICY "profiles_update_own" ON public.profiles
    FOR UPDATE TO authenticated
    USING (id = auth.uid())
    WITH CHECK (id = auth.uid() AND role = (SELECT p.role FROM public.profiles p WHERE p.id = auth.uid()));

-- Student profiles & preferences: strictly owner-only
DROP POLICY IF EXISTS "student_profiles_own_all" ON public.student_profiles;
CREATE POLICY "student_profiles_own_all" ON public.student_profiles
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "learning_preferences_own_all" ON public.learning_preferences;
CREATE POLICY "learning_preferences_own_all" ON public.learning_preferences
    FOR ALL TO authenticated
    USING (user_id = auth.uid())
    WITH CHECK (user_id = auth.uid());

-- ============================================================================
-- 4. CURRICULUM POLICIES (PUBLIC READ OF PUBLISHED; ADMIN-ONLY WRITE)
-- ============================================================================

DROP POLICY IF EXISTS "education_levels_read_all" ON public.education_levels;
CREATE POLICY "education_levels_read_all" ON public.education_levels
    FOR SELECT TO anon, authenticated USING (TRUE);

DROP POLICY IF EXISTS "education_levels_admin_write" ON public.education_levels;
CREATE POLICY "education_levels_admin_write" ON public.education_levels
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "subjects_read_published" ON public.subjects;
CREATE POLICY "subjects_read_published" ON public.subjects
    FOR SELECT TO anon, authenticated
    USING (status = 'published' OR public.is_admin());

DROP POLICY IF EXISTS "subjects_admin_write" ON public.subjects;
CREATE POLICY "subjects_admin_write" ON public.subjects
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "chapters_read_published" ON public.chapters;
CREATE POLICY "chapters_read_published" ON public.chapters
    FOR SELECT TO anon, authenticated
    USING (status = 'published' OR public.is_admin());

DROP POLICY IF EXISTS "chapters_admin_write" ON public.chapters;
CREATE POLICY "chapters_admin_write" ON public.chapters
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "topics_read_published" ON public.topics;
CREATE POLICY "topics_read_published" ON public.topics
    FOR SELECT TO anon, authenticated
    USING (status = 'published' OR public.is_admin());

DROP POLICY IF EXISTS "topics_admin_write" ON public.topics;
CREATE POLICY "topics_admin_write" ON public.topics
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "topic_prereqs_read_published" ON public.topic_prerequisites;
CREATE POLICY "topic_prereqs_read_published" ON public.topic_prerequisites
    FOR SELECT TO anon, authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.topics t
            WHERE t.id = topic_prerequisites.topic_id
              AND (t.status = 'published' OR public.is_admin())
        )
    );

DROP POLICY IF EXISTS "topic_prereqs_admin_write" ON public.topic_prerequisites;
CREATE POLICY "topic_prereqs_admin_write" ON public.topic_prerequisites
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "learning_objectives_read_published" ON public.learning_objectives;
CREATE POLICY "learning_objectives_read_published" ON public.learning_objectives
    FOR SELECT TO anon, authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.topics t
            WHERE t.id = learning_objectives.topic_id
              AND (t.status = 'published' OR public.is_admin())
        )
    );

DROP POLICY IF EXISTS "learning_objectives_admin_write" ON public.learning_objectives;
CREATE POLICY "learning_objectives_admin_write" ON public.learning_objectives
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "learning_materials_read_published" ON public.learning_materials;
CREATE POLICY "learning_materials_read_published" ON public.learning_materials
    FOR SELECT TO anon, authenticated
    USING (status = 'published' OR public.is_admin());

DROP POLICY IF EXISTS "learning_materials_admin_write" ON public.learning_materials;
CREATE POLICY "learning_materials_admin_write" ON public.learning_materials
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "curriculum_versions_admin_all" ON public.curriculum_versions;
CREATE POLICY "curriculum_versions_admin_all" ON public.curriculum_versions
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "assessments_read_published" ON public.assessments;
CREATE POLICY "assessments_read_published" ON public.assessments
    FOR SELECT TO anon, authenticated
    USING (status = 'published' OR public.is_admin());

DROP POLICY IF EXISTS "assessments_admin_write" ON public.assessments;
CREATE POLICY "assessments_admin_write" ON public.assessments
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "assessment_questions_read_published" ON public.assessment_questions;
CREATE POLICY "assessment_questions_read_published" ON public.assessment_questions
    FOR SELECT TO anon, authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.assessments a
            WHERE a.id = assessment_questions.assessment_id
              AND (a.status = 'published' OR public.is_admin())
        )
    );

DROP POLICY IF EXISTS "assessment_questions_admin_write" ON public.assessment_questions;
CREATE POLICY "assessment_questions_admin_write" ON public.assessment_questions
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

-- ============================================================================
-- 5. PRIVATE STUDENT ACADEMIC RECORDS (STRICTLY OWNER-ONLY, NO ADMIN BROWSE)
-- ============================================================================

DROP POLICY IF EXISTS "subject_enrollments_own" ON public.subject_enrollments;
CREATE POLICY "subject_enrollments_own" ON public.subject_enrollments
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "learning_plans_own" ON public.learning_plans;
CREATE POLICY "learning_plans_own" ON public.learning_plans
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "learning_plan_versions_own" ON public.learning_plan_versions;
CREATE POLICY "learning_plan_versions_own" ON public.learning_plan_versions
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "learning_plan_activities_own" ON public.learning_plan_activities;
CREATE POLICY "learning_plan_activities_own" ON public.learning_plan_activities
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "learning_sessions_own" ON public.learning_sessions;
CREATE POLICY "learning_sessions_own" ON public.learning_sessions
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "learning_history_own" ON public.learning_history;
CREATE POLICY "learning_history_own" ON public.learning_history
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "bookmarks_own" ON public.bookmarks;
CREATE POLICY "bookmarks_own" ON public.bookmarks
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "achievements_own" ON public.achievements;
CREATE POLICY "achievements_own" ON public.achievements
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "student_assessments_own" ON public.student_assessments;
CREATE POLICY "student_assessments_own" ON public.student_assessments
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "student_answers_own" ON public.student_answers;
CREATE POLICY "student_answers_own" ON public.student_answers
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "assessment_results_own" ON public.assessment_results;
CREATE POLICY "assessment_results_own" ON public.assessment_results
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "student_knowledge_profiles_own" ON public.student_knowledge_profiles;
CREATE POLICY "student_knowledge_profiles_own" ON public.student_knowledge_profiles
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "topic_mastery_own" ON public.topic_mastery;
CREATE POLICY "topic_mastery_own" ON public.topic_mastery
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "mastery_evidence_own" ON public.mastery_evidence;
CREATE POLICY "mastery_evidence_own" ON public.mastery_evidence
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "ai_conversations_own" ON public.ai_conversations;
CREATE POLICY "ai_conversations_own" ON public.ai_conversations
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "ai_messages_own" ON public.ai_messages;
CREATE POLICY "ai_messages_own" ON public.ai_messages
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "mentor_interactions_own" ON public.mentor_interactions;
CREATE POLICY "mentor_interactions_own" ON public.mentor_interactions
    FOR ALL TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

-- ============================================================================
-- 6. AI USAGE, PROVIDER CONFIG & AUDIT LOGS
-- ============================================================================

DROP POLICY IF EXISTS "ai_usage_own_insert" ON public.ai_usage_ledger;
CREATE POLICY "ai_usage_own_insert" ON public.ai_usage_ledger
    FOR INSERT TO authenticated
    WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS "ai_usage_own_select" ON public.ai_usage_ledger;
CREATE POLICY "ai_usage_own_select" ON public.ai_usage_ledger
    FOR SELECT TO authenticated
    USING (user_id = auth.uid() OR public.is_admin());

DROP POLICY IF EXISTS "ai_provider_config_read" ON public.ai_provider_config;
CREATE POLICY "ai_provider_config_read" ON public.ai_provider_config
    FOR SELECT TO authenticated USING (TRUE);

DROP POLICY IF EXISTS "ai_provider_config_admin_write" ON public.ai_provider_config;
CREATE POLICY "ai_provider_config_admin_write" ON public.ai_provider_config
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "curriculum_audit_admin_all" ON public.curriculum_audit_logs;
CREATE POLICY "curriculum_audit_admin_all" ON public.curriculum_audit_logs
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

DROP POLICY IF EXISTS "app_audit_insert_auth" ON public.app_audit_logs;
CREATE POLICY "app_audit_insert_auth" ON public.app_audit_logs
    FOR INSERT TO authenticated
    WITH CHECK (actor_id = auth.uid());

DROP POLICY IF EXISTS "app_audit_admin_select" ON public.app_audit_logs;
CREATE POLICY "app_audit_admin_select" ON public.app_audit_logs
    FOR SELECT TO authenticated
    USING (public.is_admin());

DROP POLICY IF EXISTS "system_config_admin_all" ON public.system_config;
CREATE POLICY "system_config_admin_all" ON public.system_config
    FOR ALL TO authenticated
    USING (public.is_admin())
    WITH CHECK (public.is_admin());

-- ============================================================================
-- 7. ADMIN AGGREGATE ANALYTICS FUNCTION (NO PRIVATE STUDENT CONVERSATIONS)
-- ============================================================================

CREATE OR REPLACE FUNCTION public.get_admin_aggregate_analytics()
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

    SELECT jsonb_build_object(
        'total_students', (SELECT COUNT(*) FROM public.profiles WHERE role = 'student'),
        'onboarded_students', (SELECT COUNT(*) FROM public.profiles WHERE role = 'student' AND onboarding_completed = TRUE),
        'published_subjects', (SELECT COUNT(*) FROM public.subjects WHERE status = 'published'),
        'published_topics', (SELECT COUNT(*) FROM public.topics WHERE status = 'published'),
        'draft_topics', (SELECT COUNT(*) FROM public.topics WHERE status IN ('draft', 'in_review')),
        'total_assessments_taken', (SELECT COUNT(*) FROM public.student_assessments),
        'total_ai_requests_24h', (SELECT COUNT(*) FROM public.ai_usage_ledger WHERE created_at >= NOW() - INTERVAL '24 hours'),
        'ai_quota_exhausted_24h', (SELECT COUNT(*) FROM public.ai_usage_ledger WHERE status = 'quota_exhausted' AND created_at >= NOW() - INTERVAL '24 hours')
    ) INTO result;

    RETURN result;
END;
$$;

REVOKE ALL ON FUNCTION public.get_admin_aggregate_analytics() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.get_admin_aggregate_analytics() TO authenticated;
