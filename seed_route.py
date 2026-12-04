
from fastapi import APIRouter
import sqlite3
import hashlib
import random
from datetime import datetime, timedelta
from pathlib import Path

seed_router = APIRouter(prefix="/api/seed", tags=["Seed"])
DB_PATH = Path("chaindns.db")

DOMAINS = [
    "google.com","youtube.com","facebook.com","twitter.com","instagram.com",
    "linkedin.com","github.com","stackoverflow.com","reddit.com","wikipedia.org",
    "amazon.com","microsoft.com","apple.com","netflix.com","spotify.com",
    "cloudflare.com","discord.com","twitch.tv","slack.com","zoom.us",
    "aws.amazon.com","digitalocean.com","heroku.com","vercel.app","netlify.app",
    "blockchain.com","coinbase.com","ethereum.org","bitcoin.org","binance.com",
    "opensea.io","metamask.io","chainlink.link","uniswap.org","aave.com",
    "mit.edu","stanford.edu","harvard.edu","berkeley.edu","coursera.org",
    "udemy.com","khanacademy.org","edx.org","bbc.com","cnn.com",
    "nytimes.com","theguardian.com","reuters.com","medium.com","wordpress.com",
    "shopify.com","ebay.com","paypal.com","stripe.com","etsy.com",
    "walmart.com","target.com","bestbuy.com","alibaba.com","aliexpress.com",
    "gitlab.com","docker.com","kubernetes.io","terraform.io","ansible.com",
    "steam.com","epicgames.com","roblox.com","minecraft.net","ea.com",
    "dropbox.com","notion.so","figma.com","canva.com","adobe.com",
    "salesforce.com","hubspot.com","protonmail.com","signal.org","brave.com",
    "solana.com","phantom.app","solscan.io","infura.io","alchemy.com",
    "ipfs.io","filecoin.io","arweave.org","live.com","outlook.com",
    "duckduckgo.com","startpage.com","ecosia.org","openai.com","anthropic.com",
]

SUBDOMAINS = [
    "mail","api","cdn","smtp","imap","pop","ftp","ssh","vpn","dev",
    "staging","prod","app","web","blog","shop","store","portal","auth",
    "login","dashboard","static","assets","media","img","video","docs",
    "help","support","status","monitor","metrics","analytics","ns1","ns2",
    "mx1","mx2","relay","gateway","proxy","cache","edge","beta","test",
    "sandbox","admin","secure","v1","v2","cloud","data","search","upload",
]

RECORD_TYPES = ["A","AAAA","MX","TXT","NS","CNAME"]

RECORD_VALUES = {
    "A":     ["142.250.80.46","157.240.241.35","104.16.132.229","151.101.65.140",
              "140.82.114.4","52.6.162.78","13.107.42.14","104.244.42.193",
              "208.80.154.224","66.135.192.87","23.227.38.74","35.186.224.24",
              "162.159.130.234","171.67.215.200","18.7.22.83","54.239.28.85",
              "172.217.14.206","8.8.8.8","8.8.4.4","1.1.1.1","9.9.9.9"],
    "AAAA":  ["2607:f8b0:4004:c09::64","2a03:2880:f12f:83:face:b00c:0:25de",
              "2606:4700::6810:84e5","2620:0:861:ed1a::1","2606:50c0:8000::153",
              "2001:4860:4860::8888","2001:4860:4860::8844"],
    "MX":    ["aspmx.l.google.com","smtp-out.amazon.com","mx.linkedin.com",
              "smtpin.vvv.facebook.com","afolha.mail.protection.outlook.com",
              "mx1.forwardmx.io","mail.protonmail.ch","mx.zoho.com",
              "alt1.aspmx.l.google.com","alt2.aspmx.l.google.com"],
    "TXT":   ["v=spf1 include:_spf.google.com ~all",
              "v=spf1 include:_spf.netflix.com ~all",
              "v=DKIM1; k=rsa; p=MIGfMA0GCSqGSIb3DQEBAQUA",
              "google-site-verification=abc123xyz456",
              "MS=ms12345678","v=spf1 mx ~all",
              "v=spf1 include:mailgun.org ~all"],
    "NS":    ["ns1.google.com","ns2.cloudflare.com","pdns1.ultradns.net",
              "ns1.p16.dynect.net","dns1.p09.nsone.net","ns1.digitalocean.com"],
    "CNAME": ["microsoft.com","ghs.google.com","shops.myshopify.com",
              "proxy.cloudflare.com","alias.vercel.com","cname.github.io"],
}

TTL_BY_TYPE = {
    "A": 300, "AAAA": 300, "MX": 3600,
    "TXT": 3600, "NS": 86400, "CNAME": 3600
}


def sha256(data: str, prev: str = "") -> str:
    return hashlib.sha256(f"{prev}{data}".encode()).hexdigest()


def get_schema_cols():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("PRAGMA table_info(dns_records)")
    cols = [row[1] for row in c.fetchall()]
    conn.close()
    return cols


def get_last_hash():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT record_hash FROM dns_records ORDER BY id DESC LIMIT 1")
    row = c.fetchone()
    conn.close()
    return row[0] if row and row[0] else ""


@seed_router.post("/dns-records")
async def seed_dns_records(count: int = 500):
    
    cols      = get_schema_cols()
    prev_hash = get_last_hash()
    now       = datetime.utcnow()
    conn      = sqlite3.connect(DB_PATH)

    # Load existing domain+type combos to avoid true duplicates
    c = conn.cursor()
    c.execute("SELECT domain_name, record_type FROM dns_records")
    existing = set((r[0], r[1]) for r in c.fetchall())

    inserted = 0
    attempts = 0
    max_attempts = count * 10  # try hard enough to get 500 unique ones

    while inserted < count and attempts < max_attempts:
        attempts += 1

        # 50% plain domain, 50% subdomain.domain
        base_domain = random.choice(DOMAINS)
        if random.random() > 0.5:
            domain = f"{random.choice(SUBDOMAINS)}.{base_domain}"
        else:
            domain = base_domain

        rtype = random.choice(RECORD_TYPES)

        # Skip if this exact combo already exists
        if (domain, rtype) in existing:
            continue

        existing.add((domain, rtype))  # mark as used

        value      = random.choice(RECORD_VALUES.get(rtype, RECORD_VALUES["A"]))
        ttl        = TTL_BY_TYPE.get(rtype, 3600)
        days_ago   = random.randint(0, 365)
        created_at = (now - timedelta(
            days=days_ago,
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59),
        )).isoformat()

        record_data = f"{domain}:{rtype}:{value}:{ttl}:{created_at}"
        rec_hash    = sha256(record_data, prev_hash)
        prev_hash   = rec_hash

        data = {}
        if "domain_name"   in cols: data["domain_name"]   = domain
        if "record_type"   in cols: data["record_type"]   = rtype
        if "record_value"  in cols: data["record_value"]  = value
        if "ttl"           in cols: data["ttl"]           = ttl
        if "created_at"    in cols: data["created_at"]    = created_at
        if "is_active"     in cols: data["is_active"]     = 1
        if "is_deleted"    in cols: data["is_deleted"]    = 0
        if "record_hash"   in cols: data["record_hash"]   = rec_hash
        if "previous_hash" in cols: data["previous_hash"] = prev_hash
        if "operation"     in cols: data["operation"]     = "CREATE"
        if "version"       in cols: data["version"]       = 1

        keys  = ", ".join(data.keys())
        marks = ", ".join(["?"] * len(data))
        vals  = list(data.values())

        try:
            conn.execute(
                f"INSERT INTO dns_records ({keys}) VALUES ({marks})", vals
            )
            inserted += 1
        except Exception:
            pass

    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM dns_records").fetchone()[0]
    conn.close()

    return {
        "message":  f"Successfully seeded {inserted} DNS records",
        "inserted": inserted,
        "skipped":  attempts - inserted,
        "total":    total,
    }
