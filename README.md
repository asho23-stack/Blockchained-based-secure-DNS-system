# ChainDNS Backend

A blockchain-inspired DNS record management system built with FastAPI, SQLite3, Python, and Solana. This system implements immutable record keeping where records are never truly deleted or modified - instead, changes create new entries in a verifiable chain that is anchored to the Solana blockchain.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Installation](#installation)
- [Environment Configuration](#environment-configuration)
- [Running the Server](#running-the-server)
- [Solana Integration](#solana-integration)
- [API Reference](#api-reference)
- [Database Schema](#database-schema)
- [How Immutability Works](#how-immutability-works)
- [Chain Verification](#chain-verification)
- [Examples](#examples)

---

## Overview

ChainDNS replicates blockchain principles for DNS record management:

- **Immutability**: Records cannot be edited or deleted in the traditional sense
- **Append-Only Ledger**: All changes create new records linked to previous versions
- **Audit Trail**: Complete history of all changes is permanently preserved
- **Chain Integrity**: Cryptographic hashes link records together, enabling tamper detection
- **Soft Deletes**: Deletion creates a marker record; original data remains accessible
- **Solana Anchoring**: All records are anchored to the Solana blockchain for decentralized verification

### Why This Approach?

Traditional DNS systems allow records to be modified or deleted without any trace. ChainDNS provides:

1. **Transparency**: Anyone can view the complete history of changes
2. **Accountability**: Every change is recorded with timestamps
3. **Integrity**: Hash chains detect unauthorized modifications
4. **Recovery**: Historical records are never lost
5. **Decentralization**: On-chain verification doesn't rely on trusted servers

---

## Architecture

```
backend/
├── main.py              # FastAPI application entry point, CORS, lifespan events
├── models.py            # Database models, SQLite operations, hash calculations
├── schemas.py           # Pydantic models for request/response validation
├── routes.py            # API endpoint definitions
├── solana_client.py     # Solana blockchain integration (NEW)
├── requirements.txt     # Python dependencies
├── .env                 # Environment configuration (NEW)
├── solana_wallet.json   # Solana wallet keypair (auto-generated)
└── chaindns.db          # SQLite database (created on first run)
```

### Tech Stack

| Component | Technology |
|-----------|------------|
| Framework | FastAPI |
| Database | SQLite3 |
| Validation | Pydantic v2 |
| Server | Uvicorn |
| Hashing | SHA-256 |
| Blockchain | Solana (Devnet) |
| On-chain Storage | SPL Memo Program |

---

## Installation

### Prerequisites

- Python 3.8 or higher
- pip (Python package manager)

### Setup

1. **Navigate to the backend directory:**

   ```bash
   cd backend
   ```

2. **Create a virtual environment (recommended):**

   ```bash
   python -m venv venv

   # Windows
   venv\Scripts\activate

   # Linux/macOS
   source venv/bin/activate
   ```

3. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

### Dependencies

```
fastapi>=0.100.0
uvicorn[standard]>=0.23.0
pydantic>=2.0.0
solana>=0.30.0
python-dotenv>=1.0.0
base58>=2.1.0
```

---

## Environment Configuration

Create a `.env` file in the backend directory:

```env
SOLANA_RPC_URL=https://api.devnet.solana.com
SOLANA_WALLET_PATH=solana_wallet.json
```

| Variable | Description | Default |
|----------|-------------|---------|
| `SOLANA_RPC_URL` | Solana RPC endpoint | `https://api.devnet.solana.com` |
| `SOLANA_WALLET_PATH` | Path to wallet keypair file | `solana_wallet.json` |

---

## Running the Server

### Development Mode (with auto-reload)

```bash
python main.py
```

Or using uvicorn directly:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Production Mode

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
```

### Startup Output

On first run, you'll see:

```
[ChainDNS] Created new wallet: <YOUR_PUBKEY>
[ChainDNS] Wallet saved to: solana_wallet.json
[ChainDNS] Fund this wallet with:
    solana airdrop 2 <YOUR_PUBKEY> --url https://api.devnet.solana.com
Database initialized successfully
[ChainDNS] Solana wallet loaded. Public key: <YOUR_PUBKEY>
```

### Access Points

| URL | Description |
|-----|-------------|
| http://localhost:8000 | API root / health check |
| http://localhost:8000/docs | Swagger UI (interactive docs) |
| http://localhost:8000/redoc | ReDoc documentation |
| http://localhost:8000/health | Health check endpoint |

### Swagger UI

Interactive API documentation where you can test all endpoints directly in your browser.

![Swagger UI](../files/swagger-UI.png)

---

## Solana Integration

### Overview

ChainDNS anchors all DNS record operations to the Solana blockchain using the SPL Memo Program. Each create, update, or delete operation sends a memo transaction containing the record data as JSON.

### How It Works

1. **Wallet Management**: On startup, the system loads or creates a Solana wallet
2. **Memo Transactions**: Record data is serialized to JSON and sent as memo transactions
3. **Non-Blocking**: Solana operations are fire-and-forget; API calls succeed even if Solana is unavailable
4. **Transaction Tracking**: Successful transaction signatures are stored with each record
5. **On-Chain Verification**: The verify endpoint fetches and validates records directly from Solana

### Wallet Setup

1. **Automatic Creation**: A wallet is created on first run at `solana_wallet.json`
2. **Fund the Wallet**: Use the Solana CLI or a faucet:

   ```bash
   solana airdrop 2 <YOUR_PUBKEY> --url https://api.devnet.solana.com
   ```

   Or use the web faucet: https://faucet.solana.com/

3. **Check Balance**:

   ```bash
   solana balance <YOUR_PUBKEY> --url https://api.devnet.solana.com
   ```

### Memo Format

Each memo transaction contains JSON like:

```json
{
  "chaindns": true,
  "v": 1,
  "domain": "example.com",
  "type": "A",
  "value": "192.168.1.1",
  "ttl": 3600,
  "ts": "2024-01-15T10:30:00.000000",
  "active": true,
  "deleted": false,
  "hash": "a1b2c3d4...",
  "prev_hash": null,
  "prev_id": null
}
```

### Viewing Transactions

View your transactions on Solana Explorer:
```
https://explorer.solana.com/address/<YOUR_PUBKEY>?cluster=devnet
```

---

## API Reference

### Base URL

```
http://localhost:8000/api/dns
```

### Supported Record Types

| Type | Description |
|------|-------------|
| `A` | IPv4 address |
| `AAAA` | IPv6 address |
| `CNAME` | Canonical name (alias) |
| `MX` | Mail exchange server |
| `TXT` | Text record |
| `NS` | Name server |
| `SOA` | Start of authority |
| `PTR` | Pointer record |
| `SRV` | Service record |

---

### Endpoints

#### 1. Create DNS Record

Creates a new DNS record. Fails if an active record already exists for the domain/type combination.

```
POST /api/dns/records
```

**Request Body:**

```json
{
  "domain_name": "example.com",
  "record_type": "A",
  "record_value": "192.168.1.1",
  "ttl": 3600
}
```

**Response (201 Created):**

```json
{
  "id": 1,
  "domain_name": "example.com",
  "record_type": "A",
  "record_value": "192.168.1.1",
  "ttl": 3600,
  "created_at": "2024-01-15T10:30:00.000000",
  "is_active": true,
  "is_deleted": false,
  "record_hash": "a1b2c3d4e5f6...",
  "previous_hash": null,
  "previous_record_id": null,
  "solana_txhash": "5KydXNsTNpqEnq3mf8iqsWNQyfKN63FMK26XmMxvmk5W..."
}
```

---

#### 2. Update DNS Record

Updates a record by creating a new entry in the chain. The old record is marked inactive but preserved.

```
PUT /api/dns/records
```

**Request Body:**

```json
{
  "domain_name": "example.com",
  "record_type": "A",
  "record_value": "192.168.1.100",
  "ttl": 7200
}
```

**Response (200 OK):**

```json
{
  "id": 2,
  "domain_name": "example.com",
  "record_type": "A",
  "record_value": "192.168.1.100",
  "ttl": 7200,
  "created_at": "2024-01-15T11:00:00.000000",
  "is_active": true,
  "is_deleted": false,
  "record_hash": "b2c3d4e5f6g7...",
  "previous_hash": "a1b2c3d4e5f6...",
  "previous_record_id": 1,
  "solana_txhash": "3AbcXNsTNpqEnq3mf8iqsWNQyfKN63FMK26XmMxvmk5W..."
}
```

---

#### 3. Delete DNS Record (Soft Delete)

Creates a deletion marker. The original record remains in the database.

```
DELETE /api/dns/records
```

**Request Body:**

```json
{
  "domain_name": "example.com",
  "record_type": "A"
}
```

**Response (200 OK):**

```json
{
  "id": 3,
  "domain_name": "example.com",
  "record_type": "A",
  "deleted_at": "2024-01-15T12:00:00.000000",
  "record_hash": "c3d4e5f6g7h8...",
  "previous_record_id": 2,
  "message": "Record marked as deleted (soft delete)",
  "solana_txhash": "7XyzNsTNpqEnq3mf8iqsWNQyfKN63FMK26XmMxvmk5W..."
}
```

---

#### 4. Get Current Records

Retrieves the current active record(s) for a domain.

```
GET /api/dns/records/{domain_name}
GET /api/dns/records/{domain_name}?record_type=A
```

**Response (200 OK):**

```json
[
  {
    "id": 2,
    "domain_name": "example.com",
    "record_type": "A",
    "record_value": "192.168.1.100",
    "ttl": 7200,
    "created_at": "2024-01-15T11:00:00.000000",
    "is_active": true,
    "is_deleted": false,
    "record_hash": "b2c3d4e5f6g7...",
    "previous_hash": "a1b2c3d4e5f6...",
    "previous_record_id": 1,
    "solana_txhash": "3AbcXNsTNpqEnq3mf8iqsWNQyfKN63FMK26XmMxvmk5W..."
  }
]
```

---

#### 5. Get Record History

Retrieves the complete audit trail for a domain, showing all changes over time.

```
GET /api/dns/records/{domain_name}/history
GET /api/dns/records/{domain_name}/history?record_type=A
```

**Response (200 OK):**

```json
{
  "domain_name": "example.com",
  "record_type": "A",
  "total_records": 3,
  "records": [
    {
      "id": 1,
      "domain_name": "example.com",
      "record_type": "A",
      "record_value": "192.168.1.1",
      "ttl": 3600,
      "created_at": "2024-01-15T10:30:00.000000",
      "is_active": false,
      "is_deleted": false,
      "record_hash": "a1b2c3d4e5f6...",
      "previous_hash": null,
      "previous_record_id": null,
      "solana_txhash": "5KydXNsTNpqEnq3mf8iqsWNQyfKN63FMK26XmMxvmk5W..."
    },
    ...
  ]
}
```

---

#### 6. Get All Active Records

Retrieves all currently active DNS records across all domains.

```
GET /api/dns/records
```

---

#### 7. Verify Chain Integrity (On-Chain)

Validates the hash chain by fetching records from Solana and verifying integrity.

```
GET /api/dns/verify/{domain_name}/{record_type}
```

**Response (200 OK) - Valid Chain:**

```json
{
  "valid": true,
  "message": "Chain integrity verified (on-chain)",
  "total_records": 3,
  "solana_verified": true,
  "missing_on_chain": 0
}
```

**Response (200 OK) - Invalid Chain:**

```json
{
  "valid": false,
  "message": "Hash mismatch at on-chain record index 2",
  "record_index": 2,
  "total_records": 3
}
```

**Response (200 OK) - Solana Unavailable:**

```json
{
  "valid": false,
  "message": "Solana RPC unavailable. Cannot verify on-chain.",
  "total_records": 0
}
```

---

## Database Schema

### dns_records Table

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER | Primary key, auto-increment |
| `domain_name` | TEXT | Domain name (e.g., example.com) |
| `record_type` | TEXT | DNS record type (A, AAAA, CNAME, etc.) |
| `record_value` | TEXT | Record value (IP, domain, text, etc.) |
| `ttl` | INTEGER | Time to live in seconds (default: 3600) |
| `created_at` | TIMESTAMP | Record creation timestamp |
| `is_active` | INTEGER | 1 if current valid record, 0 if superseded |
| `is_deleted` | INTEGER | 1 if soft-deleted, 0 otherwise |
| `previous_record_id` | INTEGER | Foreign key to previous version |
| `record_hash` | TEXT | SHA-256 hash of record data |
| `previous_hash` | TEXT | Hash of the previous record in chain |
| `solana_txhash` | TEXT | Solana transaction signature (NEW) |

### Indexes

- `idx_domain_active`: Optimizes lookups for active records
- `idx_domain_history`: Optimizes history queries

---

## How Immutability Works

### Create Operation

```
[New Record] → Hash calculated → Stored with is_active=1 → Memo sent to Solana
```

### Update Operation

```
[Old Record]                    [New Record]
is_active=1     →  Update  →    is_active=1
                   Request      previous_record_id → points to old
                   ↓            previous_hash → old record's hash
                is_active=0     solana_txhash → new transaction
                (preserved)
```

### Delete Operation

```
[Active Record]                 [Deletion Marker]
is_active=1     →  Delete  →    is_active=0
                   Request      is_deleted=1
                   ↓            previous_record_id → points to old
                is_active=0     record_value preserved
                (preserved)     solana_txhash → deletion tx
```

### Chain Structure

```
Record 1 (Genesis)     Record 2 (Update)      Record 3 (Delete)
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ id: 1           │    │ id: 2           │    │ id: 3           │
│ value: 1.1.1.1  │◄───│ prev_id: 1      │◄───│ prev_id: 2      │
│ hash: abc123    │    │ prev_hash: abc  │    │ prev_hash: def  │
│ prev_hash: null │    │ hash: def456    │    │ hash: ghi789    │
│ is_active: 0    │    │ is_active: 0    │    │ is_deleted: 1   │
│ txhash: 5Kyd... │    │ txhash: 3Abc... │    │ txhash: 7Xyz... │
└─────────────────┘    └─────────────────┘    └─────────────────┘
        │                      │                      │
        ▼                      ▼                      ▼
    Solana TX              Solana TX              Solana TX
```

---

## Chain Verification

The verification process now uses **on-chain data** from Solana:

1. **Fetch Memos**: Retrieves all memo transactions for the wallet
2. **Filter**: Finds memos matching the domain and record type
3. **Sort**: Orders by block time (oldest first)
4. **Verify Hashes**: Recalculates each record's hash and compares
5. **Verify Linkage**: Ensures `previous_hash` matches the actual hash of the previous record

### Hash Calculation

```python
hash = SHA256(domain_name + record_type + record_value + ttl + timestamp + previous_hash)
```

This ensures any modification to the data will result in a different hash, breaking the chain.

---

## Examples

### Using cURL

**Create a record:**

```bash
curl -X POST http://localhost:8000/api/dns/records \
  -H "Content-Type: application/json" \
  -d '{
    "domain_name": "mysite.com",
    "record_type": "A",
    "record_value": "203.0.113.50",
    "ttl": 3600
  }'
```

**Update a record:**

```bash
curl -X PUT http://localhost:8000/api/dns/records \
  -H "Content-Type: application/json" \
  -d '{
    "domain_name": "mysite.com",
    "record_type": "A",
    "record_value": "203.0.113.100",
    "ttl": 7200
  }'
```

**Delete a record:**

```bash
curl -X DELETE http://localhost:8000/api/dns/records \
  -H "Content-Type: application/json" \
  -d '{
    "domain_name": "mysite.com",
    "record_type": "A"
  }'
```

**Get current record:**

```bash
curl http://localhost:8000/api/dns/records/mysite.com
```

**Get history:**

```bash
curl http://localhost:8000/api/dns/records/mysite.com/history
```

**Verify chain (on-chain):**

```bash
curl http://localhost:8000/api/dns/verify/mysite.com/A
```

### Using Python Requests

```python
import requests

BASE_URL = "http://localhost:8000/api/dns"

# Create
response = requests.post(f"{BASE_URL}/records", json={
    "domain_name": "test.com",
    "record_type": "A",
    "record_value": "10.0.0.1",
    "ttl": 3600
})
data = response.json()
print(f"Created record with Solana TX: {data.get('solana_txhash')}")

# Get history
response = requests.get(f"{BASE_URL}/records/test.com/history")
print(response.json())

# Verify chain (uses Solana)
response = requests.get(f"{BASE_URL}/verify/test.com/A")
result = response.json()
print(f"Valid: {result['valid']}, Solana Verified: {result.get('solana_verified')}")
```

---

## Error Responses

| Status Code | Description |
|-------------|-------------|
| 400 | Bad request (e.g., record already exists for create) |
| 404 | Record not found |
| 422 | Validation error (invalid input) |
| 500 | Internal server error |

**Example Error Response:**

```json
{
  "detail": "Active record already exists for example.com (A). Use update instead."
}
```

---

## Troubleshooting

### Solana Transaction Failures

If `solana_txhash` is `null` in responses:

1. **Check wallet balance**: Ensure the wallet has SOL for transaction fees
2. **Check RPC connectivity**: Verify `SOLANA_RPC_URL` is accessible
3. **View logs**: The server logs detailed Solana transaction status

### Common Issues

| Issue | Solution |
|-------|----------|
| "Account not found" | Fund the wallet with SOL |
| "RPC unavailable" | Check internet connection and RPC URL |
| Verification fails | Ensure records were created with Solana enabled |

---

## License

This project is part of ChainDNS.
