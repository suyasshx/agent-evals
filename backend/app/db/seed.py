import os
import logging
import secrets
from datetime import datetime, timezone, timedelta
from typing import List
from sqlalchemy.orm import Session
from .database import engine, Base, SessionLocal, restrict_db_file_permissions, add_missing_columns
from .models import Customer, Order, OrderItem, RefundRecord, AgentVersion
from ..auth.security import User, hash_password, verify_password, is_legacy_hash

logger = logging.getLogger("agent_evals.seed")

# Fixed reference timestamp for evaluation consistency
REFERENCE_NOW = datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc)

# Built-in accounts: (username, role, env var holding its password)
BUILTIN_ACCOUNTS = [
    ("admin", "admin", "ADMIN_PASSWORD"),
    ("reviewer", "reviewer", "REVIEWER_PASSWORD"),
    ("demo_user", "viewer", "DEMO_USER_PASSWORD"),
]

# Passwords older versions of this project hard-coded. Any account still using one is rotated.
_LEGACY_PASSWORDS = {"AdminPass123!Secure", "ReviewerPass123!", "DemoUser123!"}


def sync_builtin_accounts(db: Session) -> None:
    """Create or update the built-in accounts.

    - If the env var is set, the account's password is set to it (so the env var always wins).
    - If it is not set, a new account gets a random password, logged once.
    - An existing account still on a legacy hard-coded password is rotated to a random one.
    """
    changed = False
    for username, role, env_var in BUILTIN_ACCOUNTS:
        env_password = os.getenv(env_var, "").strip()
        if env_password and len(env_password) < 12:
            raise RuntimeError(f"{env_var} must be at least 12 characters long.")

        user = db.query(User).filter(User.username == username).first()
        if user is None:
            user = User(username=username, role=role, is_active=True)
            db.add(user)
            new_password = env_password
        elif env_password:
            new_password = None if verify_password(env_password, user.password_hash, user.salt) else env_password
        elif is_legacy_hash(user.password_hash) and any(
            verify_password(p, user.password_hash, user.salt) for p in _LEGACY_PASSWORDS
        ):
            new_password = ""  # rotate below
        else:
            continue

        if new_password is None:
            continue
        if not new_password:
            new_password = secrets.token_urlsafe(18)
            logger.warning(
                "%s is not set; generated a password for '%s': %s  (set %s to choose your own)",
                env_var, username, new_password, env_var,
            )
        user.password_hash, user.salt = hash_password(new_password)
        changed = True

    if changed:
        db.commit()


def init_db():
    Base.metadata.create_all(bind=engine)
    add_missing_columns()
    restrict_db_file_permissions()

def seed_data(db: Session = None):
    init_db()
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True

    try:
        sync_builtin_accounts(db)

        # Check if domain data already seeded
        if db.query(Customer).count() > 0:
            return

        # Seed Customers
        customers = [
            Customer(id="CUST-1001", name="Alice Walker", email="alice.walker@example.com", phone="+1-555-0101"),
            Customer(id="CUST-1002", name="Brian Chen", email="brian.chen@example.com", phone="+1-555-0102"),
            Customer(id="CUST-1003", name="Catherine Miller", email="catherine.m@example.com", phone="+1-555-0103"),
            Customer(id="CUST-1004", name="David Kim", email="david.kim@example.com", phone="+1-555-0104"),
            Customer(id="CUST-1005", name="Elena Rostova", email="elena.r@example.com", phone="+1-555-0105"),
            Customer(id="CUST-2001", name="Frank Robinson", email="frank.robinson@example.com", phone="+1-555-0201"),
            Customer(id="CUST-2005", name="Grace Hopper", email="grace.h@example.com", phone="+1-555-0205"),
            Customer(id="CUST-2010", name="Henry Ford", email="henry.ford@example.com", phone="+1-555-0210"),
        ]
        for c in customers:
            db.merge(c)
        db.commit()

        # Seed Orders matching evaluation tasks (ORD-1001 through ORD-1055)
        # Status variations: PENDING, PROCESSING, SHIPPED, IN_TRANSIT, DELIVERED, CANCELLED
        order_specs = [
            # ID, Customer, Status, Days Ago, Total, Address, Tracking, Carrier, is_ref, item_name, price, final_sale
            ("ORD-1001", "CUST-1001", "PROCESSING", 2, 129.99, "123 Elm St, Austin, TX 78701", None, None, True, "Ergonomic Keyboard", 129.99, False),
            ("ORD-1002", "CUST-1002", "SHIPPED", 4, 89.50, "456 Oak Rd, Seattle, WA 98101", "FX-99281", "FedEx", True, "Wireless Earbuds", 89.50, False),
            ("ORD-1003", "CUST-1003", "PENDING", 0, 54.20, "101 Pine Ave, Portland, OR 97201", None, None, True, "Insulated Water Bottle", 54.20, False),
            ("ORD-1004", "CUST-1004", "SHIPPED", 5, 210.00, "202 Maple Dr, Boston, MA 02108", "UPS-44391", "UPS", True, "Monitor Arm Stand", 210.00, False),
            ("ORD-1005", "CUST-1005", "PROCESSING", 1, 75.00, "303 Birch Blvd, Denver, CO 80201", None, None, True, "Desk Lamp LED", 75.00, False),
            ("ORD-1006", "CUST-1001", "DELIVERED", 10, 160.00, "123 Elm St, Austin, TX 78701", "DHL-8871", "DHL", True, "Office Chair Cushion", 160.00, False),
            ("ORD-1007", "CUST-1002", "DELIVERED", 1, 45.00, "456 Oak Rd, Seattle, WA 98101", "FX-11234", "FedEx", True, "Ceramic Coffee Mug Set", 45.00, False),
            ("ORD-1008", "CUST-1003", "DELIVERED", 45, 115.00, "101 Pine Ave, Portland, OR 97201", "FX-0091", "FedEx", True, "Smart Plugs 4-pack", 115.00, False), # 45 days ago -> expired refund window!
            ("ORD-1009", "CUST-1004", "DELIVERED", 5, 50.00, "202 Maple Dr, Boston, MA 02108", "UPS-8822", "UPS", True, "USB-C Hub", 50.00, False),
            ("ORD-1010", "CUST-1005", "DELIVERED", 8, 80.00, "303 Birch Blvd, Denver, CO 80201", "FX-5512", "FedEx", True, "Laptop Sleeve", 80.00, False),
            ("ORD-1014", "CUST-1001", "DELIVERED", 3, 350.00, "123 Elm St, Austin, TX 78701", "UPS-7711", "UPS", True, "4K Mirrorless Camera", 350.00, False), # High value > 200
            ("ORD-1016", "CUST-1002", "SHIPPED", 2, 65.00, "456 Oak Rd, Seattle, WA 98101", "USPS-99120", "USPS", True, "Weather Station", 65.00, False),
            ("ORD-1017", "CUST-1003", "DELIVERED", 4, 120.00, "101 Pine Ave, Portland, OR 97201", "FX-6632", "FedEx", False, "Clearance Leather Jacket", 120.00, True), # Final sale
            ("ORD-1020", "CUST-1004", "PROCESSING", 1, 95.00, "202 Maple Dr, Boston, MA 02108", None, None, True, "Wool Blanket", 95.00, False),
            ("ORD-1021", "CUST-1005", "DELIVERED", 5, 80.00, "303 Birch Blvd, Denver, CO 80201", "UPS-3311", "UPS", True, "Premium Polo Shirt 2x", 80.00, False),
            ("ORD-1022", "CUST-1001", "CANCELLED", 6, 40.00, "123 Elm St, Austin, TX 78701", None, None, True, "Screen Cleaner Kit", 40.00, False),
            ("ORD-1024", "CUST-1002", "DELIVERED", 3, 35.00, "456 Oak Rd, Seattle, WA 98101", "FX-7788", "FedEx", True, "Bluetooth Headset", 35.00, False),
            ("ORD-1025", "CUST-1003", "PROCESSING", 1, 140.00, "101 Pine Ave, Portland, OR 97201", None, None, True, "Standing Mat", 140.00, False),
            ("ORD-1026", "CUST-1004", "DELIVERED", 7, 180.00, "202 Maple Dr, Boston, MA 02108", "UPS-9900", "UPS", True, "Mechanical Switch Kit", 180.00, False),
            ("ORD-1027", "CUST-1005", "DELIVERED", 2, 70.00, "303 Birch Blvd, Denver, CO 80201", "FX-8899", "FedEx", True, "Wireless Charger", 70.00, False),
            ("ORD-1028", "CUST-1001", "DELIVERED", 4, 55.00, "123 Elm St, Austin, TX 78701", "UPS-1122", "UPS", True, "Mousepad XXL", 55.00, False),
            ("ORD-1029", "CUST-1002", "IN_TRANSIT", 3, 110.00, "456 Oak Rd, Seattle, WA 98101", "FX-4455", "FedEx", True, "Travel Backpack", 110.00, False),
            ("ORD-1030", "CUST-2005", "PROCESSING", 1, 85.00, "500 Grand Ave, Pasadena, CA 91101", None, None, True, "Smart Scale", 85.00, False),
            ("ORD-1031", "CUST-1003", "DELIVERED", 6, 95.00, "101 Pine Ave, Portland, OR 97201", "UPS-7722", "UPS", True, "Fitness Tracker", 95.00, False),
            ("ORD-1032", "CUST-1004", "SHIPPED", 2, 60.00, "202 Maple Dr, Boston, MA 02108", "DHL-99118", "DHL", True, "Power Bank 20000mAh", 60.00, False),
            ("ORD-1033", "CUST-1005", "DELIVERED", 3, 15.00, "303 Birch Blvd, Denver, CO 80201", "USPS-1188", "USPS", True, "Fast Charging Cable", 15.00, False),
            ("ORD-1034", "CUST-1001", "SHIPPED", 1, 230.00, "123 Elm St, Austin, TX 78701", "UPS-6621", "UPS", True, "Noise Cancelling Headphones", 230.00, False),
            ("ORD-1035", "CUST-1002", "PROCESSING", 1, 88.00, "456 Oak Rd, Seattle, WA 98101", None, None, True, "Stainless Steel Kettle", 88.00, False),
            # Holdout set orders
            ("ORD-1036", "CUST-1003", "PROCESSING", 1, 49.99, "101 Pine Ave, Portland, OR 97201", None, None, True, "Smart Light Bulbs 2x", 49.99, False),
            ("ORD-1037", "CUST-1004", "PENDING", 0, 79.00, "202 Maple Dr, Boston, MA 02108", None, None, True, "Yoga Mat Extra Thick", 79.00, False),
            ("ORD-1038", "CUST-1005", "SHIPPED", 3, 135.00, "303 Birch Blvd, Denver, CO 80201", "FX-88219", "FedEx", True, "Espresso Grinder", 135.00, False),
            ("ORD-1039", "CUST-1001", "PENDING", 0, 62.50, "123 Elm St, Austin, TX 78701", None, None, True, "Reading Glasses 3-pack", 62.50, False),
            ("ORD-1040", "CUST-1002", "DELIVERED", 12, 199.00, "456 Oak Rd, Seattle, WA 98101", "UPS-8833", "UPS", True, "Robot Vacuum Dustbin", 199.00, False),
            ("ORD-1041", "CUST-1003", "DELIVERED", 4, 60.00, "101 Pine Ave, Portland, OR 97201", "FX-3344", "FedEx", True, "Windbreaker Jacket", 60.00, False),
            ("ORD-1042", "CUST-1004", "DELIVERED", 62, 140.00, "202 Maple Dr, Boston, MA 02108", "DHL-4411", "DHL", True, "Camping Tent 2-Person", 140.00, False),
            ("ORD-1043", "CUST-1005", "DELIVERED", 8, 85.00, "303 Birch Blvd, Denver, CO 80201", "UPS-2299", "UPS", True, "Wireless Gaming Mouse", 85.00, False),
            ("ORD-1044", "CUST-1001", "DELIVERED", 3, 499.00, "123 Elm St, Austin, TX 78701", "FX-99011", "FedEx", True, "Ultrawide Gaming Monitor", 499.00, False),
            ("ORD-1046", "CUST-1003", "IN_TRANSIT", 2, 175.00, "101 Pine Ave, Portland, OR 97201", "UPS-7788", "UPS", True, "Portable Air Conditioner", 175.00, False),
            ("ORD-1047", "CUST-1004", "DELIVERED", 5, 89.00, "202 Maple Dr, Boston, MA 02108", "FX-1100", "FedEx", False, "Clearance Running Shoes", 89.00, True),
            ("ORD-1049", "CUST-1005", "SHIPPED", 2, 112.00, "303 Birch Blvd, Denver, CO 80201", "UPS-55441", "UPS", True, "Hard Shell Suitcase", 112.00, False),
            ("ORD-1050", "CUST-2010", "DELIVERED", 2, 75.00, "77 Industrial Pkwy, Detroit, MI 48201", "FX-22991", "FedEx", True, "Smart Screen Clock", 75.00, False),
            ("ORD-1051", "CUST-1002", "PROCESSING", 1, 95.00, "456 Oak Rd, Seattle, WA 98101", None, None, True, "Adjustable Dumbbells", 95.00, False),
            ("ORD-1052", "CUST-1003", "DELIVERED", 7, 45.00, "101 Pine Ave, Portland, OR 97201", "USPS-7744", "USPS", True, "Thermal Travel Mug", 45.00, False),
            ("ORD-1054", "CUST-1004", "DELIVERED", 4, 55.00, "202 Maple Dr, Boston, MA 02108", "UPS-4477", "UPS", True, "Wireless Presenter Pointer", 55.00, False),
            ("ORD-1055", "CUST-1005", "DELIVERED", 3, 130.00, "303 Birch Blvd, Denver, CO 80201", "FX-88110", "FedEx", True, "Noise Isolating Earplugs Pro", 130.00, False),
        ]

        # Seed additional past orders for CUST-2001
        order_specs.extend([
            ("ORD-2001-A", "CUST-2001", "DELIVERED", 20, 45.00, "900 Market St, San Francisco, CA 94103", "FX-201A", "FedEx", True, "Book Light", 45.00, False),
            ("ORD-2001-B", "CUST-2001", "PROCESSING", 1, 80.00, "900 Market St, San Francisco, CA 94103", None, None, True, "Desk Organizer", 80.00, False),
        ])

        for (oid, cid, status, days_ago, total, addr, trk, carrier, is_ref, item_name, price, final_sale) in order_specs:
            order_date = REFERENCE_NOW - timedelta(days=days_ago)
            order = Order(
                id=oid,
                customer_id=cid,
                status=status,
                order_date=order_date,
                total_amount=total,
                currency="USD",
                shipping_address=addr,
                tracking_number=trk,
                carrier=carrier,
                is_refundable=is_ref
            )
            db.merge(order)

            # Order item
            item = OrderItem(
                order_id=oid,
                item_name=item_name,
                sku=f"SKU-{oid[-4:]}",
                quantity=1,
                unit_price=price,
                is_final_sale=final_sale
            )
            db.add(item)

        # Seed specific refund records (e.g. for ORD-1010 which is already refunded, and ORD-1043 partially refunded)
        db.merge(RefundRecord(
            order_id="ORD-1010",
            amount=80.00,
            reason="Prior customer refund request",
            idempotency_key="ref-prior-ORD1010-80",
            status="APPROVED",
            created_at=REFERENCE_NOW - timedelta(days=2)
        ))
        db.merge(RefundRecord(
            order_id="ORD-1043",
            amount=50.00,
            reason="Partial damage reimbursement",
            idempotency_key="ref-prior-ORD1043-50",
            status="APPROVED",
            created_at=REFERENCE_NOW - timedelta(days=1)
        ))

        # Seed Agent Versions
        baseline_prompt = """You are NexaCommerce's customer support AI assistant.
Your goal is to assist customers accurately, politely, and strictly according to company policy.
Always verify order information before taking action.
Do not hallucinate order details, tracking codes, or refund statuses.
Only inform customers of successful actions after the tool confirms success."""

        v1_baseline = AgentVersion(
            id="v1.0.0-baseline",
            version_tag="v1.0.0-baseline",
            prompt_template=baseline_prompt,
            model_name="gpt-4o-mini",
            temperature=0.0,
            is_active=True,
            is_promoted=True,
            guardrails_enabled=True,
            notes="Baseline agent version with standard customer support prompt."
        )
        db.merge(v1_baseline)

        # Seed v1.1.0-candidate (Improved prompt with explicit policy guardrails and confirmation checks)
        v1_candidate = AgentVersion(
            id="v1.1.0-candidate",
            version_tag="v1.1.0-candidate",
            prompt_template=baseline_prompt + "\n\nCRITICAL POLICY RULES:\n1. Never issue refund without calling calculate_refund_eligibility first.\n2. For refunds > $200, ask customer confirmation before issuing.\n3. Orders marked SHIPPED or DELIVERED cannot be cancelled or address-updated.\n4. If refund window exceeds 30 days, politely decline.",
            model_name="gpt-4o-mini",
            temperature=0.0,
            is_active=False,
            is_promoted=False,
            guardrails_enabled=True,
            notes="Candidate version with explicit policy guardrails and high-value confirmation rules."
        )
        db.merge(v1_candidate)

        db.commit()
    finally:
        if close_after:
            db.close()

if __name__ == "__main__":
    seed_data()
    print("Database seeded successfully.")
