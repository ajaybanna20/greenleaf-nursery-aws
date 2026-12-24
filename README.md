# GreenLeaf Nursery — AWS Inventory & Order Reservations

A production-style, full-stack **Nursery Inventory & Order Reservation** web application hosted on **AWS EC2 + CloudFront (HTTPS)** and backed by **Amazon DynamoDB** with atomic multi-item transactions, role-based access control (RBAC), and automated reservation expiry.

**Live Demo:** https://d3q0m07a3mlf52.cloudfront.net

## Architecture & AWS Stack
- **Compute:** AWS EC2 (ap-south-1, Mumbai) running Flask via systemd (nursery-api.service)
- **CDN & HTTPS:** AWS CloudFront (Redirect HTTP to HTTPS, CachingDisabled for live API data)
- **Database:** Amazon DynamoDB (4 tables: nursery-inventory, nursery-reservations, nursery-stock-history, nursery_users)
- **Security:** Least-privilege IAM role (NurseryEC2DynamoDBRole), SECRET_KEY isolated in /etc/nursery-api.env (chmod 600), salted password hashing (werkzeug.security), @login_required / @staff_required route guards, and IDOR ownership protection
- **Background Worker:** Automated run_expiry.py cron job (every 15 min) releasing expired reservations back to live inventory

## Key Backend Features
- **Atomic Multi-Item Reservations:** DynamoDB transactions prevent two customers from claiming the last pot simultaneously.
- **Role-Based Access Control (RBAC):** Separate **Staff Operations** and **Customer Shopping** panels — customers cannot view internal catalog value, warehouse totals, audit logs, or other users' orders.
- **Stock Corrections & Audit Trail:** Full stock adjustment workflow (+ / -) with mandatory reason logged to nursery-stock-history.
- **Automated Expiry:** Expired RESERVED orders automatically release stock back to DynamoDB.

## Frontend & Customer Experience
- Clean modern SaaS UI (**Plus Jakarta Sans**, emerald palette, full **Light / Dark Mode**)
- **Storefront:** Hero live-stats banner, 4-pillar trust strip, category + need-based filters (Air Purifying, Vastu Friendly, Pet Safe, Low Water, Full Sun, Medicinal), care micro-bars, "Why It's Special?" details modal with fun facts & FAQs, and **Reserve Together** bundles
- **Reservations & Tracking:** 4-card KPI hub, 3-step Active Pickup Tracker, printable receipts, **One-Click Reorder**, and **Gift a Plant** printable digital gift card
- **Customer Tools:** **Wishlist**, **Bundles & Combos**, **Plant Care Guide**, **Symptom Doctor**, **Seasonal Planting Calendar (India/Rajasthan)**, **Balcony Budget Planner**, **Help & FAQ**
- **Account & Profile:** 10 custom botanical preset avatars (saved to DynamoDB via PUT /api/auth/avatar), photo upload, password strength meter, and **Green Impact Score** level badges

## Author
**Ajay Singh** — https://github.com/ajaybanna20/greenleaf-nursery-aws
