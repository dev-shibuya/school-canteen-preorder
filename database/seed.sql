-- ============================================================================
-- School Canteen Digital Pre-Ordering System
-- File: database/seed.sql
-- Purpose: Initial pickup slots, system rules, sample categories, & menu items
-- Run this THIRD (after rls_policies.sql) in the Supabase SQL Editor.
-- ============================================================================

-- 1. Pickup Slots (Matches approved school schedule)
INSERT INTO public.pickup_slots (slot_name, start_time, end_time, max_capacity, is_active)
VALUES
    ('Morning Break', '09:15:00', '09:45:00', 80, true),
    ('Lunch Batch 1', '12:15:00', '12:45:00', 120, true)
ON CONFLICT (slot_name) DO UPDATE
SET start_time = EXCLUDED.start_time,
    end_time = EXCLUDED.end_time,
    max_capacity = EXCLUDED.max_capacity,
    is_active = EXCLUDED.is_active;

-- 2. System Settings (Approved ordering & cancellation rules)
INSERT INTO public.system_settings (key, value, description)
VALUES
    ('cancellation_cutoff_minutes', '30', 'Minimum minutes before slot start time when a student can cancel'),
    ('preorder_cutoff_minutes', '15', 'Minimum minutes before slot start time required to place a pre-order'),
    ('max_advance_days', '7', 'Maximum number of days in advance a student can pre-order'),
    ('canteen_open', 'true', 'Global toggle to pause or resume pre-ordering')
ON CONFLICT (key) DO UPDATE
SET value = EXCLUDED.value,
    description = EXCLUDED.description;

-- 3. Sample Food Categories
INSERT INTO public.categories (category_name, description, is_active)
VALUES
    ('Hot Meals', 'Freshly prepared main plates, rice bowls, and warm classics', true),
    ('Sandwiches & Wraps', 'Grilled sandwiches, toasted paninis, and fresh wraps', true),
    ('Snacks & Sides', 'Light bites, baked samosas, cutlets, and fruit cups', true),
    ('Beverages', 'Fresh juices, buttermilk, cold coffee, and hot drinks', true)
ON CONFLICT (category_name) DO NOTHING;

-- 4. Sample Food Items (linked to categories above)
INSERT INTO public.food_items (category_id, name, description, price, image_url, is_available, stock_quantity)
SELECT c.id, v.name, v.description, v.price, v.image_url, true, v.stock_quantity
FROM (
    VALUES
        ('Hot Meals', 'Paneer Tikka Rice Bowl', 'Spiced grilled paneer served over fragrant jeera rice with mint chutney.', 95.00, '', 35),
        ('Hot Meals', 'Classic Masala Dosa', 'Crisp golden dosa stuffed with spiced potato masala, coconut chutney, and sambar.', 70.00, '', 40),
        ('Sandwiches & Wraps', 'Herb Grilled Cheese Panini', 'Toasted sourdough panini with cheddar, mozzarella, and roasted bell peppers.', 65.00, '', 30),
        ('Sandwiches & Wraps', 'Crispy Veg Kathi Roll', 'Whole-wheat wrap filled with crunchy veggies, paneer, and tangy sauces.', 75.00, '', 25),
        ('Snacks & Sides', 'Baked Golden Samosa (2 Pcs)', 'Flaky baked pastry filled with spiced potatoes and green peas.', 35.00, '', 60),
        ('Snacks & Sides', 'Seasonal Fresh Fruit Cup', 'Chilled watermelon, pineapple, papaya, and pomegranate bowl.', 45.00, '', 30),
        ('Beverages', 'Iced Belgian Cold Coffee', 'Chilled espresso blended with milk and dark cocoa.', 55.00, '', 45),
        ('Beverages', 'Fresh Mint Lemonade', 'Sparkling lime cooler infused with garden mint.', 30.00, '', 50)
) AS v(category_name, name, description, price, image_url, stock_quantity)
JOIN public.categories c ON c.category_name = v.category_name
WHERE NOT EXISTS (
    SELECT 1 FROM public.food_items f WHERE f.name = v.name
);
