"""
brute_force_simulator.py
Simulates a real brute force login attack against ChainDNS.
Run this while your backend is running — watch the anomaly dashboard fill up!

Usage:
    python brute_force_simulator.py
"""

import requests
import time
import random

BASE_URL = "http://localhost:8000"

# Common passwords an attacker would try
PASSWORDS = [
    "password", "password123", "admin", "admin123", "123456",
    "letmein", "welcome", "monkey", "dragon", "master",
    "chaindns", "dns123", "admin@123", "Admin123", "root",
    "toor", "pass123", "qwerty", "abc123", "iloveyou",
    "1q2w3e", "111111", "sunshine", "princess", "football",
    "shadow", "superman", "michael", "jessica", "baseball",
    "dns@2024", "ChainDNS@1", "Secure123", "blockchain",
    "solana123", "web3admin", "dnsadmin", "Admin@2024",
    "P@ssw0rd", "Ch@inDNS1", "DNS$ecure", "Admin#123",
]

USERNAME = "admin"
ATTACK_IP = "45.33.32.156"   # Fake attacker IP in headers

print("=" * 55)
print("  ChainDNS Brute Force Attack Simulator")
print("=" * 55)
print(f"  Target   : {BASE_URL}/api/auth/login")
print(f"  Username : {USERNAME}")
print(f"  Attempts : {len(PASSWORDS)} passwords")
print(f"  Attacker : {ATTACK_IP}")
print("=" * 55)
print()
print("Starting attack simulation...")
print("Watch your anomaly dashboard at localhost:3000/admin/anomaly")
print()

success  = False
attempts = 0

for i, password in enumerate(PASSWORDS):
    attempts += 1

    try:
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={
                "username": USERNAME,
                "password": password,
            },
            headers={
                "X-Forwarded-For": ATTACK_IP,
                "User-Agent": "Mozilla/5.0 (attack-bot)",
                "Content-Type": "application/json",
            },
            timeout=5
        )

        status = response.status_code

        if status == 200:
            print(f"  [{attempts:>3}] ✓ PASSWORD FOUND: '{password}' — Status {status}")
            success = True
            break
        elif status == 401:
            print(f"  [{attempts:>3}] ✗ Failed: '{password}' — Status {status} Unauthorized")
        elif status == 429:
            print(f"  [{attempts:>3}] ⚠ Rate limited! '{password}' — Status {status}")
        elif status == 404:
            print(f"  [{attempts:>3}] — '{password}' — Status {status} (endpoint may differ)")
        else:
            print(f"  [{attempts:>3}] ? '{password}' — Status {status}")

    except requests.exceptions.ConnectionError:
        print(f"  [{attempts:>3}] ! Connection failed — is backend running on port 8000?")
        break
    except requests.exceptions.Timeout:
        print(f"  [{attempts:>3}] ! Timeout for '{password}'")

    # Small delay between attempts — still fast enough to trigger detection
    time.sleep(0.1)

print()
print("=" * 55)
print(f"  Attack complete — {attempts} attempts made")
if success:
    print("  Result: Password found!")
else:
    print("  Result: No password found — all attempts failed")
print()
print("  Now check your anomaly dashboard:")
print("  → localhost:3000/admin/anomaly")
print("  → Filter by HIGH severity")
print("  → Look for POST /api/auth/login alerts")
print("  → Attack type: brute_force_login")
print("=" * 55)
