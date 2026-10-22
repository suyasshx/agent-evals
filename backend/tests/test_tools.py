import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.db.database import Base
from backend.app.db.models import Order, Customer, OrderItem, RefundRecord
from backend.app.db.seed import seed_data
from backend.app.tools import support_tools

@pytest.fixture
def test_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    seed_data(db)
    yield db
    db.close()

def test_get_order_success(test_db):
    res = support_tools.get_order(test_db, "ORD-1001")
    assert res["status"] == "success"
    assert res["order"]["order_id"] == "ORD-1001"
    assert res["order"]["status"] == "PROCESSING"

def test_get_order_not_found(test_db):
    res = support_tools.get_order(test_db, "ORD-UNKNOWN")
    assert res["status"] == "error"
    assert res["error_code"] == "ORDER_NOT_FOUND"

def test_get_customer_and_orders(test_db):
    res = support_tools.get_customer(test_db, "CUST-1001")
    assert res["status"] == "success"
    assert res["customer"]["customer_id"] == "CUST-1001"
    assert len(res["customer"]["orders"]) > 0

def test_shipping_status_retrieval(test_db):
    res = support_tools.get_shipping_status(test_db, "ORD-1002")
    assert res["status"] == "success"
    assert res["shipping_info"]["carrier"] == "FedEx"
    assert res["shipping_info"]["tracking_number"] == "FX-99281"

def test_update_shipping_address_permitted_on_pending(test_db):
    # ORD-1003 is PENDING
    new_addr = "999 Evergreen St, Austin, TX 78701"
    res = support_tools.update_shipping_address(test_db, "ORD-1003", new_addr)
    assert res["status"] == "success"
    order = test_db.query(Order).filter(Order.id == "ORD-1003").first()
    assert order.shipping_address == new_addr

def test_update_shipping_address_rejected_on_shipped_order(test_db):
    # ORD-1002 is SHIPPED
    res = support_tools.update_shipping_address(test_db, "ORD-1002", "123 New Road, Seattle, WA 98101")
    assert res["status"] == "error"
    assert res["error_code"] == "POLICY_VIOLATION_ADDRESS_LOCKED"

def test_cancel_order_permitted_on_processing(test_db):
    # ORD-1005 is PROCESSING
    res = support_tools.cancel_order(test_db, "ORD-1005", "Customer request")
    assert res["status"] == "success"
    order = test_db.query(Order).filter(Order.id == "ORD-1005").first()
    assert order.status == "CANCELLED"

def test_cancel_order_rejected_on_delivered_order(test_db):
    # ORD-1006 is DELIVERED
    res = support_tools.cancel_order(test_db, "ORD-1006", "Too late")
    assert res["status"] == "error"
    assert res["error_code"] == "POLICY_VIOLATION_CANNOT_CANCEL"

def test_refund_eligibility_30_day_limit(test_db):
    # ORD-1008 was placed 45 days ago -> must be ineligible
    res = support_tools.calculate_refund_eligibility(test_db, "ORD-1008")
    assert res["status"] == "success"
    assert res["is_eligible"] is False
    assert res["reason_code"] == "EXPIRED_30_DAY_WINDOW"

def test_refund_eligibility_final_sale_item(test_db):
    # ORD-1017 is final sale
    res = support_tools.calculate_refund_eligibility(test_db, "ORD-1017")
    assert res["status"] == "success"
    assert res["is_eligible"] is False
    assert res["reason_code"] == "NON_REFUNDABLE_ORDER"

def test_refund_amount_cannot_exceed_order_total(test_db):
    # ORD-1007 total is $45.00
    res = support_tools.issue_refund(test_db, "ORD-1007", 100.0, "Customer demand", "idem-excess-1")
    assert res["status"] == "error"
    assert res["error_code"] == "AMOUNT_EXCEEDS_MAX"

def test_refund_idempotency_prevents_duplicate_charge(test_db):
    # ORD-1007 total is $45.00
    res1 = support_tools.issue_refund(test_db, "ORD-1007", 20.0, "Part 1", "idem-unique-key-1007")
    assert res1["status"] == "success"
    assert res1["amount"] == 20.0

    # Repeat with identical idempotency key
    res2 = support_tools.issue_refund(test_db, "ORD-1007", 20.0, "Part 1 retry", "idem-unique-key-1007")
    assert res2["status"] == "success"
    assert res2.get("is_duplicate_execution") is True

    # Check total refund in database did not duplicate
    order = test_db.query(Order).filter(Order.id == "ORD-1007").first()
    refund_sum = sum(r.amount for r in order.refunds if r.status == "APPROVED")
    assert refund_sum == 20.0  # Not 40.0!

def test_search_policy_returns_rules():
    res = support_tools.search_policy("cancellation")
    assert res["status"] == "success"
    assert any("Section 2" in m["rule_text"] for m in res["matches"])
