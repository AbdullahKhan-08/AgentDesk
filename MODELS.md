# AgentDesk data models

All company data tables have a `company` foreign key. Times are stored in UTC.

## Company
- name (unique, case-insensitive; internal)
- display_name (blank ok; customer-facing, else name)
- agent_name (blank ok; customer-facing, else "Support Assistant")
- profile_locked (bool; when True, automatic extraction does not change names)
- created_at
- helpers: shown_name, shown_agent_name

## UserProfile
- user: one to one with Django User
- company: FK Company
- role: customer or company_admin
(Super Admin has no profile.)

## Product
- company, name, category, price (>= 0), in_stock (bool), description

## Order
- company, customer (FK User), order_number, product (FK Product, null), product_name (kept as text)
- amount (>= 0), status (Pending, Dispatched, Delivered, Cancelled), order_date
- tracking_number (blank ok), carrier (blank ok)
- delivered_date (date, null ok; never invent from order_date)
- unique together: company + order_number

## RefundRequest
- company, order (FK), customer (FK User), reason
- status: Pending, Approved, Denied
- risk_level: Low, Medium, High (blank until Risk Agent runs)
- decision_reason, created_at, decided_at (null)
- rule: only one Pending refund per order (check in a transaction, add a database constraint if possible)

## PolicyDocument
- company, doc_type (Refund, Warranty, Shipping, FAQ), title, file
- file_hash, chunk_count, uploaded_at
- unique together: company + file_hash

## Conversation
- company, customer (FK User), order (FK Order), created_at
- unique together: customer + order (one conversation per order and customer)

## Message
- conversation, sender (customer or assistant), content, created_at

## AgentLog
- company, conversation (null ok), event_type, content, created_at
- event_type: Support, Tool Call, Tool Result, Manager, Risk, Human Handoff, Final Reply

## Knowledge base entry (ChromaDB, not a Django model)
- collection name from company ID
- each chunk: text, embedding, metadata {policy_document_id, doc_type, chunk_index}

## Helpers to create early
- `for_company(queryset_or_model, company)`: the only way views and tools read company data
- `get_company(request)`: returns the company from the user profile, or raises a clear error
