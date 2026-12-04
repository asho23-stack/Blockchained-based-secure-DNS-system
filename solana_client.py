"""
Solana client for ChainDNS - handles all Solana blockchain interactions.
This module owns ALL Solana interaction - nothing else should import solana directly.
"""
import os
import json
import logging
import traceback
from typing import Optional

import base64
import base58

from solana.rpc.api import Client
from solana.rpc.commitment import Confirmed
from solana.rpc.types import TxOpts
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.transaction import Transaction
from solders.instruction import Instruction, AccountMeta
from solders.message import Message

# Module-level globals
_wallet: Optional[Keypair] = None
_client: Optional[Client] = None

# Memo program ID on Solana (SPL Memo v1)
MEMO_PROGRAM_ID = Pubkey.from_string("Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo")

logger = logging.getLogger(__name__)


def _get_client() -> Client:
    """Get or create the Solana RPC client."""
    global _client
    if _client is None:
        rpc_url = os.getenv("SOLANA_RPC_URL", "https://api.devnet.solana.com")
        # Set timeout to 30 seconds
        _client = Client(rpc_url, timeout=30)
    return _client


def load_or_create_wallet() -> Keypair:
    """
    Load wallet from file or create a new one.

    Reads SOLANA_WALLET_PATH from env (default: solana_wallet.json)
    If file exists: load the 64-byte keypair JSON array from it
    If file does not exist: generate a new Keypair, save it, print airdrop command

    Returns:
        Keypair: The loaded or created wallet keypair
    """
    global _wallet

    wallet_path = os.getenv("SOLANA_WALLET_PATH", "solana_wallet.json")

    if os.path.exists(wallet_path):
        # Load existing wallet
        with open(wallet_path, 'r') as f:
            secret_key_list = json.load(f)
        secret_bytes = bytes(secret_key_list)
        _wallet = Keypair.from_bytes(secret_bytes)
        print(f"[ChainDNS] Loaded existing wallet: {_wallet.pubkey()}")
    else:
        # Create new wallet
        _wallet = Keypair()
        # Save the full 64-byte secret key (32 bytes secret + 32 bytes public)
        secret_bytes = bytes(_wallet)
        secret_list = list(secret_bytes)

        with open(wallet_path, 'w') as f:
            json.dump(secret_list, f)

        pubkey = str(_wallet.pubkey())
        print(f"[ChainDNS] Created new wallet: {pubkey}")
        print(f"[ChainDNS] Wallet saved to: {wallet_path}")
        print(f"[ChainDNS] Fund this wallet with:")
        print(f"    solana airdrop 2 {pubkey} --url https://api.devnet.solana.com")

    return _wallet


def get_wallet_pubkey() -> str:
    """
    Return the base58 public key of the loaded wallet as a string.

    Returns:
        str: The wallet's public key in base58 format
    """
    global _wallet
    if _wallet is None:
        raise RuntimeError("Wallet not loaded. Call load_or_create_wallet() first.")
    return str(_wallet.pubkey())


def send_memo(memo_payload: dict) -> Optional[str]:
    """
    Send a memo transaction to Solana with the given payload.

    Args:
        memo_payload: Dictionary to serialize as JSON and store in memo

    Returns:
        Transaction signature as base58 string on success, None on any failure
    """
    global _wallet

    if _wallet is None:
        print("[ChainDNS] ERROR: Wallet not loaded. Cannot send memo.")
        return None

    try:
        print(f"[ChainDNS] Starting memo transaction for domain: {memo_payload.get('domain')}")

        client = _get_client()
        print("[ChainDNS] Got RPC client")

        # Serialize memo to compact JSON
        memo_json = json.dumps(memo_payload, separators=(',', ':'))
        memo_bytes = memo_json.encode('utf-8')
        print(f"[ChainDNS] Memo size: {len(memo_bytes)} bytes")

        # Max memo size is 566 bytes - truncate "value" field if needed
        if len(memo_bytes) > 566:
            print(f"[ChainDNS] WARNING: Memo too large ({len(memo_bytes)} bytes), truncating 'value' field")
            excess = len(memo_bytes) - 566
            if 'value' in memo_payload and isinstance(memo_payload['value'], str):
                value = memo_payload['value']
                if len(value) > excess + 3:
                    memo_payload['value'] = value[:-(excess + 3)] + "..."
                else:
                    memo_payload['value'] = "..."
                memo_json = json.dumps(memo_payload, separators=(',', ':'))
                memo_bytes = memo_json.encode('utf-8')

        # Build memo instruction
        memo_instruction = Instruction(
            program_id=MEMO_PROGRAM_ID,
            accounts=[
                AccountMeta(pubkey=_wallet.pubkey(), is_signer=True, is_writable=False)
            ],
            data=memo_bytes
        )
        print("[ChainDNS] Built memo instruction")

        # Get recent blockhash
        print("[ChainDNS] Fetching recent blockhash...")
        blockhash_resp = client.get_latest_blockhash(commitment=Confirmed)
        recent_blockhash = blockhash_resp.value.blockhash
        print(f"[ChainDNS] Got blockhash: {recent_blockhash}")

        # Build message and transaction
        message = Message.new_with_blockhash(
            [memo_instruction],
            _wallet.pubkey(),
            recent_blockhash
        )

        # Create and sign transaction
        tx = Transaction.new_unsigned(message)
        tx.sign([_wallet], recent_blockhash)
        print("[ChainDNS] Transaction signed")

        # Send transaction (skip_confirmation=True for non-blocking)
        print("[ChainDNS] Sending transaction to Solana...")
        result = client.send_transaction(
            tx,
            opts=TxOpts(
                skip_preflight=False,
                preflight_commitment=Confirmed,
                skip_confirmation=True,  # Don't wait for confirmation
            )
        )

        signature = str(result.value)
        print(f"[ChainDNS] Transaction sent successfully! Signature: {signature}")
        return signature

    except Exception as e:
        print(f"[ChainDNS] Failed to send memo transaction: {e}")
        logger.error(traceback.format_exc())
        return None


def fetch_chaindns_memos(domain: str, record_type: str) -> list:
    """
    Fetch all ChainDNS memo transactions for a specific domain and record type.

    Args:
        domain: The domain name to filter by
        record_type: The record type to filter by (A, AAAA, CNAME, etc.)

    Returns:
        List of parsed memo dictionaries, sorted by blockTime ascending (oldest first)
    """
    global _wallet

    if _wallet is None:
        raise RuntimeError("Wallet not loaded. Call load_or_create_wallet() first.")

    client = _get_client()
    results = []
    all_signatures = []

    # Paginate through all signatures for this wallet
    before = None
    while True:
        if before:
            sig_resp = client.get_signatures_for_address(
                _wallet.pubkey(),
                before=before,
                commitment=Confirmed
            )
        else:
            sig_resp = client.get_signatures_for_address(
                _wallet.pubkey(),
                commitment=Confirmed
            )

        signatures = sig_resp.value
        if not signatures:
            break

        all_signatures.extend(signatures)

        # Check if there are more signatures
        if len(signatures) < 1000:  # Default limit, no more pages
            break

        # Get the last signature for pagination
        before = signatures[-1].signature

    # Process each transaction
    for sig_info in all_signatures:
        try:
            # Skip failed transactions
            if sig_info.err is not None:
                continue

            # Get full transaction
            tx_resp = client.get_transaction(
                sig_info.signature,
                encoding="json",
                commitment=Confirmed,
                max_supported_transaction_version=0
            )

            if tx_resp.value is None:
                continue

            tx = tx_resp.value
            block_time = tx.block_time

            # Extract memo from transaction
            # The memo is in the instruction data
            transaction_data = tx.transaction

            # Handle both legacy and versioned transactions
            if hasattr(transaction_data, 'transaction'):
                # Versioned transaction
                inner_tx = transaction_data.transaction
            else:
                inner_tx = transaction_data

            # Get the message and instructions
            if hasattr(inner_tx, 'message'):
                message = inner_tx.message
            else:
                continue

            # Find memo instruction
            memo_data = None
            if hasattr(message, 'instructions'):
                for ix in message.instructions:
                    # Check if this is a memo program instruction
                    if hasattr(message, 'account_keys'):
                        program_idx = ix.program_id_index
                        if program_idx < len(message.account_keys):
                            program_id = message.account_keys[program_idx]
                            if str(program_id) == str(MEMO_PROGRAM_ID):
                                # Decode the memo data based on its type
                                data = ix.data
                                if isinstance(data, str):
                                    # JSON encoding returns base58 string
                                    try:
                                        memo_data = base58.b58decode(data)
                                    except Exception:
                                        # Try base64 as fallback
                                        try:
                                            memo_data = base64.b64decode(data)
                                        except Exception:
                                            memo_data = data.encode('utf-8')
                                elif isinstance(data, (list, tuple)):
                                    memo_data = bytes(data)
                                elif isinstance(data, bytes):
                                    memo_data = data
                                else:
                                    memo_data = bytes(data)
                                break

            if memo_data is None:
                continue

            # Try to decode and parse memo as JSON
            try:
                if isinstance(memo_data, bytes):
                    memo_str = memo_data.decode('utf-8')
                else:
                    memo_str = str(memo_data)
                memo_dict = json.loads(memo_str)
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue

            # Check if this is a ChainDNS memo
            if not memo_dict.get('chaindns'):
                continue

            # Filter by domain and record type
            if memo_dict.get('domain') != domain:
                continue
            if memo_dict.get('type') != record_type:
                continue

            # Add block time for sorting
            memo_dict['_block_time'] = block_time
            results.append(memo_dict)

        except Exception as e:
            logger.warning(f"Failed to process transaction {sig_info.signature}: {e}")
            continue

    # Sort by block time ascending (oldest first)
    results.sort(key=lambda x: x.get('_block_time', 0) or 0)

    # Remove internal block_time field
    for r in results:
        r.pop('_block_time', None)

    return results
