-- ============================================================================
-- School Canteen Digital Pre-Ordering System
-- File: database/rls_policies.sql
-- Purpose: Row Level Security (RLS) policies & Storage bucket policies
-- Run this SECOND (after schema.sql) in the Supabase SQL Editor.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. ENABLE RLS ON ALL PUBLIC TABLES
-- ----------------------------------------------------------------------------
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.food_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pickup_slots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pickup_verifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_settings ENABLE ROW LEVEL SECURITY;

-- ----------------------------------------------------------------------------
-- 2. PROFILES POLICIES
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "profiles_select_own_or_admin_staff" ON public.profiles;
CREATE POLICY "profiles_select_own_or_admin_staff"
ON public.profiles FOR SELECT
USING (
    auth.uid() = id
    OR public.get_my_role() IN ('staff', 'admin')
);

DROP POLICY IF EXISTS "profiles_update_own_or_admin" ON public.profiles;
CREATE POLICY "profiles_update_own_or_admin"
ON public.profiles FOR UPDATE
USING (
    auth.uid() = id
    OR public.get_my_role() = 'admin'
)
WITH CHECK (
    auth.uid() = id
    OR public.get_my_role() = 'admin'
);

-- ----------------------------------------------------------------------------
-- 3. CATEGORIES POLICIES (Public read, Staff/Admin manage)
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "categories_select_all" ON public.categories;
CREATE POLICY "categories_select_all"
ON public.categories FOR SELECT
USING (true);

DROP POLICY IF EXISTS "categories_manage_staff_admin" ON public.categories;
CREATE POLICY "categories_manage_staff_admin"
ON public.categories FOR ALL
USING (public.get_my_role() IN ('staff', 'admin'))
WITH CHECK (public.get_my_role() IN ('staff', 'admin'));

-- ----------------------------------------------------------------------------
-- 4. FOOD ITEMS POLICIES (Public read, Staff/Admin manage)
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "food_items_select_all" ON public.food_items;
CREATE POLICY "food_items_select_all"
ON public.food_items FOR SELECT
USING (true);

DROP POLICY IF EXISTS "food_items_manage_staff_admin" ON public.food_items;
CREATE POLICY "food_items_manage_staff_admin"
ON public.food_items FOR ALL
USING (public.get_my_role() IN ('staff', 'admin'))
WITH CHECK (public.get_my_role() IN ('staff', 'admin'));

-- ----------------------------------------------------------------------------
-- 5. PICKUP SLOTS POLICIES (Public read, Admin manage)
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "pickup_slots_select_all" ON public.pickup_slots;
CREATE POLICY "pickup_slots_select_all"
ON public.pickup_slots FOR SELECT
USING (true);

DROP POLICY IF EXISTS "pickup_slots_manage_admin" ON public.pickup_slots;
CREATE POLICY "pickup_slots_manage_admin"
ON public.pickup_slots FOR ALL
USING (public.get_my_role() = 'admin')
WITH CHECK (public.get_my_role() = 'admin');

-- ----------------------------------------------------------------------------
-- 6. ORDERS POLICIES
-- Students read only their own orders; Staff/Admin read & update all orders.
-- Order creation & cancellation are executed by Flask backend (service_role)
-- after server-side price, stock, and cutoff validation.
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "orders_select_own_or_staff_admin" ON public.orders;
CREATE POLICY "orders_select_own_or_staff_admin"
ON public.orders FOR SELECT
USING (
    auth.uid() = user_id
    OR public.get_my_role() IN ('staff', 'admin')
);

DROP POLICY IF EXISTS "orders_update_staff_admin" ON public.orders;
CREATE POLICY "orders_update_staff_admin"
ON public.orders FOR UPDATE
USING (public.get_my_role() IN ('staff', 'admin'))
WITH CHECK (public.get_my_role() IN ('staff', 'admin'));

-- ----------------------------------------------------------------------------
-- 7. ORDER ITEMS POLICIES
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "order_items_select_own_or_staff_admin" ON public.order_items;
CREATE POLICY "order_items_select_own_or_staff_admin"
ON public.order_items FOR SELECT
USING (
    EXISTS (
        SELECT 1 FROM public.orders o
        WHERE o.id = order_items.order_id
          AND (o.user_id = auth.uid() OR public.get_my_role() IN ('staff', 'admin'))
    )
);

-- ----------------------------------------------------------------------------
-- 8. PAYMENTS POLICIES
-- Students can view their own payments; Admin can view all payments.
-- Only Flask backend (service_role) writes/updates payment records.
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "payments_select_own_or_admin" ON public.payments;
CREATE POLICY "payments_select_own_or_admin"
ON public.payments FOR SELECT
USING (
    auth.uid() = user_id
    OR public.get_my_role() = 'admin'
);

-- ----------------------------------------------------------------------------
-- 9. REVIEWS POLICIES
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "reviews_select_all" ON public.reviews;
CREATE POLICY "reviews_select_all"
ON public.reviews FOR SELECT
USING (true);

DROP POLICY IF EXISTS "reviews_insert_own" ON public.reviews;
CREATE POLICY "reviews_insert_own"
ON public.reviews FOR INSERT
WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "reviews_update_own" ON public.reviews;
CREATE POLICY "reviews_update_own"
ON public.reviews FOR UPDATE
USING (auth.uid() = user_id)
WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "reviews_delete_own_or_admin" ON public.reviews;
CREATE POLICY "reviews_delete_own_or_admin"
ON public.reviews FOR DELETE
USING (
    auth.uid() = user_id
    OR public.get_my_role() = 'admin'
);

-- ----------------------------------------------------------------------------
-- 10. NOTIFICATIONS POLICIES
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "notifications_select_own" ON public.notifications;
CREATE POLICY "notifications_select_own"
ON public.notifications FOR SELECT
USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "notifications_update_own" ON public.notifications;
CREATE POLICY "notifications_update_own"
ON public.notifications FOR UPDATE
USING (auth.uid() = user_id)
WITH CHECK (auth.uid() = user_id);

-- ----------------------------------------------------------------------------
-- 11. PICKUP VERIFICATIONS POLICIES
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "pickup_verifications_select_own_or_staff_admin" ON public.pickup_verifications;
CREATE POLICY "pickup_verifications_select_own_or_staff_admin"
ON public.pickup_verifications FOR SELECT
USING (
    public.get_my_role() IN ('staff', 'admin')
    OR EXISTS (
        SELECT 1 FROM public.orders o
        WHERE o.id = pickup_verifications.order_id
          AND o.user_id = auth.uid()
    )
);

DROP POLICY IF EXISTS "pickup_verifications_update_staff_admin" ON public.pickup_verifications;
CREATE POLICY "pickup_verifications_update_staff_admin"
ON public.pickup_verifications FOR UPDATE
USING (public.get_my_role() IN ('staff', 'admin'))
WITH CHECK (public.get_my_role() IN ('staff', 'admin'));

-- ----------------------------------------------------------------------------
-- 12. SYSTEM SETTINGS POLICIES
-- ----------------------------------------------------------------------------
DROP POLICY IF EXISTS "system_settings_select_authenticated" ON public.system_settings;
CREATE POLICY "system_settings_select_authenticated"
ON public.system_settings FOR SELECT
USING (auth.role() = 'authenticated' OR public.get_my_role() = 'admin');

DROP POLICY IF EXISTS "system_settings_manage_admin" ON public.system_settings;
CREATE POLICY "system_settings_manage_admin"
ON public.system_settings FOR ALL
USING (public.get_my_role() = 'admin')
WITH CHECK (public.get_my_role() = 'admin');

-- ----------------------------------------------------------------------------
-- 13. SUPABASE STORAGE BUCKET & POLICIES FOR FOOD IMAGES
-- ----------------------------------------------------------------------------
INSERT INTO storage.buckets (id, name, public)
VALUES ('food-images', 'food-images', true)
ON CONFLICT (id) DO NOTHING;

DROP POLICY IF EXISTS "food_images_public_read" ON storage.objects;
CREATE POLICY "food_images_public_read"
ON storage.objects FOR SELECT
USING (bucket_id = 'food-images');

DROP POLICY IF EXISTS "food_images_staff_admin_insert" ON storage.objects;
CREATE POLICY "food_images_staff_admin_insert"
ON storage.objects FOR INSERT
WITH CHECK (
    bucket_id = 'food-images'
    AND public.get_my_role() IN ('staff', 'admin')
);

DROP POLICY IF EXISTS "food_images_staff_admin_update" ON storage.objects;
CREATE POLICY "food_images_staff_admin_update"
ON storage.objects FOR UPDATE
USING (
    bucket_id = 'food-images'
    AND public.get_my_role() IN ('staff', 'admin')
);

DROP POLICY IF EXISTS "food_images_staff_admin_delete" ON storage.objects;
CREATE POLICY "food_images_staff_admin_delete"
ON storage.objects FOR DELETE
USING (
    bucket_id = 'food-images'
    AND public.get_my_role() IN ('staff', 'admin')
);
