"""
Database models for ChainDNS - Blockchain-inspired DNS system
Records are immutable - updates create new records, deletes are soft deletes
"""
import sqlite3
import hashlib
import logging
from datetime import datetime
from typing import Optional

import solana_client

logger = logging.getLogger(__name__)


def get_db_connection():
    """Get database connection with row factory"""
    conn = sqlite3.connect('chaindns.db')
    conn.row_factory = sqlite3.Row
    return conn


def calculate_record_hash(
    domain_name: str,
    record_type: str,
    record_value: str,
    ttl: int,
    timestamp: str,
    previous_hash: Optional[str] = None
) -> str:
    """Calculate hash for a record (blockchain-like)"""
    data = f"{domain_name}{record_type}{record_value}{ttl}{timestamp}{previous_hash or ''}"
    return hashlib.sha256(data.encode()).hexdigest()


def init_db():
    """Initialize the database with required tables"""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS dns_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain_name TEXT NOT NULL,
            record_type TEXT NOT NULL,
            record_value TEXT NOT NULL,
            ttl INTEGER DEFAULT 3600,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active INTEGER DEFAULT 1,
            is_deleted INTEGER DEFAULT 0,
            previous_record_id INTEGER,
            record_hash TEXT NOT NULL,
            previous_hash TEXT,
            FOREIGN KEY (previous_record_id) REFERENCES dns_records(id)
        )
    ''')

    # Index for faster lookups
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_domain_active
        ON dns_records(domain_name, record_type, is_active, is_deleted)
    ''')

    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_domain_history
        ON dns_records(domain_name, record_type, created_at)
    ''')

    # Migration: Add solana_txhash column if it doesn't exist
    cursor.execute("PRAGMA table_info(dns_records)")
    columns = [row[1] for row in cursor.fetchall()]
    if "solana_txhash" not in columns:
        cursor.execute("ALTER TABLE dns_records ADD COLUMN solana_txhash TEXT DEFAULT NULL")
        conn.commit()

    conn.commit()
    conn.close()


class DNSRecordModel:
    """Model class for DNS record operations with blockchain-like immutability"""

    @staticmethod
    def create(
        domain_name: str,
        record_type: str,
        record_value: str,
        ttl: int = 3600
    ) -> dict:
        """Create a new DNS record"""
        conn = get_db_connection()
        cursor = conn.cursor()

        timestamp = datetime.utcnow().isoformat()

        # Check if there's an existing active record for this domain/type
        cursor.execute('''
            SELECT id, record_hash FROM dns_records
            WHERE domain_name = ? AND record_type = ? AND is_active = 1 AND is_deleted = 0
            ORDER BY created_at DESC LIMIT 1
        ''', (domain_name, record_type))

        existing = cursor.fetchone()
        previous_record_id = None
        previous_hash = None

        if existing:
            # Record already exists - this should use update instead
            conn.close()
            raise ValueError(f"Active record already exists for {domain_name} ({record_type}). Use update instead.")

        # Calculate hash
        record_hash = calculate_record_hash(
            domain_name, record_type, record_value, ttl, timestamp, previous_hash
        )

        cursor.execute('''
            INSERT INTO dns_records
            (domain_name, record_type, record_value, ttl, created_at, is_active, is_deleted,
             previous_record_id, record_hash, previous_hash)
            VALUES (?, ?, ?, ?, ?, 1, 0, ?, ?, ?)
        ''', (domain_name, record_type, record_value, ttl, timestamp,
              previous_record_id, record_hash, previous_hash))

        record_id = cursor.lastrowid
        conn.commit()

        # Send memo to Solana (non-blocking on failure)
        solana_txhash = None
        try:
            memo = {
                "chaindns": True,
                "v": 1,
                "domain": domain_name,
                "type": record_type,
                "value": record_value,
                "ttl": ttl,
                "ts": str(timestamp),
                "active": True,
                "deleted": False,
                "hash": record_hash,
                "prev_hash": None,
                "prev_id": None
            }
            solana_txhash = solana_client.send_memo(memo)
            if solana_txhash:
                cursor.execute(
                    "UPDATE dns_records SET solana_txhash = ? WHERE id = ?",
                    (solana_txhash, record_id)
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to send Solana memo for record {record_id}: {e}")

        conn.close()

        return {
            "id": record_id,
            "domain_name": domain_name,
            "record_type": record_type,
            "record_value": record_value,
            "ttl": ttl,
            "created_at": timestamp,
            "is_active": True,
            "is_deleted": False,
            "record_hash": record_hash,
            "previous_hash": previous_hash,
            "solana_txhash": solana_txhash
        }

    @staticmethod
    def update(
        domain_name: str,
        record_type: str,
        new_record_value: str,
        new_ttl: Optional[int] = None
    ) -> dict:
        """
        Update a DNS record by creating a new record and marking old one as inactive.
        This maintains immutability - old record is preserved but flagged.
        """
        conn = get_db_connection()
        cursor = conn.cursor()

        # Find the current active record
        cursor.execute('''
            SELECT id, record_hash, ttl FROM dns_records
            WHERE domain_name = ? AND record_type = ? AND is_active = 1 AND is_deleted = 0
            ORDER BY created_at DESC LIMIT 1
        ''', (domain_name, record_type))

        existing = cursor.fetchone()

        if not existing:
            conn.close()
            raise ValueError(f"No active record found for {domain_name} ({record_type})")

        previous_record_id = existing['id']
        previous_hash = existing['record_hash']
        ttl = new_ttl if new_ttl is not None else existing['ttl']

        # Mark old record as inactive (but keep it in the chain)
        cursor.execute('''
            UPDATE dns_records SET is_active = 0
            WHERE id = ?
        ''', (previous_record_id,))

        # Create new record linked to the old one
        timestamp = datetime.utcnow().isoformat()
        record_hash = calculate_record_hash(
            domain_name, record_type, new_record_value, ttl, timestamp, previous_hash
        )

        cursor.execute('''
            INSERT INTO dns_records
            (domain_name, record_type, record_value, ttl, created_at, is_active, is_deleted,
             previous_record_id, record_hash, previous_hash)
            VALUES (?, ?, ?, ?, ?, 1, 0, ?, ?, ?)
        ''', (domain_name, record_type, new_record_value, ttl, timestamp,
              previous_record_id, record_hash, previous_hash))

        record_id = cursor.lastrowid
        conn.commit()

        # Send memo to Solana (non-blocking on failure)
        solana_txhash = None
        try:
            memo = {
                "chaindns": True,
                "v": 1,
                "domain": domain_name,
                "type": record_type,
                "value": new_record_value,
                "ttl": ttl,
                "ts": str(timestamp),
                "active": True,
                "deleted": False,
                "hash": record_hash,
                "prev_hash": previous_hash,
                "prev_id": previous_record_id
            }
            solana_txhash = solana_client.send_memo(memo)
            if solana_txhash:
                cursor.execute(
                    "UPDATE dns_records SET solana_txhash = ? WHERE id = ?",
                    (solana_txhash, record_id)
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to send Solana memo for record {record_id}: {e}")

        conn.close()

        return {
            "id": record_id,
            "domain_name": domain_name,
            "record_type": record_type,
            "record_value": new_record_value,
            "ttl": ttl,
            "created_at": timestamp,
            "is_active": True,
            "is_deleted": False,
            "record_hash": record_hash,
            "previous_hash": previous_hash,
            "previous_record_id": previous_record_id,
            "solana_txhash": solana_txhash
        }

    @staticmethod
    def delete(domain_name: str, record_type: str) -> dict:
        """
        Soft delete a DNS record by creating a deletion marker.
        The original record remains but is marked as deleted.
        """
        conn = get_db_connection()
        cursor = conn.cursor()

        # Find the current active record
        cursor.execute('''
            SELECT id, record_hash, record_value, ttl FROM dns_records
            WHERE domain_name = ? AND record_type = ? AND is_active = 1 AND is_deleted = 0
            ORDER BY created_at DESC LIMIT 1
        ''', (domain_name, record_type))

        existing = cursor.fetchone()

        if not existing:
            conn.close()
            raise ValueError(f"No active record found for {domain_name} ({record_type})")

        previous_record_id = existing['id']
        previous_hash = existing['record_hash']

        # Mark old record as inactive
        cursor.execute('''
            UPDATE dns_records SET is_active = 0
            WHERE id = ?
        ''', (previous_record_id,))

        # Create deletion marker record
        timestamp = datetime.utcnow().isoformat()
        record_hash = calculate_record_hash(
            domain_name, record_type, "DELETED", 0, timestamp, previous_hash
        )

        cursor.execute('''
            INSERT INTO dns_records
            (domain_name, record_type, record_value, ttl, created_at, is_active, is_deleted,
             previous_record_id, record_hash, previous_hash)
            VALUES (?, ?, ?, ?, ?, 0, 1, ?, ?, ?)
        ''', (domain_name, record_type, existing['record_value'], existing['ttl'], timestamp,
              previous_record_id, record_hash, previous_hash))

        record_id = cursor.lastrowid
        conn.commit()

        # Send memo to Solana (non-blocking on failure)
        solana_txhash = None
        try:
            memo = {
                "chaindns": True,
                "v": 1,
                "domain": domain_name,
                "type": record_type,
                "value": existing['record_value'],
                "ttl": existing['ttl'],
                "ts": str(timestamp),
                "active": False,
                "deleted": True,
                "hash": record_hash,
                "prev_hash": previous_hash,
                "prev_id": previous_record_id
            }
            solana_txhash = solana_client.send_memo(memo)
            if solana_txhash:
                cursor.execute(
                    "UPDATE dns_records SET solana_txhash = ? WHERE id = ?",
                    (solana_txhash, record_id)
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to send Solana memo for record {record_id}: {e}")

        conn.close()

        return {
            "id": record_id,
            "domain_name": domain_name,
            "record_type": record_type,
            "deleted_at": timestamp,
            "record_hash": record_hash,
            "previous_record_id": previous_record_id,
            "message": "Record marked as deleted (soft delete)",
            "solana_txhash": solana_txhash
        }

    @staticmethod
    def get_current(domain_name: str, record_type: Optional[str] = None) -> list:
        """Get the current active record(s) for a domain"""
        conn = get_db_connection()
        cursor = conn.cursor()

        if record_type:
            cursor.execute('''
                SELECT * FROM dns_records
                WHERE domain_name = ? AND record_type = ? AND is_active = 1 AND is_deleted = 0
                ORDER BY created_at DESC
            ''', (domain_name, record_type))
        else:
            cursor.execute('''
                SELECT * FROM dns_records
                WHERE domain_name = ? AND is_active = 1 AND is_deleted = 0
                ORDER BY record_type, created_at DESC
            ''', (domain_name,))

        records = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return records

    @staticmethod
    def get_history(domain_name: str, record_type: Optional[str] = None) -> list:
        """
        Get the complete history of all records for a domain.
        This shows the full audit trail including all updates and deletions.
        """
        conn = get_db_connection()
        cursor = conn.cursor()

        if record_type:
            cursor.execute('''
                SELECT * FROM dns_records
                WHERE domain_name = ? AND record_type = ?
                ORDER BY created_at ASC
            ''', (domain_name, record_type))
        else:
            cursor.execute('''
                SELECT * FROM dns_records
                WHERE domain_name = ?
                ORDER BY record_type, created_at ASC
            ''', (domain_name,))

        records = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return records

    @staticmethod
    def get_all_active() -> list:
        """Get all currently active DNS records"""
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute('''
            SELECT * FROM dns_records
            WHERE is_active = 1 AND is_deleted = 0
            ORDER BY domain_name, record_type, created_at DESC
        ''')

        records = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return records

    @staticmethod
    def get_all_latest() -> list:
        """
        Get the latest record for each domain/type combination, including deleted ones.
        This is used for admin panel to show all records with their current status.
        """
        conn = get_db_connection()
        cursor = conn.cursor()

        # Get the latest record for each domain_name + record_type combination
        cursor.execute('''
            SELECT d1.* FROM dns_records d1
            INNER JOIN (
                SELECT domain_name, record_type, MAX(created_at) as max_created
                FROM dns_records
                GROUP BY domain_name, record_type
            ) d2 ON d1.domain_name = d2.domain_name
               AND d1.record_type = d2.record_type
               AND d1.created_at = d2.max_created
            ORDER BY d1.domain_name, d1.record_type
        ''')

        records = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return records

    @staticmethod
    def get_latest(domain_name: str, record_type: Optional[str] = None) -> list:
        """
        Get the latest record(s) for a domain, including deleted ones.
        Returns the most recent record for each record type, regardless of status.
        This is used for lookup to show deleted records in the UI.
        """
        conn = get_db_connection()
        cursor = conn.cursor()

        if record_type:
            # Get the latest record for specific type (could be active or deleted)
            cursor.execute('''
                SELECT * FROM dns_records
                WHERE domain_name = ? AND record_type = ?
                ORDER BY created_at DESC
                LIMIT 1
            ''', (domain_name, record_type))
        else:
            # Get the latest record for each record type
            cursor.execute('''
                SELECT d1.* FROM dns_records d1
                INNER JOIN (
                    SELECT record_type, MAX(created_at) as max_created
                    FROM dns_records
                    WHERE domain_name = ?
                    GROUP BY record_type
                ) d2 ON d1.record_type = d2.record_type AND d1.created_at = d2.max_created
                WHERE d1.domain_name = ?
                ORDER BY d1.record_type
            ''', (domain_name, domain_name))

        records = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return records

    @staticmethod
    def verify_chain(domain_name: str, record_type: str) -> dict:
        """
        Verify the integrity of the record chain for a domain using on-chain data.
        Fetches records from Solana and validates hash chain integrity.
        """
        # Step 1: Fetch on-chain records
        try:
            on_chain_records = solana_client.fetch_chaindns_memos(domain_name, record_type)
        except Exception as e:
            logger.error(f"Solana RPC error during verification: {e}")
            return {
                "valid": False,
                "message": "Solana RPC unavailable. Cannot verify on-chain.",
                "total_records": 0
            }

        # Step 2: Check if any records exist on-chain
        if not on_chain_records:
            return {
                "valid": False,
                "message": "No on-chain records found for this domain/type.",
                "total_records": 0
            }

        # Step 3: Verify hash chain integrity
        def compute_hash(domain, rtype, value, ttl, ts, prev_hash):
            data = f"{domain}{rtype}{value}{ttl}{ts}{prev_hash or ''}"
            return hashlib.sha256(data.encode()).hexdigest()

        for i, record in enumerate(on_chain_records):
            domain = record.get("domain")
            rtype = record.get("type")
            value = record.get("value")
            ttl = record.get("ttl")
            ts = record.get("ts")
            prev_hash = record.get("prev_hash")
            record_hash = record.get("hash")

            if i == 0:
                # Genesis record: prev_hash must be None
                if prev_hash is not None:
                    return {
                        "valid": False,
                        "message": f"Genesis record has non-null prev_hash at on-chain record index 0",
                        "record_index": 0,
                        "total_records": len(on_chain_records)
                    }
            else:
                # Non-genesis: verify chain linkage
                expected_prev_hash = on_chain_records[i - 1].get("hash")
                if prev_hash != expected_prev_hash:
                    return {
                        "valid": False,
                        "message": f"Chain linkage broken at on-chain record index {i}",
                        "record_index": i,
                        "total_records": len(on_chain_records)
                    }

            # Verify hash computation
            expected_hash = compute_hash(domain, rtype, value, ttl, ts, prev_hash)
            if record_hash != expected_hash:
                return {
                    "valid": False,
                    "message": f"Hash mismatch at on-chain record index {i}",
                    "record_index": i,
                    "total_records": len(on_chain_records)
                }

        # Step 4: Count records missing on-chain
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT COUNT(*) FROM dns_records
            WHERE domain_name = ? AND record_type = ? AND solana_txhash IS NULL
        ''', (domain_name, record_type))
        missing_on_chain = cursor.fetchone()[0]
        conn.close()

        # Step 5: Return success
        return {
            "valid": True,
            "message": "Chain integrity verified (on-chain)",
            "total_records": len(on_chain_records),
            "solana_verified": True,
            "missing_on_chain": missing_on_chain
        }
