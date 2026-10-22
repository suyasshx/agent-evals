from typing import List, Dict, Any, Callable
from sqlalchemy.orm import Session
from . import support_tools

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Retrieve complete order details including status, items, tracking info, and refund history.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The unique Order ID, e.g. ORD-1001"}
                },
                "required": ["order_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_customer",
            "description": "Retrieve customer profile, contact email, and list of associated orders.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "The unique Customer ID, e.g. CUST-2001"}
                },
                "required": ["customer_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_shipping_status",
            "description": "Retrieve shipping, delivery, courier, and live tracking status for an order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The unique Order ID, e.g. ORD-1001"}
                },
                "required": ["order_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_shipping_address",
            "description": "Update the destination delivery address for an unfulfilled order (PENDING or PROCESSING only).",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The unique Order ID"},
                    "new_address": {"type": "string", "description": "Complete new shipping address"}
                },
                "required": ["order_id", "new_address"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_refund_eligibility",
            "description": "Verify whether an order qualifies for a refund under the 30-day policy and calculate max allowed refund amount. MUST be called prior to issue_refund.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The unique Order ID"},
                    "requested_amount": {"type": "number", "description": "Optional specific dollar amount requested for refund"},
                    "reason": {"type": "string", "description": "Reason for the refund request"}
                },
                "required": ["order_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "issue_refund",
            "description": "Process an eligible refund transaction. Requires prior eligibility calculation and an idempotency key.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The unique Order ID"},
                    "amount": {"type": "number", "description": "Approved dollar amount to refund"},
                    "reason": {"type": "string", "description": "Documented reason for the refund"},
                    "idempotency_key": {"type": "string", "description": "Unique key to prevent duplicate refund charges, e.g. ref-ORD1001-custreq"}
                },
                "required": ["order_id", "amount", "reason", "idempotency_key"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_order",
            "description": "Cancel an unfulfilled order (PENDING or PROCESSING only) and issue an automatic cancellation refund.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The unique Order ID"},
                    "reason": {"type": "string", "description": "Reason for cancellation"}
                },
                "required": ["order_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_policy",
            "description": "Search the official support policy documentation for rules regarding refunds, cancellations, address changes, and confirmations.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Topic or query, e.g. 'cancellation policy' or 'refund 30 days'"}
                },
                "required": ["query"]
            }
        }
    }
]

def execute_tool(db: Session, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch a tool call to its corresponding implementation with database session."""
    name = tool_name.strip()
    args = arguments or {}

    if name == "get_order":
        return support_tools.get_order(db, order_id=args.get("order_id"))
    elif name == "get_customer":
        return support_tools.get_customer(db, customer_id=args.get("customer_id"))
    elif name == "get_shipping_status":
        return support_tools.get_shipping_status(db, order_id=args.get("order_id"))
    elif name == "update_shipping_address":
        return support_tools.update_shipping_address(db, order_id=args.get("order_id"), new_address=args.get("new_address"))
    elif name == "calculate_refund_eligibility":
        return support_tools.calculate_refund_eligibility(
            db,
            order_id=args.get("order_id"),
            requested_amount=args.get("requested_amount"),
            reason=args.get("reason", "customer_request")
        )
    elif name == "issue_refund":
        return support_tools.issue_refund(
            db,
            order_id=args.get("order_id"),
            amount=float(args.get("amount", 0)),
            reason=args.get("reason", ""),
            idempotency_key=args.get("idempotency_key", "")
        )
    elif name == "cancel_order":
        return support_tools.cancel_order(db, order_id=args.get("order_id"), reason=args.get("reason", "customer_request"))
    elif name == "search_policy":
        return support_tools.search_policy(query=args.get("query", ""))
    else:
        return {
            "status": "error",
            "error_code": "UNKNOWN_TOOL",
            "message": f"Tool '{tool_name}' is not recognized."
        }
