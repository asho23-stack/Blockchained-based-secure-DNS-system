"""
anomaly/smart_dns_dataset.py

Generates DNS records where every single record has:
  - A UNIQUE domain name
  - A UNIQUE IP address
  - No repeats anywhere

Run from backend/ folder:
    python -m anomaly.smart_dns_dataset
"""

import csv
import random
import sqlite3
import hashlib
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)

BASE_DIR = Path(__file__).parent
DB_PATH  = BASE_DIR.parent / "chaindns.db"
OUT_CSV  = BASE_DIR / "dns_traffic_dataset.csv"

# ══════════════════════════════════════════════════════════════════════════
# UNIQUE IP GENERATOR — no repeats
# ══════════════════════════════════════════════════════════════════════════

_used_ips = set()

def unique_ip():
    """Generate a completely unique IP address every time."""
    while True:
        ip = (f"{random.randint(1,223)}."
              f"{random.randint(0,255)}."
              f"{random.randint(0,255)}."
              f"{random.randint(1,254)}")
        if ip not in _used_ips:
            _used_ips.add(ip)
            return ip


# ══════════════════════════════════════════════════════════════════════════
# UNIQUE DOMAIN GENERATOR — no repeats
# ══════════════════════════════════════════════════════════════════════════

_used_domains = set()

# Word lists to generate realistic looking domain names
WORDS = [
    "alpha","beta","gamma","delta","echo","foxtrot","golf","hotel",
    "india","juliet","kilo","lima","mike","nova","oscar","papa",
    "quebec","romeo","sierra","tango","uniform","victor","whiskey",
    "xray","yankee","zulu","red","blue","green","black","white",
    "north","south","east","west","prime","secure","cloud","data",
    "net","web","app","api","mail","portal","admin","server",
    "media","static","cdn","files","docs","store","shop","pay",
    "auth","login","user","core","hub","link","sync","edge",
    "fast","smart","safe","open","free","pro","max","ultra",
    "global","local","live","dev","prod","stage","test","lab",
    "info","news","blog","help","support","status","health","ping",
    "monitor","track","log","event","alert","notify","report","audit",
]

TLDS = [
    "com","net","org","io","co","dev","app","cloud",
    "tech","info","online","site","web","digital","systems",
]

SUBDOMAINS = [
    "www","mail","api","cdn","static","media","files","docs",
    "portal","admin","secure","app","web","mobile","m",
    "dashboard","monitor","status","health","metrics",
    "auth","login","sso","oauth","id","account",
    "store","shop","pay","checkout","billing","invoice",
    "support","help","kb","wiki","blog","news",
    "dev","staging","prod","test","demo","sandbox",
    "us","eu","asia","uk","in","au","ca","sg",
]

def unique_domain(record_type="A"):
    """Generate a completely unique domain name."""
    while True:
        tld = random.choice(TLDS)
        w1  = random.choice(WORDS)
        w2  = random.choice(WORDS)

        # Different patterns for variety
        pattern = random.randint(1, 5)
        if pattern == 1:
            domain = f"{w1}{w2}.{tld}"
        elif pattern == 2:
            domain = f"{w1}-{w2}.{tld}"
        elif pattern == 3:
            sub = random.choice(SUBDOMAINS)
            domain = f"{sub}.{w1}{w2}.{tld}"
        elif pattern == 4:
            domain = f"{w1}.{w2}.{tld}"
        else:
            num = random.randint(1, 999)
            domain = f"{w1}{num}.{tld}"

        if domain not in _used_domains:
            _used_domains.add(domain)
            return domain


# ══════════════════════════════════════════════════════════════════════════
# PART 1 — DNS RECORD SEED DATA (all unique)
# ══════════════════════════════════════════════════════════════════════════

def compute_hash(data: str, prev_hash: str = "") -> str:
    return hashlib.sha256(f"{prev_hash}{data}".encode()).hexdigest()


RECORD_TYPES  = ["A", "AAAA", "MX", "TXT", "NS", "CNAME", "PTR"]
TTL_BY_TYPE   = {
    "A":300, "AAAA":300, "MX":3600,
    "TXT":3600, "NS":86400, "CNAME":3600, "PTR":86400
}

AAAA_POOL = [
    "2607:f8b0:4004:c09::64","2a03:2880:f12f:83:face:b00c:0:25de",
    "2606:4700::6810:84e5","2620:0:861:ed1a::1","2606:50c0:8000::153",
    "2001:4860:4860::8888","2001:4860:4860::8844","2400:cb00:2048:1::c629:d7a2",
    "2a00:1450:4001:81e::200e","2001:db8:85a3::8a2e:370:7334",
]
_used_aaaa = set()

def unique_aaaa():
    # Generate unique IPv6
    while True:
        parts = [f"{random.randint(0,65535):04x}" for _ in range(8)]
        ip6 = ":".join(parts)
        if ip6 not in _used_aaaa:
            _used_aaaa.add(ip6)
            return ip6

MX_PROVIDERS  = ["aspmx.l.google.com","smtp-out.amazon.com",
                  "mx.linkedin.com","mail.protection.outlook.com"]
NS_PROVIDERS  = ["ns1.cloudflare.com","ns2.cloudflare.com",
                  "ns1.google.com","pdns1.ultradns.net"]


def get_record_value(rtype: str, domain: str) -> str:
    if rtype == "A":
        return unique_ip()
    elif rtype == "AAAA":
        return unique_aaaa()
    elif rtype == "MX":
        return f"mail.{domain}"
    elif rtype == "TXT":
        return f"v=spf1 include:_spf.{domain} ~all"
    elif rtype == "NS":
        return f"ns1.{domain}"
    elif rtype == "CNAME":
        return f"www.{domain}"
    elif rtype == "PTR":
        return domain
    return unique_ip()


def seed_dns_records(count=500):
    """Insert unique DNS records into chaindns.db."""
    conn = sqlite3.connect(DB_PATH)
    c    = conn.cursor()

    c.execute("PRAGMA table_info(dns_records)")
    cols = [row[1] for row in c.fetchall()]
    if not cols:
        print("[Seed] dns_records table not found — skipping.")
        conn.close()
        return []

    # Clear old records
    c.execute("DELETE FROM dns_records")
    conn.commit()
    print(f"[Seed] Cleared old DNS records")

    prev_hash  = ""
    inserted   = []
    now        = datetime.utcnow()

    for i in range(count):
        # Pick a random record type weighted toward A records
        rtype  = random.choices(
            ["A","AAAA","MX","TXT","NS","CNAME","PTR"],
            weights=[50,15,15,10,5,3,2]
        )[0]

        domain = unique_domain(rtype)
        value  = get_record_value(rtype, domain)
        ttl    = TTL_BY_TYPE.get(rtype, 3600)

        record_data = f"{domain}:{rtype}:{value}:{ttl}"
        rec_hash    = compute_hash(record_data, prev_hash)
        prev_hash   = rec_hash

        created_at  = (now - timedelta(
            days=random.randint(0,365),
            hours=random.randint(0,23),
            minutes=random.randint(0,59)
        )).isoformat()

        insert_data = {}
        if "domain_name"   in cols: insert_data["domain_name"]   = domain
        if "record_type"   in cols: insert_data["record_type"]   = rtype
        if "record_value"  in cols: insert_data["record_value"]  = value
        if "ttl"           in cols: insert_data["ttl"]           = ttl
        if "is_active"     in cols: insert_data["is_active"]     = 1
        if "is_deleted"    in cols: insert_data["is_deleted"]    = 0
        if "record_hash"   in cols: insert_data["record_hash"]   = rec_hash
        if "previous_hash" in cols: insert_data["previous_hash"] = prev_hash
        if "created_at"    in cols: insert_data["created_at"]    = created_at
        if "version"       in cols: insert_data["version"]       = 1
        if "operation"     in cols: insert_data["operation"]     = "CREATE"

        keys   = ", ".join(insert_data.keys())
        marks  = ", ".join(["?"] * len(insert_data))
        values = list(insert_data.values())

        try:
            c.execute(
                f"INSERT INTO dns_records ({keys}) VALUES ({marks})", values
            )
            inserted.append((domain, rtype, value))
        except Exception as e:
            print(f"[Seed] Skip {domain}/{rtype}: {e}")

    conn.commit()
    conn.close()
    print(f"[Seed] ✓ Inserted {len(inserted)} unique DNS records")
    return inserted


# ══════════════════════════════════════════════════════════════════════════
# PART 2 — TRAINING DATASET (unique IPs per row)
# ══════════════════════════════════════════════════════════════════════════

DNS_ATTACK_TYPES = [
    "dns_amplification","dns_tunneling","nxdomain_flood",
    "dns_cache_poisoning","subdomain_enumeration","brute_force_login",
    "path_traversal","slow_loris","resource_exhaustion","dns_spoofing",
]

_dataset_ips = set()

def dataset_unique_ip():
    """Unique IP for dataset rows."""
    while True:
        ip = (f"{random.randint(1,223)}."
              f"{random.randint(0,255)}."
              f"{random.randint(0,255)}."
              f"{random.randint(1,254)}")
        if ip not in _dataset_ips:
            _dataset_ips.add(ip)
            return ip

_dataset_domains = set()

def dataset_unique_domain():
    """Unique domain for dataset rows."""
    while True:
        w1 = random.choice(WORDS)
        w2 = random.choice(WORDS)
        tld = random.choice(TLDS)
        domain = f"{w1}{w2}.{tld}"
        if domain not in _dataset_domains:
            _dataset_domains.add(domain)
            return domain


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def gen_normal():
    domain = dataset_unique_domain()
    path   = f"/dns/lookup?domain={domain}"
    method = random.choices(
        ["GET","POST","PUT","DELETE"], weights=[50,30,12,8]
    )[0]
    status = random.choices(
        [200,201,204,400,404,422], weights=[62,14,4,8,8,4]
    )[0]
    rt     = clamp(random.gauss(105, 38), 5, 900)
    req_sz = random.randint(0, 600)
    res_sz = random.randint(80, 4000)
    ip     = dataset_unique_ip()

    return {
        "timestamp_hour":         random.randint(7, 22),
        "method":                 method,
        "path":                   path,
        "status_code":            status,
        "response_time_ms":       round(rt, 1),
        "request_size_bytes":     req_sz,
        "response_size_bytes":    res_sz,
        "client_ip":              ip,
        "is_internal_ip":         0,
        "path_depth":             path.count("/"),
        "path_length":            min(len(path), 500),
        "is_dns_endpoint":        1,
        "is_admin_endpoint":      0,
        "is_error":               int(status >= 400),
        "is_server_error":        int(status >= 500),
        "requests_per_minute":    round(random.gauss(11, 4), 1),
        "unique_paths_in_window": random.randint(1, 8),
        "same_ip_requests":       random.randint(1, 5),
        "failed_auth_count":      0,
        "response_entropy":       round(random.uniform(3.5, 7.0), 3),
        "domain_query_length":    len(domain),
        "has_suspicious_chars":   0,
        "is_bulk_request":        0,
        "amplification_ratio":    round(res_sz / max(req_sz, 1), 2),
        "attack_type":            "none",
        "label":                  "normal",
    }


def gen_attack(attack_type=None):
    if attack_type is None:
        attack_type = random.choice(DNS_ATTACK_TYPES)

    ip     = dataset_unique_ip()
    domain = dataset_unique_domain()
    base   = {"attack_type": attack_type, "label": "anomaly"}

    if attack_type == "dns_amplification":
        req = random.randint(40, 100)
        res = random.randint(4000, 65000)
        base.update({
            "timestamp_hour":random.randint(0,6),"method":"GET",
            "path":f"/dns/lookup?domain={domain}","status_code":200,
            "response_time_ms":round(random.gauss(38,8),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":2,"path_length":len(domain)+20,
            "is_dns_endpoint":1,"is_admin_endpoint":0,
            "is_error":0,"is_server_error":0,
            "requests_per_minute":round(random.uniform(300,2000),1),
            "unique_paths_in_window":1,
            "same_ip_requests":random.randint(200,1000),
            "failed_auth_count":0,
            "response_entropy":round(random.uniform(1.0,3.0),3),
            "domain_query_length":len(domain),
            "has_suspicious_chars":0,"is_bulk_request":1,
            "amplification_ratio":round(res/max(req,1),2),
        })

    elif attack_type == "dns_tunneling":
        dql = random.randint(200,500)
        req = random.randint(400,2000)
        res = random.randint(100,800)
        long_domain = "a"*dql+"."+random.choice(TLDS)
        base.update({
            "timestamp_hour":random.randint(0,23),"method":"GET",
            "path":f"/dns/lookup?domain={long_domain}",
            "status_code":random.choice([200,404]),
            "response_time_ms":round(random.gauss(290,75),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":2,"path_length":dql+20,
            "is_dns_endpoint":1,"is_admin_endpoint":0,
            "is_error":0,"is_server_error":0,
            "requests_per_minute":round(random.uniform(30,120),1),
            "unique_paths_in_window":random.randint(1,3),
            "same_ip_requests":random.randint(50,200),
            "failed_auth_count":0,
            "response_entropy":round(random.uniform(6.5,8.5),3),
            "domain_query_length":dql,
            "has_suspicious_chars":1,"is_bulk_request":0,
            "amplification_ratio":round(res/max(req,1),2),
        })

    elif attack_type == "nxdomain_flood":
        req = random.randint(20,80)
        res = random.randint(50,150)
        base.update({
            "timestamp_hour":random.randint(0,6),"method":"GET",
            "path":f"/dns/lookup?domain={domain}","status_code":404,
            "response_time_ms":round(random.gauss(28,6),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":2,"path_length":len(domain)+20,
            "is_dns_endpoint":1,"is_admin_endpoint":0,
            "is_error":1,"is_server_error":0,
            "requests_per_minute":round(random.uniform(500,3000),1),
            "unique_paths_in_window":1,
            "same_ip_requests":random.randint(300,1500),
            "failed_auth_count":0,
            "response_entropy":round(random.uniform(1.5,3.5),3),
            "domain_query_length":len(domain),
            "has_suspicious_chars":0,"is_bulk_request":1,
            "amplification_ratio":round(res/max(req,1),2),
        })

    elif attack_type == "dns_cache_poisoning":
        req = random.randint(200,600)
        res = random.randint(100,400)
        sc  = random.choices([201,400,422],weights=[40,40,20])[0]
        base.update({
            "timestamp_hour":random.randint(0,23),"method":"POST",
            "path":f"/dns/create","status_code":sc,
            "response_time_ms":round(random.gauss(78,22),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":2,"path_length":11,
            "is_dns_endpoint":1,"is_admin_endpoint":0,
            "is_error":int(sc>=400),"is_server_error":0,
            "requests_per_minute":round(random.uniform(60,400),1),
            "unique_paths_in_window":random.randint(1,3),
            "same_ip_requests":random.randint(50,300),
            "failed_auth_count":random.randint(3,15),
            "response_entropy":round(random.uniform(3.5,5.5),3),
            "domain_query_length":len(domain),
            "has_suspicious_chars":1,"is_bulk_request":1,
            "amplification_ratio":round(res/max(req,1),2),
        })

    elif attack_type == "subdomain_enumeration":
        req = random.randint(30,100)
        res = random.randint(50,300)
        sc  = random.choices([200,404],weights=[30,70])[0]
        base.update({
            "timestamp_hour":random.randint(0,6),"method":"GET",
            "path":f"/dns/lookup?domain=sub{random.randint(1,999)}.{domain}",
            "status_code":sc,
            "response_time_ms":round(random.gauss(55,18),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":2,"path_length":len(domain)+24,
            "is_dns_endpoint":1,"is_admin_endpoint":0,
            "is_error":int(sc>=400),"is_server_error":0,
            "requests_per_minute":round(random.uniform(150,800),1),
            "unique_paths_in_window":1,
            "same_ip_requests":random.randint(100,600),
            "failed_auth_count":0,
            "response_entropy":round(random.uniform(2.5,4.5),3),
            "domain_query_length":len(domain)+10,
            "has_suspicious_chars":0,"is_bulk_request":1,
            "amplification_ratio":round(res/max(req,1),2),
        })

    elif attack_type == "brute_force_login":
        req = random.randint(50,200)
        res = random.randint(50,200)
        sc  = random.choices([401,403,200],weights=[70,25,5])[0]
        base.update({
            "timestamp_hour":random.randint(0,23),"method":"POST",
            "path":"/api/auth/login","status_code":sc,
            "response_time_ms":round(random.gauss(195,48),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":3,"path_length":15,
            "is_dns_endpoint":0,"is_admin_endpoint":1,
            "is_error":int(sc>=400),"is_server_error":0,
            "requests_per_minute":round(random.uniform(100,500),1),
            "unique_paths_in_window":1,
            "same_ip_requests":random.randint(80,400),
            "failed_auth_count":random.randint(10,100),
            "response_entropy":round(random.uniform(2.0,4.0),3),
            "domain_query_length":0,
            "has_suspicious_chars":0,"is_bulk_request":1,
            "amplification_ratio":round(res/max(req,1),2),
        })

    elif attack_type == "path_traversal":
        spath = random.choice([
            f"/dns/../admin/config",
            f"/../../../etc/passwd",
            f"/.env",
            f"/dns/lookup?domain=<script>alert(1)</script>",
            f"/admin/config",
        ])
        req = random.randint(0,200)
        res = random.randint(50,500)
        sc  = random.choices([200,403,404,500],weights=[10,40,40,10])[0]
        base.update({
            "timestamp_hour":random.randint(0,23),"method":"GET",
            "path":spath,"status_code":sc,
            "response_time_ms":round(random.gauss(48,18),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":spath.count("/"),
            "path_length":min(len(spath),500),
            "is_dns_endpoint":int("/dns" in spath),
            "is_admin_endpoint":int("/admin" in spath),
            "is_error":1,"is_server_error":int(sc>=500),
            "requests_per_minute":round(random.uniform(5,30),1),
            "unique_paths_in_window":random.randint(5,20),
            "same_ip_requests":random.randint(5,50),
            "failed_auth_count":random.randint(0,5),
            "response_entropy":round(random.uniform(1.0,3.5),3),
            "domain_query_length":0,
            "has_suspicious_chars":1,"is_bulk_request":0,
            "amplification_ratio":round(res/max(req,1),2),
        })

    elif attack_type == "slow_loris":
        req = random.randint(0,40)
        res = random.randint(10,50)
        base.update({
            "timestamp_hour":random.randint(0,23),"method":"GET",
            "path":f"/dns/lookup?domain={domain}","status_code":200,
            "response_time_ms":round(random.uniform(15000,60000),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":2,"path_length":len(domain)+20,
            "is_dns_endpoint":1,"is_admin_endpoint":0,
            "is_error":0,"is_server_error":0,
            "requests_per_minute":round(random.uniform(0.5,3),1),
            "unique_paths_in_window":random.randint(1,4),
            "same_ip_requests":random.randint(50,200),
            "failed_auth_count":0,
            "response_entropy":round(random.uniform(0.5,2.0),3),
            "domain_query_length":len(domain),
            "has_suspicious_chars":0,"is_bulk_request":0,
            "amplification_ratio":round(res/max(req,1),2),
        })

    elif attack_type == "resource_exhaustion":
        req = random.randint(0,100)
        res = random.randint(500000,5000000)
        sc  = random.choices([200,429,503],weights=[30,40,30])[0]
        base.update({
            "timestamp_hour":random.randint(0,23),"method":"GET",
            "path":"/dns/records?limit=99999","status_code":sc,
            "response_time_ms":round(random.uniform(5000,30000),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":2,"path_length":25,
            "is_dns_endpoint":1,"is_admin_endpoint":0,
            "is_error":int(sc>=400),"is_server_error":int(sc>=500),
            "requests_per_minute":round(random.uniform(10,60),1),
            "unique_paths_in_window":1,
            "same_ip_requests":random.randint(10,60),
            "failed_auth_count":0,
            "response_entropy":round(random.uniform(5.0,7.5),3),
            "domain_query_length":0,
            "has_suspicious_chars":0,"is_bulk_request":1,
            "amplification_ratio":round(res/max(req,1),2),
        })

    else:  # dns_spoofing
        req = random.randint(100,800)
        res = random.randint(100,500)
        sc  = random.choices([201,400,422],weights=[50,30,20])[0]
        base.update({
            "timestamp_hour":random.randint(0,23),"method":"POST",
            "path":"/dns/create","status_code":sc,
            "response_time_ms":round(random.gauss(145,48),1),
            "request_size_bytes":req,"response_size_bytes":res,
            "client_ip":ip,"is_internal_ip":0,
            "path_depth":2,"path_length":11,
            "is_dns_endpoint":1,"is_admin_endpoint":0,
            "is_error":int(sc>=400),"is_server_error":0,
            "requests_per_minute":round(random.uniform(40,200),1),
            "unique_paths_in_window":random.randint(1,5),
            "same_ip_requests":random.randint(30,200),
            "failed_auth_count":random.randint(2,8),
            "response_entropy":round(random.uniform(4.0,6.5),3),
            "domain_query_length":len(domain),
            "has_suspicious_chars":random.randint(0,1),
            "is_bulk_request":1,
            "amplification_ratio":round(res/max(req,1),2),
        })

    return base


COLUMNS = [
    "timestamp_hour","method","path","status_code",
    "response_time_ms","request_size_bytes","response_size_bytes",
    "client_ip","is_internal_ip","path_depth","path_length",
    "is_dns_endpoint","is_admin_endpoint","is_error","is_server_error",
    "requests_per_minute","unique_paths_in_window","same_ip_requests",
    "failed_auth_count","response_entropy","domain_query_length",
    "has_suspicious_chars","is_bulk_request","amplification_ratio",
    "attack_type","label",
]


def generate_dataset(n_normal=10000, n_attack=5000):
    print(f"\n[Dataset] Generating {n_normal} normal + {n_attack} attack rows…")
    rows = [gen_normal() for _ in range(n_normal)]

    per_type = n_attack // len(DNS_ATTACK_TYPES)
    for at in DNS_ATTACK_TYPES:
        for _ in range(per_type):
            rows.append(gen_attack(at))

    random.shuffle(rows)

    with open(OUT_CSV, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"[Dataset] ✓ {len(rows)} rows saved → {OUT_CSV}")
    print(f"[Dataset]   Normal:  {sum(1 for r in rows if r['label']=='normal')}")
    print(f"[Dataset]   Anomaly: {sum(1 for r in rows if r['label']=='anomaly')}")
    return rows


# ══════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("=" * 60)
    print(" ChainDNS Dataset Generator — Unique IPs & Domains")
    print("=" * 60)

    print("\n── Step 1: Clearing old records + seeding fresh unique ones ──")
    inserted = seed_dns_records(count=12000)

    print("\n── Step 2: Generating training dataset ──")
    generate_dataset(n_normal=10000, n_attack=5000)

    print("\n── Step 3: Retraining ML model ──")
    import sys
    sys.path.insert(0, str(BASE_DIR.parent))
    try:
        from anomaly.model_train import main as train
        train()
    except Exception as e:
        print(f"[Train] Run manually: python -m anomaly.model_train ({e})")

    print("\n" + "=" * 60)
    print(" ✓ All done!")
    print(f"   DNS records → chaindns.db ({len(inserted)} fresh unique records)")
    print(f"   Dataset     → anomaly/dns_traffic_dataset.csv (15,000 rows)")
    print(f"   ML model    → anomaly/anomaly_model.pkl")
    print("=" * 60)
