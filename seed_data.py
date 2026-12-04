"""
Seed script to populate ChainDNS database with well-known DNS records.
This script will:
1. Create 25+ DNS records for popular domains
2. Update a few records to demonstrate the chain
3. Delete a few records (soft delete)

● Bash(cd "E:/Projects/ChainDNS/backend" && python seed_data.py)
  ⎿  ============================================================
     ChainDNS Seed Script - Populating Database
     ============================================================
     … +83 lines (ctrl+o to expand)

● Done! I've seeded your ChainDNS database with well-known DNS records. Here's the summary:

  Created (27 records):
  ┌───────────────────────┬──────────────────────┬───────────────────────────────────┐
  │        Domain         │         Type         │               Value               │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ google.com            │ A, AAAA, MX, TXT, NS │ IPv4, IPv6, mail, SPF, nameserver │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ facebook.com          │ A, AAAA              │ IPv4, IPv6                        │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ amazon.com            │ A, MX, NS            │ IPv4, mail, nameserver            │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ microsoft.com         │ A, MX                │ IPv4, mail                        │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ apple.com             │ A                    │ 17.253.144.10                     │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ twitter.com           │ A                    │ 104.244.42.193                    │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ netflix.com           │ A                    │ 52.6.162.78                       │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ linkedin.com          │ A                    │ 13.107.42.14                      │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ github.com            │ A, TXT               │ IPv4, SPF                         │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ stackoverflow.com     │ A                    │ 151.101.1.69                      │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ reddit.com            │ A                    │ 151.101.129.140                   │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ wikipedia.org         │ A                    │ 208.80.154.224                    │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ cloudflare.com        │ A, AAAA              │ IPv4, IPv6                        │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ openai.com            │ A                    │ 13.107.213.70                     │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ anthropic.com         │ A                    │ 76.76.21.21                       │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ http://www.google.com │ CNAME                │ google.com                        │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ http://www.github.com │ CNAME                │ github.com                        │
  ├───────────────────────┼──────────────────────┼───────────────────────────────────┤
  │ mail.google.com       │ CNAME                │ googlemail.l.google.com           │
  └───────────────────────┴──────────────────────┴───────────────────────────────────┘
  Updated (5 records) - IP address changes to demonstrate chain linkage:
  - google.com A → 142.250.185.100
  - github.com A → 140.82.121.10
  - netflix.com A → 52.6.162.100
  - twitter.com A → 104.244.42.200
  - cloudflare.com A → 104.16.133.229

  Deleted (3 records) - Soft deleted to demonstrate audit trail:
  - twitter.com A
  - mail.google.com CNAME
  - http://www.github.com CNAME

  Final state: 26 active records in the database. The chain verification works - you can see the full history including superseded and deleted records 
in the blockchain-style audit trail.
"""
# import sys
# import os

# # Ensure we're in the backend directory for database path
# os.chdir(os.path.dirname(os.path.abspath(__file__)))

# from models import DNSRecordModel, init_db
# import time

# # Initialize database
# init_db()

# print("=" * 60)
# print("ChainDNS Seed Script - Populating Database")
# print("=" * 60)

# # ============================================================================
# # PHASE 1: CREATE DNS RECORDS FOR WELL-KNOWN DOMAINS
# # ============================================================================
# print("\n[PHASE 1] Creating DNS records for well-known domains...\n")

# records_to_create = [
#     # Major Tech Companies - A Records (IPv4)
#     {"domain_name": "google.com", "record_type": "A", "record_value": "142.250.185.46", "ttl": 300},
#     {"domain_name": "facebook.com", "record_type": "A", "record_value": "157.240.1.35", "ttl": 300},
#     {"domain_name": "amazon.com", "record_type": "A", "record_value": "54.239.28.85", "ttl": 60},
#     {"domain_name": "microsoft.com", "record_type": "A", "record_value": "20.70.246.20", "ttl": 300},
#     {"domain_name": "apple.com", "record_type": "A", "record_value": "17.253.144.10", "ttl": 3600},
#     {"domain_name": "twitter.com", "record_type": "A", "record_value": "104.244.42.193", "ttl": 300},
#     {"domain_name": "netflix.com", "record_type": "A", "record_value": "52.6.162.78", "ttl": 60},
#     {"domain_name": "linkedin.com", "record_type": "A", "record_value": "13.107.42.14", "ttl": 300},
#     {"domain_name": "github.com", "record_type": "A", "record_value": "140.82.121.4", "ttl": 60},
#     {"domain_name": "stackoverflow.com", "record_type": "A", "record_value": "151.101.1.69", "ttl": 300},

#     # More Popular Sites
#     {"domain_name": "reddit.com", "record_type": "A", "record_value": "151.101.129.140", "ttl": 300},
#     {"domain_name": "wikipedia.org", "record_type": "A", "record_value": "208.80.154.224", "ttl": 600},
#     {"domain_name": "cloudflare.com", "record_type": "A", "record_value": "104.16.132.229", "ttl": 300},
#     {"domain_name": "openai.com", "record_type": "A", "record_value": "13.107.213.70", "ttl": 300},
#     {"domain_name": "anthropic.com", "record_type": "A", "record_value": "76.76.21.21", "ttl": 300},

#     # AAAA Records (IPv6)
#     {"domain_name": "google.com", "record_type": "AAAA", "record_value": "2607:f8b0:4004:800::200e", "ttl": 300},
#     {"domain_name": "facebook.com", "record_type": "AAAA", "record_value": "2a03:2880:f12f:83:face:b00c:0:25de", "ttl": 300},
#     {"domain_name": "cloudflare.com", "record_type": "AAAA", "record_value": "2606:4700::6810:84e5", "ttl": 300},

#     # MX Records (Mail Servers)
#     {"domain_name": "google.com", "record_type": "MX", "record_value": "10 smtp.google.com", "ttl": 3600},
#     {"domain_name": "microsoft.com", "record_type": "MX", "record_value": "10 microsoft-com.mail.protection.outlook.com", "ttl": 3600},
#     {"domain_name": "amazon.com", "record_type": "MX", "record_value": "10 amazon-smtp-in.amazon.com", "ttl": 3600},

#     # CNAME Records
#     {"domain_name": "www.google.com", "record_type": "CNAME", "record_value": "google.com", "ttl": 3600},
#     {"domain_name": "www.github.com", "record_type": "CNAME", "record_value": "github.com", "ttl": 3600},
#     {"domain_name": "mail.google.com", "record_type": "CNAME", "record_value": "googlemail.l.google.com", "ttl": 3600},

#     # TXT Records (SPF, verification, etc.)
#     {"domain_name": "google.com", "record_type": "TXT", "record_value": "v=spf1 include:_spf.google.com ~all", "ttl": 3600},
#     {"domain_name": "github.com", "record_type": "TXT", "record_value": "v=spf1 ip4:192.30.252.0/22 include:_netblocks.google.com ~all", "ttl": 3600},

#     # NS Records (Name Servers)
#     {"domain_name": "google.com", "record_type": "NS", "record_value": "ns1.google.com", "ttl": 86400},
#     {"domain_name": "amazon.com", "record_type": "NS", "record_value": "ns1.p31.dynect.net", "ttl": 86400},
# ]

# created_count = 0
# for record in records_to_create:
#     try:
#         result = DNSRecordModel.create(**record)
#         print(f"  [CREATE] {record['domain_name']:25} {record['record_type']:6} -> {record['record_value'][:40]}")
#         created_count += 1
#         time.sleep(0.01)  # Small delay to ensure unique timestamps
#     except ValueError as e:
#         print(f"  [SKIP]   {record['domain_name']:25} {record['record_type']:6} -> Already exists")

# print(f"\n  Total records created: {created_count}")

# # ============================================================================
# # PHASE 2: UPDATE SOME RECORDS (Demonstrates chain linkage)
# # ============================================================================
# print("\n[PHASE 2] Updating some DNS records (chain linkage demo)...\n")

# records_to_update = [
#     # Update IP addresses (simulating infrastructure changes)
#     {"domain_name": "google.com", "record_type": "A", "record_value": "142.250.185.100", "ttl": 300},
#     {"domain_name": "github.com", "record_type": "A", "record_value": "140.82.121.10", "ttl": 120},
#     {"domain_name": "netflix.com", "record_type": "A", "record_value": "52.6.162.100", "ttl": 60},
#     {"domain_name": "twitter.com", "record_type": "A", "record_value": "104.244.42.200", "ttl": 600},
#     {"domain_name": "cloudflare.com", "record_type": "A", "record_value": "104.16.133.229", "ttl": 300},
# ]

# updated_count = 0
# for record in records_to_update:
#     try:
#         result = DNSRecordModel.update(
#             domain_name=record["domain_name"],
#             record_type=record["record_type"],
#             new_record_value=record["record_value"],
#             new_ttl=record.get("ttl")
#         )
#         print(f"  [UPDATE] {record['domain_name']:25} {record['record_type']:6} -> {record['record_value']}")
#         updated_count += 1
#         time.sleep(0.01)
#     except ValueError as e:
#         print(f"  [ERROR]  {record['domain_name']:25} {record['record_type']:6} -> {str(e)}")

# print(f"\n  Total records updated: {updated_count}")

# # ============================================================================
# # PHASE 3: DELETE SOME RECORDS (Soft delete demonstration)
# # ============================================================================
# print("\n[PHASE 3] Deleting some DNS records (soft delete demo)...\n")

# records_to_delete = [
#     # Remove some records
#     {"domain_name": "twitter.com", "record_type": "A"},
#     {"domain_name": "mail.google.com", "record_type": "CNAME"},
#     {"domain_name": "www.github.com", "record_type": "CNAME"},
# ]

# deleted_count = 0
# for record in records_to_delete:
#     try:
#         result = DNSRecordModel.delete(
#             domain_name=record["domain_name"],
#             record_type=record["record_type"]
#         )
#         print(f"  [DELETE] {record['domain_name']:25} {record['record_type']:6} -> Marked as deleted")
#         deleted_count += 1
#         time.sleep(0.01)
#     except ValueError as e:
#         print(f"  [ERROR]  {record['domain_name']:25} {record['record_type']:6} -> {str(e)}")

# print(f"\n  Total records deleted: {deleted_count}")

# # ============================================================================
# # SUMMARY
# # ============================================================================
# print("\n" + "=" * 60)
# print("SEED COMPLETE - Summary")
# print("=" * 60)

# # Get final stats
# all_records = DNSRecordModel.get_all_active()
# print(f"\n  Records created:  {created_count}")
# print(f"  Records updated:  {updated_count}")
# print(f"  Records deleted:  {deleted_count}")
# print(f"\n  Active records in database: {len(all_records)}")

# # Show some example chains
# print("\n" + "-" * 60)
# print("Example: google.com A record chain verification")
# print("-" * 60)
# verification = DNSRecordModel.verify_chain("google.com", "A")
# print(f"  Chain valid: {verification['valid']}")
# print(f"  Total records in chain: {verification.get('total_records', 0)}")

# history = DNSRecordModel.get_history("google.com", "A")
# print(f"\n  History for google.com A record:")
# for h in history:
#     status = "ACTIVE" if h['is_active'] else ("DELETED" if h['is_deleted'] else "SUPERSEDED")
#     print(f"    ID:{h['id']:3} | {h['record_value']:20} | {status}")

# print("\n" + "-" * 60)
# print("Example: twitter.com A record chain (deleted record)")
# print("-" * 60)
# history = DNSRecordModel.get_history("twitter.com", "A")
# print(f"  History for twitter.com A record:")
# for h in history:
#     status = "ACTIVE" if h['is_active'] else ("DELETED" if h['is_deleted'] else "SUPERSEDED")
#     print(f"    ID:{h['id']:3} | {h['record_value']:20} | {status}")

# print("\n" + "=" * 60)
# print("Database seeded successfully!")
# print("=" * 60)
