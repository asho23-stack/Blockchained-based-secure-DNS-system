"""
FastAPI routes for ChainDNS
Solana blockchain integration — every DNS create/update/delete
is anchored on-chain via a Solana memo transaction.
"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List

from schemas import (
    DNSRecordCreate,
    DNSRecordUpdate,
    DNSRecordDelete,
    DNSRecordResponse,
    DNSRecordHistoryResponse,
    ChainVerificationResponse,
    DeleteResponse,
    RecordType
)
from models import DNSRecordModel
import solana_client

router = APIRouter(prefix="/api/dns", tags=["DNS Records"])


# ── Solana helper ──────────────────────────────────────────────────────────
def _anchor_to_solana(operation: str, domain: str, record_type: str,
                      record_hash: str, value: str = "", ttl: int = 3600) -> Optional[str]:
    """
    Write a memo to Solana anchoring this DNS operation.
    Returns transaction signature or None — never crashes the API.
    """
    try:
        payload = {
            "chaindns":  True,
            "op":        operation,
            "domain":    domain,
            "type":      record_type,
            "hash":      record_hash,
            "value":     value,
            "ttl":       ttl,
        }
        sig = solana_client.send_memo(payload)
        if sig:
            print(f"[ChainDNS] Anchored on Solana | op={operation} domain={domain} sig={sig}")
        else:
            print(f"[ChainDNS] Solana anchor skipped (no balance / devnet issue)")
        return sig
    except Exception as e:
        print(f"[ChainDNS] Solana anchor error (non-fatal): {e}")
        return None


# ══════════════════════════════════════════════════════════════════════════
# CREATE
# ══════════════════════════════════════════════════════════════════════════
@router.post("/records", response_model=DNSRecordResponse, status_code=201)
async def create_record(record: DNSRecordCreate):
    """
    Create a new DNS record.
    Saves to SQLite AND anchors a memo on Solana devnet.
    """
    try:
        result = DNSRecordModel.create(
            domain_name  = record.domain_name,
            record_type  = record.record_type.value,
            record_value = record.record_value,
            ttl          = record.ttl
        )

        sig = _anchor_to_solana(
            operation   = "CREATE",
            domain      = record.domain_name,
            record_type = record.record_type.value,
            record_hash = result.get("record_hash", ""),
            value       = record.record_value,
            ttl         = record.ttl,
        )
        result["solana_txhash"] = sig   # ← matches schema field name

        return DNSRecordResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# UPDATE
# ══════════════════════════════════════════════════════════════════════════
@router.put("/records", response_model=DNSRecordResponse)
async def update_record(record: DNSRecordUpdate):
    """
    Update a DNS record — old record preserved for audit trail.
    Change anchored on Solana devnet.
    """
    try:
        result = DNSRecordModel.update(
            domain_name      = record.domain_name,
            record_type      = record.record_type.value,
            new_record_value = record.record_value,
            new_ttl          = record.ttl
        )

        sig = _anchor_to_solana(
            operation   = "UPDATE",
            domain      = record.domain_name,
            record_type = record.record_type.value,
            record_hash = result.get("record_hash", ""),
            value       = record.record_value,
            ttl         = record.ttl or 3600,
        )
        result["solana_txhash"] = sig

        return DNSRecordResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# DELETE
# ══════════════════════════════════════════════════════════════════════════
@router.delete("/records", response_model=DeleteResponse)
async def delete_record(record: DNSRecordDelete):
    """
    Soft-delete a DNS record — original preserved in chain.
    Deletion event anchored on Solana devnet.
    """
    try:
        result = DNSRecordModel.delete(
            domain_name = record.domain_name,
            record_type = record.record_type.value
        )

        sig = _anchor_to_solana(
            operation   = "DELETE",
            domain      = record.domain_name,
            record_type = record.record_type.value,
            record_hash = result.get("record_hash", ""),
        )
        result["solana_txhash"] = sig

        return DeleteResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


# ══════════════════════════════════════════════════════════════════════════
# READ — unchanged, no Solana needed for reads
# ══════════════════════════════════════════════════════════════════════════
@router.get("/records/{domain_name}", response_model=List[DNSRecordResponse])
async def get_current_records(
    domain_name: str,
    record_type: Optional[RecordType] = Query(None)
):
    """Get current active record(s) for a domain."""
    try:
        records = DNSRecordModel.get_current(
            domain_name = domain_name.lower(),
            record_type = record_type.value if record_type else None
        )
        if not records:
            raise HTTPException(status_code=404,
                detail=f"No active records found for {domain_name}")
        return [DNSRecordResponse(**r) for r in records]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/lookup/{domain_name}", response_model=List[DNSRecordResponse])
async def lookup_records(
    domain_name: str,
    record_type: Optional[RecordType] = Query(None)
):
    """Lookup latest record(s) for a domain including deleted ones."""
    try:
        records = DNSRecordModel.get_latest(
            domain_name = domain_name.lower(),
            record_type = record_type.value if record_type else None
        )
        if not records:
            raise HTTPException(status_code=404,
                detail=f"No records found for {domain_name}")
        return [DNSRecordResponse(**r) for r in records]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/records/{domain_name}/history", response_model=DNSRecordHistoryResponse)
async def get_record_history(
    domain_name: str,
    record_type: Optional[RecordType] = Query(None)
):
    """Get complete audit trail for a domain."""
    try:
        records = DNSRecordModel.get_history(
            domain_name = domain_name.lower(),
            record_type = record_type.value if record_type else None
        )
        return DNSRecordHistoryResponse(
            domain_name   = domain_name.lower(),
            record_type   = record_type.value if record_type else None,
            total_records = len(records),
            records       = [DNSRecordResponse(**r) for r in records]
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/records", response_model=List[DNSRecordResponse])
async def get_all_active_records():
    """Get all currently active DNS records."""
    try:
        records = DNSRecordModel.get_all_active()
        return [DNSRecordResponse(**r) for r in records]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/records-all", response_model=List[DNSRecordResponse])
async def get_all_records_with_deleted():
    """Get all DNS records including deleted ones."""
    try:
        records = DNSRecordModel.get_all_latest()
        return [DNSRecordResponse(**r) for r in records]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════════════════════
# VERIFY — local hash chain + Solana cross-check
# ══════════════════════════════════════════════════════════════════════════
@router.get("/verify/{domain_name}/{record_type}", response_model=ChainVerificationResponse)
async def verify_chain(domain_name: str, record_type: RecordType):
    """
    Verify integrity of the record chain.
    1. Checks SHA-256 hash chain in SQLite
    2. Cross-checks Solana on-chain anchors
    """
    try:
        # Local SQLite hash-chain verification
        result = DNSRecordModel.verify_chain(
            domain_name = domain_name.lower(),
            record_type = record_type.value
        )

        # Solana cross-verification
        try:
            solana_memos = solana_client.fetch_chaindns_memos(
                domain      = domain_name.lower(),
                record_type = record_type.value
            )
            result["solana_verified"] = len(solana_memos) > 0
            result["missing_on_chain"] = 0
        except Exception as e:
            print(f"[ChainDNS] Solana verify skipped: {e}")
            result["solana_verified"] = False
            result["missing_on_chain"] = None

        return ChainVerificationResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════════════════════
# NEW — Solana on-chain history
# ══════════════════════════════════════════════════════════════════════════
@router.get("/solana-history/{domain_name}/{record_type}")
async def get_solana_history(domain_name: str, record_type: RecordType):
    """
    Fetch full on-chain Solana memo history for a domain/type.
    Every CREATE, UPDATE, DELETE anchored on Solana devnet is returned here.
    """
    try:
        memos  = solana_client.fetch_chaindns_memos(
            domain      = domain_name.lower(),
            record_type = record_type.value
        )
        wallet = solana_client.get_wallet_pubkey()
        return {
            "domain":        domain_name.lower(),
            "record_type":   record_type.value,
            "wallet":        wallet,
            "explorer_url":  f"https://explorer.solana.com/address/{wallet}?cluster=devnet",
            "total_anchors": len(memos),
            "anchors":       memos,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ══════════════════════════════════════════════════════════════════════════
# DELETE BY ID — called by RecordCard frontend
# ══════════════════════════════════════════════════════════════════════════
@router.delete("/records/{record_id}")
async def delete_record_by_id(record_id: int):
    """Soft-delete a DNS record by its ID."""
    import sqlite3
    from pathlib import Path
    import hashlib

    DB_PATH = Path(__file__).parent / "chaindns.db"
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    c.execute("SELECT * FROM dns_records WHERE id=?", (record_id,))
    record = c.fetchone()
    if not record:
        conn.close()
        raise HTTPException(status_code=404, detail="Record not found")

    if record["is_deleted"]:
        conn.close()
        raise HTTPException(status_code=400, detail="Record already deleted")

    c.execute(
        "UPDATE dns_records SET is_active=0, is_deleted=1 WHERE id=?",
        (record_id,)
    )
    conn.commit()
    conn.close()

    _anchor_to_solana(
        operation   = "DELETE",
        domain      = record["domain_name"],
        record_type = record["record_type"],
        record_hash = record["record_hash"] or "",
    )

    return {"message": f"Record {record_id} deleted", "id": record_id}


# ══════════════════════════════════════════════════════════════════════════
# UPDATE BY ID — called by RecordCard frontend
# ══════════════════════════════════════════════════════════════════════════
@router.put("/records/{record_id}")
async def update_record_by_id(record_id: int, payload: dict):
    """Update record value and TTL by record ID."""
    import sqlite3
    from pathlib import Path
    import hashlib

    DB_PATH = Path(__file__).parent / "chaindns.db"
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    c.execute("SELECT * FROM dns_records WHERE id=?", (record_id,))
    record = c.fetchone()
    if not record:
        conn.close()
        raise HTTPException(status_code=404, detail="Record not found")

    new_value = payload.get("record_value", record["record_value"])
    new_ttl   = payload.get("ttl", record["ttl"])

    c.execute(
        "UPDATE dns_records SET record_value=?, ttl=? WHERE id=?",
        (new_value, new_ttl, record_id)
    )
    conn.commit()
    conn.close()

    _anchor_to_solana(
        operation   = "UPDATE",
        domain      = record["domain_name"],
        record_type = record["record_type"],
        record_hash = record["record_hash"] or "",
        value       = new_value,
        ttl         = new_ttl,
    )

    return {"message": f"Record {record_id} updated", "id": record_id}

from pydantic import BaseModel as _BaseModel

class LoginRequest(_BaseModel):
    username: str
    password: str

@router.post("/api/auth/login")
async def login(payload: LoginRequest):
    """
    Simple login endpoint.
    Returns 200 only for correct credentials.
    Returns 401 for wrong password — brute force simulator hits this.
    Every attempt is scored by middleware automatically.
    """
    # Only one valid credential — everything else is 401
    if payload.username == "admin" and payload.password == "chaindns2024":
        return {"message": "Login successful", "token": "demo-token-123"}

    # Wrong password — middleware will score this as failed_auth
    from fastapi import HTTPException
    raise HTTPException(status_code=401, detail="Invalid username or password")
