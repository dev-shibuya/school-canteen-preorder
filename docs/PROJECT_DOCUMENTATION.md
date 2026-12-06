# School Canteen Digital Pre-Ordering System (Obsidian Canteen)
## Complete Academic & Technical Project Documentation

---

## 1. Project Abstract

The **School Canteen Digital Pre-Ordering System (Obsidian Canteen)** is a full-stack web application designed to modernize school cafeteria operations by replacing long physical queues and manual cash handling with scheduled digital pre-ordering, cashless Razorpay payments, and QR-verified counter pickup. Built using **HTML5, CSS3, and Vanilla JavaScript** on the frontend, **Python (Flask REST API)** on the backend, **Supabase (PostgreSQL, Auth, Storage)** for data persistence and Row Level Security, and **Razorpay (Test Mode)** for payment verification, the platform serves three distinct user roles: **Students**, **Canteen Staff**, and **Administrators**. Through advance slot booking, real-time stock tracking, automated notifications, and demand/wastage analytics, the system saves students' break time, improves kitchen predictability, and minimizes food wastage.

---

## 2. Introduction

School canteens experience intense crowding during short break and lunch windows (`09:15 AM – 09:45 AM` and `12:15 PM – 12:45 PM`). Students often spend most of their break standing in line, only to discover that popular items have sold out. Simultaneously, canteen staff struggle to estimate daily demand, resulting in either over-preparation (food wastage) or under-preparation (lost sales). The **Obsidian Canteen** platform solves both sides of this problem by allowing students to pre-order up to 7 days in advance, pay digitally, and collect meals swiftly using a unique `SC-XXXXXX` verification code or QR pass.

---

## 3. Problem Statement

Traditional school canteen ordering suffers from:
1. **Severe Counter Congestion:** Hundreds of students ordering simultaneously during 30-minute break periods.
2. **Time Loss:** Students miss recess or arrive late to class due to queue delays.
3. **Unpredictable Food Demand:** Staff prepare food without advance order visibility, leading to spoilage and wastage.
4. **Slow Cash Handling:** Making change manually slows service and introduces accounting discrepancies.
5. **Lack of Transparency:** Students have no live visibility into item stock or order preparation status.

---

## 4. Objectives

1. Eliminate physical queues by introducing scheduled pickup windows (`Morning Break` & `Lunch Batch 1`).
2. Save student and staff time with fast menu filtering, cart management, and QR/code pickup verification.
3. Reduce food wastage by giving staff advance pre-order visibility and giving administrators demand-vs-stock alerts.
4. Provide secure cashless payments via Razorpay Test Mode (including UPI-compatible test flows) verified server-side via HMAC-SHA256 signatures.
5. Enforce strict data isolation and role-based access control (RBAC) across Student, Canteen Staff, and Admin modules.

---

## 5. Existing System vs. Proposed System

### Existing System (Manual Counter)
- Walk-up ordering and physical queues during breaks.
- Cash-only or unrecorded manual transactions.
- No advance slot reservation or stock visibility.
- No automated order tracking, notifications, or demand analytics.

### Proposed System (Obsidian Canteen Digital Pre-Ordering)
- Online menu browsing with category filters, search, ratings, and live stock counts.
- Scheduled pre-ordering (`15`-minute pre-order cutoff, `7`-day advance window, `30`-minute cancellation cutoff).
- Backend-verified Razorpay digital payments.
- Live 5-stage order tracking (`Pending -> Confirmed -> Preparing -> Ready for Pickup -> Completed`) and QR pickup verification.
- Dedicated Staff kitchen/counter portal and Admin analytics/governance dashboard.

---

## 6. Functional Requirements

### A. Student Module
- Register (always assigned `student` role), log in, log out, reset password, and manage profile.
- Browse food menu, filter by category, search by keyword, view stock and ratings.
- Manage shopping cart (`+`, `-`, remove, subtotal/total calculation).
- Select pickup date and slot (`Morning Break 09:15–09:45`, `Lunch Batch 1 12:15–12:45`), place pre-order, and pay via Razorpay.
- Track order status, view QR/pickup code, cancel eligible orders (`Pending`/`Confirmed` and `>= 30` mins prior), view payment history, read notifications, and review ordered items.

### B. Canteen Staff Module
- View incoming and daily orders filtered by status, pickup date, and pickup slot.
- Accept/reject orders and advance status (`Pending -> Confirmed -> Preparing -> Ready for Pickup -> Completed`, or `Cancelled`).
- Verify student pickup via `SC-XXXXXX` code / QR pass to mark orders `Completed`.
- Add, edit, enable/disable, restock, and delete/deactivate food items and categories, plus upload food images to Supabase Storage.
- View daily order counts and daily revenue summary.

### C. Admin Module
- View daily, weekly, and monthly revenue and order statistics.
- View popular food items and demand/wastage alerts.
- Manage user accounts, assign roles (`student`, `staff`, `admin`), and activate/deactivate accounts.
- Monitor all orders, payment transactions, and customer reviews.
- Configure system rules (`cancellation_cutoff_minutes`, `preorder_cutoff_minutes`, `max_advance_days`, `canteen_open`) and pickup slots.

---

## 7. Non-Functional Requirements

- **Security:** `SUPABASE_SERVICE_ROLE_KEY` and `RAZORPAY_KEY_SECRET` remain strictly server-side; backend validates all prices, stock, roles, and HMAC-SHA256 payment signatures; Supabase RLS provides database-level isolation.
- **Usability & UI Consistency:** **Obsidian Dining** dark luxury theme (`#090A09`, `#171714`, `#B1945E`, `#D5BE91`, `#F0E9DC`, `#513729`) with responsive mobile/tablet/desktop layouts, toast alerts, confirmation modals, spinners, and empty states.
- **Reliability:** Idempotency keys prevent duplicate order submissions; stock deduction and cancellation restoration maintain inventory accuracy.
- **Maintainability:** Modular Flask Blueprints (`auth`, `menu`, `orders`, `payments`, `staff`, `admin`), service layer, and separated frontend ES/script modules.

---

## 8. Hardware and Software Requirements

### Hardware Requirements (Development & Client)
- Processor: Dual-core 2.0 GHz or higher
- RAM: 4 GB minimum (8 GB recommended)
- Storage: 500 MB free disk space
- Network: Broadband internet for Supabase, Razorpay, and Render cloud services

### Software Requirements
- OS: Windows 10/11 (Development), Linux (Render Production)
- Backend Runtime: Python 3.11+ (tested on Python 3.15.2), Flask 3.1.0, Gunicorn 23.0.0
- Frontend: HTML5, CSS3, Vanilla JavaScript (ES6+)
- Database & Auth: Supabase (PostgreSQL + GoTrue Auth + Storage)
- Payment Gateway: Razorpay Test Mode API
- Version Control & Hosting: Git, GitHub, Render

---

## 9. System Architecture

```mermaid
flowchart TD
    Browser["User Browser (HTML5 / CSS3 / Vanilla JS)"] -->|"REST API + Bearer JWT"| Flask["Flask REST API Backend (Python)"]
    Browser -->|"Razorpay Checkout Modal"| RzpClient["Razorpay Test Checkout"]
    Flask -->|"Verify JWT & Auth"| SupaAuth["Supabase Auth"]
    Flask -->|"CRUD via Service Role"| SupaDB["Supabase PostgreSQL + RLS"]
    Flask -->|"Upload / Public URL"| SupaStore["Supabase Storage (food-images)"]
    Flask -->|"Create Order & Verify HMAC"| RzpAPI["Razorpay Orders API"]
    RzpClient -->|"Payment Proof"| Browser
    Browser -->|"POST /api/payments/verify"| Flask
```

---

## 10. Database Design & ER Diagram

The database contains **11 normalized PostgreSQL tables** (`profiles`, `categories`, `food_items`, `pickup_slots`, `orders`, `order_items`, `payments`, `reviews`, `notifications`, `pickup_verifications`, `system_settings`) with Row Level Security enabled on every table (`rowsecurity = true`), `SECURITY DEFINER` role helper (`get_my_role()`), and anti-escalation triggers (`handle_new_user()`, `protect_profile_role_change()`).

```mermaid
erDiagram
    PROFILES ||--o{ ORDERS : places
    PROFILES ||--o{ PAYMENTS : makes
    PROFILES ||--o{ REVIEWS : writes
    PROFILES ||--o{ NOTIFICATIONS : receives
    PROFILES ||--o{ PICKUP_VERIFICATIONS : verifies
    CATEGORIES ||--o{ FOOD_ITEMS : contains
    FOOD_ITEMS ||--o{ ORDER_ITEMS : included_in
    FOOD_ITEMS ||--o{ REVIEWS : receives
    PICKUP_SLOTS ||--o{ ORDERS : scheduled_for
    ORDERS ||--|{ ORDER_ITEMS : consists_of
    ORDERS ||--o{ PAYMENTS : settled_by
    ORDERS ||--|| PICKUP_VERIFICATIONS : verified_with
```

---

## 11. Use-Case Diagram

```mermaid
flowchart LR
    Student((Student))
    Staff((Canteen Staff))
    Admin((Administrator))

    UC1["Register / Login"]
    UC2["Browse & Search Menu"]
    UC3["Manage Cart & Pre-Order"]
    UC4["Pay via Razorpay"]
    UC5["Track Order & View QR"]
    UC6["Cancel Eligible Order"]
    UC7["Update Order Status"]
    UC8["Verify Pickup QR/Code"]
    UC9["Manage Menu & Stock"]
    UC10["Manage Users & Roles"]
    UC11["View Sales & Wastage Reports"]
    UC12["Configure Rules & Slots"]

    Student --> UC1
    Student --> UC2
    Student --> UC3
    Student --> UC4
    Student --> UC5
    Student --> UC6

    Staff --> UC1
    Staff --> UC7
    Staff --> UC8
    Staff --> UC9

    Admin --> UC1
    Admin --> UC9
    Admin --> UC10
    Admin --> UC11
    Admin --> UC12
```

---

## 12. Data Flow Diagram (Level 1)

```mermaid
flowchart TD
    S["Student"] -->|"1. Cart + Slot + Date"| P1["Order Validation Process (Flask)"]
    P1 -->|"2. Check Stock & Cutoffs"| DB1[("PostgreSQL: food_items, pickup_slots, system_settings")]
    P1 -->|"3. Create Pending Order + Code"| DB2[("PostgreSQL: orders, order_items, pickup_verifications")]
    P1 -->|"4. Create Razorpay Order"| RZP["Razorpay API"]
    S -->|"5. Complete Payment"| RZP
    S -->|"6. Payment ID + Signature"| P2["Payment Verification Process (Flask)"]
    P2 -->|"7. Verify HMAC & Confirm Order"| DB3[("PostgreSQL: payments, orders, notifications")]
    ST["Canteen Staff"] -->|"8. Scan/Enter Code"| P3["Pickup Verification Process"]
    P3 -->|"9. Mark Completed"| DB2
```

---

## 13. Implementation Details

- **Backend (`backend/app/`):**
  - 6 modular Flask Blueprints registering **47 REST API endpoints**.
  - `supabase_client.py` communicates cleanly with Supabase Auth, PostgREST, and Storage.
  - `auth_middleware.py` verifies Bearer JWTs and reads authoritative roles from `profiles`.
  - `order_service.py` enforces IST (`+05:30`) slot cutoffs, stock deduction/restoration, and pure-Python SVG QR code generation (`qrcode.image.svg.SvgPathImage`).
  - `payment_routes.py` integrates Razorpay Orders API and `hmac.compare_digest` SHA-256 verification.
- **Frontend (`frontend/`):**
  - 12 HTML5 pages (`index.html`, `login.html`, `register.html`, `reset-password.html`, `menu.html`, `cart.html`, `checkout.html`, `orders.html`, `student-dashboard.html`, `profile.html`, `staff-dashboard.html`, `admin-dashboard.html`).
  - Shared **Obsidian Dining** stylesheet (`styles.css`) and 10 Vanilla JS modules.

---

## 14. Testing Documentation

Automated backend test suites (`backend/tests/test_phases_6_to_9.py` and `backend/tests/test_phases_10_to_11.py`) were executed using `python -m unittest discover -s tests -v`:

| Test Suite | Scope Covered | Result |
| :--- | :--- | :--- |
| `test_phases_6_to_9.py` | Missing auth token (`401`), student RBAC block (`403`), inactive account (`403`), pickup cutoff rules (`15m`/`30m`/`7d`), blocked cancel on `Preparing` order, Razorpay HMAC valid vs. tampered rejection | **6 Passed** |
| `test_phases_10_to_11.py` | JSON `404`/`405` error handlers, staff valid/invalid status transitions, pickup QR verification & reuse prevention, soft-deactivation of ordered food items, admin self-demotion guard, settings integer validation, dashboard analytics & wastage alerts | **6 Passed** |
| **Total** | **All Automated Unit & API Route Tests** | **12 Passed in 0.210s (OK)** |

*(Note: Automated tests mock the external Supabase HTTP client to run deterministically offline; live end-to-end verification against Supabase and Razorpay Test Mode is performed using the interactive checklists.)*

---

## 15. Screenshots Checklist (For Final Report Submission)

Capture and insert screenshots of the following screens into your academic report:
1. Landing Page (`index.html`) showing Obsidian Dining hero & pickup slots.
2. Login & Student Registration Pages.
3. Food Menu (`menu.html`) with category filter and search results.
4. Shopping Cart (`cart.html`) and Checkout (`checkout.html`) with slot selector.
5. Razorpay Test Checkout modal (UPI / Test Card view).
6. Student Orders Page (`orders.html`) showing 5-step tracker & QR verification modal.
7. Student Dashboard (`student-dashboard.html`) with notifications.
8. Canteen Staff Dashboard (`staff-dashboard.html`) showing order queue, pickup code verifier, and menu table.
9. Admin Dashboard (`admin-dashboard.html`) showing daily/weekly/monthly KPIs, popular items, wastage alerts, and user role table.
10. Supabase Table Editor & RLS enabled view.

---

## 16. Results

The implemented **Obsidian Canteen** application successfully satisfies all planned functional, security, and architectural objectives:
- Students can browse, filter, pre-order, pay securely, track orders live, cancel within policy, and collect food via QR verification.
- Canteen staff can manage kitchen workflows, inventory, and counter pickups in real time.
- Administrators have complete oversight over users, roles, transactions, system rules, sales metrics, and wastage alerts.

---

## 17. Future Enhancements

1. **Automated Refund API Integration:** Trigger Razorpay Refunds API automatically upon eligible student cancellations.
2. **Real-Time WebSockets:** Use Supabase Realtime subscriptions so Staff and Student dashboards refresh instantaneously without manual reloads.
3. **Dietary & Allergen Tags:** Add vegetarian/vegan/allergen badges and nutritional info per dish.
4. **SMS / WhatsApp / Push Notifications:** Alert students automatically when status changes to `Ready for Pickup`.

---

## 18. Conclusion

The **School Canteen Digital Pre-Ordering System** demonstrates how a clean, framework-free frontend paired with a modular Python Flask REST API, Supabase PostgreSQL/Auth/RLS, and Razorpay payment verification can eliminate cafeteria bottlenecks, reduce food wastage, and deliver a secure, modern campus dining experience.

---

## 19. Presentation Outline & Live Demonstration Workflow

### 8-Slide Presentation Outline
1. **Title & Problem Statement:** Campus queue congestion and canteen wastage.
2. **Objectives & Scope:** Time savings, cashless security, wastage reduction.
3. **System Architecture:** Browser -> Flask API -> Supabase & Razorpay.
4. **Database Design & Security:** 11 tables, ER diagram, RLS + triggers + HMAC verification.
5. **UI/UX Design:** Obsidian Dining design system & responsive layouts.
6. **Key Workflows:** Pre-order cutoffs (`15m` / `30m` / `7d`), QR pickup, staff/admin controls.
7. **Testing & Deployment:** 12 automated tests + Render deployment architecture.
8. **Live Demo & Future Scope.**

### 5-Minute Live Demo Script
1. **Student Flow (2 min):** Open `index.html` -> `menu.html` -> add 2 items -> `checkout.html` (select `Morning Break` or `Lunch Batch 1` for tomorrow) -> complete Razorpay Test UPI (`success@razorpay`) -> show `Confirmed` order & QR code on `orders.html`.
2. **Staff Flow (1.5 min):** Log in as Staff -> move order to `Preparing` -> `Ready for Pickup` -> switch to **Verify Pickup** tab -> enter `SC-XXXXXX` code -> confirm order moves to `Completed`.
3. **Admin Flow (1.5 min):** Log in as Admin -> show daily/weekly/monthly revenue KPIs, popular items, wastage watch, user role selector, and configurable cutoff settings.
