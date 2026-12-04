"""
anomaly/detector.py — Hybrid ML detector
Compatible with existing middleware.py imports:
  - detector         (instance with .predict() method)
  - extract_features (function)
  - log_request      (function)
  - log_alert        (function)
  - init_anomaly_db  (function)

Uses IsolationForest for anomaly scoring (unsupervised, all traffic)
Uses RandomForest for attack type naming (supervised, labelled data)
"""

import pickle
import math
import numpy as np
import sqlite3
from datetime import datetime
from pathlib import Path

MODEL_PATH = Path(__file__).parent / "anomaly_model.pkl"
DB_PATH    = Path(__file__).parent.parent / "chaindns.db"

# ── Load model bundle once at import time ────────────────────────────────────
_bundle     = None
_scaler     = None
_iso_forest = None
_rf         = None
_label_enc  = None
_has_rf     = False

def _load():
    global _bundle, _scaler, _iso_forest, _rf, _label_enc, _has_rf
    if not MODEL_PATH.exists():
        print("[!] anomaly_model.pkl not found. Run: python -m anomaly.model_train")
        return
    try:
        with open(MODEL_PATH, "rb") as f:
            _bundle = pickle.load(f)
        if isinstance(_bundle, dict) and "iso_forest" in _bundle:
            _scaler     = _bundle.get("scaler")
            _iso_forest = _bundle.get("iso_forest")
            _rf         = _bundle.get("random_forest")
            _label_enc  = _bundle.get("label_encoder")
            _has_rf     = _bundle.get("has_rf", False)
            print(f"[✓] Hybrid model loaded — IsolationForest + {'RandomForest' if _has_rf else 'rule-based'}")
        else:
            _iso_forest = _bundle.get("model") if isinstance(_bundle, dict) else _bundle
            _has_rf     = False
            print("[✓] Legacy model loaded")
    except Exception as e:
        print(f"[!] Model load error: {e}")

_load()


# ── Feature extraction ────────────────────────────────────────────────────────
def extract_features(method: str, path: str, status_code: int,
                     response_time_ms: float, request_size: int,
                     response_size: int, client_ip: str) -> list:
    """Extract 23 features from a request."""
    method_map  = {"GET":0,"POST":1,"PUT":2,"DELETE":3,"PATCH":4}
    method_enc  = method_map.get(method.upper(), 0)
    path_depth  = path.count("/")
    path_length = len(path)

    is_dns      = 1 if "/dns/" in path else 0
    is_admin    = 1 if "/admin" in path else 0
    is_error    = 1 if status_code >= 400 else 0
    is_5xx      = 1 if status_code >= 500 else 0
    is_429      = 1 if status_code == 429 else 0
    is_post_dns = 1 if (method.upper() == "POST" and "/dns/" in path) else 0
    has_query   = 1 if "?" in path else 0
    suspicious  = 1 if any(x in path for x in ["../", "//", "%00", "script", "<", ">"]) else 0

    is_bulk = 0
    if "limit=" in path:
        try:
            limit_val = int("".join(filter(str.isdigit, path.split("limit=")[-1][:8])))
            if limit_val >= 999:
                is_bulk = 1
        except:
            pass

    dql = 0
    if "domain=" in path:
        dql = len(path.split("domain=")[-1].split("&")[0])

    if response_size > 0 and response_size > request_size:
        raw_ratio = response_size / (request_size + 64)
        amp_ratio = math.log1p(raw_ratio)
    else:
        amp_ratio = 0.0

    entropy     = (response_size % 256) / 256.0
    rpm         = _get_rpm(client_ip)
    same_ip     = _get_same_ip(client_ip)
    failed_auth = _get_failed_auth(client_ip)
    risk        = method_enc * is_dns

    return [
        method_enc, path_depth, path_length, status_code,
        response_time_ms, request_size, response_size,
        is_dns, is_admin, is_error, is_5xx,
        rpm, same_ip, failed_auth,
        dql, entropy, suspicious,
        is_bulk, amp_ratio, is_429, is_post_dns,
        has_query, risk,
    ]


def _get_rpm(ip: str) -> float:
    try:
        conn = sqlite3.connect(DB_PATH)
        c    = conn.cursor()
        c.execute("""SELECT COUNT(*) FROM request_logs
                     WHERE client_ip=? AND timestamp>=datetime('now','-1 minute')""", (ip,))
        count = c.fetchone()[0]
        conn.close()
        return float(count)
    except:
        return 0.0


def _get_same_ip(ip: str) -> float:
    try:
        conn = sqlite3.connect(DB_PATH)
        c    = conn.cursor()
        c.execute("""SELECT COUNT(*) FROM request_logs
                     WHERE client_ip=? AND timestamp>=datetime('now','-5 minutes')""", (ip,))
        count = c.fetchone()[0]
        conn.close()
        return float(count)
    except:
        return 0.0


def _get_failed_auth(ip: str) -> float:
    """Count recent 401 responses from this IP — key feature for brute force."""
    try:
        conn = sqlite3.connect(DB_PATH)
        c    = conn.cursor()
        c.execute("""SELECT COUNT(*) FROM request_logs
                     WHERE client_ip=? AND status_code=401
                     AND timestamp>=datetime('now','-10 minutes')""", (ip,))
        count = c.fetchone()[0]
        conn.close()
        return float(count)
    except:
        return 0.0


def _name_attack(path, status_code, response_time_ms,
                 request_size, response_size) -> str:
    """Rule-based attack naming — used when RandomForest is not available."""
    raw_ratio  = response_size / (request_size + 64)
    path_lower = path.lower()

    # Check login/auth first — most specific
    if ("login" in path_lower or "auth" in path_lower) and status_code == 401:
        return "brute_force_login"
    if "limit=99999" in path or "limit=9999" in path or is_bulk_path(path):
        return "resource_exhaustion"
    if response_time_ms > 30000:
        return "slow_loris"
    if raw_ratio > 1000:
        return "dns_amplification"
    if status_code == 429:
        return "nxdomain_flood"
    if "../" in path or "%00" in path or "<script" in path_lower:
        return "path_traversal"
    if "domain=" in path and len(path) > 150:
        return "dns_tunneling"
    if status_code == 404:
        return "subdomain_enumeration"
    if status_code == 401:
        return "brute_force_login"
    return "dns_spoofing"


def is_bulk_path(path: str) -> bool:
    if "limit=" not in path:
        return False
    try:
        val = int("".join(filter(str.isdigit, path.split("limit=")[-1][:8])))
        return val >= 999
    except:
        return False


# ── Override scoring ──────────────────────────────────────────────────────────
def _override_score(features: list, path: str, status_code: int,
                    response_time_ms: float, request_size: int,
                    response_size: int) -> float | None:
    """
    Returns a forced score for obvious attacks the model may miss.
    Returns None to let the ML model decide normally.
    """
    raw_ratio   = response_size / (request_size + 64)
    failed_auth = features[13]
    rpm         = features[11]
    path_lower  = path.lower()

    # ── Brute force login ─────────────────────────────────────────────────
    # Flag on the VERY FIRST 401 on login/auth — don't wait for count to build
    if status_code == 401 and ("login" in path_lower or "auth" in path_lower):
        return 0.83

    # Also flag when failed_auth count builds up on any path
    if failed_auth >= 3:
        return 0.83

    # ── DNS Amplification ─────────────────────────────────────────────────
    if raw_ratio > 1000:
        return 0.88

    # ── Resource exhaustion ───────────────────────────────────────────────
    if is_bulk_path(path) and response_size > 500_000:
        return 0.85

    # ── Slow loris ────────────────────────────────────────────────────────
    if response_time_ms > 25000:
        return 0.90

    # ── Path traversal ────────────────────────────────────────────────────
    if any(x in path for x in ["../", "%00", "<script", "etc/passwd", ".env"]):
        return 0.75

    # ── NXDOMAIN flood ────────────────────────────────────────────────────
    if rpm > 80 and status_code == 404:
        return 0.78

    # ── General flood ─────────────────────────────────────────────────────
    if rpm > 150:
        return 0.80

    return None


# ── Detector class ────────────────────────────────────────────────────────────
class _Detector:

    def predict(self, features: list):
        score      = self._score(features)
        is_anomaly = score >= 0.4
        return is_anomaly, round(score, 4)

    def _score(self, features: list) -> float:
        if _iso_forest is None:
            return self._rule_score(features)
        X = np.array(features, dtype=float).reshape(1, -1)
        if _scaler:
            X = _scaler.transform(X)
        raw   = _iso_forest.decision_function(X)[0]
        score = float(np.clip(-raw * 1.5, 0, 1))
        return score

    def predict_with_context(self, features: list, path: str,
                             status_code: int, response_time_ms: float,
                             request_size: int, response_size: int):
        """Full prediction with override logic. Called by middleware."""
        override = _override_score(features, path, status_code,
                                   response_time_ms, request_size, response_size)
        if override is not None:
            return True, round(override, 4)
        score      = self._score(features)
        is_anomaly = score >= 0.4
        return is_anomaly, round(score, 4)

    def _rule_score(self, features: list) -> float:
        try:
            rt        = features[4]
            amp       = features[18]
            rpm       = features[11]
            fail_auth = features[13]
            s         = 0.0
            if rt        > 15000: s += 0.45
            elif rt      > 5000:  s += 0.25
            if amp       > 6.0:   s += 0.40
            elif amp     > 4.0:   s += 0.20
            if rpm       > 100:   s += 0.25
            if fail_auth > 3:     s += 0.30
            if features[19]:      s += 0.20
            return min(s, 1.0)
        except:
            return 0.0

    def score_full(self, method, path, status_code, response_time_ms,
                   request_size, response_size, client_ip) -> dict:
        """Full scoring used by /anomaly/check endpoint."""
        features = extract_features(method, path, status_code,
                                    response_time_ms, request_size,
                                    response_size, client_ip)

        is_anomaly, anomaly_score = self.predict_with_context(
            features, path, status_code, response_time_ms,
            request_size, response_size
        )

        severity = ("HIGH"   if anomaly_score >= 0.7 else
                    "MEDIUM" if anomaly_score >= 0.4 else "LOW")

        attack_type = "normal"
        algorithm   = "IsolationForest"

        if is_anomaly:
            if _has_rf and _rf and _label_enc:
                X = np.array(features, dtype=float).reshape(1, -1)
                if _scaler:
                    X = _scaler.transform(X)
                pred        = _rf.predict(X)[0]
                attack_type = _label_enc.inverse_transform([pred])[0]
                algorithm   = "RandomForest"
            else:
                attack_type = _name_attack(path, status_code,
                                           response_time_ms,
                                           request_size, response_size)
                algorithm   = "rule-based"

        return {
            "anomaly_score": round(anomaly_score, 4),
            "is_anomaly":    is_anomaly,
            "severity":      severity,
            "attack_type":   attack_type,
            "algorithm":     algorithm,
            "message":       (
                f"Detected as {attack_type.replace('_',' ')} by {algorithm}"
                if is_anomaly else
                "Traffic looks normal"
            ),
        }


# ── Module-level singleton ────────────────────────────────────────────────────
detector = _Detector()


# ── Standalone helper functions (imported by middleware.py) ───────────────────
def log_request(method, path, status_code, response_time,
                request_size, response_size, client_ip,
                is_anomaly, anomaly_score):
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("""
            INSERT INTO request_logs
            (timestamp,method,path,status_code,response_time,
             request_size,response_size,client_ip,is_anomaly,anomaly_score)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, (datetime.utcnow().isoformat(), method, path, status_code,
              response_time, request_size, response_size, client_ip,
              int(is_anomaly), anomaly_score))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[!] log_request: {e}")


def log_alert(method, path, status_code, response_time,
              client_ip, anomaly_score, attack_type="unknown"):
    severity = ("HIGH"   if anomaly_score >= 0.7 else
                "MEDIUM" if anomaly_score >= 0.4 else "LOW")
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("""
            INSERT INTO anomaly_alerts
            (timestamp,method,path,status_code,response_time,
             client_ip,anomaly_score,severity,attack_type,acknowledged)
            VALUES (?,?,?,?,?,?,?,?,?,0)
        """, (datetime.utcnow().isoformat(), method, path, status_code,
              response_time, client_ip, anomaly_score, severity, attack_type))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"[!] log_alert: {e}")


def init_anomaly_db():
    """Called from main.py on startup to ensure tables exist."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS request_logs (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp     TEXT,
                method        TEXT,
                path          TEXT,
                status_code   INTEGER,
                response_time REAL,
                request_size  INTEGER,
                response_size INTEGER,
                client_ip     TEXT,
                is_anomaly    INTEGER DEFAULT 0,
                anomaly_score REAL    DEFAULT 0.0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS anomaly_alerts (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp     TEXT,
                method        TEXT,
                path          TEXT,
                status_code   INTEGER,
                response_time REAL,
                client_ip     TEXT,
                anomaly_score REAL,
                severity      TEXT,
                attack_type   TEXT,
                acknowledged  INTEGER DEFAULT 0
            )
        """)
        conn.commit()
        conn.close()
        print("[✓] Anomaly DB tables ready")
    except Exception as e:
        print(f"[!] init_anomaly_db: {e}")

