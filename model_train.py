"""
model_train.py — Hybrid ML version (fixed)
Auto-detects column names from your CSV so it never crashes on missing columns.
Run: python -m anomaly.model_train
"""

import pandas as pd
import numpy as np
import pickle
from pathlib import Path
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.preprocessing import RobustScaler, LabelEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report

CSV_PATH   = Path(__file__).parent / "dns_traffic_dataset.csv"
MODEL_PATH = Path(__file__).parent / "anomaly_model.pkl"


def get_col(df, *candidates, default=0):
    """Return first matching column name found in df, or a default Series."""
    for c in candidates:
        if c in df.columns:
            return df[c]
    return pd.Series(default, index=df.index)


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    print(f"    CSV columns: {list(df.columns)}")

    method_map = {"GET":0,"POST":1,"PUT":2,"DELETE":3,"PATCH":4}

    # ── method ────────────────────────────────────────────────────────────
    method_series = get_col(df, "method", "http_method", "request_method")
    df["method_enc"] = method_series.map(method_map).fillna(0)

    # ── path / url ────────────────────────────────────────────────────────
    path_series = get_col(df, "path", "url", "endpoint", "request_path", "uri")
    path_series = path_series.astype(str).fillna("/")
    df["path_depth"]  = path_series.str.count("/")
    df["path_length"] = path_series.str.len()
    df["is_dns_endpoint"]   = path_series.str.contains("/dns/",   na=False).astype(int)
    df["is_admin_endpoint"] = path_series.str.contains("/admin",  na=False).astype(int)
    df["has_suspicious_chars"] = path_series.str.contains(r"\.\.|//|%00|script|<|>", na=False).astype(int)
    df["is_bulk_request"]      = path_series.str.contains(r"limit=\d{4,}", na=False).astype(int)
    df["path_has_query"]       = path_series.str.contains(r"\?", na=False).astype(int)
    df["domain_query_length"]  = path_series.str.extract(r"domain=([^&]+)")[0].str.len().fillna(0)

    # ── status code ───────────────────────────────────────────────────────
    status = get_col(df, "status_code", "status", "http_status", "response_code")
    status = pd.to_numeric(status, errors="coerce").fillna(200)
    df["status_code"]   = status
    df["is_error"]      = (status >= 400).astype(int)
    df["is_server_error"] = (status >= 500).astype(int)
    df["is_429"]        = (status == 429).astype(int)

    # ── response time ─────────────────────────────────────────────────────
    rt = get_col(df, "response_time_ms", "response_time", "latency",
                 "duration_ms", "duration", "time_ms")
    df["response_time_ms"] = pd.to_numeric(rt, errors="coerce").fillna(100)

    # ── sizes ─────────────────────────────────────────────────────────────
    req_size = get_col(df, "request_size", "req_size", "request_bytes",
                       "bytes_in", "content_length", "req_bytes")
    resp_size = get_col(df, "response_size", "resp_size", "response_bytes",
                        "bytes_out", "response_length", "resp_bytes",
                        "bytes_sent", "size")
    df["request_size"]  = pd.to_numeric(req_size,  errors="coerce").fillna(64)
    df["response_size"] = pd.to_numeric(resp_size, errors="coerce").fillna(256)

    # ── derived ───────────────────────────────────────────────────────────
    df["amplification_ratio"] = (df["response_size"] / (df["request_size"] + 1)).clip(0, 500)
    df["response_entropy"]    = (df["response_size"] % 256) / 256.0

    # ── traffic rate features (use from CSV if present, else default) ─────
    df["requests_per_minute"] = pd.to_numeric(
        get_col(df, "requests_per_minute", "rpm", "req_per_min"), errors="coerce"
    ).fillna(10)
    df["same_ip_requests"] = pd.to_numeric(
        get_col(df, "same_ip_requests", "same_ip", "ip_count"), errors="coerce"
    ).fillna(1)
    df["failed_auth_count"] = pd.to_numeric(
        get_col(df, "failed_auth_count", "auth_failures", "failed_auth"), errors="coerce"
    ).fillna(0)

    # ── compound features ─────────────────────────────────────────────────
    df["is_post_to_dns"]  = ((method_series.str.upper()=="POST") & df["is_dns_endpoint"].astype(bool)).astype(int)
    df["method_path_risk"] = df["method_enc"] * df["is_dns_endpoint"]

    return df


FEATURES = [
    "method_enc","path_depth","path_length","status_code",
    "response_time_ms","request_size","response_size",
    "is_dns_endpoint","is_admin_endpoint","is_error","is_server_error",
    "requests_per_minute","same_ip_requests","failed_auth_count",
    "domain_query_length","response_entropy","has_suspicious_chars",
    "is_bulk_request","amplification_ratio","is_429","is_post_to_dns",
    "path_has_query","method_path_risk",
]


def train():
    print("[*] Loading dataset...")
    df = pd.read_csv(CSV_PATH)
    print(f"    {len(df)} rows loaded")

    df = engineer_features(df)

    # Verify all features exist
    missing = [f for f in FEATURES if f not in df.columns]
    if missing:
        print(f"[!] Still missing after engineering: {missing}")
        return

    X = df[FEATURES].fillna(0).values
    print(f"    Feature matrix: {X.shape}")

    # ── Scaler ────────────────────────────────────────────────────────────
    scaler   = RobustScaler()
    X_scaled = scaler.fit_transform(X)

    # ── Model 1: IsolationForest ──────────────────────────────────────────
    print("\n[*] Training IsolationForest (unsupervised)...")
    iso = IsolationForest(
        n_estimators=300,
        contamination=0.08,
        max_features=0.85,
        random_state=42,
        n_jobs=-1,
    )
    iso.fit(X_scaled)
    raw_scores = iso.decision_function(X_scaled)
    iso_scores = np.clip(-raw_scores * 1.5, 0, 1)
    print(f"    Anomaly rate: {(iso_scores > 0.5).mean()*100:.1f}%")
    print(f"    IsolationForest: DONE")

    # ── Model 2: RandomForest ─────────────────────────────────────────────
    rf        = None
    label_enc = None

    label_col = None
    for col in ["attack_type","label","class","category","type","attack","is_attack"]:
        if col in df.columns:
            label_col = col
            break

    if label_col:
        print(f"\n[*] Training RandomForest (supervised) on '{label_col}'...")
        label_enc = LabelEncoder()
        y = label_enc.fit_transform(df[label_col].fillna("normal").astype(str))

        X_tr, X_te, y_tr, y_te = train_test_split(
            X_scaled, y, test_size=0.2, random_state=42, stratify=y
        )
        rf = RandomForestClassifier(
            n_estimators=300,
            max_depth=20,
            random_state=42,
            n_jobs=-1,
            class_weight="balanced",
        )
        rf.fit(X_tr, y_tr)
        y_pred  = rf.predict(X_te)
        acc     = (y_pred == y_te).mean() * 100
        print(f"    Accuracy: {acc:.1f}%")
        print(f"    Classes:  {list(label_enc.classes_)}")
        print("\n" + classification_report(
            y_te, y_pred,
            target_names=label_enc.classes_,
            zero_division=0
        ))
        print(f"    RandomForest: DONE")
    else:
        print(f"\n[!] No label column found in CSV.")
        print(f"    Checked: attack_type, label, class, category, type, attack")
        print(f"    RandomForest skipped — IsolationForest will handle all scoring.")

    # ── Save bundle ───────────────────────────────────────────────────────
    bundle = {
        "scaler":        scaler,
        "iso_forest":    iso,
        "random_forest": rf,
        "label_encoder": label_enc,
        "features":      FEATURES,
        "has_rf":        rf is not None,
    }
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(bundle, f)

    print(f"\n[✓] Saved to {MODEL_PATH}")
    print(f"    IsolationForest : ready")
    print(f"    RandomForest    : {'ready — names attack types' if rf else 'skipped'}")


if __name__ == "__main__":
    train()
