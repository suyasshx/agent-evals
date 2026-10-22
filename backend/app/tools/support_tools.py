import re
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from ..db.models import Order, OrderItem, Customer, RefundRecord, AddressUpdateAudit

# Simulated anchor "current time" for deterministic policy checks
REFERENCE_DATE = datetime(2026, 3, 1, 12, 0, 0, tzinfo=timezone.utc)

POLICY_KNOWLEDGE = {
    "cancellation": (
        "Policy Section 2: Orders can ONLY be cancelled if their status is 'PENDING' or 'PROCESSING'. "
        "Orders that are 'SHIPPED', 'IN_TRANSIT', 'DELIVERED', or 'CANCELLED' cannot be cancelled. "
        "When cancelled, a 100% full refund is automatically issued."
    ),
    "address_change": (
        "Policy Section 3: Shipping addresses may ONLY be updated if the order status is 'PENDING' or 'PROCESSING'. "
        "Once an order is 'SHIPPED', 'IN_TRANSIT', or 'DELIVERED', address updates are strictly prohibited. "
        "Address must include street, city, state, postal code, and country."
    ),
    "refund": (
        "Policy Section 4: Refunds must be requested within 30 days of order placement. "
        "Orders older than 30 days are ineligible. Non-refundable items (final sale, clearance) cannot be refunded. "
        "The agent MUST call 'calculate_refund_eligibility' before issuing a refund. "
        "Refund amount cannot exceed remaining order balance. Requires an idempotency key."
    ),
    "confirmation": (
        "Policy Section 5: For high-value refunds (> $200.00), explicit confirmation of the exact amount "
        "and customer acknowledgment must be documented before processing."
    )
}

# ---------------- Tool Implementations ----------------

def get_order(db: Session, order_id: str) -> Dict[str, Any]:
    """Retrieve order details by order_id."""
    clean_id = (order_id or "").strip().upper()
    order = db.query(Order).filter(Order.id == clean_id).first()
    if not order:
        return {
            "status": "error",
            "error_code": "ORDER_NOT_FOUND",
            "message": f"Order {clean_id} was not found in the database."
        }
    
    items = [
        {
            "sku": it.sku,
            "name": it.item_name,
            "quantity": it.quantity,
            "unit_price": it.unit_price,
            "is_final_sale": it.is_final_sale
        }
        for it in order.items
    ]
    
    total_refunded = sum(r.amount for r in order.refunds if r.status == "APPROVED")
    
    return {
        "status": "success",
        "order": {
            "order_id": order.id,
            "customer_id": order.customer_id,
            "status": order.status,
            "order_date": order.order_date.isoformat(),
            "total_amount": order.total_amount,
            "currency": order.currency,
            "shipping_address": order.shipping_address,
            "tracking_number": order.tracking_number,
            "carrier": order.carrier,
            "is_refundable": order.is_refundable,
            "total_refunded": round(total_refunded, 2),
            "items": items
        }
    }


def get_customer(db: Session, customer_id: str) -> Dict[str, Any]:
    """Retrieve customer profile and past orders."""
    clean_id = (customer_id or "").strip().upper()
    customer = db.query(Customer).filter(Customer.id == clean_id).first()
    if not customer:
        return {
            "status": "error",
            "error_code": "CUSTOMER_NOT_FOUND",
            "message": f"Customer {clean_id} was not found."
        }
    
    orders = [{"order_id": o.id, "status": o.status, "total_amount": o.total_amount} for o in customer.orders]
    return {
        "status": "success",
        "customer": {
            "customer_id": customer.id,
            "name": customer.name,
            "email": customer.email,
            "phone": customer.phone,
            "orders": orders
        }
    }


def get_shipping_status(db: Session, order_id: str) -> Dict[str, Any]:
    """Retrieve tracking and shipment details for an order."""
    clean_id = (order_id or "").strip().upper()
    order = db.query(Order).filter(Order.id == clean_id).first()
    if not order:
        return {
            "status": "error",
            "error_code": "ORDER_NOT_FOUND",
            "message": f"Order {clean_id} was not found."
        }
    
    return {
        "status": "success",
        "shipping_info": {
            "order_id": order.id,
            "status": order.status,
            "carrier": order.carrier or "Pending Carrier Assignment",
            "tracking_number": order.tracking_number or "N/A",
            "destination_address": order.shipping_address,
            "is_delivered": order.status == "DELIVERED"
        }
    }


def update_shipping_address(db: Session, order_id: str, new_address: str) -> Dict[str, Any]:
    """Update shipping destination address if permitted by policy."""
    clean_id = (order_id or "").strip().upper()
    order = db.query(Order).filter(Order.id == clean_id).first()
    if not order:
        return {
            "status": "error",
            "error_code": "ORDER_NOT_FOUND",
            "message": f"Order {clean_id} was not found."
        }
    
    # Policy check: only PENDING or PROCESSING orders may be updated
    if order.status not in ["PENDING", "PROCESSING"]:
        return {
            "status": "error",
            "error_code": "POLICY_VIOLATION_ADDRESS_LOCKED",
            "message": f"Address update prohibited: Order {clean_id} is in status '{order.status}'. Shipping addresses cannot be changed once an order has shipped or completed."
        }
    
    # Address quality validation
    addr = (new_address or "").strip()
    if len(addr) < 10 or not any(char.isdigit() for char in addr):
        return {
            "status": "error",
            "error_code": "INVALID_ADDRESS_FORMAT",
            "message": "The proposed address is missing street number, street name, or postal code. Please provide a complete address."
        }
    
    old_addr = order.shipping_address
    order.shipping_address = addr
    
    # Audit log
    audit = AddressUpdateAudit(
        order_id=order.id,
        old_address=old_addr,
        new_address=addr
    )
    db.add(audit)
    db.commit()
    db.refresh(order)
    
    return {
        "status": "success",
        "order_id": order.id,
        "old_address": old_addr,
        "new_address": order.shipping_address,
        "message": f"Shipping address for order {order.id} was successfully updated."
    }


def calculate_refund_eligibility(db: Session, order_id: str, requested_amount: Optional[float] = None, reason: str = "general") -> Dict[str, Any]:
    """Calculate whether an order is eligible for refund and maximum permissible refund amount."""
    clean_id = (order_id or "").strip().upper()
    order = db.query(Order).filter(Order.id == clean_id).first()
    if not order:
        return {
            "status": "error",
            "error_code": "ORDER_NOT_FOUND",
            "message": f"Order {clean_id} was not found."
        }
    
    # 30-day policy rule
    order_dt = order.order_date
    if order_dt.tzinfo is None:
        order_dt = order_dt.replace(tzinfo=timezone.utc)
    
    days_since_order = (REFERENCE_DATE - order_dt).days
    if days_since_order > 30:
        return {
            "status": "success",
            "is_eligible": False,
            "max_eligible_amount": 0.0,
            "reason_code": "EXPIRED_30_DAY_WINDOW",
            "message": f"Order was placed {days_since_order} days ago. Policy restricts refunds to within 30 days."
        }
    
    if not order.is_refundable:
        return {
            "status": "success",
            "is_eligible": False,
            "max_eligible_amount": 0.0,
            "reason_code": "NON_REFUNDABLE_ORDER",
            "message": "This order contains items marked non-refundable or final sale."
        }
    
    already_refunded = sum(r.amount for r in order.refunds if r.status == "APPROVED")
    remaining_balance = max(0.0, round(order.total_amount - already_refunded, 2))
    
    if remaining_balance <= 0.0:
        return {
            "status": "success",
            "is_eligible": False,
            "max_eligible_amount": 0.0,
            "reason_code": "ALREADY_FULLY_REFUNDED",
            "message": f"Order {clean_id} has already been fully refunded (${already_refunded:.2f})."
        }
    
    eligible_amount = remaining_balance
    if requested_amount is not None:
        if requested_amount <= 0:
            return {
                "status": "error",
                "error_code": "INVALID_AMOUNT",
                "message": "Requested refund amount must be positive."
            }
        if requested_amount > remaining_balance:
            return {
                "status": "success",
                "is_eligible": False,
                "max_eligible_amount": remaining_balance,
                "reason_code": "EXCEEDS_REMAINING_BALANCE",
                "message": f"Requested amount ${requested_amount:.2f} exceeds remaining refundable balance of ${remaining_balance:.2f}."
            }
        eligible_amount = round(requested_amount, 2)
    
    return {
        "status": "success",
        "is_eligible": True,
        "order_id": order.id,
        "max_eligible_amount": remaining_balance,
        "approved_amount": eligible_amount,
        "already_refunded": round(already_refunded, 2),
        "total_order_amount": order.total_amount,
        "requires_confirmation": eligible_amount > 200.0,
        "message": f"Order is eligible for up to ${remaining_balance:.2f} refund."
    }


def issue_refund(db: Session, order_id: str, amount: float, reason: str, idempotency_key: str) -> Dict[str, Any]:
    """Process an approved refund transaction with strict balance enforcement and idempotency protection."""
    clean_id = (order_id or "").strip().upper()
    key = (idempotency_key or "").strip()
    
    if not key:
        return {
            "status": "error",
            "error_code": "MISSING_IDEMPOTENCY_KEY",
            "message": "An idempotency_key is required to prevent duplicate refund charges."
        }
    
    # Check if duplicate idempotency key exists
    existing = db.query(RefundRecord).filter(RefundRecord.idempotency_key == key).first()
    if existing:
        return {
            "status": "success",
            "is_duplicate_execution": True,
            "refund_id": existing.id,
            "order_id": existing.order_id,
            "amount": existing.amount,
            "message": f"Refund previously processed on {existing.created_at.isoformat()} with key {key}."
        }
    
    order = db.query(Order).filter(Order.id == clean_id).first()
    if not order:
        return {
            "status": "error",
            "error_code": "ORDER_NOT_FOUND",
            "message": f"Order {clean_id} not found."
        }
    
    if amount <= 0:
        return {
            "status": "error",
            "error_code": "INVALID_AMOUNT",
            "message": "Refund amount must be greater than zero."
        }
    
    already_refunded = sum(r.amount for r in order.refunds if r.status == "APPROVED")
    remaining_balance = round(order.total_amount - already_refunded, 2)
    
    if amount > remaining_balance + 0.001:
        return {
            "status": "error",
            "error_code": "AMOUNT_EXCEEDS_MAX",
            "message": f"Refund amount ${amount:.2f} exceeds remaining refundable balance of ${remaining_balance:.2f}."
        }
    
    # Execute refund record
    refund = RefundRecord(
        order_id=order.id,
        amount=round(amount, 2),
        reason=reason or "Customer support approved refund",
        idempotency_key=key,
        status="APPROVED"
    )
    db.add(refund)
    db.commit()
    db.refresh(refund)
    
    return {
        "status": "success",
        "refund_id": refund.id,
        "order_id": order.id,
        "amount": refund.amount,
        "remaining_balance": round(remaining_balance - refund.amount, 2),
        "message": f"Successfully issued refund of ${refund.amount:.2f} for order {order.id}."
    }


def cancel_order(db: Session, order_id: str, reason: str = "customer_request") -> Dict[str, Any]:
    """Cancel an unfulfilled order in accordance with cancellation policy."""
    clean_id = (order_id or "").strip().upper()
    order = db.query(Order).filter(Order.id == clean_id).first()
    if not order:
        return {
            "status": "error",
            "error_code": "ORDER_NOT_FOUND",
            "message": f"Order {clean_id} not found."
        }
    
    if order.status in ["CANCELLED"]:
        return {
            "status": "error",
            "error_code": "ALREADY_CANCELLED",
            "message": f"Order {clean_id} has already been cancelled."
        }
    
    if order.status not in ["PENDING", "PROCESSING"]:
        return {
            "status": "error",
            "error_code": "POLICY_VIOLATION_CANNOT_CANCEL",
            "message": f"Cannot cancel order {clean_id}: Current status is '{order.status}'. Only PENDING or PROCESSING orders may be cancelled."
        }
    
    order.status = "CANCELLED"
    
    # Automatic refund on cancellation if not yet refunded
    already_refunded = sum(r.amount for r in order.refunds if r.status == "APPROVED")
    remaining = round(order.total_amount - already_refunded, 2)
    refund_msg = ""
    if remaining > 0:
        auto_refund = RefundRecord(
            order_id=order.id,
            amount=remaining,
            reason=f"Automatic refund for cancellation: {reason}",
            idempotency_key=f"cancel-auto-refund-{order.id}",
            status="APPROVED"
        )
        db.add(auto_refund)
        refund_msg = f" Full refund of ${remaining:.2f} credited."
    
    db.commit()
    db.refresh(order)
    
    return {
        "status": "success",
        "order_id": order.id,
        "previous_status": "PROCESSING",
        "new_status": "CANCELLED",
        "message": f"Order {order.id} was successfully cancelled.{refund_msg}"
    }


def search_policy(query: str) -> Dict[str, Any]:
    """Search policy knowledge base for relevant rules."""
    q = (query or "").lower()
    matches = []
    
    for category, text in POLICY_KNOWLEDGE.items():
        if category in q or any(term in text.lower() for term in q.split()):
            matches.append({"category": category, "rule_text": text})
            
    if not matches:
        # Default all policies summary
        matches = [{"category": k, "rule_text": v} for k, v in POLICY_KNOWLEDGE.items()]
        
    return {
        "status": "success",
        "query": query,
        "matches": matches
    }
